import base64
import datetime as dt
import importlib.util
import io
import json
import time
from pathlib import Path

import pytest
from conftest import HEADERS, create, key, make_invite, needs_db, pq_key
from fastapi.testclient import TestClient

from app import inspections, policy, worker
from app.main import app
from app.nodes import NodeError, set_analysis

pytestmark = needs_db
spec = importlib.util.spec_from_file_location("health_warn", Path(__file__).parents[2] / "deploy" / "health_warn.py")
health_warn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health_warn)
SEALED = {"epk": "e", "iv": "i", "ct": "c"}


class FakeAnalysis:
    def __init__(self):
        self.cleared, self.down, self.reports, self.flushes, self.waiting = [], False, 0, 0, 0
        self.connected = ["sg"]
        self.lists_at = int(time.time()) - 3600
        self.summaries: list[str] = []  # the keys each summary was sealed to
        self.report_keys: list[str] = []  # the keys each report was sealed to
        self.sealed: dict = SEALED  # what the report comes back as
        self.research = True  # whether its keys are set for research inspections
        self.marks: dict[str, tuple] = {}  # research id: (node, address, until), while it is marked
        self.stopped: list[str] = []
        self.deleted: list[str] = []
        self.research_down = False
        self.given_up: object = 0
        self.disk_used: float | None = 0.1  # None: an analysis host from before it said how full its disk is
        self.keys: dict[tuple, tuple] = {}  # (node, address): the keys given at the start

    def report(self, node, address, public_key):
        if self.down:
            raise NodeError("timeout")
        # as inspect/analyze.py: with keys given at the start, no other is taken
        if (node, address) in self.keys and public_key != self.keys[node, address][0]:
            raise NodeError("report: not the key given when the inspection started")
        self.reports += 1
        self.report_keys.append(public_key)
        return self.sealed

    def summary(self, node, address, public_key):
        if self.down:
            raise NodeError("timeout")
        if (node, address) in self.keys and public_key not in self.keys[node, address][1]:
            raise NodeError("summary: not the key given when the inspection started")
        self.summaries.append(public_key)
        return {"sealed_to": public_key}

    def start(self, node, address, report_key, summary_keys):
        if self.down:
            raise NodeError("timeout")
        self.cleared.append((node, address))
        self.keys[node, address] = (report_key, list(summary_keys))

    def clear(self, node, address):
        if self.down:
            raise NodeError("timeout")
        self.cleared.append((node, address))
        self.keys.pop((node, address), None)

    def status(self):
        if self.down:
            raise NodeError("timeout")
        status = {"last_batch": 1, "waiting": self.waiting, "connected": self.connected, "research": self.research}
        if self.disk_used is not None:
            status["disk_used"] = self.disk_used
            status["given_up"] = self.given_up
        # an analysis host from before it said how old its lists are has no "lists_at" at all
        return status if self.lists_at is False else {**status, "lists_at": self.lists_at}

    def flush(self):
        if self.down:
            raise NodeError("timeout")
        self.flushes += 1

    def research_start(self, node, address, until):
        if self.down or self.research_down:
            raise NodeError("timeout")
        rid = f"{len(self.marks) + len(self.deleted) + 1:016x}"
        self.marks[rid] = (node, address, until)
        return rid

    def research_stop(self, rid):
        if self.down:
            raise NodeError("timeout")
        self.stopped.append(rid)

    def research_delete(self, rid):
        if self.down:
            raise NodeError("timeout")
        self.marks.pop(rid, None)
        self.deleted.append(rid)


@pytest.fixture
def analysis():
    fake = FakeAnalysis()
    set_analysis(fake)
    yield fake
    set_analysis(None)


@pytest.fixture
def device(signed_in, node, analysis):
    return create(signed_in).json()["id"]


def start(client, device_id, **kw):
    body = {"consent_version": policy.INSPECT_CONSENT_VERSION, "public_key": key()} | kw
    return client.post(f"/api/devices/{device_id}/inspection", json=body, headers=HEADERS)


def read(client, device_id):
    return client.get(f"/api/devices/{device_id}/inspection").json()


def confirm(client, device_id, node, db, address="10.8.1.2"):
    code = start(client, device_id).json()["code"]
    node.confirms.append({"code": code, "address": address})
    worker.tick(db)
    return code


def finish_it(db):
    """The steps of ending an inspection, without waiting for the seconds between them."""
    worker.tick(db)
    db.execute("UPDATE device_inspections SET stopped_at = now() - interval '1 minute' WHERE stopped_at IS NOT NULL")
    worker.tick(db)
    worker.tick(db)


def test_nothing_starts_until_it_is_confirmed_on_the_device(signed_in, node, db, device):
    r = start(signed_in, device).json()
    assert r["url"] == f"https://{policy.INSPECT_CONFIRM_HOST_BEFORE}/c/{r['code']}" and r["minutes"] == policy.INSPECT_CONFIRM_MINUTES
    worker.tick(db)
    assert node.inspecting == {} and read(signed_in, device)["status"] == "confirming"


def test_confirming_on_the_device_starts_it_for_the_days_in_the_policy(signed_in, node, db, device, analysis):
    code = confirm(signed_in, device, node, db)
    after = read(signed_in, device)
    assert after["status"] == "active" and device in node.inspecting
    days = (node.inspecting[device] - dt.datetime.now(dt.UTC).timestamp()) / 86400
    assert policy.INSPECT_DAYS - 0.1 < days <= policy.INSPECT_DAYS
    assert code in node.acked
    # the address may have been someone else's: nothing of theirs carries over
    assert analysis.cleared == [("sg", "10.8.1.2")]
    assert db.execute("SELECT code_hmac FROM device_inspections").fetchone()[0] is None


def test_a_code_opened_on_another_device_confirms_nothing(signed_in, node, db, device):
    code = confirm(signed_in, device, node, db, address="10.8.1.99")
    assert read(signed_in, device)["status"] == "confirming" and node.inspecting == {}
    assert code in node.acked


def test_a_code_is_not_stored_as_it_is(signed_in, db, device):
    code = start(signed_in, device).json()["code"]
    assert bytes(db.execute("SELECT code_hmac FROM device_inspections").fetchone()[0]) != code.encode()


def test_an_unconfirmed_request_goes_away(signed_in, db, device):
    start(signed_in, device)
    db.execute("UPDATE device_inspections SET code_at = now() - interval '31 minutes'")
    # past its time it is gone for the page at once, and from the database at the next tick
    assert read(signed_in, device)["status"] == "none"
    worker.tick(db)
    assert db.execute("SELECT count(*) FROM device_inspections").fetchone()[0] == 0


def test_the_page_is_told_how_long_the_link_is_good_for(signed_in, db, device):
    start(signed_in, device)
    assert policy.INSPECT_CONFIRM_MINUTES * 60 - 5 < read(signed_in, device)["confirm_seconds"] <= policy.INSPECT_CONFIRM_MINUTES * 60
    db.execute("UPDATE device_inspections SET code_at = now() - interval '28 minutes'")
    assert 100 < read(signed_in, device)["confirm_seconds"] <= 120


def renew(client, device_id):
    return client.post(f"/api/devices/{device_id}/inspection/code", headers=HEADERS)


