"""Device inspection (toomore/anoni-net-ws#480): a person asks for it on the device page, agrees to what is collected,
and confirms on the device itself. The node then copies that device's traffic to the analysis host until the end time;
the result is sealed to a key the person's browser made, so the database holds only ciphertext. Kept for
INSPECT_REPORT_DAYS after the end, then gone.

A group's leader can ask for one on a member's device (app/groups.py, toomore/anoni-net-ws#483). The member still
agrees and confirms on the device, with the group's consent, and each leader who had a key then gets a summary sealed
to it: the verdict and the kinds of finding, never the sites, the counts or the hours. Without a request an inspection
is the member's alone, and the leaders are not told of it.

A research inspection (toomore/anoni-net-ws#535, #559) is one the person turned on as such, with its own consent, while
`settings research_open` is on and `research_slots` has places. Once the device confirms, the analysis host marks it
and keeps the device's packets and Zeek's logs sealed to the maintainers' keys; the report is kept
RESEARCH_REPORT_DAYS. What was kept is deleted when the person turns it off before its end, and whenever the row goes
(migrations/040_research_inspections.sql), so it never outlives the report.

Where the person also ticked 「之後想再檢一次」, the maintainers keep a comparison summary of it for the device's next
research inspection: by site, connections and bytes, sealed to their keys (migrations/045_research_baselines.sql). That
next one takes no place of `research_slots`. The summary outlives the row, which a new inspection replaces, and goes after RESEARCH_BASELINE_DAYS, when the person deletes it or
a research report of the device, and with the device or the account."""

import datetime as dt
import re
import secrets
from typing import Annotated

from fastapi import APIRouter, Depends
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from app import certs, crypto, jobs, policy
from app.auth import Account, Conn, error, require_app_header, setting
from app.config import load
from app.nodes import SUMMARY_KEYS, NodeError, get_analysis, get_node

router = APIRouter(prefix="/api")

# The public half of the key a browser made for the report or the summaries (web/src/inspection-key.ts): age's
# post-quantum hybrid recipient (ML-KEM-768 with X25519), `age1pq1` and 1952 bech32 characters for 1216 bytes, or a
# key made before those, 32 bytes of X25519 in base64. Only these characters, so it passes as one word to the analysis
# host (app/nodes.py).
PUBLIC_KEY = re.compile(r"^(?:[A-Za-z0-9+/]{43}=|age1pq1[02-9ac-hj-np-z]{1952})$")
PUBLIC_KEY_MAX = 1959
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
RUNNING = ("confirming", "active", "ending")
REFRESH_MINUTES = 30
SETTLE_SECONDS = 5  # for packets already on their way when the node stopped copying
DRAIN_MINUTES = 20  # the longest a report waits for the analysis


class NewInspection(BaseModel):
    consent_version: Annotated[str, Field(max_length=20)]
    public_key: Annotated[str, Field(max_length=PUBLIC_KEY_MAX)]
    # agreeing to a leader's request: the leaders get the summary
    group: bool = False
    # a research inspection, with the research consent
    research: bool = False
    # and a comparison summary kept for the next one (「之後想再檢一次」)
    research_again: bool = False
    # and read by the maintainers alone, sent to no AI model (「不要經 Claude 判讀」)
    research_no_claude: bool = False


def code_hash(code: str) -> bytes:
    return crypto.keyed_hash(load().hmac_key, code)


CODE_LENGTH = 16


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


def is_code(code: object) -> bool:
    """Whether this could be a code from new_code. What a node says a device confirmed is checked with it before it
    is looked up or sent back to the node."""
    return isinstance(code, str) and len(code) == CODE_LENGTH and all(c in ALPHABET for c in code)


def link(conn, device_id: str, code: str) -> dict:
    region = conn.execute("SELECT region_id FROM devices WHERE id = %s", (device_id,)).fetchone()[0]
    return {"code": code, "url": f"https://{certs.confirm_host(conn, region)}/c/{code}", "minutes": policy.INSPECT_CONFIRM_MINUTES}


def owned(conn, device_id: str, account_id: int, lock: str = ""):
    row = conn.execute(f"SELECT status FROM devices WHERE id = %s AND account_id = %s {lock}", (device_id, account_id)).fetchone()
    if row is None:
        raise error(404, "not_found")
    return row[0]


