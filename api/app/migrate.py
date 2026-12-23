"""Apply migrations/*.sql in name order, once each, then let the app's own database account read and write the tables.
Usage: python -m app.migrate

Two accounts (deploy/README.md): the one that owns the tables is used here only, from VESSEL_OWNER_DATABASE_URL; the API,
the worker and app.admin connect with VESSEL_DATABASE_URL, as an account that reads and writes rows and nothing more. It
is made here from the name and password in that address, so changing its password is a change to the address and a
deploy. Without VESSEL_OWNER_DATABASE_URL there is one account for everything, as before there were two."""

import os
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from app.config import load

MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"


def migrate(conn: psycopg.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
    done = {row[0] for row in conn.execute("SELECT name FROM schema_migrations")}
    for path in sorted(MIGRATIONS.glob("*.sql")):
        if path.name in done:
            continue
        with conn.transaction():
            conn.execute(path.read_text())
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
        print(f"applied {path.name}")


def grant(conn: psycopg.Connection, app_url: str) -> None:
    """Make the app's account, or set it right, and give it the rows of every table there is now. Every run does it
    again, so a migration that adds a table needs no grant of its own."""
    app = conninfo_to_dict(app_url)
    name, password = app.get("user"), app.get("password")
    if not name or not password:
        raise SystemExit("migrate: VESSEL_DATABASE_URL needs a user and a password")
    if name == conn.info.user:
        raise SystemExit("migrate: VESSEL_DATABASE_URL connects as the owner of the tables; give the app an account of its own")
    role = sql.Identifier(name)
    with conn.transaction():
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (name,)).fetchone():
            conn.execute(sql.SQL("CREATE ROLE {}").format(role))
        # hashed here, as psql's \password does: the statement, and with it the server's log, never has the password
        verifier = conn.pgconn.encrypt_password(password.encode(), name.encode(), b"scram-sha-256").decode()
        conn.execute(sql.SQL(
            "ALTER ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}"
        ).format(role, sql.Literal(verifier)))
        conn.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        for statement in (
            "GRANT USAGE ON SCHEMA public TO {}",
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}",
            "GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO {}",
            # which migrations have run: whoever takes a row out has it run again, by the owner
            "REVOKE ALL ON schema_migrations FROM {}",
        ):
            conn.execute(sql.SQL(statement).format(role))
    print(f"{name} can read and write the tables")


def main() -> None:
    app_url = load().database_url
    owner_url = os.environ.get("VESSEL_OWNER_DATABASE_URL")
    with psycopg.connect(owner_url or app_url) as conn:
        migrate(conn)
        if owner_url:
            grant(conn, app_url)
        else:
            print("VESSEL_OWNER_DATABASE_URL is not set: the app connects as the owner of the tables")


if __name__ == "__main__":
    main()
