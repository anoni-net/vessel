"""A node's answer that cannot be read leaves that node out, a step that fails leaves the other steps alone, and
neither looks well to deploy/health_warn.py."""

import importlib.util
import subprocess
from pathlib import Path

import pytest
from conftest import HEADERS, create, needs_db

from app import inspections, jobs, worker
from app.nodes import NodeError, SSHNode

spec = importlib.util.spec_from_file_location("health_warn", Path(__file__).parents[2] / "deploy" / "health_warn.py")
health_warn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health_warn)

GB = 10**9


@pytest.fixture(autouse=True)
def nothing_failed_before():
    worker.failed.clear()
    jobs.unreadable.clear()
    yield
    worker.failed.clear()
    jobs.unreadable.clear()


def health(client) -> dict:
    return client.get("/internal/health").json()


def used(client) -> int:
    return client.get("/api/me").json()["used_bytes"]


def peer(name: str, **kw) -> dict:
    return {"name": name, "rx": 1, "tx": 1, "latest_handshake": 0, "blocked": 0, "blocked_ads": 0,
            "throttled": False} | kw


def answers(node, host: str, answer):
    """`host` answers usage with `answer` (raised when it is an exception); the other hosts as before."""
    original = node.usage

    def usage(asked):
        if asked != host:
            return original(asked)
        if isinstance(answer, Exception):
            raise answer
        return answer

    node.usage = usage


@pytest.mark.parametrize("output", ["", "not json", '{"interface_started": "x", "peers": [', "\x00"])
def test_usage_that_is_not_json_is_a_node_error(monkeypatch, output):
    monkeypatch.setattr(SSHNode, "_run", lambda self, host, *args, jump=None: output)
    with pytest.raises(NodeError):
        SSHNode("key", "known_hosts").usage("node-sg")


def test_output_that_is_not_text_is_a_node_error(monkeypatch):
    def run(*args, **kw):
        raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(NodeError):
        SSHNode("key", "known_hosts").usage("node-sg")


STARTED = "2026-10-27T00:00:00Z"
UNREADABLE = {
    "a list": [],
    "a string": "usage",
    "nothing": None,
    "no interface_started": {"peers": []},
    "interface_started is a number": {"interface_started": 5, "peers": []},
    "no peers": {"interface_started": STARTED},
    "peers is an object": {"interface_started": STARTED, "peers": {}},
    "a peer is a string": {"interface_started": STARTED, "peers": ["d-aaaaaaaaaaaa"]},
    "a peer without a name": {"interface_started": STARTED, "peers": [{"rx": 1, "tx": 1}]},
    "a name that is a number": {"interface_started": STARTED, "peers": [peer(5)]},
    "no rx": {"interface_started": STARTED, "peers": [{"name": "x", "tx": 1}]},
    "rx below zero": {"interface_started": STARTED, "peers": [peer("x", rx=-1)]},
    "tx as a string": {"interface_started": STARTED, "peers": [peer("x", tx="5")]},
    "rx as true": {"interface_started": STARTED, "peers": [peer("x", rx=True)]},
    "tx as a fraction": {"interface_started": STARTED, "peers": [peer("x", tx=1.5)]},
    "rx too large to keep": {"interface_started": STARTED, "peers": [peer("x", rx=2**63)]},
    "blocked below zero": {"interface_started": STARTED, "peers": [peer("x", blocked=-1)]},
    "blocked_ads as a string": {"interface_started": STARTED, "peers": [peer("x", blocked_ads="1")]},
    "blocked as false": {"interface_started": STARTED, "peers": [peer("x", blocked=False)]},
    "a handshake below zero": {"interface_started": STARTED, "peers": [peer("x", latest_handshake=-1)]},
    "a total below zero": {"interface_started": STARTED, "peers": [], "totals": {"bt-dht": -1}},
    "a total as true": {"interface_started": STARTED, "peers": [], "totals": {"bt-dht": True}},
}


@pytest.mark.parametrize("answer", UNREADABLE.values(), ids=UNREADABLE.keys())
def test_usage_that_cannot_be_read_is_refused_as_a_whole(answer):
    with pytest.raises((KeyError, TypeError, ValueError)):
        jobs.usage_reply(answer)