def summary(row) -> dict:
    status, started_at, ends_at, stopped_at, report, report_until, research, research_early = row
    # when copying stopped: before ends_at for one ended early, so the report's days end there and not at the planned end
    return {"status": status, "started_at": started_at.isoformat() if started_at else None,
            "ends_at": ends_at.isoformat() if ends_at else None, "stopped_at": stopped_at.isoformat() if stopped_at else None,
            "report": report, "report_until": report_until.isoformat() if report_until else None,
            "research": research, "research_early": research_early}


def research_open(conn) -> bool:
    return setting(conn, "research_open") == "true"


def research_allowed(conn, device_id: str, account_id: int, retest: bool) -> None:
    """Whether a research inspection may start now, in the transaction that inserts it. The settings row stays locked
    to its end, so two at once cannot both take the last place. A retest, the one a comparison summary was kept for,
    needs no place."""
    row = conn.execute("SELECT value FROM settings WHERE key = 'research_slots' FOR UPDATE").fetchone()
    if not research_open(conn):
        raise error(409, "research_closed")
    waiting, running = conn.execute(
        "SELECT count(*) FILTER (WHERE status = 'confirming' AND NOT research_retest), count(*) FROM device_inspections "
        "WHERE research AND status IN ('confirming', 'active', 'ending')"
    ).fetchone()
    # places are taken when a device confirms; one still waiting for its device holds one
    if not retest and int(row[0]) - waiting <= 0:
        raise error(409, "research_full")
    if running >= policy.RESEARCH_AT_ONCE:
        raise error(409, "research_busy")
    # an account made on the spot, or a device never used, is not one to keep packets of: someone else's phone, set up
    # in a hurry, is the case this guards against
    new, connected = conn.execute(
        "SELECT a.created_on > current_date - %s, d.connected FROM devices d JOIN accounts a ON a.id = d.account_id "
        "WHERE d.id = %s AND a.id = %s",
        (policy.RESEARCH_ACCOUNT_DAYS, device_id, account_id),
    ).fetchone()
    if new:
        raise error(409, "research_too_new")
    if not connected:
        raise error(409, "research_not_connected")


@router.post("/devices/{device_id}/inspection", dependencies=[Depends(require_app_header)])
def start(device_id: str, body: NewInspection, account_id: Account, conn: Conn) -> dict:
    analysis = get_analysis()
    if analysis is None:
        raise error(503, "inspection_unavailable")
    # a leader's request is never a research one: the leaders would be asking for the device's packets
    if body.group and body.research:
        raise error(400, "research_group")
    if body.research_again and not body.research:
        raise error(400, "research_again")
    if body.research_no_claude and not body.research:
        raise error(400, "research_no_claude")
    consent = (policy.GROUP_INSPECT_CONSENT_VERSION if body.group else
               policy.RESEARCH_CONSENT_VERSION if body.research else policy.INSPECT_CONSENT_VERSION)
    if body.consent_version != consent:
        raise error(400, "consent_outdated")
    if not PUBLIC_KEY.fullmatch(body.public_key):
        raise error(400, "invalid_key")
    if body.research:
        # closed, as it is by default: no call to the analysis host for it. Checked again in the transaction.
        if not research_open(conn):
            raise error(409, "research_closed")
        # before the person goes to the device: an analysis host without the keys, or too old an age, keeps nothing
        try:
            ready = analysis.status().get("research") is True
        except NodeError:
            ready = False
        if not ready:
            raise error(503, "research_unavailable")
    code = new_code()
    with conn.transaction():
        if owned(conn, device_id, account_id, "FOR UPDATE") != "active":
            raise error(409, "device_not_active")
        current = conn.execute("SELECT status, report_until FROM device_inspections WHERE device_id = %s",
                               (device_id,)).fetchone()
        if current and current[0] in RUNNING:
            raise error(409, "inspection_running")
        asked = conn.execute("SELECT status FROM group_inspections WHERE device_id = %s FOR UPDATE",
                             (device_id,)).fetchone()
        if body.group and (asked is None or asked[0] != "requested"):
            raise error(409, "not_requested")
        # the device has a comparison summary: this is the inspection it was kept for
        retest = body.research and baseline_until(conn, device_id) is not None
        if body.research:
            research_allowed(conn, device_id, account_id, retest)
        # a new inspection replaces the last one's report, and the page says so before this is called. Where the last
        # was a leader's request, they are told the member deleted it, as with the delete button.
        if current and asked and asked[0] == "started":
            gone(conn, device_id, current[1])
        conn.execute("DELETE FROM device_inspections WHERE device_id = %s", (device_id,))
        conn.execute(
            "INSERT INTO device_inspections (device_id, status, code_hmac, public_key, consent_version, research, "
            "research_again, research_retest, research_no_claude) VALUES (%s, 'confirming', %s, %s, %s, %s, %s, %s, %s)",
            (device_id, code_hash(code), body.public_key, body.consent_version, body.research, body.research_again,
             retest, body.research_no_claude),
        )
        if body.group:
            conn.execute("UPDATE group_inspections SET status = 'started', until = NULL WHERE device_id = %s", (device_id,))
            # the leaders the member agreed to: those with a key now. One who comes later is not told this one's result.
            conn.execute(
                "INSERT INTO leader_summaries (device_id, account_id, public_key) "
                "SELECT %s, k.account_id, k.public_key FROM leader_keys k JOIN accounts l ON l.id = k.account_id "
                "JOIN accounts m ON m.group_code = l.group_code JOIN devices d ON d.account_id = m.id "
                "WHERE d.id = %s AND l.group_role = 'leader'",
                (device_id, device_id),
            )
    return link(conn, device_id, code)


