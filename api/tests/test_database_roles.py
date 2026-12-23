"""The app's account in the database reads and writes rows and nothing more (app/migrate.py)."""

import psycopg
import pytest
from conftest import APP_ROLE, APP_URL, DB_URL, needs_db
from psycopg.conninfo import make_conninfo

from app import migrate
from app.db import connection

pytestmark = needs_db


def test_the_app_and_the_tests_connect_as_the_apps_account(db):
    with connection() as conn:
        for c in (conn, db):
            assert c.execute("SELECT current_user, rolsuper, rolcreaterole, rolcreatedb, rolreplication, rolbypassrls "
                             "FROM pg_roles WHERE rolname = current_user").fetchone() == (APP_ROLE, *[False] * 5)


def test_it_reads_and_writes_every_table_and_owns_none(db):
    rows = db.execute(
        "SELECT c.relname, pg_get_userbyid(c.relowner) = current_user, "
        "array_agg(p ORDER BY p) FILTER (WHERE has_table_privilege(c.oid, p)) "
        "FROM pg_class c CROSS JOIN unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER']) p "
        "WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'r' GROUP BY c.oid, c.relname, c.relowner"
    ).fetchall()
    assert len(rows) > 30
    for name, owned, allowed in rows:
        assert not owned and allowed == (None if name == "schema_migrations" else ["DELETE", "INSERT", "SELECT", "UPDATE"]), name


@pytest.mark.parametrize("statement", [
    "CREATE TABLE extra (n int)",
    "DROP TABLE sessions",
    "ALTER TABLE accounts ADD COLUMN extra int",
    "TRUNCATE sessions",
    "ALTER TABLE device_inspections DISABLE TRIGGER ALL",
    "CREATE FUNCTION extra() RETURNS int LANGUAGE sql AS 'SELECT 1'",
    # what a superuser could do to the machine the database runs on
    "COPY settings TO PROGRAM 'cat'",
    "COPY settings TO '/tmp/settings'",
    "SELECT pg_read_file('/etc/passwd')",
    "SELECT rolpassword FROM pg_authid",
    "CREATE ROLE extra",
    # which migrations have run
    "DELETE FROM schema_migrations",
])
def test_it_can_do_nothing_else(db, statement):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.execute(statement)


def test_a_table_added_later_is_covered_by_the_next_run(db):
    with psycopg.connect(DB_URL, autocommit=True) as owner:
        owner.execute("CREATE TABLE added_later (id bigserial PRIMARY KEY)")
        try:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                db.execute("INSERT INTO added_later DEFAULT VALUES")
            migrate.main()
            db.execute("INSERT INTO added_later DEFAULT VALUES")
        finally:
            owner.execute("DROP TABLE added_later")


def test_its_password_follows_the_address(schema):
    changed = make_conninfo(APP_URL, password="another")
    try:
        with psycopg.connect(DB_URL) as owner:
            migrate.grant(owner, changed)
        psycopg.connect(changed).close()
        with pytest.raises(psycopg.OperationalError):
            psycopg.connect(APP_URL).close()
    finally:
        with psycopg.connect(DB_URL) as owner:
            migrate.grant(owner, APP_URL)
    psycopg.connect(APP_URL).close()


def test_one_account_for_everything_is_refused_once_there_is_an_owner(schema):
    with psycopg.connect(DB_URL) as owner:
        for url in (make_conninfo(DB_URL, password="x"), make_conninfo(DB_URL, user="someone", password="")):
            with pytest.raises(SystemExit):
                migrate.grant(owner, url)


def test_without_an_owners_address_it_migrates_as_before(schema, monkeypatch, capsys):
    from app import config
    monkeypatch.delenv("VESSEL_OWNER_DATABASE_URL")
    monkeypatch.setenv("VESSEL_DATABASE_URL", DB_URL)
    config.load.cache_clear()
    try:
        migrate.main()
    finally:
        config.load.cache_clear()
    assert "is not set" in capsys.readouterr().out
