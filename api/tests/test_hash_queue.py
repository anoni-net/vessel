"""Hashing an account number can wait its turn for seconds (app/crypto.py). The handlers that hash hold no database
connection while they do, at most HASH_WAITING of them wait, and a request the pool has no connection for gets an
answer instead of a wait.

Nothing here depends on how long anything takes: the hash is held at a gate the test opens, and each request says when
it has reached the hash."""

import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager

import pytest
from conftest import HEADERS, make_invite, needs_db
from softkey import SoftKey
from test_passkeys import add

from app import crypto
from app import db as database

pytestmark = needs_db

# what a test waits for at most before it fails; nothing waits this long when the code is right
GUARD_SECONDS = 20


class Gate:
    """Holds every hash until open(). arrived counts the requests that are at the hash: running it (and held here), or
    waiting for one of the HASH_AT_ONCE turns."""

    def __init__(self, monkeypatch):
        self.arrived = threading.Semaphore(0)
        self._open = threading.Event()
        real = crypto._argon2
        gate = self

        def held(number, salt):
            gate.arrived.release()
            assert gate._open.wait(GUARD_SECONDS)
            return real(number, salt)

        class Turns(threading.BoundedSemaphore):
            def acquire(self, blocking=True, timeout=None):
                if blocking:
                    gate.arrived.release()
                return super().acquire(blocking, timeout)

        monkeypatch.setattr(crypto, "_argon2", held)
        monkeypatch.setattr(crypto, "_hashing", Turns(crypto.HASH_AT_ONCE))
        # the ones waiting for a turn stay waiting until the gate opens
        monkeypatch.setattr(crypto, "HASH_WAIT_SECONDS", GUARD_SECONDS)

    def wait_for(self, count: int) -> None:
        for _ in range(count):
            assert self.arrived.acquire(timeout=GUARD_SECONDS), "a request did not reach the hash"

    def open(self) -> None:
        self._open.set()


@contextmanager
def held_at_the_hash(monkeypatch, requests):
    """Send the requests at once and wait until each is at the hash; yields their futures. Leaving opens the gate and
    waits for the answers."""
    gate = Gate(monkeypatch)
    with ThreadPoolExecutor(max_workers=len(requests)) as pool:
        futures = [pool.submit(request) for request in requests]
        try:
            gate.wait_for(len(requests))
            yield futures
        finally:
            gate.open()
            for future in futures:
                future.exception(timeout=GUARD_SECONDS)
    assert crypto._waiting == 0


def address(n: int) -> dict:
    # the sign-in limit counts by address; these tests are about the hash, not about that limit
    return {**HEADERS, "CF-Connecting-IP": f"198.51.100.{n}"}


def redeem(client, db):
    return client.post("/api/redeem", json={"code": make_invite(db)}, headers=HEADERS).json()["account_number"]


def logins(client, count):
    return [
        lambda n=n: client.post("/api/login", json={"account_number": f"{n:016d}"}, headers=address(n))
        for n in range(count)
    ]


def more_than_the_pool() -> int:
    database.open_pool()
    return database._pool.max_size + 1


def test_sign_ins_at_the_hash_hold_no_connection(client, db):
    number = redeem(client, db)
    client.post("/api/logout", headers=HEADERS)

    def sign_in(n):
        return client.post("/api/login", json={"account_number": number}, headers=address(n))

    count = more_than_the_pool()
    # monkeypatch by hand: the gate has to be gone before the fixture's client closes
    with pytest.MonkeyPatch.context() as mp, held_at_the_hash(mp, [lambda n=n: sign_in(n) for n in range(count)]) as f:
        # every connection is free: an endpoint that reads the database answers
        assert client.get("/api/status").status_code == 200
    assert [x.result().status_code for x in f] == [200] * count


def test_confirmations_at_the_hash_hold_no_connection(client, db):
    number = redeem(client, db)

    def confirm(n):
        return client.post("/api/account/verify", json={"account_number": number}, headers=address(n))

    count = more_than_the_pool()
    with pytest.MonkeyPatch.context() as mp, held_at_the_hash(mp, [lambda n=n: confirm(n) for n in range(count)]) as f:
        assert client.get("/api/me").status_code == 200
    assert [x.result().json() for x in f] == [{"ok": True}] * count


def test_redemptions_at_the_hash_hold_no_connection(client, db):
    count = more_than_the_pool()
    codes = [make_invite(db) for _ in range(count)]

    def use(n):
        return client.post("/api/redeem", json={"code": codes[n]}, headers=address(n))

    with pytest.MonkeyPatch.context() as mp, held_at_the_hash(mp, [lambda n=n: use(n) for n in range(count)]) as f:
        assert client.get("/api/status").status_code == 200
        assert db.execute("SELECT count(*) FROM accounts").fetchone()[0] == 0
    assert [x.result().status_code for x in f] == [200] * count
    assert db.execute("SELECT count(*) FROM accounts").fetchone()[0] == count
    assert db.execute("SELECT count(*) FROM invites WHERE redeemed_at IS NULL").fetchone()[0] == 0