def gone(conn, device_id: str, report_until) -> None:
    """The member deleted the report of a leader's request, or replaced it: the summaries go with it, and the leaders
    see that it was deleted until the day it would have gone."""
    conn.execute("UPDATE group_inspections SET status = 'deleted', until = %s WHERE device_id = %s AND status = 'started'",
                 (report_until or dt.date.today(), device_id))


def declined(conn, device_id: str) -> None:
    conn.execute(
        "UPDATE group_inspections SET status = 'declined', until = current_date + %s WHERE device_id = %s",
        (policy.GROUP_INSPECT_REQUEST_DAYS, device_id),
    )


@router.post("/devices/{device_id}/inspection/code", dependencies=[Depends(require_app_header)])
def renew(device_id: str, account_id: Account, conn: Conn) -> dict:
    """A new confirmation link before the last one runs out (WCAG 2.2.1): the old code stops working and the time to
    open the link starts again. Nothing else changes, the browser keeps the key it made."""
    code = new_code()
    with conn.transaction():
        owned(conn, device_id, account_id, "FOR UPDATE")
        renewed = conn.execute(
            "UPDATE device_inspections SET code_hmac = %s, code_at = now() WHERE device_id = %s AND status = 'confirming' "
            "AND code_at > now() - make_interval(mins => %s)",
            (code_hash(code), device_id, policy.INSPECT_CONFIRM_MINUTES),
        ).rowcount
    if not renewed:
        raise error(409, "inspection_expired")
    return link(conn, device_id, code)


@router.get("/devices/{device_id}/inspection")
def read(device_id: str, account_id: Account, conn: Conn) -> dict:
    owned(conn, device_id, account_id)
    row = conn.execute(
        "SELECT status, started_at, ends_at, stopped_at, report, report_until, research, research_early, "
        "ceil(extract(epoch FROM code_at + make_interval(mins => %s) - now()))::int, research_report, research_again, "
        "research_no_claude FROM device_inspections WHERE device_id = %s",
        (policy.INSPECT_CONFIRM_MINUTES, device_id),
    ).fetchone()
    asked = conn.execute("SELECT status FROM group_inspections WHERE device_id = %s AND status IN ('requested', 'started')",
                         (device_id,)).fetchone()
    earlier = baseline_until(conn, device_id)
    base = {"consent_version": policy.INSPECT_CONSENT_VERSION, "days": policy.INSPECT_DAYS, "report_days": policy.INSPECT_REPORT_DAYS,
            "group_consent_version": policy.GROUP_INSPECT_CONSENT_VERSION,
            # a leader's request waits for an answer, or this inspection is the one they asked for
            "requested": bool(asked and asked[0] == "requested"), "group": bool(asked and asked[0] == "started"),
            # offered on the page only while it is open; places and the rest are checked when it is asked for
            "research_open": research_open(conn), "research_consent_version": policy.RESEARCH_CONSENT_VERSION,
            "research_report_days": policy.RESEARCH_REPORT_DAYS, "research_account_days": policy.RESEARCH_ACCOUNT_DAYS,
            "research_baseline_days": policy.RESEARCH_BASELINE_DAYS,
            # a comparison summary kept for this device, until when: the next research inspection is compared with it
            "research_earlier_until": earlier.isoformat() if earlier else None}
    # a link past its time confirms nothing, even before the worker deletes it
    if row is None or (row[0] == "confirming" and row[8] <= 0):
        return {**base, "status": "none"}
    # how long the link is still good for, so the page can say so before it runs out
    left = {"confirm_seconds": row[8]} if row[0] == "confirming" else {}
    # sealed to the same key as the report, once the maintainers have put it here
    return {**base, **summary(row[:8]), **left, "research_report": row[9], "research_again": row[10],
            "research_no_claude": row[11]}


