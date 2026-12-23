"""The confirmation page's certificate: when it is renewed, what is done when that fails, and the exchange with a real
ACME server (Let's Encrypt's Pebble, VESSEL_TEST_PEBBLE; deploy/test/acme-test.sh runs it)."""

import datetime as dt
import http.server
import importlib.util
import os
import threading
import time
from pathlib import Path

import pytest
from conftest import create, needs_db
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from test_inspections import FakeAnalysis, start

from app import acme, certs, policy
from app.nodes import set_analysis

spec = importlib.util.spec_from_file_location("health_warn", Path(__file__).parents[2] / "deploy" / "health_warn.py")
health_warn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health_warn)

pytestmark = needs_db
DAY = 86400
NOW = dt.datetime(2027, 1, 1, tzinfo=dt.UTC)


@pytest.fixture
def analysis():
    set_analysis(FakeAnalysis())
    yield
    set_analysis(None)


@pytest.fixture
def signed(monkeypatch):
    asked = []
    monkeypatch.setattr(acme, "issue", lambda conn, csr, name: asked.append((csr, name)) or "the chain")
    return asked


def row(db):
    return db.execute("SELECT region_id, not_after > now() + interval '85 days', last_error, "
                      "round(extract(epoch FROM next_check - now()) / 3600)::int FROM confirm_certs").fetchall()


def request(*names, subject=()):
    key = ec.generate_private_key(ec.SECP256R1())
    csr = x509.CertificateSigningRequestBuilder().subject_name(x509.Name(subject))
    if names:
        csr = csr.add_extension(x509.SubjectAlternativeName([x509.DNSName(n) for n in names]), critical=False)
    return key, csr.sign(key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM).decode()


@pytest.mark.parametrize("lifetime", [90, 64, 45, 6])
def test_it_is_renewed_with_a_third_of_its_time_left(lifetime):
    begins = NOW - dt.timedelta(days=lifetime * 2 / 3)
    ends = begins + dt.timedelta(days=lifetime)
    assert not certs.due(begins, ends, NOW - dt.timedelta(hours=1)) and certs.due(begins, ends, NOW + dt.timedelta(hours=1))
    assert certs.due(None, None, NOW)


def test_a_good_one_is_only_looked_at(signed_in, node, db, analysis, signed):
    certs.tick(db)
    assert signed == [] and node.installed == [] and row(db) == [("sg", False, None, certs.CHECK_HOURS)]
    # not again until it is time
    node.cert = (None, None)
    certs.tick(db)
    assert signed == []


@pytest.mark.parametrize("cert", [(None, None), (int(time.time()) - 80 * DAY, int(time.time()) + 10 * DAY)])
def test_one_that_is_missing_or_runs_out_is_replaced(signed_in, node, db, analysis, signed, cert):
    node.cert, node.csr = cert, "the request"
    certs.tick(db)
    assert signed == [("the request", policy.INSPECT_CONFIRM_HOST)] and node.installed == ["the chain"]
    assert row(db) == [("sg", True, None, certs.CHECK_HOURS)]


def test_a_failure_keeps_what_is_known_and_tries_again_later(signed_in, node, db, analysis, monkeypatch, capsys):
    ends = int(time.time()) + 8 * DAY
    node.cert = (ends - 90 * DAY, ends)
    monkeypatch.setattr(acme, "issue", lambda *a: (_ for _ in ()).throw(acme.AcmeError("429 too many")))
    certs.tick(db)
    assert row(db) == [("sg", False, "AcmeError: 429 too many", certs.CHECK_HOURS)] and "429" in capsys.readouterr().err
    assert certs.days_left(db)["sg"] == pytest.approx(8, abs=0.1)
    # signed, but the node did not take it: the authority signs only a few a week, so wait longer
    monkeypatch.setattr(acme, "issue", lambda *a: "the chain")
    node.refuses_cert = True
    db.execute("UPDATE confirm_certs SET next_check = now()")
    certs.tick(db)
    assert row(db)[0][3] == certs.SIGNED_HOURS and "refused" in row(db)[0][2]


def test_one_node_a_round_and_none_without_inspections(signed_in, node, db, signed):
    db.execute("UPDATE regions SET is_open = true")
    node.cert = (None, None)
    certs.tick(db)
    assert signed == [] and row(db) == []
    set_analysis(FakeAnalysis())
    try:
        certs.tick(db)
        assert len(signed) == 1
        node.cert = (None, None)
        certs.tick(db)
        certs.tick(db)
        assert len(signed) == 2 and {r[0] for r in row(db)} == {"sg", "jp"}
    finally:
        set_analysis(None)