def test_new_numbers_at_the_hash_hold_no_connection(client, db):
    redeem(client, db)
    key, _ = add(client)
    count = more_than_the_pool()
    answers = [
        key.get(client.post("/api/account/number/options", headers=HEADERS).json()) for _ in range(count)
    ]

    def replace(n):
        return client.post("/api/account/number", json={"credential": answers[n]}, headers=HEADERS)

    with pytest.MonkeyPatch.context() as mp, held_at_the_hash(mp, [lambda n=n: replace(n) for n in range(count)]) as f:
        assert client.get("/api/me").status_code == 200
    assert [x.result().status_code for x in f] == [200] * count
    # the number that signs in is one of those handed out, and this browser stayed in
    assert client.get("/api/me").status_code == 200
    numbers = [x.result().json()["account_number"] for x in f]
    client.post("/api/logout", headers=HEADERS)
    signed = [client.post("/api/login", json={"account_number": n}, headers=address(i)).status_code
              for i, n in enumerate(numbers)]
    assert sorted(signed) == [200] + [401] * (count - 1)


def test_one_more_than_may_wait_is_turned_away_at_once(client, db):
    at_the_hash = crypto.HASH_AT_ONCE + crypto.HASH_WAITING
    with pytest.MonkeyPatch.context() as mp, held_at_the_hash(mp, logins(client, at_the_hash)) as f:
        assert crypto._waiting == crypto.HASH_WAITING
        r = client.post("/api/login", json={"account_number": "9" * 16}, headers=address(200))
        assert r.status_code == 429 and r.json() == {"error": "too_many_attempts"}
        # the ones already in line keep their place
        assert not any(x.done() for x in f)
    assert [x.result().status_code for x in f] == [401] * at_the_hash
    # and once they are through, the next one gets a turn
    assert client.post("/api/login", json={"account_number": "9" * 16}, headers=address(201)).status_code == 401


def test_no_connection_left_is_answered_with_503(client, db, monkeypatch):
    database.open_pool()
    with ExitStack() as held:
        for _ in range(database._pool.max_size):
            held.enter_context(database.connection())
        # not a pause the test depends on: how long the request below is allowed to look for a connection
        monkeypatch.setattr(database, "POOL_TIMEOUT_SECONDS", 0.05)
        r = client.get("/api/status")
        assert r.status_code == 503 and r.json() == {"error": "unavailable"}
        assert r.headers["cache-control"] == "no-store"
        r = client.post("/api/login", json={"account_number": "0" * 16}, headers=HEADERS)
        assert r.status_code == 503 and r.json() == {"error": "unavailable"}
    assert client.get("/api/status").status_code == 200


def test_what_cannot_be_redeemed_costs_no_hash(client, db, monkeypatch):
    hashed = []
    real = crypto.hash_account_number
    monkeypatch.setattr(crypto, "hash_account_number", lambda *a: hashed.append(1) or real(*a))

    def use(code):
        r = client.post("/api/redeem", json={"code": code}, headers=HEADERS)
        return r.status_code, r.json()

    assert use("0000-0000-0000-0000") == (400, {"error": "invalid_invite"})
    assert use(make_invite(db, days=-1)) == (400, {"error": "invalid_invite"})
    db.execute("UPDATE settings SET value = 'true' WHERE key = 'redeem_paused'")
    assert use(make_invite(db)) == (503, {"error": "redeem_paused"})
    db.execute("UPDATE settings SET value = 'false' WHERE key = 'redeem_paused'")
    code = make_invite(db)
    assert use(code)[0] == 200 and hashed == [1]
    assert use(code) == (400, {"error": "invalid_invite"})
    db.execute("UPDATE settings SET value = '1' WHERE key = 'account_cap'")
    assert use(make_invite(db)) == (409, {"error": "full"})
    assert hashed == [1]


def test_an_answer_that_does_not_count_costs_no_hash(client, db, monkeypatch):
    redeem(client, db)
    key, _ = add(client)
    hashed = []
    monkeypatch.setattr(crypto, "hash_account_number", lambda *a: hashed.append(1))
    options = client.post("/api/account/number/options", headers=HEADERS).json()
    r = client.post("/api/account/number", json={"credential": SoftKey().get(options)}, headers=HEADERS)
    assert r.status_code == 401 and r.json() == {"error": "invalid_passkey"}
    # the challenge is used up, so the right key's answer to it is late
    r = client.post("/api/account/number", json={"credential": key.get(options)}, headers=HEADERS)
    assert r.json() == {"error": "passkey_expired"}
    client.post("/api/logout", headers=HEADERS)
    r = client.post("/api/account/verify", json={"account_number": "0" * 16}, headers=HEADERS)
    assert r.status_code == 401 and r.json() == {"error": "signed_out"}
    assert hashed == []