def test_a_new_link_replaces_the_old_one_and_starts_the_time_again(signed_in, node, db, device):
    old = start(signed_in, device).json()["code"]
    db.execute("UPDATE device_inspections SET code_at = now() - interval '28 minutes'")
    created, consented = db.execute("SELECT created_at, consented_on FROM device_inspections").fetchone()
    r = renew(signed_in, device).json()
    assert r["code"] != old and r["url"] == f"https://{policy.INSPECT_CONFIRM_HOST_BEFORE}/c/{r['code']}"
    assert r["minutes"] == policy.INSPECT_CONFIRM_MINUTES
    assert read(signed_in, device)["confirm_seconds"] > policy.INSPECT_CONFIRM_MINUTES * 60 - 5
    # when it was asked for and agreed to stay as they were
    assert db.execute("SELECT created_at, consented_on FROM device_inspections").fetchone() == (created, consented)
    # the old link confirms nothing, the new one does
    node.confirms.append({"code": old, "address": "10.8.1.2"})
    worker.tick(db)
    assert read(signed_in, device)["status"] == "confirming" and old in node.acked
    node.confirms.append({"code": r["code"], "address": "10.8.1.2"})
    worker.tick(db)
    assert read(signed_in, device)["status"] == "active"


def test_a_link_past_its_time_cannot_be_renewed(signed_in, db, device):
    start(signed_in, device)
    db.execute("UPDATE device_inspections SET code_at = now() - interval '31 minutes'")
    r = renew(signed_in, device)
    assert r.status_code == 409 and r.json() == {"error": "inspection_expired"}


def test_only_a_link_waiting_to_be_opened_is_renewed(signed_in, node, db, device):
    assert renew(signed_in, device).json() == {"error": "inspection_expired"}
    confirm(signed_in, device, node, db)
    assert renew(signed_in, device).json() == {"error": "inspection_expired"}
    assert db.execute("SELECT code_hmac FROM device_inspections").fetchone()[0] is None


def test_the_node_is_given_the_code_the_device_confirmed(signed_in, node, db, device):
    """The node starts only when it holds the code as confirmed by the device (node/awgctl, confirmed)."""
    code = start(signed_in, device).json()["code"]
    node.confirms.append({"code": code, "address": "10.8.1.2"})
    original, seen = node.inspect_on, []
    node.inspect_on = lambda host, device_id, until, code: (seen.append(code), original(host, device_id, until, code))[1]
    worker.tick(db)
    assert seen == [code] and read(signed_in, device)["status"] == "active"


def test_a_node_that_does_not_hold_the_confirmation_starts_nothing(signed_in, node, db, device):
    code = start(signed_in, device).json()["code"]
    node.confirms.append({"code": code, "address": "10.8.1.2"})
    original = node.inspect_on
    node.inspect_on = lambda host, device_id, until, code: original(host, device_id, until, "ZZZZZZZZ23456789")
    worker.tick(db)
    assert read(signed_in, device)["status"] == "confirming" and device not in node.inspecting


def test_the_node_down_at_confirmation_is_tried_again(signed_in, node, db, device):
    code = start(signed_in, device).json()["code"]
    node.confirms.append({"code": code, "address": "10.8.1.2"})
    original = node.inspect_on
    node.inspect_on = lambda *a: (_ for _ in ()).throw(NodeError("timeout"))
    worker.tick(db)
    assert read(signed_in, device)["status"] == "confirming" and code not in node.acked
    node.inspect_on = original
    worker.tick(db)
    assert read(signed_in, device)["status"] == "active"


@pytest.mark.parametrize(("body", "status", "err"), [
    ({"consent_version": "1999-01-01"}, 400, "consent_outdated"),
    ({"public_key": "nope"}, 400, "invalid_key"),
    ({"public_key": key() + "\n"}, 400, "invalid_key"),
    # a post-quantum key one character short, in upper case, or as an X25519 age recipient
    ({"public_key": pq_key()[:-1]}, 400, "invalid_key"),
    ({"public_key": pq_key().upper()}, 400, "invalid_key"),
    ({"public_key": "age1" + pq_key()[7:66]}, 400, "invalid_key"),
    # longer than any key: refused before it is looked at
    ({"public_key": pq_key() + "q"}, 422, None),
])
def test_bad_requests(signed_in, device, body, status, err):
    r = start(signed_in, device, **body)
    assert r.status_code == status and (err is None or r.json() == {"error": err})


@pytest.mark.parametrize("make", [key, pq_key], ids=["x25519", "post-quantum"])
def test_either_kind_of_key_has_the_report_sealed_to_it(signed_in, node, db, device, analysis, make):
    """A key made before post-quantum keys, 44 characters of base64, and an age post-quantum one, `age1pq1` and 1952
    more: either goes to the analysis host as it is, and what comes back is kept as it is."""
    public = make()
    analysis.sealed = {"v": 2, "age": "YWdlLWVuY3J5cHRpb24ub3JnL3YxCg=="}
    code = start(signed_in, device, public_key=public).json()["code"]
    node.confirms.append({"code": code, "address": "10.8.1.2"})
    worker.tick(db)
    assert read(signed_in, device)["status"] == "active"
    assert analysis.report_keys and set(analysis.report_keys) == {public}
    assert read(signed_in, device)["report"] == analysis.sealed


def test_without_an_analysis_host_it_is_not_offered(signed_in, node):
    set_analysis(None)
    device_id = create(signed_in).json()["id"]
    r = start(signed_in, device_id)
    assert r.status_code == 503 and r.json() == {"error": "inspection_unavailable"}


def test_only_the_devices_account(signed_in, db, device):
    other = TestClient(app, base_url="https://testserver")
    other.post("/api/redeem", json={"code": make_invite(db)}, headers=HEADERS)
    assert start(other, device).status_code == 404
    assert other.get(f"/api/devices/{device}/inspection").status_code == 404
    assert other.delete(f"/api/devices/{device}/inspection", headers=HEADERS).status_code == 404
    assert renew(other, device).status_code == 404


def test_one_at_a_time(signed_in, node, db, device):
    confirm(signed_in, device, node, db)
    assert start(signed_in, device).json() == {"error": "inspection_running"}


def test_a_suspended_device_cannot_start(signed_in, db, device):
    db.execute("UPDATE devices SET status = 'suspended'")
    assert start(signed_in, device).json() == {"error": "device_not_active"}


def test_turning_it_off_stops_the_node_and_keeps_a_report_for_seven_days(signed_in, node, db, device, analysis):
    confirm(signed_in, device, node, db)
    assert signed_in.delete(f"/api/devices/{device}/inspection", headers=HEADERS).status_code == 200
    finish_it(db)
    after = read(signed_in, device)
    assert after["status"] == "ended" and device not in node.inspecting
    assert after["report"] == SEALED
    assert after["report_until"] == (dt.datetime.now(dt.UTC).date() + dt.timedelta(days=policy.INSPECT_REPORT_DAYS)).isoformat()
    # the analysis host keeps nothing once the report is out
    assert analysis.cleared.count(("sg", "10.8.1.2")) == 2


def test_an_inspection_ended_early_says_when_it_stopped(signed_in, node, db, device, analysis):
    confirm(signed_in, device, node, db)
    # running: nothing has stopped yet
    assert read(signed_in, device)["stopped_at"] is None
    signed_in.delete(f"/api/devices/{device}/inspection", headers=HEADERS)
    finish_it(db)
    after = read(signed_in, device)
    stopped, ends = (dt.datetime.fromisoformat(after[k]) for k in ("stopped_at", "ends_at"))
    # the report's days end where copying stopped, days before the planned end
    assert after["status"] == "ended" and stopped < ends - dt.timedelta(days=policy.INSPECT_DAYS - 1)
    assert abs(stopped - dt.datetime.now(dt.UTC)) < dt.timedelta(minutes=5)


def test_it_ends_by_itself_on_the_day(signed_in, node, db, device):
    confirm(signed_in, device, node, db)
    db.execute("UPDATE device_inspections SET ends_at = now() - interval '1 minute'")
    finish_it(db)
    assert read(signed_in, device)["status"] == "ended" and device not in node.inspecting