def test_the_link_changes_name_once_the_node_has_the_certificate(signed_in, node, db, analysis):
    device = create(signed_in).json()["id"]
    assert start(signed_in, device).json()["url"].startswith(f"https://{policy.INSPECT_CONFIRM_HOST_BEFORE}/c/")
    certs.tick(db)
    assert certs.confirm_host(db, "sg") == policy.INSPECT_CONFIRM_HOST
    # a region that moved to another host starts over: what the old one had says nothing about the new one
    db.execute("UPDATE regions SET node_host = 'node-new' WHERE id = 'sg'")
    assert certs.confirm_host(db, "sg") == policy.INSPECT_CONFIRM_HOST_BEFORE and certs.days_left(db) == {}
    certs.tick(db)
    assert certs.confirm_host(db, "sg") == policy.INSPECT_CONFIRM_HOST


def test_a_node_that_says_something_else_is_an_error(signed_in, node, db, analysis, signed, monkeypatch):
    for answer in ({}, {"name": "example.org", "not_before": 1, "not_after": 2}, {"name": policy.INSPECT_CONFIRM_HOST, "not_before": "x", "not_after": 2}):
        monkeypatch.setattr(node, "confirm_status", lambda host, a=answer: a)
        certs.tick(db)
        assert row(db)[0][2] and signed == [] and certs.days_left(db) == {"sg": None}
        db.execute("DELETE FROM confirm_certs")


def test_health_warn_says_which_node_and_how_long():
    ok = {"worker_age": 5, "usage_age": {}, "stuck_jobs": 0}
    assert health_warn.evaluate(ok | {"confirm_certs": {"sg": 30.0, "jp": 10.0}}) == ("ok", [])
    state, lines = health_warn.evaluate(ok | {"confirm_certs": {"jp": 9.4, "sg": None, "tw": -1.0}})
    assert state == "cert:jp,cert:sg,cert:tw"
    assert "9 天到期" in lines[0] and "沒有憑證" in lines[1] and "已經到期" in lines[2]
    assert "檢測確認頁的憑證" in health_warn.check(ok | {"confirm_certs": {"sg": None}})[1]


def test_only_answers_that_wait_are_served(client, db):
    db.execute("INSERT INTO acme_challenges (token, answer) VALUES ('token-token-token', 'token-token-token.print')")
    r = client.get("/.well-known/acme-challenge/token-token-token")
    assert r.status_code == 200 and r.text == "token-token-token.print" and r.headers["content-type"].startswith("text/plain")
    for other in ("token-token-other", "short", "%2e%2e%2fetc", "a" * 200):
        assert client.get(f"/.well-known/acme-challenge/{other}").status_code == 404


@pytest.mark.parametrize("csr", [
    "", "-----BEGIN CERTIFICATE REQUEST-----\nAAAA\n-----END CERTIFICATE REQUEST-----\n",
    request()[1], request("example.org")[1], request(policy.INSPECT_CONFIRM_HOST, "example.org")[1],
    request(policy.INSPECT_CONFIRM_HOST, subject=[x509.NameAttribute(x509.NameOID.COMMON_NAME, "example.org")])[1],
])
def test_a_request_for_anything_else_goes_nowhere(db, monkeypatch, csr):
    monkeypatch.setattr(acme, "Client", lambda *a: pytest.fail("asked the authority"))
    with pytest.raises(acme.AcmeError):
        acme.issue(db, csr, policy.INSPECT_CONFIRM_HOST)


@pytest.mark.skipif(not os.environ.get("VESSEL_TEST_PEBBLE"), reason="VESSEL_TEST_PEBBLE not set")
def test_an_acme_server_signs_it(client, db, monkeypatch):
    asked = []

    class Portal(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            r = client.get(self.path)
            asked.append((self.path, r.status_code))
            self.send_response(r.status_code)
            self.end_headers()
            self.wfile.write(r.content if self.server.answers else b"no")

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 5002), Portal)
    server.answers = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("VESSEL_ACME_DIRECTORY", os.environ["VESSEL_TEST_PEBBLE"])
    try:
        key, csr = request(policy.INSPECT_CONFIRM_HOST)
        chain = x509.load_pem_x509_certificates(acme.issue(db, csr, policy.INSPECT_CONFIRM_HOST).encode())
        assert len(chain) >= 2 and chain[0].public_key() == key.public_key()
        assert chain[0].extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName) == [policy.INSPECT_CONFIRM_HOST]
        assert asked and all(status == 200 for _, status in asked)
        server.answers = False
        with pytest.raises(acme.AcmeError, match="invalid"):
            acme.issue(db, request(policy.INSPECT_CONFIRM_HOST)[1], policy.INSPECT_CONFIRM_HOST)
        assert db.execute("SELECT count(*) FROM acme_challenges").fetchone()[0] == 0
    finally:
        server.shutdown()
        server.server_close()