def test_an_invite_is_used_once_by_two_at_the_hash(client, db):
    code = make_invite(db)

    def use(n):
        return client.post("/api/redeem", json={"code": code}, headers=address(n))

    with pytest.MonkeyPatch.context() as mp, held_at_the_hash(mp, [lambda n=n: use(n) for n in range(2)]) as f:
        pass
    assert sorted(x.result().status_code for x in f) == [200, 400]
    assert db.execute("SELECT count(*) FROM accounts").fetchone()[0] == 1


def test_the_cap_holds_for_two_at_the_hash(client, db):
    db.execute("UPDATE settings SET value = '1' WHERE key = 'account_cap'")
    codes = [make_invite(db), make_invite(db)]

    def use(n):
        return client.post("/api/redeem", json={"code": codes[n]}, headers=address(n))

    with pytest.MonkeyPatch.context() as mp, held_at_the_hash(mp, [lambda n=n: use(n) for n in range(2)]) as f:
        pass
    assert sorted(x.result().json().get("error", "") for x in f) == ["", "full"]
    assert db.execute("SELECT count(*) FROM accounts").fetchone()[0] == 1
    assert db.execute("SELECT count(*) FROM invites WHERE redeemed_at IS NULL").fetchone()[0] == 1


def test_a_pause_set_during_the_hash_stops_the_redemption(client, db):
    code = make_invite(db)
    request = [lambda: client.post("/api/redeem", json={"code": code}, headers=HEADERS)]
    with pytest.MonkeyPatch.context() as mp, held_at_the_hash(mp, request) as f:
        db.execute("UPDATE settings SET value = 'true' WHERE key = 'redeem_paused'")
    assert f[0].result().json() == {"error": "redeem_paused"}
    assert db.execute("SELECT count(*) FROM accounts").fetchone()[0] == 0


def test_a_taken_number_gets_another(client, db, monkeypatch):
    first = redeem(client, db).replace(" ", "")
    numbers = iter([first, first, "1111222233334444"])
    monkeypatch.setattr(crypto, "new_account_number", lambda: next(numbers))
    r = client.post("/api/redeem", json={"code": make_invite(db)}, headers=HEADERS)
    assert r.json()["account_number"] == "1111 2222 3333 4444"
    assert db.execute("SELECT count(*) FROM accounts").fetchone()[0] == 2
    assert client.get("/api/me").status_code == 200


def test_a_passkey_removed_during_the_hash_does_not_replace_the_number(client, db):
    number = redeem(client, db)
    key, _ = add(client)
    options = client.post("/api/account/number/options", headers=HEADERS).json()
    request = [lambda: client.post("/api/account/number", json={"credential": key.get(options)}, headers=HEADERS)]
    with pytest.MonkeyPatch.context() as mp, held_at_the_hash(mp, request) as f:
        db.execute("DELETE FROM passkeys")
    assert f[0].result().status_code == 401 and f[0].result().json() == {"error": "invalid_passkey"}
    client.post("/api/logout", headers=HEADERS)
    assert client.post("/api/login", json={"account_number": number}, headers=HEADERS).status_code == 200


def test_a_session_ended_during_the_hash_is_signed_out(client, db):
    number = redeem(client, db)
    key, _ = add(client)
    db.execute("UPDATE sessions SET verified_until = now() - interval '1 second'")
    options = client.post("/api/account/number/options", headers=HEADERS).json()
    requests = [
        lambda: client.post("/api/account/number", json={"credential": key.get(options)}, headers=HEADERS),
        lambda: client.post("/api/account/verify", json={"account_number": number}, headers=HEADERS),
    ]
    with pytest.MonkeyPatch.context() as mp, held_at_the_hash(mp, requests) as f:
        db.execute("UPDATE sessions SET expires_at = now() - interval '1 second'")
    assert [x.result().json() for x in f] == [{"error": "signed_out"}] * 2
    db.execute("UPDATE sessions SET expires_at = now() + interval '1 day'")
    # neither took effect: the old number still confirms, and the session was not confirmed by the one that failed
    assert client.delete("/api/account", headers=HEADERS).json() == {"error": "verify_required"}
    assert client.post("/api/account/verify", json={"account_number": number}, headers=HEADERS).json() == {"ok": True}
