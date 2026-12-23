"""Tests run against a real PostgreSQL given by VESSEL_TEST_DATABASE_URL; its public schema is recreated."""

import base64
import os
import time

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

# The app takes today from Python (date.today()) in some places and from the database (current_date) in others. In
# production the containers and the database are all on UTC, so the two agree. Tests run on a developer's machine,
# where Python follows the local time zone: between midnight and 08:00 in Taipei the two were a day apart and the
# tests that compare dates failed. Put Python and the database session on UTC here, as in production.
os.environ["TZ"] = "UTC"
os.environ["PGTZ"] = "UTC"
time.tzset()

DB_URL = os.environ.get("VESSEL_TEST_DATABASE_URL")
# The app connects as it does in production: with an account of its own that reads and writes rows and nothing more,
# made by app.migrate. So does the `db` fixture, which stands in for the worker's connection, so code that needs a right
# the account does not have fails here. Only the fixtures' cleaning up uses DB_URL, the owner of the tables.
APP_ROLE = "vessel_test_app"
APP_URL = make_conninfo(DB_URL, user=APP_ROLE, password="test-app-password") if DB_URL else "postgresql:///unused"
os.environ["VESSEL_DATABASE_URL"] = APP_URL
if DB_URL:
    os.environ["VESSEL_OWNER_DATABASE_URL"] = DB_URL
os.environ.setdefault("VESSEL_ACCOUNT_PEPPER", "test-pepper")
os.environ.setdefault("VESSEL_HMAC_KEY", "test-hmac-key")

from app import auth, blocklists, check, crypto, devices, migrate, network, pickups, policy
from app.config import load
from app.main import app
from app.nodes import NodeError, set_node

needs_db = pytest.mark.skipif(not DB_URL, reason="VESSEL_TEST_DATABASE_URL not set")
HEADERS = {"X-Vessel-Request": "1"}


@pytest.fixture(autouse=True)
def no_blocklist_downloads(monkeypatch):
    # the app fetches the DNS blocklists from HaGeZi when it starts; tests never reach the network
    monkeypatch.setattr(blocklists, "_rcode", lambda host, server, port=53: 0)
    monkeypatch.setattr(network, "refresh_in_background", lambda: None)
    monkeypatch.setattr(blocklists, "refresh_in_background", lambda force=False: None)


@pytest.fixture(scope="session")
def schema():
    if not DB_URL:
        pytest.skip("VESSEL_TEST_DATABASE_URL not set")
    with psycopg.connect(DB_URL, autocommit=True) as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
    migrate.main()


@pytest.fixture
def db(schema):
    with psycopg.connect(DB_URL, autocommit=True) as conn:
        conn.execute(
            "TRUNCATE groups, accounts, invites, sessions, regions, relays, devices, account_usage, device_counters, jobs, heartbeats, node_totals, research_deletions, analysis_disk CASCADE"
        )
        conn.execute("UPDATE settings SET value = '0' WHERE key = 'account_cap'")
        conn.execute("UPDATE settings SET value = 'false' WHERE key = 'redeem_paused'")
        conn.execute("UPDATE settings SET value = '0' WHERE key = 'user_invites'")
        conn.execute("UPDATE settings SET value = '50' WHERE key = 'monthly_quota_gb'")
        conn.execute("UPDATE settings SET value = 'false' WHERE key = 'pickup_open'")
        conn.execute("UPDATE settings SET value = 'false' WHERE key = 'research_open'")
        conn.execute("UPDATE settings SET value = '0' WHERE key = 'research_slots'")
        conn.execute("UPDATE settings SET value = 'false' WHERE key = 'matrix_codes_open'")
        conn.execute("DELETE FROM matrix_codes")
    with psycopg.connect(APP_URL, autocommit=True) as conn:
        yield conn


