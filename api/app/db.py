import threading
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg_pool import ConnectionPool

from app.config import load

_pool: ConnectionPool | None = None
# requests run in threads: the first few after a start would each open a pool of their own
_pool_lock = threading.Lock()

# TCP keepalives notice a connection that went away without a word reaching us; on 2026-10-27 the worker
# lost its connection that way and kept retrying the dead one for over an hour
KEEPALIVE = {"keepalives": 1, "keepalives_idle": 30, "keepalives_interval": 10, "keepalives_count": 3}
# A request waits this long for a connection, then gets psycopg_pool.PoolTimeout, which app/main.py answers with 503.
# The pool's own default is 30 seconds; an answer to try again later is worth more than a wait that long.
POOL_TIMEOUT_SECONDS = 5


def open_pool() -> None:
    global _pool
    with _pool_lock:
        if _pool is None:
            # autocommit, so every `with conn.transaction()` is a real transaction that commits when it ends
            # check: a connection that died while idle in the pool is replaced before a request gets it
            _pool = ConnectionPool(
                load().database_url, min_size=1, max_size=5, open=True, check=ConnectionPool.check_connection,
                kwargs={"autocommit": True, **KEEPALIVE},
            )


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def connection() -> Iterator[psycopg.Connection]:
    """A connection for part of a request. For handlers that hash an account number (app/crypto.py): the hash can
    wait its turn for seconds, and they take a connection only before and after it, never across it."""
    open_pool()
    assert _pool is not None
    with _pool.connection(timeout=POOL_TIMEOUT_SECONDS) as conn:
        yield conn


def get_conn() -> Iterator[psycopg.Connection]:
    with connection() as conn:
        yield conn