def test_the_analysis_host_down_at_the_end_is_tried_again(signed_in, node, db, device, analysis):
    confirm(signed_in, device, node, db)
    signed_in.delete(f"/api/devices/{device}/inspection", headers=HEADERS)
    analysis.down = True
    finish_it(db)
    assert read(signed_in, device)["status"] == "ending"
    analysis.down = False
    finish_it(db)
    assert read(signed_in, device)["report"] == SEALED


def test_a_report_past_its_days_is_gone(signed_in, node, db, device):
    confirm(signed_in, device, node, db)
    signed_in.delete(f"/api/devices/{device}/inspection", headers=HEADERS)
    finish_it(db)
    db.execute("UPDATE device_inspections SET report_until = current_date - 1")
    worker.tick(db)
    assert read(signed_in, device)["status"] == "none"
    assert db.execute("SELECT count(*) FROM device_inspections").fetchone()[0] == 0


def test_a_report_on_its_last_day_is_still_there(signed_in, node, db, device):
    confirm(signed_in, device, node, db)
    signed_in.delete(f"/api/devices/{device}/inspection", headers=HEADERS)
    finish_it(db)
    db.execute("UPDATE device_inspections SET report_until = current_date")
    worker.tick(db)
    assert read(signed_in, device)["report"] == SEALED


def test_the_node_stops_first_and_the_rest_waits_for_what_was_on_its_way(signed_in, node, db, device, analysis):
    confirm(signed_in, device, node, db)
    signed_in.delete(f"/api/devices/{device}/inspection", headers=HEADERS)
    worker.tick(db)
    assert device not in node.inspecting and read(signed_in, device)["status"] == "ending"
    worker.tick(db)
    assert analysis.flushes == 0


def test_the_report_waits_for_what_is_still_being_analysed(signed_in, node, db, device, analysis):
    confirm(signed_in, device, node, db)
    signed_in.delete(f"/api/devices/{device}/inspection", headers=HEADERS)
    analysis.reports = 0  # the report so far, from the tick that confirmed it
    analysis.waiting = 1
    finish_it(db)
    assert analysis.flushes == 1 and analysis.reports == 0 and read(signed_in, device)["status"] == "ending"
    # nothing is cleared before the report, or the last packets' results would come back afterwards
    assert analysis.cleared.count(("sg", "10.8.1.2")) == 1
    analysis.waiting = 0
    worker.tick(db)
    assert read(signed_in, device)["report"] == SEALED


def test_a_capture_that_cannot_be_analysed_does_not_hold_the_report_back(signed_in, node, db, device, analysis):
    confirm(signed_in, device, node, db)
    signed_in.delete(f"/api/devices/{device}/inspection", headers=HEADERS)
    analysis.waiting = 1
    finish_it(db)
    db.execute("UPDATE device_inspections SET flushed_at = now() - interval '21 minutes'")
    worker.tick(db)
    assert read(signed_in, device)["status"] == "ended"


def test_the_person_can_delete_a_finished_report(signed_in, node, db, device):
    confirm(signed_in, device, node, db)
    signed_in.delete(f"/api/devices/{device}/inspection", headers=HEADERS)
    finish_it(db)
    signed_in.delete(f"/api/devices/{device}/inspection", headers=HEADERS)
    assert read(signed_in, device)["status"] == "none"


def test_a_new_inspection_can_follow_a_finished_one(signed_in, node, db, device):
    confirm(signed_in, device, node, db)
    signed_in.delete(f"/api/devices/{device}/inspection", headers=HEADERS)
    finish_it(db)
    assert start(signed_in, device).status_code == 200
    assert read(signed_in, device)["report"] is None


def test_a_running_inspection_gets_a_report_so_far(signed_in, node, db, device, analysis):
    confirm(signed_in, device, node, db)
    worker.tick(db, usage=True)
    assert read(signed_in, device)["report"] == SEALED


def test_deleting_the_device_takes_the_inspection_with_it(signed_in, node, db, device, analysis):
    confirm(signed_in, device, node, db)
    analysis.cleared.clear()
    signed_in.delete(f"/api/devices/{device}", headers=HEADERS)
    worker.tick(db)
    assert db.execute("SELECT count(*) FROM device_inspections").fetchone()[0] == 0
    # what the analysis host counted goes too, and the note of it
    assert analysis.cleared == [("sg", "10.8.1.2")]
    assert db.execute("SELECT count(*) FROM inspection_leftovers").fetchone()[0] == 0


def test_deleting_a_device_that_is_not_being_inspected_leaves_no_note(signed_in, db, device):
    signed_in.delete(f"/api/devices/{device}", headers=HEADERS)
    assert db.execute("SELECT count(*) FROM inspection_leftovers").fetchone()[0] == 0


INSPECTION_FIELDS = ("inspection", "inspection_ends_at", "inspection_days", "inspection_report_until", "inspection_confirm_minutes")


def listed(client) -> dict:
    """The inspection's own fields; a leader's request is in test_group_inspections.py."""
    return {k: v for k, v in client.get("/api/devices").json()[0].items()
            if k.startswith("inspection") and k not in ("inspection_request", "inspection_group")}


def test_the_device_list_says_there_is_one(signed_in, node, db, device):
    assert listed(signed_in) == dict.fromkeys(INSPECTION_FIELDS)
    code = start(signed_in, device).json()["code"]
    # the link's time from the policy, for the card to say; the same the inspection's page is told when it is made
    assert listed(signed_in) == {"inspection": "confirming", "inspection_ends_at": None,
                                 "inspection_days": policy.INSPECT_DAYS, "inspection_report_until": None,
                                 "inspection_confirm_minutes": policy.INSPECT_CONFIRM_MINUTES}
    node.confirms.append({"code": code, "address": "10.8.1.2"})
    worker.tick(db)
    assert signed_in.get("/api/devices").json()[0]["inspection"] == "active"


def test_the_device_list_gives_the_dates_the_inspection_page_has(signed_in, node, db, device, analysis):
    confirm(signed_in, device, node, db)
    page = read(signed_in, device)
    running = listed(signed_in)
    # the same end and the same days, so the card and the inspection's page count the same day
    assert running == {"inspection": "active", "inspection_ends_at": page["ends_at"], "inspection_days": page["days"],
                       "inspection_report_until": None, "inspection_confirm_minutes": None}
    signed_in.delete(f"/api/devices/{device}/inspection", headers=HEADERS)
    assert listed(signed_in)["inspection"] == "ending"
    finish_it(db)
    ended = listed(signed_in)
    assert ended["inspection"] == "ended" and ended["inspection_report_until"] == read(signed_in, device)["report_until"]


def test_the_device_list_drops_a_request_past_its_link(signed_in, db, device):
    start(signed_in, device)
    db.execute("UPDATE device_inspections SET code_at = now() - interval '31 minutes'")
    # as on the inspection's page, before the worker deletes it
    assert listed(signed_in) == dict.fromkeys(INSPECTION_FIELDS)


def test_the_device_list_never_carries_the_report(signed_in, node, db, device, analysis):
    """Only where the inspection stands: what it found stays on the inspection's own page (toomore/anoni-net-ws#461)."""
    confirm(signed_in, device, node, db)
    signed_in.delete(f"/api/devices/{device}/inspection", headers=HEADERS)
    finish_it(db)
    body = signed_in.get("/api/devices").json()
    assert set(listed(signed_in)) == set(INSPECTION_FIELDS)
    for value in SEALED.values():
        assert f"'{value}'" not in str(body)
    assert "report" not in str(body).replace("inspection_report_until", "")