def test_usage_from_an_older_node_is_read():
    started, totals, peers = jobs.usage_reply({"interface_started": STARTED, "peers": [{"name": "d-aaaaaaaaaaaa", "rx": 0, "tx": 7},
                                                    {"name": "by-hand", "rx": 1, "tx": 1}]})
    assert (started, totals) == (STARTED, None)
    assert peers == [{"name": "d-aaaaaaaaaaaa", "rx": 0, "tx": 7, "latest_handshake": 0, "blocked": 0, "blocked_ads": 0,
                      "throttled": None}]


@needs_db
@pytest.mark.parametrize("bad", ["sg", "jp"])
@pytest.mark.parametrize("answer", [
    NodeError("usage: Expecting value: line 1 column 1 (char 0)"),
    "not an object",
    {"interface_started": STARTED},
    "one bad peer",
], ids=["not json", "not an object", "no peers", "one bad peer"])
def test_a_node_that_cannot_be_read_is_left_out_and_the_others_are_read(signed_in, node, db, capsys, bad, answer):
    db.execute("UPDATE regions SET is_open = true")
    here = {region: create(signed_in, name=region, region=region).json()["id"] for region in ("sg", "jp")}
    for device_id in here.values():
        node.counters[device_id] = (GB, GB)
    worker.tick(db)
    assert used(signed_in) == 4 * GB
    db.execute("UPDATE heartbeats SET at = now() - interval '1 hour'")
    for device_id in here.values():
        node.counters[device_id] = (2 * GB, 2 * GB)
    if answer == "one bad peer":
        # the peer before it is not counted either: the answer is checked as a whole first
        answer = {"interface_started": node.started,
                  "peers": [peer(here[bad], rx=3 * GB, tx=3 * GB), peer(here[bad], rx=-1)]}
    answers(node, f"node-{bad}", answer)
    well = worker.tick(db)
    good = "jp" if bad == "sg" else "sg"
    # the node that could be read: its device's 2 GB more; nothing from the other
    assert used(signed_in) == 6 * GB
    assert db.execute("SELECT rx_bytes FROM device_counters WHERE device_id = %s", (here[bad],)).fetchone()[0] == GB
    data = health(signed_in)
    assert data["usage_age"][good] == 0 and data["usage_age"][bad] >= 3600
    assert f"usage:{bad}" in health_warn.evaluate(data)[0].split(",")
    assert f"usage:{good}" not in health_warn.evaluate(data)[0].split(",")
    if not isinstance(answer, NodeError):
        assert not well
        err = capsys.readouterr().err
        assert f"usage of {bad}: the answer could not be read" in err and str(GB) not in err
    # once it answers properly again, what it counted meanwhile is added
    node.usage = type(node).usage.__get__(node)
    assert worker.tick(db)
    assert used(signed_in) == 8 * GB
    assert health_warn.evaluate(health(signed_in))[0] == "ok"


@needs_db
def test_a_node_never_read_properly_has_no_usage_heartbeat(signed_in, node, db):
    answers(node, "node-sg", {"interface_started": STARTED, "peers": [peer("x", rx="1")]})
    worker.tick(db)
    data = health(signed_in)
    assert data["usage_age"] == {"jp": 0, "sg": None}
    assert "usage:sg" in health_warn.evaluate(data)[0]


@needs_db
def test_a_counter_that_starts_over_is_still_new_traffic(signed_in, node, db):
    device_id = create(signed_in).json()["id"]
    node.counters[device_id] = (1000, 1000)
    worker.tick(db)
    node.counters[device_id] = (0, 5)
    assert worker.tick(db)
    assert used(signed_in) == 2005


@needs_db
def test_the_steps_after_an_unreadable_node_still_run(signed_in, node, db):
    device_id = create(signed_in).json()["id"]
    assert device_id in node.peers
    signed_in.delete(f"/api/devices/{device_id}", headers=HEADERS)
    # the removal waits for the worker
    node.peers[device_id] = {}
    db.execute("INSERT INTO jobs (region_id, device_id, action) VALUES ('sg', %s, 'remove')", (device_id,))
    answers(node, "node-sg", {"interface_started": STARTED, "peers": [peer(device_id, tx=True)]})
    worker.tick(db)
    assert device_id not in node.peers
    assert db.execute("SELECT count(*) FROM jobs WHERE status = 'queued'").fetchone()[0] == 0


def boom(conn, *args):
    raise RuntimeError("boom")


