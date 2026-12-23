from conftest import HEADERS, create, key, make_invite, needs_db

from app import devices, jobs, policy, worker
from app.db import get_conn
from app.main import app

pytestmark = needs_db


def test_create_device_returns_config_once(signed_in, node, db):
    r = create(signed_in)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "active" and body["config"]["interface"]["Address"] == "10.8.1.2/32, fd60:f74e:973c::2/128"
    # the device keeps its IPv4 tunnel address, the one the node's counters go by
    assert str(db.execute("SELECT tunnel_address FROM devices").fetchone()[0]) == "10.8.1.2"
    assert signed_in.get("/api/devices").json()[0]["ipv6"] is True
    # a device made before configs had an IPv6 address
    db.execute("UPDATE devices SET ipv6 = false")
    assert signed_in.get("/api/devices").json()[0]["ipv6"] is False
    assert node.peers[body["id"]]["dns_filter"] == "ads"
    # nothing in the config came from the private key, and the backend never stored one
    assert "PrivateKey" not in body["config"]["interface"]
    assert signed_in.get(f"/api/devices/{body['id']}/config").status_code == 410
    assert db.execute("SELECT payload, result FROM jobs").fetchall() == [(None, None)]
    listed = signed_in.get("/api/devices").json()
    assert [(d["name"], d["status"], d["dns_filter"]) for d in listed] == [("phone", "active", "ads")]


def test_node_down_then_worker_finishes(signed_in, node, db):
    node.down = True
    r = create(signed_in)
    assert r.status_code == 202 and r.json()["status"] == "pending"
    device_id = r.json()["id"]
    assert signed_in.get(f"/api/devices/{device_id}/config").status_code == 202
    node.down = False
    db.execute("UPDATE jobs SET next_try_at = now()")
    worker.tick(db)
    r = signed_in.get(f"/api/devices/{device_id}/config")
    assert r.status_code == 200 and r.json()["config"]["peer"]["Endpoint"] == "198.51.100.1:443"
    assert signed_in.get(f"/api/devices/{device_id}/config").status_code == 410


def test_a_request_waits_briefly_and_the_worker_takes_over_at_once(signed_in, node, db):
    node.down = True
    r = create(signed_in)
    assert r.status_code == 202 and node.limits == [jobs.REQUEST_SECONDS]
    node.down = False
    # due right away, without waiting out the time between the worker's own tries
    worker.tick(db)
    assert signed_in.get(f"/api/devices/{r.json()['id']}/config").status_code == 200
    node.down = True
    assert signed_in.delete(f"/api/devices/{r.json()['id']}", headers=HEADERS).status_code == 200
    # the worker has no limit but the node's own, and spaces out its tries
    worker.tick(db)
    assert node.limits == [jobs.REQUEST_SECONDS] * 2
    assert db.execute("SELECT count(*) FROM jobs WHERE action = 'remove' AND status = 'queued' AND next_try_at > now()").fetchone()[0] == 1


def test_lost_answer_is_retried_cleanly(signed_in, node, db):
    node.down = True
    device_id = create(signed_in).json()["id"]
    # the node got the peer but the answer never came back
    node.down = False
    node.peers[device_id] = {"public_key": "stale"}
    db.execute("UPDATE jobs SET next_try_at = now()")
    worker.tick(db)
    assert signed_in.get(f"/api/devices/{device_id}/config").status_code == 200
    assert node.peers[device_id]["public_key"] != "stale"


def test_job_gives_up_after_max_attempts(signed_in, node, db):
    node.down = True
    device_id = create(signed_in).json()["id"]
    for _ in range(jobs.MAX_ATTEMPTS):
        db.execute("UPDATE jobs SET next_try_at = now()")
        worker.tick(db)
    r = signed_in.get(f"/api/devices/{device_id}/config")
    assert r.status_code == 502 and r.json() == {"error": "node_failed"}
    assert db.execute("SELECT payload FROM jobs").fetchone()[0] is None


def test_limits(signed_in, node, db):
    for i in range(3):
        assert create(signed_in, name=f"d{i}").status_code == 200
    r = create(signed_in, name="d3")
    assert r.status_code == 409 and r.json() == {"error": "device_limit"}