def test_health_watches_the_analysis_host_only_while_something_is_inspected(client, signed_in, node, db, device, analysis):
    assert client.get("/internal/health").json()["analysis_age"] is None
    confirm(signed_in, device, node, db)
    worker.tick(db, usage=True)
    assert client.get("/internal/health").json()["analysis_age"] is not None


def test_health_says_how_long_ago_a_node_under_inspection_was_connected(client, signed_in, node, db, device, analysis):
    assert client.get("/internal/health").json()["stream_age"] == {}
    confirm(signed_in, device, node, db)
    assert client.get("/internal/health").json()["stream_age"]["sg"] is not None
    analysis.connected = []
    db.execute("UPDATE heartbeats SET at = now() - interval '20 minutes' WHERE name = 'stream:sg'")
    worker.tick(db, usage=True)
    assert client.get("/internal/health").json()["stream_age"]["sg"] >= 1200
    analysis.connected = ["sg"]
    worker.tick(db, usage=True)
    assert client.get("/internal/health").json()["stream_age"]["sg"] < 60


def test_health_says_how_old_the_lists_are_while_something_is_inspected(client, signed_in, node, db, device, analysis):
    assert client.get("/internal/health").json()["lists_age"] is None
    confirm(signed_in, device, node, db)
    worker.tick(db, usage=True)
    data = client.get("/internal/health").json()
    assert 3600 <= data["lists_age"] < 3700 and health_warn.evaluate(data)[0] == "ok"
    analysis.lists_at = int(time.time()) - 2 * 86400
    worker.tick(db, usage=True)
    data = client.get("/internal/health").json()
    assert data["lists_age"] >= 2 * 86400
    state, lines = health_warn.evaluate(data)
    assert state == "lists" and "48 小時" in lines[0]


def test_a_list_that_was_never_downloaded_is_stale(client, signed_in, node, db, device, analysis):
    analysis.lists_at = None
    confirm(signed_in, device, node, db)
    worker.tick(db, usage=True)
    state, lines = health_warn.evaluate(client.get("/internal/health").json())
    assert state == "lists" and "還沒下載過" in lines[0]


def test_an_older_analysis_host_says_nothing_about_its_lists(client, signed_in, node, db, device, analysis):
    analysis.lists_at = False
    confirm(signed_in, device, node, db)
    worker.tick(db, usage=True)
    data = client.get("/internal/health").json()
    assert data["lists_age"] is None and health_warn.evaluate(data)[0] == "ok"


def test_health_warns_when_the_analysis_hosts_disk_fills(client, signed_in, node, db, device, analysis):
    assert client.get("/internal/health").json()["analysis_disk"] is None
    confirm(signed_in, device, node, db)
    worker.tick(db, usage=True)
    data = client.get("/internal/health").json()
    assert abs(data["analysis_disk"] - 0.1) < 1e-6 and health_warn.evaluate(data)[0] == "ok"
    analysis.disk_used = 0.85
    worker.tick(db, usage=True)
    state, lines = health_warn.evaluate(client.get("/internal/health").json())
    assert state == "disk" and "85%" in lines[0]
    assert "research_open false" in health_warn.check(client.get("/internal/health").json())[1]
    # with nothing being inspected nothing is written there, and nothing is said
    db.execute("UPDATE device_inspections SET status = 'ended'")
    assert client.get("/internal/health").json()["analysis_disk"] is None


def test_health_warns_of_captures_that_could_not_be_analysed(client, signed_in, node, db, device, analysis):
    assert client.get("/internal/health").json()["analysis_given_up"] is None
    confirm(signed_in, device, node, db)
    analysis.given_up = 2
    worker.tick(db, usage=True)
    state, lines = health_warn.evaluate(client.get("/internal/health").json())
    assert state == "given-up" and "2 份封包分析失敗" in lines[0]
    assert "vessel-inspect-batch" in health_warn.check(client.get("/internal/health").json())[1]
    # none any more, or an answer that is no count
    for value in (0, "2", True, -1, None):
        analysis.given_up = value
        worker.tick(db, usage=True)
        data = client.get("/internal/health").json()
        assert data["analysis_given_up"] == 0 and health_warn.evaluate(data)[0] == "ok"
    db.execute("UPDATE device_inspections SET status = 'ended'")
    assert client.get("/internal/health").json()["analysis_given_up"] is None


def test_an_older_analysis_host_says_nothing_about_its_disk(client, signed_in, node, db, device, analysis):
    analysis.disk_used = None
    confirm(signed_in, device, node, db)
    worker.tick(db, usage=True)
    data = client.get("/internal/health").json()
    assert data["analysis_disk"] is None and health_warn.evaluate(data)[0] == "ok"


def test_nothing_happens_without_an_analysis_host(db, node):
    set_analysis(None)
    inspections.tick(db, True)


# research inspections (toomore/anoni-net-ws#535, #559)


@pytest.fixture
def research(db, device):
    """Open, with places, for an account old enough and a device that has connected."""
    db.execute("UPDATE settings SET value = 'true' WHERE key = 'research_open'")
    db.execute("UPDATE settings SET value = '2' WHERE key = 'research_slots'")
    db.execute("UPDATE accounts SET created_on = current_date - %s", (policy.RESEARCH_ACCOUNT_DAYS,))
    db.execute("UPDATE devices SET connected = true")
    return device


def start_research(client, device_id, **kw):
    return start(client, device_id, consent_version=policy.RESEARCH_CONSENT_VERSION, research=True, **kw)


def confirm_research(client, device_id, node, db, address="10.8.1.2", **kw):
    code = start_research(client, device_id, **kw).json()["code"]
    node.confirms.append({"code": code, "address": address})
    worker.tick(db)
    return code


def slots(db) -> int:
    return int(db.execute("SELECT value FROM settings WHERE key = 'research_slots'").fetchone()[0])


def queued(db) -> list[str]:
    return [r[0] for r in db.execute("SELECT research_id FROM research_deletions")]


def test_research_is_not_offered_until_it_is_opened(signed_in, db, device):
    assert read(signed_in, device)["research_open"] is False
    assert start_research(signed_in, device).json() == {"error": "research_closed"}
    db.execute("UPDATE settings SET value = 'true' WHERE key = 'research_open'")
    assert read(signed_in, device)["research_open"] is True


def test_research_closed_never_asks_the_analysis_host(signed_in, db, device, analysis, monkeypatch):
    monkeypatch.setattr(analysis, "status", lambda: pytest.fail("asked the analysis host"))
    assert start_research(signed_in, device).json() == {"error": "research_closed"}


def test_turning_it_off_past_its_end_keeps_what_was_kept(signed_in, node, db, research, analysis):
    confirm_research(signed_in, research, node, db)
    (rid,) = analysis.marks
    db.execute("UPDATE device_inspections SET ends_at = now() - interval '1 minute'")
    signed_in.delete(f"/api/devices/{research}/inspection", headers=HEADERS)
    finish_it(db)
    assert read(signed_in, research)["research_early"] is False
    assert analysis.stopped == [rid] and analysis.deleted == []


def test_research_has_its_own_consent(signed_in, research):
    assert start(signed_in, research, research=True).json() == {"error": "consent_outdated"}
    assert read(signed_in, research)["research_consent_version"] == policy.RESEARCH_CONSENT_VERSION


def test_a_leaders_request_is_never_a_research_one(signed_in, research):
    r = start(signed_in, research, consent_version=policy.GROUP_INSPECT_CONSENT_VERSION, group=True, research=True)
    assert r.status_code == 400 and r.json() == {"error": "research_group"}


