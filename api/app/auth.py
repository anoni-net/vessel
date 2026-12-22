"""Redeeming invites, signing in and out, and the account itself.

Errors are short codes the frontend translates. A bad, expired or used invite all return the same code, so
the endpoint cannot be used to learn which codes exist.
"""

from datetime import date, timedelta
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel

from app import crypto, db, policy
from app.config import load
from app.db import get_conn
from app.ratelimit import Limiter

router = APIRouter(prefix="/api")

COOKIE = "__Host-vessel"
# The onion site (vessel.<onion>, #147) is plain http. Tor Browser counts .onion as secure, but other browsers that
# open onion addresses (Onion Browser on iOS among them) may not, and drop a Secure or __Host- cookie, which signs
# the person straight back out. Tor already encrypts the whole connection, so there the cookie goes without Secure,
# under a name without the prefix. It is still host-only, HttpOnly and SameSite=Strict.
ONION_COOKIE = "vessel"
# per client IP, in memory only
sign_in_limiter = Limiter(limit=10, window_seconds=60)

Conn = Annotated[psycopg.Connection, Depends(get_conn)]


def error(status: int, code: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": code})


def require_app_header(x_vessel_request: Annotated[str | None, Header()] = None) -> None:
    """Every state-changing request carries this header. Other anoni.net subdomains count as the same site,
    so SameSite cookies alone do not stop them; a custom header forces a CORS preflight they cannot pass."""
    if x_vessel_request != "1":
        raise error(403, "missing_header")


def client_key(request: Request) -> str:
    # nginx sets the header on every request it forwards (deploy/nginx). One without it came some other way: those
    # share one count, whatever address they came from
    return request.headers.get("cf-connecting-ip") or "-"


def on_onion(request: Request) -> bool:
    """nginx passes the Host the browser asked for; only the onion site's server block answers for .onion."""
    return (request.url.hostname or "").endswith(".onion")


def limit(request: Request) -> None:
    key = client_key(request)
    if on_onion(request):
        # every onion visitor is the same client here: a count for each thing asked for, so that a run of sign-ins
        # leaves redeeming an invite open, and the other way round (deploy/nginx/vessel-onion.conf does the same)
        key = f"{key} {request.url.path}"
    if not sign_in_limiter.allow(key):
        raise error(429, "too_many_attempts")


def session_token(request: Request) -> str | None:
    return request.cookies.get(ONION_COOKIE if on_onion(request) else COOKIE)


def set_session_cookie(request: Request, response: Response, token: str) -> None:
    onion = on_onion(request)
    response.set_cookie(
        ONION_COOKIE if onion else COOKIE, token, max_age=policy.SESSION_DAYS * 86400, path="/", secure=not onion,
        httponly=True, samesite="strict",
    )


def clear_session_cookie(request: Request, response: Response) -> None:
    onion = on_onion(request)
    response.delete_cookie(ONION_COOKIE if onion else COOKIE, path="/", secure=not onion, httponly=True, samesite="strict")


# The start of the day SESSION_DAYS from now: a session ends within its last day, and the row does not say what time the
# person was here. The other dates in the database are days too.
SESSION_END = "date_trunc('day', now() + make_interval(days => %s), 'UTC')"


def start_session(conn: psycopg.Connection, request: Request, response: Response, account_id: int) -> None:
    token = crypto.new_session_token()
    # signing in is a confirmation too, for VERIFY_MINUTES
    conn.execute(
        "INSERT INTO sessions (id_hmac, account_id, expires_at, verified_until) "
        f"VALUES (%s, %s, {SESSION_END}, now() + make_interval(mins => %s))",
        (crypto.keyed_hash(load().hmac_key, token), account_id, policy.SESSION_DAYS, policy.VERIFY_MINUTES),
    )
    set_session_cookie(request, response, token)


def mark_verified(conn: psycopg.Connection, request: Request) -> None:
    """The person at this browser just confirmed it is them (app/passkeys.py, /api/account/verify)."""
    conn.execute(
        "UPDATE sessions SET verified_until = now() + make_interval(mins => %s) WHERE id_hmac = %s",
        (policy.VERIFY_MINUTES, crypto.keyed_hash(load().hmac_key, session_token(request) or "")),
    )


def extend_session(conn: psycopg.Connection, request: Request, response: Response) -> None:
    """Move the session's end, and the cookie's, SESSION_DAYS past today."""
    token = session_token(request)
    if not token:
        return
    conn.execute(
        f"UPDATE sessions SET expires_at = {SESSION_END} WHERE id_hmac = %s",
        (policy.SESSION_DAYS, crypto.keyed_hash(load().hmac_key, token)),
    )
    set_session_cookie(request, response, token)


def current_account(request: Request, conn: Conn) -> int:
    token = session_token(request)
    if not token:
        raise error(401, "signed_out")
    row = conn.execute(
        "SELECT a.id FROM sessions s JOIN accounts a ON a.id = s.account_id "
        "WHERE s.id_hmac = %s AND s.expires_at > now() AND a.status = 'active'",
        (crypto.keyed_hash(load().hmac_key, token),),
    ).fetchone()
    if row is None:
        raise error(401, "signed_out")
    return row[0]


Account = Annotated[int, Depends(current_account)]


def require_recent(request: Request, account_id: Account, conn: Conn) -> int:
    """For what someone holding a signed-in browser for a minute must not do on their own: adding or removing a
    passkey, and deleting the account. A new passkey would let them replace the number and lock the person out.
    Signing in counts for VERIFY_MINUTES; after that the person confirms again with a passkey or the number."""
    row = conn.execute(
        "SELECT verified_until > now() FROM sessions WHERE id_hmac = %s",
        (crypto.keyed_hash(load().hmac_key, session_token(request) or ""),),
    ).fetchone()
    if row is None or not row[0]:
        raise error(403, "verify_required")
    return account_id


Recent = Annotated[int, Depends(require_recent)]


class RedeemBody(BaseModel):
    code: str


class LoginBody(BaseModel):
    account_number: str


def setting(conn: psycopg.Connection, key: str) -> str:
    row = conn.execute("SELECT value FROM settings WHERE key = %s", (key,)).fetchone()
    return row[0] if row else ""


def open_invite(conn: psycopg.Connection, code: str, lock: bool) -> tuple:
    """The invite this code can redeem right now, or the error that says why not. redeem asks twice: once before
    hashing the new number, so a code that cannot be redeemed costs no hash, and again with lock=True inside the
    transaction that uses the invite up."""
    invite = conn.execute(
        "SELECT id, from_account, created_by, group_code, group_role, group_label, pickup_state FROM invites "
        "WHERE code_hmac = %s AND redeemed_at IS NULL AND expires_at > now()" + (" FOR UPDATE" if lock else ""),
        (crypto.keyed_hash(load().hmac_key, code),),
    ).fetchone()
    # a pickup number (app/pickups.py) is an invite once a maintainer has approved it: until then it says so, and a
    # declined one is like a code that does not exist
    if invite is not None and invite[6] == "waiting":
        raise error(400, "pickup_waiting")
    if invite is not None and invite[6] == "declined":
        invite = None
    # a group's places are its own (toomore/anoni-net-ws#464): the pause and the cap are about everyone else
    if invite is None or invite[3] is None:
        if setting(conn, "redeem_paused") == "true":
            raise error(503, "redeem_paused")
        cap = int(setting(conn, "account_cap") or 0)
        if cap > 0 and conn.execute("SELECT count(*) FROM accounts WHERE group_code IS NULL").fetchone()[0] >= cap:
            raise error(409, "full")
    if invite is None:
        raise error(400, "invalid_invite")
    # checked here, and under the lock, because a duplicate alias would look like a taken number to redeem's loop
    if invite[3] and conn.execute(
        "SELECT 1 FROM accounts WHERE group_code = %s AND group_label = %s", (invite[3], invite[5])
    ).fetchone():
        raise error(400, "invalid_invite")
    return invite


@router.post("/redeem", dependencies=[Depends(require_app_header), Depends(limit)])
def redeem(body: RedeemBody, request: Request, response: Response) -> dict[str, str | None]:
    code = crypto.normalize_invite_code(body.code)
    if code is None:
        raise error(400, "invalid_invite")
    settings = load()
    # The new number is hashed with no connection held: the hash may wait its turn (app/crypto.py), and the pool is
    # small. A first look, without locks, turns away what cannot be redeemed before it costs a hash; the transaction
    # below looks again under the lock, and only that look decides.
    with db.connection() as conn:
        open_invite(conn, code, lock=False)
    while True:
        number = crypto.new_account_number()
        number_hash = crypto.hash_account_number(number, settings.account_pepper)
        with db.connection() as conn, conn.transaction():
            # one redemption at a time, so the account cap holds under concurrent requests
            conn.execute("SELECT pg_advisory_xact_lock(hashtext('vessel-redeem'))")
            invite = open_invite(conn, code, lock=True)
            group_code, group_role, group_label = invite[3:6]
            try:
                with conn.transaction():
                    account_id = conn.execute(
                        "INSERT INTO accounts (number_hash, group_code, group_role, group_label) "
                        "VALUES (%s, %s, %s, %s) RETURNING id",
                        (number_hash, group_code, group_role, group_label),
                    ).fetchone()[0]
            except psycopg.errors.UniqueViolation:
                # the number is taken: nothing was written, so let go of the lock and the connection for the next hash
                continue
            if invite[1]:
                # an account's invite: count it for the account that made it (app/invites.py)
                conn.execute("UPDATE accounts SET invites_used = invites_used + 1 WHERE id = %s", (invite[2],))
            # Used, and nothing more: not which account made it, not which account it made. Only the day, so the order
            # the codes were used in does not line up with the order the accounts were made (one at a time, the lock
            # above). Whoever handed out a code and kept a note of whom it went to cannot find that person's account
            # by it.
            conn.execute(
                "UPDATE invites SET redeemed_at = date_trunc('day', now()), created_by = NULL, "
                "group_code = NULL, group_role = NULL, group_label = NULL WHERE id = %s",
                (invite[0],),
            )
            start_session(conn, request, response, account_id)
        break
    return {"account_number": crypto.format_account_number(number), "group_role": group_role}


def keep_alive(conn: psycopg.Connection, account_id: int) -> None:
    """Signing in, or coming back while still signed in, keeps the account's devices for another DEVICE_DAYS. A group's
    devices last until the group ends instead."""
    conn.execute("UPDATE accounts SET last_login_on = current_date WHERE id = %s", (account_id,))
    conn.execute(
        "UPDATE devices SET expires_on = current_date + %s WHERE account_id = %s AND status <> 'revoking' "
        "AND account_id IN (SELECT id FROM accounts WHERE group_code IS NULL)",
        (policy.DEVICE_DAYS, account_id),
    )


@router.post("/login", dependencies=[Depends(require_app_header), Depends(limit)])
def login(body: LoginBody, request: Request, response: Response) -> dict[str, bool]:
    number = crypto.normalize_account_number(body.account_number)
    if number is None:
        raise error(400, "invalid_number")
    # hashed before a connection is taken: the hash may wait its turn (app/crypto.py), and the pool is small
    number_hash = crypto.hash_account_number(number, load().account_pepper)
    with db.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT id FROM accounts WHERE number_hash = %s AND status = 'active'", (number_hash,)
        ).fetchone()
        if row is None:
            raise error(401, "invalid_number")
        account_id = row[0]
        keep_alive(conn, account_id)
        conn.execute("DELETE FROM sessions WHERE expires_at <= now()")
        start_session(conn, request, response, account_id)
    return {"ok": True}