def make_and_remove(client, times):
    for _ in range(times):
        r = create(client)
        assert r.status_code == 200
        assert client.delete(f"/api/devices/{r.json()['id']}", headers=HEADERS).status_code == 200


def test_making_devices_over_and_over_is_limited(signed_in, node, db):
    make_and_remove(signed_in, policy.DEVICE_CREATES_PER_HOUR - 1)
    last = create(signed_in).json()["id"]
    r = create(signed_in, name="one more")
    assert r.status_code == 429 and r.json() == {"error": "device_rate"}
    # nothing was written for it, and nothing went to the node
    assert db.execute("SELECT count(*) FROM devices").fetchone()[0] == 1 and set(node.peers) == {last}
    # removing is never refused
    assert signed_in.delete(f"/api/devices/{last}", headers=HEADERS).status_code == 200 and not node.peers
    # another account is counted on its own
    signed_in.post("/api/logout", headers=HEADERS)
    assert signed_in.post("/api/redeem", json={"code": make_invite(db)}, headers=HEADERS).status_code == 200
    assert create(signed_in).status_code == 200


def test_only_what_goes_to_the_node_counts(signed_in, node, db):
    for _ in range(policy.DEVICE_CREATES_PER_HOUR + 1):
        assert create(signed_in, region="nowhere").json() == {"error": "region_closed"}
    assert create(signed_in).status_code == 200


def test_a_group_with_many_devices_each_can_make_them_all(signed_in, node, db):
    db.execute("INSERT INTO groups (code, account_limit, device_limit, monthly_quota_bytes, ends_on) "
               "VALUES ('g1', 5, 12, 1000000000, current_date + 30)")
    db.execute("UPDATE accounts SET group_code = 'g1', group_label = 'a', group_role = 'member'")
    for i in range(12):
        assert create(signed_in, name=f"d{i}").status_code == 200


def test_full_node_takes_no_more_devices(signed_in, node, db, monkeypatch):
    monkeypatch.setattr(policy, "NODE_PEER_LIMIT", 2)
    full = lambda: {r["id"]: r["full"] for r in signed_in.get("/api/regions").json()}["sg"]
    first = create(signed_in, name="a").json()["id"]
    assert full() is False and create(signed_in, name="b").status_code == 200
    assert full() is True
    r = create(signed_in, name="c")
    assert r.status_code == 409 and r.json() == {"error": "region_full"}
    # a closed city still says it is closed
    assert create(signed_in, name="c", region="jp").json() == {"error": "region_closed"}
    # the address comes back once the peer is off the node
    assert signed_in.delete(f"/api/devices/{first}", headers=HEADERS).status_code == 200
    assert full() is False and create(signed_in, name="c").status_code == 200


def test_deleted_account_keeps_its_addresses_until_the_peers_are_gone(signed_in, node, db, monkeypatch):
    monkeypatch.setattr(policy, "NODE_PEER_LIMIT", 1)
    create(signed_in, name="a")
    device_id = db.execute("SELECT id FROM devices").fetchone()[0]
    # what deleting an account leaves: no row, and a remove job the node has not done yet
    db.execute("INSERT INTO jobs (region_id, device_id, action) VALUES ('sg', %s, 'remove')", (device_id,))
    db.execute("DELETE FROM devices")
    assert create(signed_in, name="b").json() == {"error": "region_full"}
    worker.tick(db)
    assert node.peers == {} and create(signed_in, name="b").status_code == 200


def test_validation(signed_in, node):
    assert create(signed_in, region="jp").json() == {"error": "region_closed"}
    assert create(signed_in, public_key="nope").json() == {"error": "invalid_key"}
    assert create(signed_in, name="   ").json() == {"error": "invalid_name"}
    assert create(signed_in, dns_filter="all").status_code == 422
    same = key()
    assert create(signed_in, public_key=same).status_code == 200
    assert create(signed_in, public_key=same).json() == {"error": "key_in_use"}