def test_research_waits_for_an_analysis_host_that_can_keep_it(signed_in, db, research, analysis):
    analysis.research = False
    assert start_research(signed_in, research).json() == {"error": "research_unavailable"}
    analysis.research, analysis.down = True, True
    assert start_research(signed_in, research).json() == {"error": "research_unavailable"}
    assert db.execute("SELECT count(*) FROM device_inspections").fetchone()[0] == 0


def test_research_needs_an_account_some_days_old(signed_in, db, research):
    db.execute("UPDATE accounts SET created_on = current_date - %s", (policy.RESEARCH_ACCOUNT_DAYS - 1,))
    assert start_research(signed_in, research).json() == {"error": "research_too_new"}


def test_research_needs_a_device_that_has_connected(signed_in, db, research):
    db.execute("UPDATE devices SET connected = false")
    assert start_research(signed_in, research).json() == {"error": "research_not_connected"}


def test_research_needs_a_place_and_one_waiting_holds_it(signed_in, db, research):
    db.execute("UPDATE settings SET value = '1' WHERE key = 'research_slots'")
    other = create(signed_in, name="laptop").json()["id"]
    db.execute("UPDATE devices SET connected = true")
    assert "code" in start_research(signed_in, research).json()
    assert start_research(signed_in, other).json() == {"error": "research_full"}
    db.execute("UPDATE settings SET value = '0' WHERE key = 'research_slots'")
    signed_in.delete(f"/api/devices/{research}/inspection", headers=HEADERS)
    assert start_research(signed_in, other).json() == {"error": "research_full"}


def test_only_so_many_research_inspections_at_once(signed_in, db, research, monkeypatch):
    monkeypatch.setattr(policy, "RESEARCH_AT_ONCE", 1)
    other = create(signed_in, name="laptop").json()["id"]
    db.execute("UPDATE devices SET connected = true")
    start_research(signed_in, research)
    assert start_research(signed_in, other).json() == {"error": "research_busy"}
    # an ordinary inspection is not held back by it
    assert "code" in start(signed_in, other).json()


def test_confirming_marks_it_after_clearing_and_takes_a_place(signed_in, node, db, research, analysis):
    confirm_research(signed_in, research, node, db)
    after = read(signed_in, research)
    assert after["status"] == "active" and after["research"] is True and research in node.inspecting
    (rid, (where, address, until)), = analysis.marks.items()
    ends = dt.datetime.fromisoformat(after["ends_at"])
    assert (where, address, until) == ("sg", "10.8.1.2", ends.date().isoformat())
    assert analysis.cleared == [("sg", "10.8.1.2")]
    assert db.execute("SELECT research_id FROM device_inspections").fetchone()[0] == rid
    assert slots(db) == 1


def test_an_ordinary_inspection_marks_nothing_and_takes_no_place(signed_in, node, db, research, analysis):
    confirm(signed_in, research, node, db)
    assert analysis.marks == {} and slots(db) == 2 and read(signed_in, research)["research"] is False


def test_no_copying_starts_before_the_mark(signed_in, node, db, research, analysis):
    analysis.research_down = True
    code = confirm_research(signed_in, research, node, db)
    assert research not in node.inspecting and read(signed_in, research)["status"] == "confirming"
    # the confirmation stays on the node for the next try
    assert code not in node.acked
    analysis.research_down = False
    worker.tick(db)
    assert read(signed_in, research)["status"] == "active" and len(analysis.marks) == 1


def test_a_mark_from_a_try_that_failed_after_it_is_deleted(signed_in, node, db, research, analysis, monkeypatch):
    real = node.inspect_on
    monkeypatch.setattr(node, "inspect_on", lambda *a: (_ for _ in ()).throw(NodeError("timeout")))
    confirm_research(signed_in, research, node, db)
    (first,) = analysis.marks
    assert db.execute("SELECT research_id, status FROM device_inspections").fetchone() == (first, "confirming")
    monkeypatch.setattr(node, "inspect_on", real)
    worker.tick(db)
    worker.tick(db)
    (second,) = analysis.marks
    assert second != first and first in analysis.deleted and queued(db) == []
    assert db.execute("SELECT research_id, status FROM device_inspections").fetchone() == (second, "active")
    assert slots(db) == 1


def test_a_research_inspection_that_runs_to_its_end_keeps_its_data_with_the_report(signed_in, node, db, research, analysis):
    confirm_research(signed_in, research, node, db)
    (rid,) = analysis.marks
    db.execute("UPDATE device_inspections SET ends_at = now() - interval '1 minute'")
    finish_it(db)
    after = read(signed_in, research)
    assert after["status"] == "ended" and after["research"] is True and after["research_early"] is False
    assert after["report_until"] == (dt.datetime.now(dt.UTC).date() + dt.timedelta(days=policy.RESEARCH_REPORT_DAYS)).isoformat()
    assert analysis.stopped == [rid] and analysis.deleted == []


def test_turning_research_off_early_deletes_what_was_kept(signed_in, node, db, research, analysis):
    confirm_research(signed_in, research, node, db)
    (rid,) = analysis.marks
    signed_in.delete(f"/api/devices/{research}/inspection", headers=HEADERS)
    assert queued(db) == [rid]
    finish_it(db)
    after = read(signed_in, research)
    assert after["status"] == "ended" and after["research_early"] is True
    # no research report to wait for: kept as an ordinary report is
    assert after["report_until"] == (dt.datetime.now(dt.UTC).date() + dt.timedelta(days=policy.INSPECT_REPORT_DAYS)).isoformat()
    assert analysis.deleted == [rid] and analysis.stopped == [] and queued(db) == []
    assert db.execute("SELECT research_id FROM device_inspections").fetchone()[0] is None


@pytest.mark.parametrize("how", ["report", "device", "account", "expired", "replaced"])
def test_what_was_kept_goes_with_the_report(signed_in, node, db, research, analysis, how):
    confirm_research(signed_in, research, node, db)
    (rid,) = analysis.marks
    if how == "device":
        signed_in.delete(f"/api/devices/{research}", headers=HEADERS)
    elif how == "account":
        db.execute("DELETE FROM accounts")
    else:
        db.execute("UPDATE device_inspections SET ends_at = now() - interval '1 minute'")
        finish_it(db)
        if how == "report":
            signed_in.delete(f"/api/devices/{research}/inspection", headers=HEADERS)
        elif how == "expired":
            db.execute("UPDATE device_inspections SET report_until = current_date - 1")
            worker.tick(db)
        else:
            start(signed_in, research)
    worker.tick(db)
    assert rid in analysis.deleted and queued(db) == []


def test_a_deletion_the_analysis_host_missed_is_tried_again(signed_in, node, db, research, analysis):
    confirm_research(signed_in, research, node, db)
    (rid,) = analysis.marks
    signed_in.delete(f"/api/devices/{research}", headers=HEADERS)
    analysis.down = True
    worker.tick(db)
    assert queued(db) == [rid]
    analysis.down = False
    worker.tick(db)
    assert analysis.deleted == [rid] and queued(db) == []


def ended_research(signed_in, node, db, research, analysis, **kw):
    """A research inspection that ran to its end, its data kept: its research id."""
    confirm_research(signed_in, research, node, db, **kw)
    (rid,) = analysis.marks
    db.execute("UPDATE device_inspections SET ends_at = now() - interval '1 minute'")
    finish_it(db)
    return rid


LEGACY_SEALED = {"epk": base64.b64encode(b"e" * 32).decode(), "iv": base64.b64encode(b"i" * 12).decode(),
                 "ct": base64.b64encode(b"ciphertext").decode()}
AGE_SEALED = {"v": 2, "age": base64.b64encode(b"age-encryption.org/v1\n-> mlkem768x25519 ...").decode()}


