"""Background worker: runs queued node jobs, expires devices, clears unfetched configs, and every few minutes
reads the nodes' transfer counters and enforces the monthly quota. Every half hour it also reads which common sites
each node can open, counting each day's results per site for 400 days, and copies each node's hourly counts of what
reached its port from addresses that are not a device's.
Usage: python -m app.worker [--once]"""

import sys
import time
import traceback

import psycopg

from app import certs, inspections, jobs, policy
from app.config import load
from app.db import KEEPALIVE

USAGE_EVERY = 300  # seconds


# The steps whose last run failed. Some run only every USAGE_EVERY, so a name stays until that step next runs and
# succeeds: the rounds in between do not make the worker look well again.
failed: set[str] = set()


def step(conn: psycopg.Connection, name: str, run, *args) -> None:
    """Run one step of a round. One that fails is printed and noted, and what it left open on the connection is
    rolled back, so the steps after it run as they would have. A lost connection fails every step alike: that goes
    up to main, which opens a new one."""
    try:
        run(conn, *args)
        failed.discard(name)
    except Exception as e:
        failed.add(name)
        if conn.closed or conn.broken:
            raise psycopg.OperationalError("the connection was lost") from e
        traceback.print_exc()
        conn.rollback()


def tick(conn: psycopg.Connection, usage: bool = True) -> bool:
    """One round. False when a step failed, now or on its last run, or a node's answer could not be read: the
    worker's heartbeat is then left as it was, and deploy/health_warn.py says so once that has lasted."""
    jobs.unreadable.clear()
    step(conn, "expire_devices", jobs.expire_devices)
    step(conn, "close_groups", jobs.close_groups)
    if usage:
        step(conn, "poll_usage", jobs.poll_usage)
        step(conn, "enforce_quota", lambda c: jobs.enforce_quota(c, policy.personal_quota(c)))
        step(conn, "poll_reach", jobs.poll_reach)
        step(conn, "poll_probe", jobs.poll_probe)
        step(conn, "reconcile_peers", jobs.reconcile_peers)
    # the longer round does more in it, and is its own step: a shorter round that went well says nothing about it
    step(conn, "inspections:usage" if usage else "inspections", inspections.tick, usage)
    step(conn, "run_due_jobs", jobs.run_due_jobs)
    step(conn, "confirm_certs", certs.tick)
    step(conn, "clear_stale_results", jobs.clear_stale_results)
    step(conn, "forget_confirmations", jobs.forget_confirmations)
    step(conn, "forget_finished_jobs", jobs.forget_finished_jobs)
    step(conn, "forget_expired_invites", jobs.forget_expired_invites)
    step(conn, "forget_expired_matrix_codes", jobs.forget_expired_matrix_codes)
    step(conn, "forget_expired_messages", jobs.forget_expired_messages)
    if failed or jobs.unreadable:
        return False
    jobs.beat(conn, "worker")
    return True


def connect() -> psycopg.Connection:
    return psycopg.connect(load().database_url, autocommit=True, **KEEPALIVE)


def main(argv: list[str]) -> None:
    last_usage = 0.0
    conn: psycopg.Connection | None = None
    while True:
        now = time.monotonic()
        due = now - last_usage >= USAGE_EVERY
        try:
            # a lost connection stays lost, so open a new one instead of retrying it every tick
            if conn is None or conn.closed or conn.broken:
                conn = connect()
            well = tick(conn, usage=due)
            if due:
                last_usage = now
            if "--once" in argv and not well:
                sys.exit(1)
        except psycopg.Error:
            # a database hiccup (or a deploy that has not migrated yet) should not kill the worker
            traceback.print_exc()
            if "--once" in argv:
                raise
        if "--once" in argv:
            return
        time.sleep(10)


if __name__ == "__main__":
    main(sys.argv[1:])