@router.post("/logout", dependencies=[Depends(require_app_header)])
def logout(request: Request, response: Response, conn: Conn) -> dict[str, bool]:
    token = session_token(request)
    if token:
        conn.execute("DELETE FROM sessions WHERE id_hmac = %s", (crypto.keyed_hash(load().hmac_key, token),))
    clear_session_cookie(request, response)
    return {"ok": True}


@router.get("/me")
def me(account_id: Account, request: Request, response: Response, conn: Conn) -> dict:
    # every page asks this when it loads, so opening the portal while signed in counts as signing in, once a day:
    # the devices and the session both last another 30 days
    with conn.transaction():
        stale = conn.execute(
            "SELECT 1 FROM accounts WHERE id = %s AND (last_login_on IS NULL OR last_login_on < current_date)",
            (account_id,),
        ).fetchone()
        if stale:
            keep_alive(conn, account_id)
            extend_session(conn, request, response)
    created_on, last_login_on = conn.execute(
        "SELECT created_on, last_login_on FROM accounts WHERE id = %s", (account_id,)
    ).fetchone()
    period = date.today().replace(day=1)
    usage = conn.execute(
        "SELECT rx_bytes + tx_bytes FROM account_usage WHERE account_id = %s AND period = %s", (account_id, period)
    ).fetchone()
    # when the worker last read the counters of the nodes this account's devices are on; the oldest one wins
    as_of = conn.execute(
        "SELECT min(h.at) FROM heartbeats h WHERE h.name IN "
        "(SELECT 'usage:' || region_id FROM devices WHERE account_id = %s)",
        (account_id,),
    ).fetchone()[0]
    limits = policy.limits_of(conn, account_id)
    group = conn.execute(
        "SELECT a.group_role, a.group_label, a.device_revoked_on, g.closing_on FROM accounts a "
        "JOIN groups g ON g.code = a.group_code WHERE a.id = %s",
        (account_id,),
    ).fetchone()
    from app import inbox  # it reads the invites, which need this module

    return {
        "created_on": created_on.isoformat(),
        "last_login_on": last_login_on.isoformat() if last_login_on else None,
        "device_limit": limits.devices,
        "monthly_quota_bytes": limits.monthly_quota_bytes,
        "used_bytes": usage[0] if usage else 0,
        "usage_as_of": as_of.isoformat() if as_of else None,
        "group": group and {
            "role": group[0], "label": group[1], "device_revoked_on": group[2].isoformat() if group[2] else None,
            "closing_on": group[3].isoformat() if group[3] else None,
        },
        "inbox": inbox.summary(conn, account_id),
    }


