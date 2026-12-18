"""Registration codes for the community's Matrix server, im.anoni.net: someone using Vessel can join the community's
chat without writing to a maintainer for a code.

The homeserver issues single-use codes that expire; a script on the maintainer's host adds them to a pool here
(`python -m app.admin matrix-codes add`). An account may take one: the code leaves the pool in the same transaction
that marks the account, and is shown this once. The account keeps only that it took one, with no day, so nothing
here ties it to the Matrix account made with the code. Codes that expire unused are deleted by the worker
(app.jobs.forget_expired_matrix_codes). Personal accounts only, with a device that has connected, while the setting
`matrix_codes_open` is true.
"""

import psycopg
from fastapi import APIRouter, Depends, Response

from app import policy
from app.auth import Account, Conn, error, require_app_header, setting

router = APIRouter(prefix="/api")

# a code given out has at least this long left (policy.MATRIX_CODE_MIN_DAYS), so the person has time to use it
USABLE = "expires_at > now() + make_interval(days => %s)"


def usable(conn: psycopg.Connection) -> int:
    """Codes in the pool that may still be given out."""
    return conn.execute(f"SELECT count(*) FROM matrix_codes WHERE {USABLE}", (policy.MATRIX_CODE_MIN_DAYS,)).fetchone()[0]


def state(conn: psycopg.Connection, account_id: int) -> dict:
    taken, group_code = conn.execute(
        "SELECT matrix_code_taken, group_code FROM accounts WHERE id = %s", (account_id,)
    ).fetchone()
    connected = conn.execute(
        "SELECT EXISTS (SELECT 1 FROM devices WHERE account_id = %s AND connected)", (account_id,)
    ).fetchone()[0]
    # why the account cannot take one now, the first that applies; a group's accounts are for the group's people,
    # like their invites (app/invites.py)
    reason = (
        "off" if setting(conn, "matrix_codes_open") != "true" or group_code
        else "taken" if taken
        else "not_connected" if not connected
        else "none_left" if usable(conn) == 0
        else None
    )
    return {"reason": reason}


@router.get("/matrix-code")
def get_state(account_id: Account, conn: Conn) -> dict:
    return state(conn, account_id)


@router.post("/matrix-code", dependencies=[Depends(require_app_header)])
def take(account_id: Account, conn: Conn, response: Response) -> dict:
    with conn.transaction():
        # one at a time per account, so two quick presses cannot take two codes
        conn.execute("SELECT 1 FROM accounts WHERE id = %s FOR UPDATE", (account_id,))
        reason = state(conn, account_id)["reason"]
        if reason:
            raise error(409, f"matrix_code_{reason}")
        # the one that runs out first, still with time left; another account taking one at the same moment skips it
        row = conn.execute(
            f"DELETE FROM matrix_codes WHERE code = (SELECT code FROM matrix_codes WHERE {USABLE} "
            "ORDER BY expires_at LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING code, expires_at",
            (policy.MATRIX_CODE_MIN_DAYS,),
        ).fetchone()
        if row is None:
            raise error(409, "matrix_code_none_left")
        conn.execute("UPDATE accounts SET matrix_code_taken = true WHERE id = %s", (account_id,))
    response.headers["Cache-Control"] = "no-store"
    # the code exists only here now: it left the pool above
    return {"code": row[0], "expires_at": row[1].isoformat()}