def deliver(monkeypatch, rid, sealed) -> None:
    from app import admin
    monkeypatch.setattr("sys.stdin", io.StringIO(sealed if isinstance(sealed, str) else json.dumps(sealed)))
    admin.main(["research", "deliver", rid])


def test_a_research_report_is_put_on_the_page_sealed_as_it_came(signed_in, node, db, research, analysis, monkeypatch, capsys):
    from app import admin
    rid = ended_research(signed_in, node, db, research, analysis)
    assert read(signed_in, research)["research_report"] is None
    admin.main(["research", "list"])
    assert f"{rid}  ended " in capsys.readouterr().out
    # the key to seal it to is the one the person's browser made
    admin.main(["research", "key", rid])
    assert capsys.readouterr().out.strip() == db.execute("SELECT public_key FROM device_inspections").fetchone()[0]
    deliver(monkeypatch, rid, LEGACY_SEALED)
    assert "delivered" in capsys.readouterr().out
    assert read(signed_in, research)["research_report"] == LEGACY_SEALED
    admin.main(["research", "list"])
    assert "delivered" in capsys.readouterr().out
    # again replaces it
    other = {**LEGACY_SEALED, "ct": base64.b64encode(b"another").decode()}
    deliver(monkeypatch, rid, other)
    assert "replaced" in capsys.readouterr().out and read(signed_in, research)["research_report"] == other
    # the inbox says it is there, and the note goes with the report
    notes = [n for n in signed_in.get("/api/inbox").json()["notes"] if n["kind"] == "research_report"]
    assert [n["device"] for n in notes] == [research] and notes[0]["key"].startswith(f"research_report:{research}:")
    assert signed_in.delete(f"/api/devices/{research}/inspection", headers=HEADERS).status_code == 200
    worker.tick(db)
    assert not [n for n in signed_in.get("/api/inbox").json()["notes"] if n["kind"] == "research_report"]


def test_a_research_report_past_its_days_goes_with_the_inspection(signed_in, node, db, research, analysis, monkeypatch):
    rid = ended_research(signed_in, node, db, research, analysis)
    deliver(monkeypatch, rid, LEGACY_SEALED)
    db.execute("UPDATE device_inspections SET report_until = current_date - 1")
    worker.tick(db)
    assert read(signed_in, research)["status"] == "none"
    assert db.execute("SELECT count(*) FROM device_inspections").fetchone()[0] == 0
    assert not [n for n in signed_in.get("/api/inbox").json()["notes"] if n["kind"] == "research_report"]


@pytest.mark.parametrize(("sealed", "why"), [
    ("not json", "not JSON"),
    ({"report": "plain"}, "X25519"),
    ({**LEGACY_SEALED, "extra": "x"}, "X25519"),
    ({**LEGACY_SEALED, "epk": base64.b64encode(b"short").decode()}, "not a sealed research report"),
    (AGE_SEALED, "X25519"),  # an age file for an inspection whose key is X25519
])
def test_only_a_sealed_report_is_taken(signed_in, node, db, research, analysis, monkeypatch, sealed, why):
    rid = ended_research(signed_in, node, db, research, analysis)
    with pytest.raises(SystemExit, match=why):
        deliver(monkeypatch, rid, sealed)
    assert read(signed_in, research)["research_report"] is None


def test_an_inspection_with_a_post_quantum_key_takes_an_age_file_only(signed_in, node, db, research, analysis, monkeypatch):
    rid = ended_research(signed_in, node, db, research, analysis)
    db.execute("UPDATE device_inspections SET public_key = %s", (pq_key(),))
    with pytest.raises(SystemExit, match="post-quantum"):
        deliver(monkeypatch, rid, LEGACY_SEALED)
    with pytest.raises(SystemExit, match="post-quantum"):
        deliver(monkeypatch, rid, {"v": 2, "age": base64.b64encode(b"not an age file").decode()})
    deliver(monkeypatch, rid, AGE_SEALED)
    assert read(signed_in, research)["research_report"] == AGE_SEALED


def test_a_research_report_only_for_an_ended_research_inspection_still_kept(signed_in, node, db, research, analysis, monkeypatch):
    from app import admin
    for bad in ("nothex", "0" * 16):
        with pytest.raises(SystemExit):
            admin.main(["research", "key", bad])
    confirm_research(signed_in, research, node, db)
    (rid,) = analysis.marks
    # still running
    with pytest.raises(SystemExit, match="no ended research inspection"):
        deliver(monkeypatch, rid, LEGACY_SEALED)
    db.execute("UPDATE device_inspections SET ends_at = now() - interval '1 minute'")
    finish_it(db)
    # its report past its time
    db.execute("UPDATE device_inspections SET report_until = current_date - 1")
    with pytest.raises(SystemExit, match="no ended research inspection"):
        deliver(monkeypatch, rid, LEGACY_SEALED)
    # and the database refuses one on an inspection that is not research, however it got there
    db.execute("UPDATE device_inspections SET report_until = current_date, research = false")
    with pytest.raises(Exception, match="device_inspections_research_report"):
        db.execute("UPDATE device_inspections SET research_report = %s", (json.dumps(LEGACY_SEALED),))


# the comparison summary kept for a second research inspection (「之後想再檢一次」)


def keep(monkeypatch, rid, sealed=AGE_SEALED) -> None:
    from app import admin
    monkeypatch.setattr("sys.stdin", io.StringIO(sealed if isinstance(sealed, str) else json.dumps(sealed)))
    admin.main(["research", "keep", rid])


def kept_days(n=policy.RESEARCH_BASELINE_DAYS) -> str:
    return (dt.datetime.now(dt.UTC).date() + dt.timedelta(days=n)).isoformat()


def test_asking_for_another_inspection_is_part_of_the_research_one(signed_in, db, research):
    assert start(signed_in, research, research_again=True).json() == {"error": "research_again"}
    start_research(signed_in, research, research_again=True)
    assert db.execute("SELECT research_again FROM device_inspections").fetchone()[0] is True
    assert read(signed_in, research)["research_again"] is True
    assert read(signed_in, research)["research_baseline_days"] == policy.RESEARCH_BASELINE_DAYS
    # and the database holds to it, however the row got there
    with pytest.raises(Exception, match="device_inspections_research_again"):
        db.execute("UPDATE device_inspections SET research = false")


def test_reading_by_the_maintainers_alone_is_part_of_the_research_one(signed_in, db, research):
    assert start(signed_in, research, research_no_claude=True).json() == {"error": "research_no_claude"}
    start_research(signed_in, research, research_no_claude=True)
    assert db.execute("SELECT research_no_claude FROM device_inspections").fetchone()[0] is True
    assert read(signed_in, research)["research_no_claude"] is True
    with pytest.raises(Exception, match="device_inspections_research_no_claude"):
        db.execute("UPDATE device_inspections SET research = false")


def test_left_unticked_the_maintainers_read_it_with_claude(signed_in, db, research):
    start_research(signed_in, research)
    assert db.execute("SELECT research_no_claude FROM device_inspections").fetchone()[0] is False
    assert read(signed_in, research)["research_no_claude"] is False


def test_the_maintainer_sees_who_asked_for_no_claude(signed_in, node, db, research, analysis, capsys):
    from app import admin
    rid = ended_research(signed_in, node, db, research, analysis, research_no_claude=True)
    admin.main(["research", "list"])
    assert f"{rid}  ended " in (out := capsys.readouterr().out) and "maintainers only, no Claude" in out


def summary_for(db, device_id, days=30) -> None:
    db.execute("INSERT INTO research_baselines (device_id, research_id, sealed, kept_until) "
               "VALUES (%s, '0123456789abcdef', %s, current_date + %s)", (device_id, json.dumps(AGE_SEALED), days))