def baseline_until(conn, device_id: str):
    """Until when the device's comparison summary is kept, or None: past that day it is gone, even before the worker
    deletes it."""
    row = conn.execute("SELECT kept_until FROM research_baselines WHERE device_id = %s AND kept_until >= current_date",
                       (device_id,)).fetchone()
    return row[0] if row else None


@router.delete("/devices/{device_id}/inspection", dependencies=[Depends(require_app_header)])
def stop(device_id: str, account_id: Account, conn: Conn) -> dict[str, bool]:
    """Turning it off: an active one ends at the next tick. Asked of a finished one, it deletes the report."""
    with conn.transaction():
        owned(conn, device_id, account_id, "FOR UPDATE")
        row = conn.execute("SELECT status, report_until, research FROM device_inspections WHERE device_id = %s",
                           (device_id,)).fetchone()
        if row is None:
            raise error(404, "not_found")
        if row[0] == "active":
            # a research one turned off before its end: what was kept is deleted now, as the page said it would be.
            # One past its end that the worker has not reached yet ran its full time, and keeps it.
            conn.execute(
                "INSERT INTO research_deletions (research_id) SELECT research_id FROM device_inspections "
                "WHERE device_id = %s AND research_id IS NOT NULL AND ends_at > now() ON CONFLICT DO NOTHING",
                (device_id,),
            )
            conn.execute(
                "UPDATE device_inspections SET status = 'ending', research_id = CASE WHEN ends_at > now() THEN NULL "
                "ELSE research_id END, research_early = research AND ends_at > now() WHERE device_id = %s",
                (device_id,),
            )
        elif row[0] != "ending":
            conn.execute("DELETE FROM device_inspections WHERE device_id = %s", (device_id,))
            # a research report deleted: the comparison summary goes with it, as the page and the privacy policy say
            if row[0] == "ended" and row[2]:
                conn.execute("DELETE FROM research_baselines WHERE device_id = %s", (device_id,))
            # a leader's request: cancelled before the device confirmed it is a no; a report deleted is one deleted
            if row[0] == "confirming":
                if conn.execute("SELECT 1 FROM group_inspections WHERE device_id = %s AND status = 'started'",
                                (device_id,)).fetchone():
                    declined(conn, device_id)
            else:
                gone(conn, device_id, row[1])
    return {"ok": True}


@router.delete("/devices/{device_id}/inspection/earlier", dependencies=[Depends(require_app_header)])
def forget_earlier(device_id: str, account_id: Account, conn: Conn) -> dict[str, bool]:
    """The person deletes the comparison summary kept for the device: the next research inspection is not compared."""
    with conn.transaction():
        owned(conn, device_id, account_id, "FOR UPDATE")
        if not conn.execute("DELETE FROM research_baselines WHERE device_id = %s", (device_id,)).rowcount:
            raise error(404, "not_found")
    return {"ok": True}


@router.post("/devices/{device_id}/inspection/decline", dependencies=[Depends(require_app_header)])
def decline(device_id: str, account_id: Account, conn: Conn) -> dict[str, bool]:
    """The member says no to a leader's request. Using Vessel goes on as before; the leaders see a no, and nothing else."""
    with conn.transaction():
        owned(conn, device_id, account_id, "FOR UPDATE")
        if not conn.execute("SELECT 1 FROM group_inspections WHERE device_id = %s AND status = 'requested'",
                            (device_id,)).fetchone():
            raise error(404, "not_found")
        declined(conn, device_id)
    return {"ok": True}


