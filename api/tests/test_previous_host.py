"""After `regions move` the old host keeps its devices until a given day: what the portal takes off or slows down has to
reach that host too, or a deleted device would stay connected through it."""

import pytest
from conftest import HEADERS, FakeNode, create, needs_db

from app import admin, worker
from app.nodes import set_node

pytestmark = needs_db
HOST_CALLS = ("add_pubkey", "remove", "suspend", "resume", "throttle_on", "throttle_off", "list_peers", "usage", "reach",
              "probe", "inspect_confirms", "confirm_status")


class Hosts:
    """A FakeNode for each host, so a call for one leaves the others as they are."""

    def __init__(self):
        self.nodes: dict[str, FakeNode] = {}

    def __getitem__(self, host) -> FakeNode:
        return self.nodes.setdefault(host, FakeNode())

    def within(self, seconds):
        return self

    def __getattr__(self, name):
        if name not in HOST_CALLS:
            raise AttributeError(name)
        return lambda host, *args, **kw: getattr(self[host], name)(host, *args, **kw)


@pytest.fixture
def hosts(signed_in):
    hosts = Hosts()
    set_node(hosts)
    return hosts


def move(hosts, until="2999-01-01"):
    """As deploy/README.md does it: the peers are copied to the new host, then the region points there."""
    hosts["node-sg-2"].peers = dict(hosts["node-sg"].peers)
    hosts["node-sg-2"].throttled = set(hosts["node-sg"].throttled)
    admin.main(["regions", "move", "sg", "--node-host", "node-sg-2", "--exit-ip", "203.0.113.7", "--until", until])


def retry(db):
    db.execute("UPDATE jobs SET next_try_at = now() WHERE status = 'queued'")
    worker.tick(db, usage=False)


def queued(db):
    return db.execute("SELECT action, previous FROM jobs WHERE status = 'queued' ORDER BY id").fetchall()


def test_a_deleted_device_leaves_the_old_host_too(signed_in, hosts, db):
    device = create(signed_in).json()["id"]
    kept = create(signed_in, name="kept").json()["id"]
    move(hosts)
    assert signed_in.delete(f"/api/devices/{device}", headers=HEADERS).status_code == 200
    worker.tick(db, usage=False)
    assert set(hosts["node-sg-2"].peers) == {kept}
    assert set(hosts["node-sg"].peers) == {kept}
    assert queued(db) == []


def test_the_account_and_expiry_reach_the_old_host(signed_in, hosts, db):
    expired = create(signed_in).json()["id"]
    create(signed_in, name="other")
    move(hosts)
    db.execute("UPDATE devices SET expires_on = current_date - 1 WHERE id = %s", (expired,))
    worker.tick(db, usage=False)
    assert expired not in hosts["node-sg"].peers
    signed_in.delete("/api/account", headers=HEADERS)
    worker.tick(db, usage=False)
    assert hosts["node-sg"].peers == {} and hosts["node-sg-2"].peers == {}


def test_an_old_host_that_does_not_answer_is_tried_again(signed_in, hosts, db):
    device = create(signed_in).json()["id"]
    move(hosts)
    hosts["node-sg"].down = True
    signed_in.delete(f"/api/devices/{device}", headers=HEADERS)
    for _ in range(12):  # past MAX_ATTEMPTS
        retry(db)
    # the page and the account's device count go by the new host; only the old host's job waits
    assert signed_in.get("/api/devices").json() == [] and hosts["node-sg-2"].peers == {}
    assert queued(db) == [("remove", True)]
    hosts["node-sg"].down = False
    retry(db)
    assert hosts["node-sg"].peers == {} and queued(db) == []


def test_a_new_host_that_does_not_answer_does_not_hold_the_old_one_back(signed_in, hosts, db):
    device = create(signed_in).json()["id"]
    move(hosts)
    hosts["node-sg-2"].down = True
    signed_in.delete(f"/api/devices/{device}", headers=HEADERS)
    worker.tick(db, usage=False)
    assert hosts["node-sg"].peers == {}
    # the row stays until the new host has let go of it
    assert db.execute("SELECT status FROM devices WHERE id = %s", (device,)).fetchone() == ("revoking",)