def test_the_inspection_a_summary_was_kept_for_takes_no_place(signed_in, node, db, research, analysis):
    db.execute("UPDATE settings SET value = '1' WHERE key = 'research_slots'")
    other = create(signed_in, name="laptop").json()["id"]
    db.execute("UPDATE devices SET connected = true")
    summary_for(db, research)
    code = start_research(signed_in, research).json()["code"]
    assert db.execute("SELECT research_retest FROM device_inspections WHERE device_id = %s",
                      (research,)).fetchone()[0] is True
    # waiting for its device, it holds no place: the one place is still there for a new one
    assert "code" in start_research(signed_in, other).json()
    assert db.execute("SELECT research_retest FROM device_inspections WHERE device_id = %s",
                      (other,)).fetchone()[0] is False
    node.confirms.append({"code": code, "address": "10.8.1.2"})
    worker.tick(db)
    assert db.execute("SELECT status FROM device_inspections WHERE device_id = %s", (research,)).fetchone()[0] == "active"
    assert slots(db) == 1
    # with none left, a new one waits for a place and the one with a summary does not
    db.execute("UPDATE settings SET value = '0' WHERE key = 'research_slots'")
    signed_in.delete(f"/api/devices/{other}/inspection", headers=HEADERS)
    assert start_research(signed_in, other).json() == {"error": "research_full"}


def test_the_inspection_a_summary_was_kept_for_is_still_research(signed_in, db, research, monkeypatch):
    db.execute("UPDATE settings SET value = '0' WHERE key = 'research_slots'")
    other = create(signed_in, name="laptop").json()["id"]
    db.execute("UPDATE devices SET connected = true")
    summary_for(db, research)
    # an ordinary one is not a retest
    start(signed_in, research)
    assert db.execute("SELECT research_retest FROM device_inspections").fetchone()[0] is False
    signed_in.delete(f"/api/devices/{research}/inspection", headers=HEADERS)
    # only so many at once, whatever the places
    monkeypatch.setattr(policy, "RESEARCH_AT_ONCE", 1)
    db.execute("UPDATE settings SET value = '1' WHERE key = 'research_slots'")
    start_research(signed_in, other)
    assert start_research(signed_in, research).json() == {"error": "research_busy"}
    signed_in.delete(f"/api/devices/{other}/inspection", headers=HEADERS)
    db.execute("UPDATE settings SET value = '0' WHERE key = 'research_slots'")
    # closed is closed
    db.execute("UPDATE settings SET value = 'false' WHERE key = 'research_open'")
    assert start_research(signed_in, research).json() == {"error": "research_closed"}
    db.execute("UPDATE settings SET value = 'true' WHERE key = 'research_open'")
    # a summary past its days is none
    db.execute("UPDATE research_baselines SET kept_until = current_date - 1")
    assert start_research(signed_in, research).json() == {"error": "research_full"}
    # and the database holds to it
    with pytest.raises(Exception, match="device_inspections_research_retest"):
        db.execute("INSERT INTO device_inspections (device_id, status, public_key, consent_version, research_retest) "
                   "VALUES (%s, 'confirming', 'x', 'x', true)", (other,))


def test_a_summary_is_kept_only_where_the_person_asked(signed_in, node, db, research, analysis, monkeypatch, capsys):
    from app import admin
    rid = ended_research(signed_in, node, db, research, analysis)
    with pytest.raises(SystemExit, match="did not ask"):
        keep(monkeypatch, rid)
    assert db.execute("SELECT count(*) FROM research_baselines").fetchone()[0] == 0
    admin.main(["research", "list"])
    assert "summary" not in capsys.readouterr().out


def test_the_summary_outlives_the_inspection_it_came_from(signed_in, node, db, research, analysis, monkeypatch, capsys):
    from app import admin
    first = ended_research(signed_in, node, db, research, analysis, research_again=True)
    admin.main(["research", "list"])
    assert f"{first}  ended " in (out := capsys.readouterr().out) and "summary to keep" in out
    keep(monkeypatch, first)
    assert f"until {kept_days()}" in capsys.readouterr().out
    assert read(signed_in, research)["research_earlier_until"] == kept_days()
    admin.main(["research", "list"])
    assert "summary kept" in capsys.readouterr().out
    # the person asks for another: the first report goes, the summary stays for the second to be compared with
    db.execute("UPDATE settings SET value = '2' WHERE key = 'research_slots'")
    db.execute("UPDATE device_inspections SET report = NULL")
    second = ended_research(signed_in, node, db, research, analysis)
    assert second != first
    assert db.execute("SELECT count(*) FROM device_inspections").fetchone()[0] == 1
    assert read(signed_in, research)["research_earlier_until"] == kept_days()
    admin.main(["research", "list"])
    assert "compare with the earlier summary" in capsys.readouterr().out
    admin.main(["research", "earlier", second])
    assert json.loads(capsys.readouterr().out) == AGE_SEALED
    # the inspection it came from has no earlier one of its own
    with pytest.raises(SystemExit, match="no comparison summary"):
        admin.main(["research", "earlier", first])


@pytest.mark.parametrize("sealed", ["not json", LEGACY_SEALED, {"v": 2, "age": base64.b64encode(b"plain").decode()},
                                    {**AGE_SEALED, "kind": "baseline"}])
def test_only_a_sealed_summary_is_kept(signed_in, node, db, research, analysis, monkeypatch, sealed):
    rid = ended_research(signed_in, node, db, research, analysis, research_again=True)
    with pytest.raises(SystemExit):
        keep(monkeypatch, rid, sealed)
    assert db.execute("SELECT count(*) FROM research_baselines").fetchone()[0] == 0


def test_a_summary_only_while_the_report_is_kept(signed_in, node, db, research, analysis, monkeypatch):
    rid = ended_research(signed_in, node, db, research, analysis, research_again=True)
    db.execute("UPDATE device_inspections SET report_until = current_date - 1")
    with pytest.raises(SystemExit, match="no ended research inspection"):
        keep(monkeypatch, rid)


@pytest.mark.parametrize("how", ["days", "report", "forget", "device", "account"])
def test_the_summary_goes(signed_in, node, db, research, analysis, monkeypatch, how):
    rid = ended_research(signed_in, node, db, research, analysis, research_again=True)
    keep(monkeypatch, rid)
    if how == "days":
        db.execute("UPDATE research_baselines SET kept_until = current_date - 1")
        # past its day it is gone from the page at once, and from the database at the next tick
        assert read(signed_in, research)["research_earlier_until"] is None
        worker.tick(db)
    elif how == "report":
        assert signed_in.delete(f"/api/devices/{research}/inspection", headers=HEADERS).status_code == 200
    elif how == "forget":
        assert signed_in.delete(f"/api/devices/{research}/inspection/earlier", headers=HEADERS).json() == {"ok": True}
        # the report stays
        assert read(signed_in, research)["status"] == "ended"
        r = signed_in.delete(f"/api/devices/{research}/inspection/earlier", headers=HEADERS)
        assert r.status_code == 404
    elif how == "device":
        signed_in.delete(f"/api/devices/{research}", headers=HEADERS)
    else:
        db.execute("DELETE FROM accounts")
    assert db.execute("SELECT count(*) FROM research_baselines").fetchone()[0] == 0