def poll_confirms(conn, analysis) -> None:
    node = get_node()
    regions = conn.execute(
        "SELECT DISTINCT r.id, r.node_host FROM device_inspections i JOIN devices d ON d.id = i.device_id "
        "JOIN regions r ON r.id = d.region_id WHERE i.status = 'confirming'"
    ).fetchall()
    for region, host in regions:
        try:
            confirms = node.inspect_confirms(host)
        except NodeError:
            continue
        if not isinstance(confirms, list) or not all(
            isinstance(c, dict) and isinstance(c.get("code"), str) and isinstance(c.get("address"), str)
            for c in confirms
        ):
            jobs.unread(f"confirmations of {region}", TypeError())
            continue
        for item in confirms:
            code, address = item["code"], item["address"]
            if not is_code(code):
                # The node takes any 16 letters and digits from a device, so this is nothing wrong with the node. It
                # is not acknowledged either: the node drops it within the hour (node/awgctl, inspect_confirms).
                continue
            row = conn.execute(
                "SELECT i.device_id, d.tunnel_address, i.research, i.research_id, i.public_key, i.research_retest "
                "FROM device_inspections i "
                "JOIN devices d ON d.id = i.device_id WHERE i.code_hmac = %s AND i.status = 'confirming' AND d.region_id = %s",
                (code_hash(code), region),
            ).fetchone()
            try:
                # opened from another device, or an old code: it confirms nothing
                if row is not None and str(row[1]) == address:
                    until = dt.datetime.now(dt.UTC) + dt.timedelta(days=policy.INSPECT_DAYS)
                    # the address may have been someone else's: start from nothing. The keys go with it: the
                    # analysis host seals this inspection's report and summaries to them and to no other
                    analysis.start(region, address, row[4], leader_keys(conn, row[0]))
                    if row[2]:
                        mark(conn, analysis, row[0], row[3], region, address, until)
                    node.inspect_on(host, row[0], int(until.timestamp()), code)
                    jobs.beat(conn, "analysis")
                    jobs.beat(conn, f"stream:{region}")
                    # together, with the settings row locked as start() locks it: no place is given out twice
                    with conn.transaction():
                        # a retest takes no place
                        if row[2] and not row[5]:
                            conn.execute("UPDATE settings SET value = greatest(value::int - 1, 0)::text "
                                         "WHERE key = 'research_slots'")
                        conn.execute(
                            "UPDATE device_inspections SET status = 'active', started_at = now(), ends_at = %s, "
                            "code_hmac = NULL WHERE device_id = %s",
                            (until, row[0]),
                        )
                node.inspect_ack(host, code)
            except NodeError:
                continue


def mark(conn, analysis, device_id: str, old: str | None, region: str, address: str, until: dt.datetime) -> None:
    """Make the inspection a research one on the analysis host, after `clear` and before the node copies anything, so
    no capture comes in unmarked. Its id is saved at once: a later step that fails leaves a row that knows what to
    delete. A mark from a try that failed after it was made went with `clear`; its folder is deleted."""
    if old:
        conn.execute("INSERT INTO research_deletions (research_id) VALUES (%s) ON CONFLICT DO NOTHING", (old,))
        conn.execute("UPDATE device_inspections SET research_id = NULL WHERE device_id = %s", (device_id,))
    rid = analysis.research_start(region, address, until.date().isoformat())
    conn.execute("UPDATE device_inspections SET research_id = %s WHERE device_id = %s", (rid, device_id))