def test_a_key_taken_between_the_check_and_the_write_is_in_use(signed_in, node, db):
    """Two requests with one key at once: the second finds no device with the key, then cannot write its own."""
    taken = key()

    class Raced:
        def __init__(self, conn):
            self.conn = conn

        def __getattr__(self, name):
            return getattr(self.conn, name)

        def execute(self, query, params=None, **kw):
            cur = self.conn.execute(query, params, **kw)
            if str(query).startswith("SELECT 1 FROM devices WHERE public_key"):
                account_id = self.conn.execute("SELECT id FROM accounts").fetchone()[0]
                self.conn.execute(
                    "INSERT INTO devices (id, account_id, region_id, name, public_key, dns_filter, expires_on) "
                    "VALUES (%s, %s, 'sg', 'other', %s, 'ads', current_date + 30)",
                    (devices.new_device_id(), account_id, taken),
                )
            return cur

    def raced_conn():
        for conn in get_conn():
            yield Raced(conn)

    app.dependency_overrides[get_conn] = raced_conn
    try:
        r = create(signed_in, public_key=taken)
    finally:
        del app.dependency_overrides[get_conn]
    assert r.status_code == 409 and r.json() == {"error": "key_in_use"}
    # nothing of the request is left, and the node was not asked for anything
    assert db.execute("SELECT (SELECT count(*) FROM devices), (SELECT count(*) FROM jobs)").fetchone() == (0, 0)
    assert node.peers == {}
    # the connection went back to the pool in working order
    assert create(signed_in, public_key=taken).status_code == 200
    assert create(signed_in).status_code == 200


def test_quota(signed_in, node, db):
    account_id = db.execute("SELECT id FROM accounts").fetchone()[0]
    db.execute(
        "INSERT INTO account_usage (account_id, period, rx_bytes, tx_bytes) "
        "VALUES (%s, date_trunc('month', current_date), 50000000000, 0)",
        (account_id,),
    )
    assert create(signed_in).json() == {"error": "quota_exceeded"}


def test_delete_device(signed_in, node, db):
    device_id = create(signed_in).json()["id"]
    assert signed_in.delete(f"/api/devices/{device_id}", headers=HEADERS).status_code == 200
    assert device_id not in node.peers
    assert signed_in.get("/api/devices").json() == []


def test_other_accounts_devices_are_invisible(signed_in, node, db, client):
    device_id = create(signed_in).json()["id"]
    signed_in.post("/api/logout", headers=HEADERS)
    client.post("/api/redeem", json={"code": make_invite(db)}, headers=HEADERS)
    assert client.get(f"/api/devices/{device_id}/config").status_code == 404
    assert client.delete(f"/api/devices/{device_id}", headers=HEADERS).status_code == 404
    assert client.get("/api/devices").json() == []


def test_expired_devices_are_removed(signed_in, node, db):
    device_id = create(signed_in).json()["id"]
    db.execute("UPDATE devices SET expires_on = current_date - 1")
    worker.tick(db)
    assert device_id not in node.peers
    assert db.execute("SELECT count(*) FROM devices").fetchone()[0] == 0


def test_account_deletion_cleans_the_node(signed_in, node, db):
    device_id = create(signed_in).json()["id"]
    signed_in.delete("/api/account", headers=HEADERS)
    worker.tick(db)
    assert device_id not in node.peers


def test_regions_hide_node_hosts(signed_in):
    assert signed_in.get("/api/regions").json() == [
        {"id": "jp", "open": False, "full": False}, {"id": "sg", "open": True, "full": False},
    ]


def test_devices_made_before_a_move_ask_for_a_new_config(signed_in, node, db):
    from app import admin

    before = create(signed_in, name="old").json()["id"]
    admin.main(["regions", "move", "sg", "--node-host", "node-sg-2", "--exit-ip", "203.0.113.7", "--until", "2999-01-01"])
    after = create(signed_in, name="new").json()["id"]
    listed = {d["id"]: d["moved_until"] for d in signed_in.get("/api/devices").json()}
    assert listed == {before: "2999-01-01", after: None}
    # the old device is still on the new host's peer list, so deleting it from the portal works
    assert signed_in.delete(f"/api/devices/{before}", headers=HEADERS).status_code == 200