@pytest.fixture
def client(db):
    auth.sign_in_limiter.reset()
    pickups.request_limiter.reset()
    check.check_limiter.reset()
    devices.create_limiter.reset()
    # the session cookie is Secure, so the test client has to speak https
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def make_invite(conn, days: int = 30) -> str:
    code = crypto.new_invite_code()
    conn.execute(
        "INSERT INTO invites (code_hmac, expires_at) VALUES (%s, now() + make_interval(days => %s))",
        (crypto.keyed_hash(load().hmac_key, crypto.normalize_invite_code(code)), days),
    )
    return code


def key() -> str:
    return base64.b64encode(os.urandom(32)).decode()


BECH32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def _polymod(values: list[int]) -> int:
    chk = 1
    for v in values:
        top = chk >> 25
        chk = (chk & 0x1FFFFFF) << 5 ^ v
        for i, g in enumerate((0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)):
            chk ^= g if (top >> i) & 1 else 0
    return chk


def pq_key(data: bytes | None = None) -> str:
    """The public half of an age post-quantum hybrid key, as web/src/inspection-key.ts sends it: 1216 bytes (ML-KEM-768
    and X25519) in bech32, without bech32's 90-character limit. Random bytes stand in for a real key."""
    data = os.urandom(1216) if data is None else data
    acc, bits, words = 0, 0, []
    for b in data:
        acc, bits = acc << 8 | b, bits + 8
        while bits >= 5:
            bits -= 5
            words.append(acc >> bits & 31)
    if bits:
        words.append(acc << (5 - bits) & 31)
    hrp = "age1pq"
    expanded = [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp]
    mod = _polymod(expanded + words + [0] * 6) ^ 1
    checksum = [mod >> 5 * (5 - i) & 31 for i in range(6)]
    return hrp + "1" + "".join(BECH32[w] for w in words + checksum)