def finish(conn, analysis) -> None:
    """One step per tick. The node stops copying; a few seconds later, for what was on its way, the analysis host closes
    what it has received; once that has been analysed the report is sealed and the results cleared. Clearing any sooner
    would leave the last packets out of the report, and the next analysis would bring their results back."""
    node = get_node()
    for device_id, region, host, address, key, stopped, settled, flushed, overdue, research, rid, early in conn.execute(
        "SELECT d.id, r.id, r.node_host, d.tunnel_address, i.public_key, i.stopped_at IS NOT NULL, "
        "i.stopped_at < now() - make_interval(secs => %s), i.flushed_at IS NOT NULL, "
        "i.flushed_at < now() - make_interval(mins => %s), i.research, i.research_id, i.research_early "
        "FROM device_inspections i JOIN devices d ON d.id = i.device_id JOIN regions r ON r.id = d.region_id "
        "WHERE i.status = 'ending' OR (i.status = 'active' AND i.ends_at <= now())",
        (SETTLE_SECONDS, DRAIN_MINUTES),
    ).fetchall():
        address = str(address)
        try:
            if not stopped:
                node.inspect_off(host, device_id)
                conn.execute("UPDATE device_inspections SET status = 'ending', stopped_at = now() WHERE device_id = %s", (device_id,))
            elif not flushed:
                if settled:
                    analysis.flush()
                    conn.execute("UPDATE device_inspections SET flushed_at = now() WHERE device_id = %s", (device_id,))
            # a capture that cannot be analysed stays for a day: it does not hold the report back past the limit
            elif overdue or not analysis.status()["waiting"]:
                report = analysis.report(region, address, key)
                # the leaders' summaries before the results are cleared: there is nothing to make them from after
                summarize(conn, analysis, device_id, region, address)
                # what was kept stops here, and is deleted with the report or at its own time on the analysis host
                if rid:
                    analysis.research_stop(rid)
                analysis.clear(region, address)
                conn.execute(
                    "UPDATE device_inspections SET status = 'ended', report = %s, report_until = current_date + %s WHERE device_id = %s",
                    # one ended early has no research report to wait for: its report is kept as an ordinary one's
                    (Jsonb(report), policy.RESEARCH_REPORT_DAYS if research and not early else policy.INSPECT_REPORT_DAYS,
                     device_id),
                )
        except NodeError:
            # the node's own end time has stopped it either way; the next tick tries this step again
            continue
        except (KeyError, TypeError, ValueError) as e:
            # an answer that could not be read is tried again the same way; the other inspections go on
            jobs.unread(f"end of an inspection on {region}", e)
            continue


def leader_summaries(conn, device_id: str) -> list[tuple]:
    """The leaders a summary is made for, with the key each had when the member agreed. The analysis host takes
    SUMMARY_KEYS of them at the start, so the same ones are asked for afterwards."""
    return conn.execute("SELECT account_id, public_key FROM leader_summaries WHERE device_id = %s "
                        "ORDER BY account_id LIMIT %s", (device_id, SUMMARY_KEYS)).fetchall()


def leader_keys(conn, device_id: str) -> list[str]:
    return [key for _, key in leader_summaries(conn, device_id)]


def summarize(conn, analysis, device_id: str, region: str, address: str) -> None:
    """Each leader's summary, sealed to the key they had when the member agreed. None for an inspection without a
    leader's request."""
    for leader, key in leader_summaries(conn, device_id):
        conn.execute("UPDATE leader_summaries SET summary = %s WHERE device_id = %s AND account_id = %s",
                     (Jsonb(analysis.summary(region, address, key)), device_id, leader))


def refresh(conn, analysis) -> None:
    """The report so far, for the page while the inspection runs, and the leaders' summaries so far."""
    for device_id, region, address, key in conn.execute(
        "SELECT d.id, d.region_id, d.tunnel_address, i.public_key FROM device_inspections i JOIN devices d ON d.id = i.device_id "
        "WHERE i.status = 'active'"
    ).fetchall():
        try:
            conn.execute("UPDATE device_inspections SET report = %s WHERE device_id = %s",
                         (Jsonb(analysis.report(region, str(address), key)), device_id))
            summarize(conn, analysis, device_id, region, str(address))
        except NodeError:
            continue


def clear_leftovers(conn, analysis) -> None:
    """Devices deleted during an inspection: what the analysis host counted for them goes too."""
    for region, address in conn.execute("SELECT region_id, address FROM inspection_leftovers").fetchall():
        try:
            analysis.clear(region, str(address))
        except NodeError:
            continue
        conn.execute("DELETE FROM inspection_leftovers WHERE region_id = %s AND address = %s", (region, address))


def delete_research(conn, analysis) -> None:
    """What was kept for research inspections whose rows went, or that were turned off before their end."""
    for (rid,) in conn.execute("SELECT research_id FROM research_deletions").fetchall():
        try:
            analysis.research_delete(rid)
        except NodeError:
            continue
        conn.execute("DELETE FROM research_deletions WHERE research_id = %s", (rid,))


