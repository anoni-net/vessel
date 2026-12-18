"""Matrix registration codes (app/matrix_codes.py): who may take one, that it leaves the pool as it is shown, and that
the account keeps nothing but that it took one."""

import io
import sys

import pytest
from conftest import HEADERS, create, needs_db

from app import admin, jobs

pytestmark = needs_db


def open_with(db, *codes: tuple[str, int]):
    """Turn the feature on and fill the pool: (code, days until it expires)."""
    db.execute("UPDATE settings SET value = 'true' WHERE key = 'matrix_codes_open'")
    for code, days in codes:
        db.execute("INSERT INTO matrix_codes VALUES (%s, now() + make_interval(days => %s))", (code, days))


def connected(client, db):
    create(client)
    db.execute("UPDATE devices SET connected = true")


def take(client):
    return client.post("/api/matrix-code", headers=HEADERS)


def add(codes: str, monkeypatch, capsys) -> str:
    monkeypatch.setattr(sys, "stdin", io.StringIO(codes))
    admin.main(["matrix-codes", "add"])
    return capsys.readouterr().out


def test_off_until_the_setting_is_on(signed_in, db):
    db.execute("INSERT INTO matrix_codes VALUES ('code1', now() + interval '90 days')")
    connected(signed_in, db)
    assert signed_in.get("/api/matrix-code").json() == {"reason": "off"}
    r = take(signed_in)
    assert r.status_code == 409 and r.json() == {"error": "matrix_code_off"}


def test_an_account_whose_devices_never_connected_waits(signed_in, db):
    open_with(db, ("code1", 90))
    assert signed_in.get("/api/matrix-code").json() == {"reason": "not_connected"}
    create(signed_in)
    assert take(signed_in).json() == {"error": "matrix_code_not_connected"}
    db.execute("UPDATE devices SET connected = true")
    assert signed_in.get("/api/matrix-code").json() == {"reason": None}


def test_take_one_it_leaves_the_pool_and_the_account_keeps_only_that_it_took_one(signed_in, db):
    open_with(db, ("later", 90), ("sooner", 30))
    connected(signed_in, db)
    r = take(signed_in)
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    # the one that runs out first goes first
    assert r.json()["code"] == "sooner"
    assert [c for (c,) in db.execute("SELECT code FROM matrix_codes")] == ["later"]
    # nothing in the database says which code the account took, or when
    assert "sooner" not in str(db.execute("SELECT * FROM accounts").fetchall())
    assert db.execute("SELECT matrix_code_taken FROM accounts").fetchone() == (True,)
    assert signed_in.get("/api/matrix-code").json() == {"reason": "taken"}
    again = take(signed_in)
    assert again.status_code == 409 and again.json() == {"error": "matrix_code_taken"}
    assert db.execute("SELECT count(*) FROM matrix_codes").fetchone()[0] == 1


def test_codes_about_to_expire_are_not_given_out(signed_in, db):
    open_with(db, ("soon", 3))
    connected(signed_in, db)
    assert signed_in.get("/api/matrix-code").json() == {"reason": "none_left"}
    assert take(signed_in).json() == {"error": "matrix_code_none_left"}
    # the account can still take one once the pool is filled again
    assert db.execute("SELECT matrix_code_taken FROM accounts").fetchone() == (False,)


def test_a_groups_accounts_do_not_take_codes(signed_in, db):
    open_with(db, ("code1", 90))
    connected(signed_in, db)
    db.execute("INSERT INTO groups (code, account_limit, device_limit, monthly_quota_bytes, ends_on) VALUES ('g1', 5, 3, 1, current_date + 30)")
    db.execute("UPDATE accounts SET group_code = 'g1', group_role = 'member', group_label = 'A1'")
    assert signed_in.get("/api/matrix-code").json() == {"reason": "off"}
    assert take(signed_in).json() == {"error": "matrix_code_off"}


def test_taking_needs_the_app_header_and_a_session(client, signed_in, db):
    open_with(db, ("code1", 90))
    connected(signed_in, db)
    assert signed_in.post("/api/matrix-code").status_code == 403
    signed_in.cookies.clear()
    assert signed_in.get("/api/matrix-code").status_code == 401
    assert db.execute("SELECT count(*) FROM matrix_codes").fetchone()[0] == 1


def test_the_worker_deletes_codes_that_expired(db):
    db.execute("INSERT INTO matrix_codes VALUES ('gone', now() - interval '1 minute'), ('kept', now() + interval '1 day')")
    jobs.forget_expired_matrix_codes(db)
    assert [c for (c,) in db.execute("SELECT code FROM matrix_codes")] == ["kept"]


def test_admin_adds_codes_without_printing_them_and_counts_what_may_be_given(db, monkeypatch, capsys):
    out = add("abcDEF123 2027-03-18T12:00:00+00:00\n\nshort._~- 2026-01-01T00:00:00Z\n", monkeypatch, capsys)
    assert "abcDEF123" not in out and "short" not in out
    assert out.startswith("added 2,")
    # a line already in the pool is not added twice
    assert add("abcDEF123 2027-03-18T12:00:00Z\n", monkeypatch, capsys).startswith("added 0,")
    admin.main(["matrix-codes", "count"])
    # the one that expired does not count; that depends on today's date only through the far-off 2027 code
    assert capsys.readouterr().out.strip() == "1"


@pytest.mark.parametrize("line", [
    "onlyacode",
    "has/slash 2027-03-18T12:00:00Z",
    "code 2027-03-18",
    "code not-a-time",
    "a" * 65 + " 2027-03-18T12:00:00Z",
])
def test_admin_refuses_a_line_it_cannot_read_and_adds_nothing(db, monkeypatch, capsys, line):
    monkeypatch.setattr(sys, "stdin", io.StringIO(f"good 2027-03-18T12:00:00Z\n{line}\n"))
    with pytest.raises(SystemExit) as e:
        admin.main(["matrix-codes", "add"])
    assert "line 2" in str(e.value) and line.split()[0] not in str(e.value)
    assert db.execute("SELECT count(*) FROM matrix_codes").fetchone()[0] == 0


def test_the_setting_takes_true_or_false(db, capsys):
    admin.main(["settings", "matrix_codes_open", "true"])
    assert "matrix_codes_open = true" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        admin.main(["settings", "matrix_codes_open", "yes"])