def test_an_ordinary_report_deleted_keeps_the_summary(signed_in, node, db, research, analysis, monkeypatch):
    rid = ended_research(signed_in, node, db, research, analysis, research_again=True)
    keep(monkeypatch, rid)
    db.execute("UPDATE device_inspections SET report = NULL")
    confirm(signed_in, research, node, db)
    db.execute("UPDATE device_inspections SET ends_at = now() - interval '1 minute'")
    finish_it(db)
    signed_in.delete(f"/api/devices/{research}/inspection", headers=HEADERS)
    assert read(signed_in, research)["research_earlier_until"] == kept_days()


def test_only_the_devices_owner_deletes_its_summary(signed_in, node, db, research, analysis, monkeypatch):
    rid = ended_research(signed_in, node, db, research, analysis, research_again=True)
    keep(monkeypatch, rid)
    other = TestClient(app, base_url="https://testserver")
    other.post("/api/redeem", json={"code": make_invite(db)}, headers=HEADERS)
    assert other.delete(f"/api/devices/{research}/inspection/earlier", headers=HEADERS).status_code == 404
    assert db.execute("SELECT count(*) FROM research_baselines").fetchone()[0] == 1


def test_the_settings_for_research(db, capsys):
    from app import admin
    admin.main(["settings", "research_open", "true"])
    admin.main(["settings", "research_slots", "3"])
    out = capsys.readouterr().out
    assert "research_open = true" in out and "research_slots = 3" in out
    for bad in (["research_open", "yes"], ["research_slots", "-1"]):
        with pytest.raises(SystemExit):
            admin.main(["settings", *bad])


@pytest.mark.parametrize("code", ["ABCDEFGHJKLMNPQ0", "ABCDEFGHJKLMNP;X", "ABCDEFGHJKLMNPQ", "abcdefghjklmnpqr"])
def test_what_could_not_be_a_code_is_not_sent_back_to_the_node(signed_in, node, db, device, code):
    mine = start(signed_in, device).json()["code"]
    node.confirms.append({"code": code, "address": "10.8.1.2"})
    node.confirms.append({"code": mine, "address": "10.8.1.2"})
    seen, original = [], node.inspect_on
    node.inspect_on = lambda host, device_id, until, code: (seen.append(code), original(host, device_id, until, code))[1]
    # a device can leave such a code on the node, so the round is none the worse for it
    assert worker.tick(db) is True
    assert node.acked == [mine] and seen == [mine]
    assert read(signed_in, device)["status"] == "active"


@pytest.mark.parametrize("confirms", [
    {"code": "x"}, "ABCDEFGHJKLMNPQR", None, ["ABCDEFGHJKLMNPQR"], [{"address": "10.8.1.2"}],
    [{"code": 5, "address": "10.8.1.2"}], [{"code": "ABCDEFGHJKLMNPQR", "address": 5}],
    [{"code": ["ABCDEFGHJKLMNPQR"], "address": "10.8.1.2"}],
])
def test_confirmations_that_cannot_be_read_start_nothing_and_do_not_look_well(signed_in, node, db, device, confirms, capsys):
    start(signed_in, device)
    assert worker.tick(db) is True
    db.execute("UPDATE heartbeats SET at = now() - interval '1 hour' WHERE name = 'worker'")
    node.inspect_confirms = lambda host: confirms
    other = create(signed_in, name="other").json()["id"]
    signed_in.delete(f"/api/devices/{other}", headers=HEADERS)
    db.execute("UPDATE jobs SET status = 'queued', next_try_at = now() WHERE device_id = %s", (other,))
    assert worker.tick(db) is False
    assert "confirmations of sg: the answer could not be read" in capsys.readouterr().err
    assert node.acked == [] and node.inspecting == {} and read(signed_in, device)["status"] == "confirming"
    data = signed_in.get("/internal/health").json()
    assert data["worker_age"] >= 3600 and health_warn.evaluate(data)[0] == "worker"
    # the node that reads properly again is well again
    del node.inspect_confirms
    assert worker.tick(db) is True


@pytest.mark.parametrize("status", [[], "ok", None, {}, {"waiting": "none"}])
def test_an_ending_the_analysis_host_answers_unreadably_is_tried_again(signed_in, node, db, device, analysis, status):
    confirm(signed_in, device, node, db)
    signed_in.delete(f"/api/devices/{device}/inspection", headers=HEADERS)
    original = analysis.status
    analysis.status = lambda: status
    finish_it(db)
    if status == {"waiting": "none"}:
        # read as something still waiting: no worse than a host that is busy
        assert read(signed_in, device)["status"] == "ending"
    else:
        assert read(signed_in, device)["status"] == "ending" and worker.tick(db) is False
    analysis.status = original
    finish_it(db)
    assert read(signed_in, device)["report"] == SEALED and worker.tick(db) is True


@pytest.mark.parametrize("change", [
    None, [], "ok", {"lists_at": "yesterday"}, {"lists_at": -1}, {"lists_at": True}, {"lists_at": float("nan")},
    {"connected": "sg"}, {"connected": 5}, {"connected": None},
])
def test_a_status_that_cannot_be_read_is_no_sign_of_a_working_analysis_host(signed_in, node, db, device, analysis, change, capsys):
    confirm(signed_in, device, node, db)
    assert worker.tick(db) is True
    db.execute("UPDATE heartbeats SET at = now() - interval '1 hour' WHERE name IN ('analysis', 'stream:sg', 'inspect-refresh')")
    original = analysis.status
    analysis.status = lambda: {**original(), **change} if isinstance(change, dict) else change
    reports = analysis.reports
    assert worker.tick(db) is False
    assert "status of the analysis host: the answer could not be read" in capsys.readouterr().err
    data = signed_in.get("/internal/health").json()
    assert data["analysis_age"] >= 3600 and data["stream_age"]["sg"] >= 3600 and analysis.reports == reports
    assert {"analysis", "stream:sg"} <= set(health_warn.evaluate(data)[0].split(","))
    analysis.status = original
    assert worker.tick(db) is True
    assert health_warn.evaluate(signed_in.get("/internal/health").json())[0] == "ok"


def test_the_keys_go_to_the_analysis_host_when_the_inspection_starts(signed_in, node, db, device, analysis):
    mine = key()
    code = start(signed_in, device, public_key=mine).json()["code"]
    assert analysis.keys == {}
    node.confirms.append({"code": code, "address": "10.8.1.2"})
    worker.tick(db)
    assert analysis.keys == {("sg", "10.8.1.2"): (mine, [])}
    # the report so far and the final one are asked for with that key; the fake refuses any other, as the host does
    assert signed_in.delete(f"/api/devices/{device}/inspection", headers=HEADERS).status_code == 200
    finish_it(db)
    assert read(signed_in, device)["status"] == "ended" and set(analysis.report_keys) == {mine}
    assert analysis.keys == {}


def test_a_start_the_analysis_host_refuses_clears_nothing(monkeypatch):
    from app.nodes import SUMMARY_KEYS, SSHAnalysis, SSHNode

    ran = []

    def run(self, host, *args):
        ran.append(args)
        if refuses:
            raise NodeError(refuses)
        return ""

    monkeypatch.setattr(SSHNode, "_run", run)
    host = SSHAnalysis("analysis", SSHNode("key", "known_hosts"))
    refuses = ""
    host.start("sg", "10.8.1.2", "mine", [f"leader{n}" for n in range(SUMMARY_KEYS + 3)])
    assert ran == [("start", "sg", "10.8.1.2", "mine", *(f"leader{n}" for n in range(SUMMARY_KEYS)))]
    # whatever the host answers a start it does not take with, that is a failure, and the address is left as it was
    for refuses in ("inspect-remote: command not allowed", "timeout"):
        ran.clear()
        with pytest.raises(NodeError):
            host.start("sg", "10.8.1.2", "mine", ["leader"])
        assert ran == [("start", "sg", "10.8.1.2", "mine", "leader")]