@needs_db
def test_a_step_that_fails_leaves_the_others_running_and_the_worker_not_well(signed_in, node, db, monkeypatch, capsys):
    device_id = create(signed_in).json()["id"]
    node.counters[device_id] = (GB, GB)
    assert worker.tick(db)
    db.execute("UPDATE heartbeats SET at = now() - interval '1 hour' WHERE name = 'worker'")
    db.execute("INSERT INTO jobs (region_id, device_id, action) VALUES ('sg', 'd-zzzzzzzzzzzz', 'remove')")
    node.peers["d-zzzzzzzzzzzz"] = {}
    node.counters[device_id] = (2 * GB, 2 * GB)
    monkeypatch.setattr(jobs, "enforce_quota", boom)
    assert worker.tick(db) is False
    assert "RuntimeError: boom" in capsys.readouterr().err
    # the steps before and after it ran
    assert used(signed_in) == 4 * GB
    assert "d-zzzzzzzzzzzz" not in node.peers
    data = health(signed_in)
    assert data["usage_age"]["sg"] == 0 and data["worker_age"] >= 3600
    assert health_warn.evaluate(data)[0] == "worker"
    # the rounds in between, which leave that step out, do not make the worker look well
    assert worker.tick(db, usage=False) is False
    assert health_warn.evaluate(health(signed_in))[0] == "worker"
    monkeypatch.undo()
    assert worker.tick(db, usage=False) is False
    assert worker.tick(db) is True
    assert health_warn.evaluate(health(signed_in))[0] == "ok"


@needs_db
@pytest.mark.parametrize("name", [
    "expire_devices", "close_groups", "poll_usage", "poll_reach", "poll_probe", "reconcile_peers", "run_due_jobs",
    "clear_stale_results", "forget_finished_jobs", "forget_expired_invites", "forget_expired_messages",
])
def test_any_step_may_fail_without_the_round_failing(signed_in, node, db, monkeypatch, name):
    monkeypatch.setattr(jobs, name, boom)
    assert worker.tick(db) is False
    assert worker.failed == {name}
    assert health(signed_in)["worker_age"] is None


@needs_db
def test_a_failed_step_leaves_the_connection_clean_for_the_next(signed_in, node, db, monkeypatch):
    device_id = create(signed_in).json()["id"]
    node.counters[device_id] = (GB, GB)

    def left_open(conn):
        # a transaction opened by hand and left in error: the next statement would be refused
        conn.execute("BEGIN")
        conn.execute("INSERT INTO heartbeats (name, at) VALUES ('left-open', now())")
        conn.execute("SELECT 1 / 0")

    monkeypatch.setattr(jobs, "close_groups", left_open)
    assert worker.tick(db) is False
    assert worker.failed == {"close_groups"}
    assert used(signed_in) == 2 * GB
    assert db.execute("SELECT count(*) FROM heartbeats WHERE name = 'left-open'").fetchone()[0] == 0


@needs_db
def test_a_lost_connection_is_left_to_main(signed_in, node, db, monkeypatch):
    import psycopg
    from conftest import APP_URL

    ran = []
    monkeypatch.setattr(jobs, "run_due_jobs", lambda conn: ran.append("run_due_jobs"))
    with psycopg.connect(APP_URL, autocommit=True) as conn:
        monkeypatch.setattr(jobs, "close_groups", lambda c: db.execute("SELECT pg_terminate_backend(%s)", (c.info.backend_pid,)))
        with pytest.raises(psycopg.Error):
            worker.tick(conn)
    assert ran == []


def test_once_exits_with_an_error_when_a_step_failed(monkeypatch):
    monkeypatch.setattr(worker, "connect", lambda: None)
    monkeypatch.setattr(worker, "tick", lambda conn, usage=True: False)
    with pytest.raises(SystemExit) as e:
        worker.main(["--once"])
    assert e.value.code == 1
    monkeypatch.setattr(worker, "tick", lambda conn, usage=True: True)
    worker.main(["--once"])


@pytest.mark.parametrize("code", [
    "ABCDEFGHJKLMNPQR"[:15], "ABCDEFGHJKLMNPQRS", "ABCDEFGHJKLMNPQ0", "ABCDEFGHJKLMNPQI", "abcdefghjklmnpqr",
    "ABCDEFGH JKLMNPQ", "ABCDEFGHJKLMNP;x", "", None, 5, ["ABCDEFGHJKLMNPQR"],
])
def test_what_is_not_a_code(code):
    assert not inspections.is_code(code)


def test_a_new_code_is_a_code():
    assert inspections.is_code(inspections.new_code())