class FakeNode:
    """Stands in for awgctl on a node."""

    def __init__(self):
        self.peers: dict[str, dict] = {}
        self.suspended: dict[str, dict] = {}
        self.counters: dict[str, tuple[int, int]] = {}
        self.blocked: dict[str, int] = {}
        self.blocked_ads: dict[str, int] = {}
        self.handshakes: dict[str, int] = {}
        self.started = "2026-10-27T00:00:00Z"
        self.down = False
        # what node/host/vessel-reach.py last wrote, or None before its first run
        self.reach_result: dict | None = None
        self.reach_calls = 0
        # the node's hourly.csv as awgctl-remote sends it, or None on a node without the call
        self.probe_result: str | None = None
        self.probe_calls = 0
        self.probe_asked: list[tuple] = []
        # hourly.csv of hosts without Vessel (probe_controls), by host
        self.control_results: dict[str, str] = {}
        self.totals = None  # the node's own counts in usage; None like a node from before they were added
        # device inspection
        self.inspecting: dict[str, int] = {}
        self.confirms: list[dict] = []
        self.acked: list[str] = []
        # devices held to a low speed (awgctl throttle)
        self.throttled: set[str] = set()
        # the confirmation page's certificate: when it began and ends
        self.cert: tuple[int | None, int | None] = (int(time.time()) - 86400, int(time.time()) + 80 * 86400)
        self.csr = ""
        self.installed: list[str] = []
        self.refuses_cert = False
        # how long each call that was given a limit may take
        self.limits: list[float] = []

    def within(self, seconds):
        self.limits.append(seconds)
        return self

    def add_pubkey(self, host, device_id, public_key, psk, dns_filter):
        if self.down:
            raise NodeError("timeout")
        if device_id in self.peers:
            raise NodeError(f"awgctl: {device_id} already exists")
        n = len(self.peers) + 2
        self.peers[device_id] = {"public_key": public_key, "psk": psk, "dns_filter": dns_filter}
        return {"name": device_id,
                "interface": {"Address": f"10.8.1.{n}/32, fd60:f74e:973c::{n}/128", "DNS": "10.8.1.1", "MTU": "1280", "Jc": "5"},
                "peer": {"PublicKey": "srv", "AllowedIPs": "0.0.0.0/0, ::/0", "Endpoint": "198.51.100.1:443"}}

    def remove(self, host, device_id):
        if self.down:
            raise NodeError("timeout")
        self.peers.pop(device_id, None)
        self.suspended.pop(device_id, None)
        self.throttled.discard(device_id)

    def suspend(self, host, device_id):
        if self.down:
            raise NodeError("timeout")
        if device_id in self.peers:
            self.suspended[device_id] = self.peers.pop(device_id)

    def resume(self, host, device_id):
        if self.down:
            raise NodeError("timeout")
        if device_id in self.suspended:
            self.peers[device_id] = self.suspended.pop(device_id)
            self.counters[device_id] = (0, 0)

    def throttle_on(self, host, device_id):
        if self.down:
            raise NodeError("timeout")
        if device_id in self.peers or device_id in self.suspended:
            self.throttled.add(device_id)

    def throttle_off(self, host, device_id):
        if self.down:
            raise NodeError("timeout")
        self.throttled.discard(device_id)

    def inspect_on(self, host, device_id, until, code):
        if self.down:
            raise NodeError("timeout")
        # as the node does: only with a code a device confirmed there
        if not any(c["code"] == code for c in self.confirms):
            raise NodeError(f"awgctl: {device_id} has not confirmed this on the device")
        self.inspecting[device_id] = until

    def inspect_off(self, host, device_id):
        if self.down:
            raise NodeError("timeout")
        self.inspecting.pop(device_id, None)

    def inspect_confirms(self, host):
        if self.down:
            raise NodeError("timeout")
        return list(self.confirms)

    def confirm_status(self, host):
        if self.down:
            raise NodeError("timeout")
        return {"name": policy.INSPECT_CONFIRM_HOST, "not_before": self.cert[0], "not_after": self.cert[1]}

    def confirm_csr(self, host):
        return self.csr

    def confirm_install(self, host, chain):
        self.installed.append(chain)
        if self.refuses_cert:
            raise NodeError("vessel-confirm-cert: refused")
        self.cert = (int(time.time()) - 60, int(time.time()) + 90 * 86400)
        return self.confirm_status(host)

    def inspect_ack(self, host, code):
        self.acked.append(code)
        self.confirms = [c for c in self.confirms if c["code"] != code]

    def list_peers(self, host):
        if self.down:
            raise NodeError("timeout")
        return [{"name": n} for n in self.peers]

    def reach(self, host):
        self.reach_calls += 1
        if self.down or self.reach_result is None:
            raise NodeError("cat: /opt/vessel-node/reach.json: No such file or directory")
        return self.reach_result

    def probe(self, host, jump=None):
        self.probe_calls += 1
        self.probe_asked.append((host, jump))
        if host in self.control_results:
            return self.control_results[host]
        if self.down or self.probe_result is None:
            raise NodeError("awgctl-remote: command not allowed")
        return self.probe_result

    def usage(self, host):
        if self.down:
            raise NodeError("timeout")
        return {"interface_started": self.started,
                "peers": [{"name": n, "rx": self.counters.get(n, (0, 0))[0], "tx": self.counters.get(n, (0, 0))[1],
                           "latest_handshake": self.handshakes.get(n, 0), "blocked": self.blocked.get(n, 0),
                           "blocked_ads": self.blocked_ads.get(n, 0), "throttled": n in self.throttled}
                          for n in self.peers], **({} if self.totals is None else {"totals": self.totals})}


@pytest.fixture
def node():
    fake = FakeNode()
    set_node(fake)
    yield fake
    set_node(None)


@pytest.fixture
def signed_in(client, db, node):
    db.execute("INSERT INTO regions (id, node_host, is_open) VALUES ('sg', 'node-sg', true), ('jp', 'node-jp', false)")
    client.post("/api/redeem", json={"code": make_invite(db)}, headers=HEADERS)
    return client


def create(client, **kw):
    body = {"name": "phone", "region": "sg", "dns_filter": "ads", "public_key": key(), "preshared_key": key()} | kw
    return client.post("/api/devices", json=body, headers=HEADERS)