MONTHS_KEPT = 12


@router.get("/usage/months")
def usage_months(account_id: Account, conn: Conn) -> dict:
    """The account page's monthly record: every month since the account was made, the last twelve, newest first."""
    created_on = conn.execute("SELECT created_on FROM accounts WHERE id = %s", (account_id,)).fetchone()[0]
    rows = {
        r[0]: r[1:]
        for r in conn.execute(
            "SELECT period, rx_bytes + tx_bytes, blocked, blocked_ads FROM account_usage WHERE account_id = %s",
            (account_id,),
        )
    }
    # the strongest filter on the account's devices now: the page leaves out the counts a filter never made
    strongest = conn.execute(
        "SELECT max(CASE dns_filter WHEN 'ads' THEN 2 WHEN 'malware' THEN 1 ELSE 0 END) FROM devices "
        "WHERE account_id = %s",
        (account_id,),
    ).fetchone()[0]
    months, month, first = [], date.today().replace(day=1), created_on.replace(day=1)
    while month >= first and len(months) < MONTHS_KEPT:
        used, blocked, ads = rows.get(month, (0, 0, 0))
        months.append({"month": month.isoformat(), "used_bytes": used, "blocked": blocked, "blocked_ads": ads})
        month = (month - timedelta(days=1)).replace(day=1)
    return {"filter": ("none", "malware", "ads")[strongest or 0], "months": months}