@needs_db
@pytest.mark.parametrize("bad", ["sg", "jp"])
@pytest.mark.parametrize("change", [
    {"interface_started": "x\x00"}, {"interface_started": "\ud800"}, {"totals": {"bt\x00": 1}}, "a name the database refuses",
], ids=["a start with a zero byte", "a start that is not text", "a total's name with a zero byte", "a name with a zero byte"])
def test_text_the_database_would_refuse_leaves_only_that_node_out(signed_in, node, db, bad, change):
    db.execute("UPDATE regions SET is_open = true")
    here = {region: create(signed_in, name=region, region=region).json()["id"] for region in ("sg", "jp")}
    for device_id in here.values():
        node.counters[device_id] = (GB, GB)
    original = node.usage(f"node-{bad}")
    if isinstance(change, dict):
        answers(node, f"node-{bad}", original | change)
        counted = 2 * GB
    else:
        # no device has such a name: the peer is nobody's, like one made by hand on the node
        answers(node, f"node-{bad}", original | {"peers": [*original["peers"], peer("d-\x00aaaaaaaaaaa"), peer("d-aaaaaaaaaaaa\n")]})
        counted = 4 * GB
    worker.tick(db)
    assert worker.failed == set()
    assert used(signed_in) == counted
    good = "jp" if bad == "sg" else "sg"
    assert health(signed_in)["usage_age"][good] == 0
    assert (health(signed_in)["usage_age"][bad] is None) == isinstance(change, dict)


@needs_db
@pytest.mark.parametrize("change", [
    {"interface": {"Address": "x"}}, {"name": "a\x00"}, {"interface": {"Address": "10.8.1.9/32", "DNS": "\ud800"}},
    {"interface": {}}, {"interface": {"Address": 5}},
], ids=["an address that is none", "a zero byte", "not text", "no address", "an address that is a number"])
def test_an_answer_to_adding_a_device_that_cannot_be_kept_does_not_hold_up_the_jobs_behind_it(signed_in, node, db, change):
    other = create(signed_in, name="other").json()["id"]
    node.down = True
    device_id = create(signed_in).json()["id"]
    signed_in.delete(f"/api/devices/{other}", headers=HEADERS)
    node.down = False
    db.execute("UPDATE jobs SET next_try_at = now()")
    original = node.add_pubkey
    node.add_pubkey = lambda *args: original(*args) | change
    worker.tick(db)
    assert worker.failed == set()
    # the removal queued behind it ran, and the add counts as a try that failed
    assert other not in node.peers
    assert db.execute("SELECT status, attempts > 1, last_error IS NOT NULL FROM jobs WHERE device_id = %s AND action = 'add'",
                      (device_id,)).fetchone() == ("queued", True, True)
    assert db.execute("SELECT status FROM devices WHERE id = %s", (device_id,)).fetchone()[0] == "pending"


@needs_db
def test_an_error_from_a_node_that_cannot_be_kept_as_it_is_still_counts_as_a_try(signed_in, node, db):
    device_id = create(signed_in).json()["id"]
    other = create(signed_in, name="other").json()["id"]
    signed_in.delete(f"/api/devices/{device_id}", headers=HEADERS)
    signed_in.delete(f"/api/devices/{other}", headers=HEADERS)
    node.peers[device_id] = node.peers[other] = {}
    db.execute("INSERT INTO jobs (region_id, device_id, action) VALUES ('sg', %s, 'remove'), ('sg', %s, 'remove')",
               (device_id, other))
    original = node.remove

    def remove(host, name):
        if name == device_id:
            raise NodeError("awgctl: \x00 went wrong")
        original(host, name)

    node.remove = remove
    worker.tick(db)
    assert worker.failed == set() and other not in node.peers
    assert db.execute("SELECT attempts, last_error FROM jobs WHERE device_id = %s AND status = 'queued'", (device_id,)).fetchone() == (
        1, "awgctl:  went wrong")


@needs_db
@pytest.mark.parametrize("peers", ["peers", {"name": "x"}, [5], [{"address": "10.8.1.2"}], None])
def test_peers_that_cannot_be_read_are_not_compared(signed_in, node, db, peers, capsys):
    node.list_peers = lambda host: peers
    assert worker.tick(db) is False
    assert "peers of sg: the answer could not be read" in capsys.readouterr().err
    assert db.execute("SELECT count(*) FROM heartbeats WHERE name LIKE 'reconcile:%'").fetchone()[0] == 0