def tick(conn, usage: bool) -> None:
    # a comparison summary past its time, with or without an analysis host
    conn.execute("DELETE FROM research_baselines WHERE kept_until < current_date")
    analysis = get_analysis()
    if analysis is None:
        return
    # a leader's request the member agreed to but never confirmed on the device is waiting again
    conn.execute(
        "UPDATE group_inspections g SET status = 'requested', until = current_date + %s FROM device_inspections i "
        "WHERE g.device_id = i.device_id AND g.status = 'started' AND i.status = 'confirming' "
        "AND i.code_at < now() - make_interval(mins => %s)",
        (policy.GROUP_INSPECT_REQUEST_DAYS, policy.INSPECT_CONFIRM_MINUTES),
    )
    conn.execute("DELETE FROM device_inspections WHERE status = 'confirming' AND code_at < now() - make_interval(mins => %s)",
                 (policy.INSPECT_CONFIRM_MINUTES,))
    # before any confirmation: a new inspection may be about to use the same address
    clear_leftovers(conn, analysis)
    delete_research(conn, analysis)
    poll_confirms(conn, analysis)
    finish(conn, analysis)
    # a report past its time is deleted, whether or not the person downloaded it
    conn.execute("DELETE FROM device_inspections WHERE status = 'ended' AND report_until < current_date")
    # what the leaders see of a request goes when the report does, or on its own day
    conn.execute(
        "DELETE FROM group_inspections g WHERE (g.status = 'started' AND NOT EXISTS "
        "(SELECT 1 FROM device_inspections i WHERE i.device_id = g.device_id)) OR g.until < current_date"
    )
    if not usage:
        return
    regions = [r[0] for r in conn.execute(
        "SELECT DISTINCT d.region_id FROM device_inspections i JOIN devices d ON d.id = i.device_id WHERE i.status = 'active'"
    ).fetchall()]
    if not regions:
        return
    try:
        status = analysis.status()
    except NodeError:
        return
    try:
        if not isinstance(status, dict):
            raise TypeError("not an object")
        lists_at, connected = status.get("lists_at"), status.get("connected", [])
        if lists_at is not None and (isinstance(lists_at, bool) or not isinstance(lists_at, (int, float))
                                     or not 0 <= lists_at < 2**40):
            raise ValueError("lists_at")
        if not isinstance(connected, list):
            raise TypeError("connected")
    except (TypeError, ValueError) as e:
        # before the heartbeat: an answer that cannot be read is no sign that the analysis host is well
        jobs.unread("status of the analysis host", e)
        return
    jobs.beat(conn, "analysis")
    # when the oldest of the lists the captures are compared with was downloaded (inspect/analyze.py, lists_at): a
    # capture is deleted once analysed, so a list that stopped updating is not made up for later. A missing list
    # counts as never downloaded. An analysis host from before it said so leaves nothing to check.
    if "lists_at" in status:
        conn.execute(
            "INSERT INTO heartbeats (name, at) VALUES ('inspect-lists', to_timestamp(%s)) "
            "ON CONFLICT (name) DO UPDATE SET at = EXCLUDED.at",
            (lists_at or 0,),
        )
    # how full its disk is: deploy/health_warn.py warns before research data fills it
    if isinstance(status.get("disk_used"), (int, float)):
        # and how many captures of the last day it could not analyse; an older analysis host does not say
        lost = status.get("given_up")
        lost = lost if isinstance(lost, int) and not isinstance(lost, bool) and 0 <= lost < 2**31 else 0
        conn.execute(
            "INSERT INTO analysis_disk (used, given_up, at) VALUES (%s, %s, now()) "
            "ON CONFLICT (only_row) DO UPDATE SET used = EXCLUDED.used, given_up = EXCLUDED.given_up, at = EXCLUDED.at",
            (min(max(float(status["disk_used"]), 0.0), 1.0), lost),
        )
    # deploy/health_warn.py warns when a node with a device under inspection has stopped sending
    for region in regions:
        if region in connected:
            jobs.beat(conn, f"stream:{region}")
    due = conn.execute("SELECT NOT EXISTS (SELECT 1 FROM heartbeats WHERE name = 'inspect-refresh' AND at > now() - make_interval(mins => %s))",
                       (REFRESH_MINUTES,)).fetchone()[0]
    if due:
        refresh(conn, analysis)
        jobs.beat(conn, "inspect-refresh")