def remove_account(conn: psycopg.Connection, account_id: int) -> None:
    """Delete an account and queue its peers' removal, inside the caller's transaction."""
    # waits for a device being created right now, so its add is either queued below or already on the node
    conn.execute("SELECT id FROM accounts WHERE id = %s FOR UPDATE", (account_id,))
    devices = "SELECT id FROM devices WHERE account_id = %s"
    # adds still waiting to reach a node are dropped, and configs nobody fetched go with them
    conn.execute(
        f"UPDATE jobs SET status = 'done', payload = NULL, result = NULL, done_at = now(), updated_at = now() "
        f"WHERE device_id IN ({devices}) AND status = 'queued' AND action <> 'remove'",
        (account_id,),
    )
    conn.execute(f"UPDATE jobs SET result = NULL WHERE device_id IN ({devices}) AND result IS NOT NULL",
                 (account_id,))
    # the nodes still hold these peers; the worker removes them after the rows are gone. A device already
    # revoking has its remove job.
    conn.execute(
        "INSERT INTO jobs (region_id, device_id, action) "
        "SELECT region_id, id, 'remove' FROM devices WHERE account_id = %s AND status <> 'revoking'",
        (account_id,),
    )
    conn.execute("DELETE FROM accounts WHERE id = %s", (account_id,))


@router.delete("/account", dependencies=[Depends(require_app_header)])
def delete_account(account_id: Recent, request: Request, response: Response, conn: Conn) -> dict[str, bool]:
    with conn.transaction():
        remove_account(conn, account_id)
    clear_session_cookie(request, response)
    return {"ok": True}