def test_after_the_last_day_the_old_host_is_left_alone(signed_in, hosts, db):
    first, second = create(signed_in).json()["id"], create(signed_in, name="second").json()["id"]
    move(hosts)
    hosts["node-sg"].down = True
    signed_in.delete(f"/api/devices/{first}", headers=HEADERS)
    worker.tick(db, usage=False)
    assert queued(db) == [("remove", True)]
    db.execute("UPDATE regions SET previous_until = current_date - 1 WHERE id = 'sg'")
    hosts["node-sg"].down = False
    retry(db)
    signed_in.delete(f"/api/devices/{second}", headers=HEADERS)
    worker.tick(db, usage=False)
    # its address may be someone else's by now
    assert queued(db) == [] and set(hosts["node-sg"].peers) == {first, second}


def test_a_removal_waiting_when_the_region_moves_goes_to_both(signed_in, hosts, db):
    device = create(signed_in).json()["id"]
    hosts["node-sg"].down = True
    signed_in.delete(f"/api/devices/{device}", headers=HEADERS)
    move(hosts)
    hosts["node-sg"].down = False
    retry(db)
    assert hosts["node-sg"].peers == {} and hosts["node-sg-2"].peers == {}


def test_a_speed_limit_goes_on_and_off_on_both(signed_in, hosts, db):
    device = create(signed_in).json()["id"]
    move(hosts)
    db.execute("INSERT INTO account_usage (account_id, period, rx_bytes, tx_bytes) "
               "SELECT account_id, date_trunc('month', current_date), 10::bigint ^ 15, 0 FROM devices")
    worker.tick(db)
    assert hosts["node-sg"].throttled == hosts["node-sg-2"].throttled == {device}
    db.execute("UPDATE account_usage SET rx_bytes = 0")
    worker.tick(db)
    assert hosts["node-sg"].throttled == hosts["node-sg-2"].throttled == set()


def test_changing_the_last_day_keeps_the_old_host(signed_in, hosts, db):
    db.execute("UPDATE regions SET exit_ip = '198.51.100.1' WHERE id = 'sg'")
    device = create(signed_in).json()["id"]
    move(hosts)
    admin.main(["regions", "move", "sg", "--node-host", "node-sg-2", "--exit-ip", "203.0.113.7", "--until", "2998-01-01"])
    assert db.execute("SELECT host(exit_ip), host(previous_exit_ip), previous_until::text FROM regions WHERE id = 'sg'"
                      ).fetchone() == ("203.0.113.7", "198.51.100.1", "2998-01-01")
    signed_in.delete(f"/api/devices/{device}", headers=HEADERS)
    worker.tick(db, usage=False)
    assert hosts["node-sg"].peers == {}


def test_a_region_that_never_moved_gets_one_job(signed_in, hosts, db):
    device = create(signed_in).json()["id"]
    signed_in.delete(f"/api/devices/{device}", headers=HEADERS)
    assert db.execute("SELECT count(*) FROM jobs WHERE action = 'remove'").fetchone() == (1,)


def test_a_job_waiting_for_the_old_host_does_not_count_on_the_new_one(signed_in, hosts, db):
    from app.devices import PEERS_ON_NODE

    device = create(signed_in).json()["id"]
    move(hosts)
    hosts["node-sg"].down = True
    signed_in.delete(f"/api/devices/{device}", headers=HEADERS)
    worker.tick(db, usage=False)
    assert queued(db) == [("remove", True)]
    assert db.execute(f"SELECT {PEERS_ON_NODE} FROM regions r WHERE r.id = 'sg'").fetchone() == (0,)
    # and a peer left behind on the new host is still found and taken off
    hosts["node-sg-2"].peers[device] = {}
    worker.tick(db)
    assert hosts["node-sg-2"].peers == {}
