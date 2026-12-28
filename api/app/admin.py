"""Maintainer commands, run on the portal host. There is no admin web UI.

  python -m app.admin invites create [--count N] [--days D]   print new invite codes, one per line
  python -m app.admin settings [KEY VALUE]                     show or change a setting
  python -m app.admin pickups [list]                           requests for an invite waiting for a decision
                                                               (toomore/anoni-net-ws#441): what each asked for
  python -m app.admin pickups approve ID [ID ...]              the number becomes an invite, good for 14 days
  python -m app.admin pickups decline ID [ID ...]              the number says declined for 14 days, then goes
  python -m app.admin stats                                    counts only, no per-account data
  python -m app.admin report [--days N]                        totals for reviewing the test (it reads the nodes
                                                               for the accounts connected in the last 24 hours),
                                                               and the daily stats of the last N days (default 14)
  python -m app.admin daily                                    JSON for deploy/daily_report.py: the last two UTC days
                                                               that ended, by region, the probes of the last 24
                                                               hours and the 24 before, notices, sites the nodes
                                                               cannot open, and pickup requests waiting (a count).
                                                               Totals only, like report; it reads the nodes too
  python -m app.admin probes [--days N] [--csv]                what reached each node's port from addresses that are
                                                               not a device's, per day (default 14 days), counts
                                                               only; --csv prints every hour, for a report
  python -m app.admin reach [--days N] [--csv]                 how each node's hourly check of common sites came out
                                                               (reach_daily), the sites a node could not always
                                                               open over the last N days (default 30); --csv prints
                                                               every site per day, for a report
  python -m app.admin probe-controls [list]                    hosts without Vessel that count the same next to a
                                                               region's node (toomore/anoni-net-ws#487)
  python -m app.admin probe-controls set REGION --host HOST [--jump USER@HOST]
                                                               add or change a region's; the worker reads it over
                                                               SSH, through the jump host when one is given
  python -m app.admin probe-controls remove REGION             stop reading it; its hours stay
  python -m app.admin regions [set ID --node-host HOST (--open|--closed) [--exit-ip IP]]
                                                               list regions, or add/change one; the exit IP
                                                               is the node's public address, for /api/exit
  python -m app.admin regions move ID --node-host HOST --exit-ip IP --until YYYY-MM-DD
                                                               the region moves to a new host; its devices ask
                                                               for a new config, and the old host's exit counts
                                                               for /api/exit until the given day
                                                               (a relay of the region forwards to the old host
                                                               until its forward is changed by hand on the relay)

  python -m app.admin relays [list]                            relay routes: an entry that forwards to a region's node
  python -m app.admin relays set ID --region REGION --endpoint HOST:PORT (--open|--closed)
                                                               add or change one; the endpoint goes into the
                                                               configs of devices made through it

  python -m app.admin groups [list]                            groups: codes, settings and totals, nothing about
                                                               their people (toomore/anoni-net-ws#464)
  python -m app.admin groups create CODE --accounts N --ends-on YYYY-MM-DD [--devices N] [--quota-gb N] [--inspections N]
                                                               --accounts is how many members it can invite;
                                                               --devices and --quota-gb are per account;
                                                               --inspections is how many device inspections its
                                                               leaders can ask for at once (default 0, none)
  python -m app.admin groups set CODE [--accounts N] [--devices N] [--quota-gb N] [--inspections N] [--ends-on YYYY-MM-DD]
                                                               a new end date moves its devices' date too
  python -m app.admin groups leader-invite CODE --label ALIAS [--days D]
                                                               print a code that makes a leader's account; the same
                                                               alias again replaces a code not used yet

  python -m app.admin groups remove-leader CODE --label ALIAS --confirm ALIAS
                                                               delete a leader's account and devices, for a leader
                                                               who left or is no longer trusted
  python -m app.admin groups close CODE [--until YYYY-MM-DD]   stop new invites, void unused ones, and on that day
                                                               (default in 30 days) delete its accounts and devices
  python -m app.admin groups close CODE --now --confirm CODE   the same today, with no time to move elsewhere
  python -m app.admin groups close CODE --cancel               it goes on; voided invites do not come back

  python -m app.admin notices [list]                           notices on the status page, newest first
  python -m app.admin notices add (REGION|all) KIND [--start ISO] [--minutes N]
                                                               KIND is restart, maintenance or outage; without
                                                               --minutes it stays open until `notices end`
  python -m app.admin notices end ID [--at ISO]
  python -m app.admin notices delete ID

  python -m app.admin messages [list]                          the inbox's announcements, newest first; a group
                                                               leaders' are listed without what they say
  python -m app.admin messages add [--region ID | --group CODE] [--days N] < message.toml
                                                               an announcement for every account, the accounts with
                                                               a device in a region, or a group's accounts, until N
                                                               days from today (default 30). The TOML on stdin has a
                                                               table per language, [zh-TW] always, with title and
                                                               body (`docker compose exec -T` passes stdin on)
  python -m app.admin messages delete ID

  python -m app.admin research [list]                          ended research inspections whose data is kept, by
                                                               research id, whether each has its research report,
                                                               and its comparison summary: one to keep, or one from
                                                               an earlier inspection to compare it with
  python -m app.admin research key RESEARCH_ID                 the key the person's browser made, to seal the
                                                               research report to on the maintainer's computer
                                                               (tools/research/research.py seal --to)
  python -m app.admin research deliver RESEARCH_ID < sealed.json
                                                               put the sealed research report on the person's
                                                               inspection page; again replaces it
  python -m app.admin research keep RESEARCH_ID < sealed.json  keep the comparison summary sealed to the maintainers'
                                                               keys (research.py baseline make), where the person
                                                               ticked 「之後想再檢一次」; kept 90 days
  python -m app.admin research earlier RESEARCH_ID > sealed.json
                                                               the summary kept from an earlier inspection of the
                                                               same device, for research.py baseline open

  python -m app.admin matrix-codes add < codes.txt             add Matrix registration codes to the pool, one per
                                                               line as `CODE EXPIRES_AT` (ISO 8601). It prints how
                                                               many were added and how many may be given out, never
                                                               the codes (`docker compose exec -T` passes stdin on)
  python -m app.admin matrix-codes [count]                     how many may still be given out: a number alone, for
                                                               the host's refill script

Settings: account_cap (0 means no cap), redeem_paused (true/false), user_invites (how many invites each account
may make, 0 turns it off; toomore/anoni-net-ws#458), monthly_quota_gb (personal accounts' monthly quota, read by the
portal and the worker within minutes; a group keeps the quota it was made with), pickup_open (true/false: whether
/pickup/ takes requests; numbers already given still work when it is false), research_open (true/false: whether the
device page offers research inspections; toomore/anoni-net-ws#559) and research_slots (how many more may start: one is
taken each time a device confirms one, and it stops at 0; one started while the device has a comparison summary takes
none), matrix_codes_open (true/false: whether the account page hands out Matrix registration codes from the pool;
app/matrix_codes.py).
"""

import argparse
import base64
import json
import re
import sys
import time
import tomllib
from datetime import UTC, date, datetime, timedelta

import psycopg
from psycopg.types.json import Jsonb

from app import auth, crypto, inbox, jobs, matrix_codes, policy
from app.config import load
from app.nodes import ADDRESS, JUMP, NodeError, get_node
from app.status import REACH_STALE_HOURS


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.admin")
    sub = parser.add_subparsers(dest="cmd", required=True)
    inv = sub.add_parser("invites").add_subparsers(dest="action", required=True).add_parser("create")
    inv.add_argument("--count", type=int, default=1)
    inv.add_argument("--days", type=int, default=policy.INVITE_DAYS)
    st = sub.add_parser("settings")
    st.add_argument("key", nargs="?")
    st.add_argument("value", nargs="?")
    pk = sub.add_parser("pickups").add_subparsers(dest="action")
    pk.add_parser("list")
    for name in ("approve", "decline"):
        pk.add_parser(name).add_argument("ids", type=int, nargs="+")
    sub.add_parser("stats")
    rp = sub.add_parser("report")
    rp.add_argument("--days", type=int, default=14)
    sub.add_parser("daily")
    pb = sub.add_parser("probes")
    pb.add_argument("--days", type=int, default=14)
    pb.add_argument("--csv", action="store_true")
    rc = sub.add_parser("reach")
    rc.add_argument("--days", type=int, default=30)
    rc.add_argument("--csv", action="store_true")
    pc = sub.add_parser("probe-controls").add_subparsers(dest="action")
    pc.add_parser("list")
    pcs = pc.add_parser("set")
    pcs.add_argument("region")
    pcs.add_argument("--host", required=True)
    pcs.add_argument("--jump")
    pc.add_parser("remove").add_argument("region")
    rg = sub.add_parser("regions")
    rg_sub = rg.add_subparsers(dest="action")
    rs = rg_sub.add_parser("set")
    rs.add_argument("id")
    rs.add_argument("--node-host", required=True)
    state = rs.add_mutually_exclusive_group(required=True)
    state.add_argument("--open", dest="is_open", action="store_true")
    state.add_argument("--closed", dest="is_open", action="store_false")
    rs.add_argument("--exit-ip")
    # a region moving to a new host: devices made before now ask for a new config, the old host goes away after --until
    rm = rg_sub.add_parser("move")
    rm.add_argument("id")
    rm.add_argument("--node-host", required=True)
    rm.add_argument("--exit-ip", required=True)
    rm.add_argument("--until", required=True, type=date.fromisoformat)
    rl = sub.add_parser("relays").add_subparsers(dest="action")
    rl.add_parser("list")
    rls = rl.add_parser("set")
    rls.add_argument("id")
    rls.add_argument("--region", required=True)
    rls.add_argument("--endpoint", required=True)
    rstate = rls.add_mutually_exclusive_group(required=True)
    rstate.add_argument("--open", dest="is_open", action="store_true")
    rstate.add_argument("--closed", dest="is_open", action="store_false")
    gr = sub.add_parser("groups").add_subparsers(dest="action")
    gr.add_parser("list")
    gc = gr.add_parser("create")
    gc.add_argument("code")
    gc.add_argument("--accounts", type=int, required=True)
    gc.add_argument("--ends-on", type=date.fromisoformat, required=True)
    gc.add_argument("--devices", type=int, default=policy.DEVICE_LIMIT)
    gc.add_argument("--quota-gb", type=int, help="per account; personal accounts' quota if left out")
    gc.add_argument("--inspections", type=int, default=0, help="inspections the leaders can ask for at once; 0 is none")
    gs = gr.add_parser("set")
    gs.add_argument("code")
    gs.add_argument("--accounts", type=int)
    gs.add_argument("--ends-on", type=date.fromisoformat)
    gs.add_argument("--devices", type=int)
    gs.add_argument("--quota-gb", type=int)
    gs.add_argument("--inspections", type=int)
    gi = gr.add_parser("leader-invite")
    gi.add_argument("code")
    gi.add_argument("--label", required=True)
    gi.add_argument("--days", type=int, default=policy.INVITE_DAYS)
    gm = gr.add_parser("remove-leader")
    gm.add_argument("code")
    gm.add_argument("--label", required=True)
    gm.add_argument("--confirm")
    gl = gr.add_parser("close")
    gl.add_argument("code")
    when = gl.add_mutually_exclusive_group()
    when.add_argument("--until", type=date.fromisoformat)
    when.add_argument("--now", action="store_true")
    when.add_argument("--cancel", action="store_true")
    gl.add_argument("--confirm")
    nt = sub.add_parser("notices").add_subparsers(dest="action")
    nt.add_parser("list")
    na = nt.add_parser("add")
    na.add_argument("region")
    na.add_argument("kind", choices=["restart", "maintenance", "outage"])
    na.add_argument("--start")
    na.add_argument("--minutes", type=int)
    ne = nt.add_parser("end")
    ne.add_argument("id", type=int)
    ne.add_argument("--at")
    nt.add_parser("delete").add_argument("id", type=int)
    ms = sub.add_parser("messages").add_subparsers(dest="action")
    ms.add_parser("list")
    ma = ms.add_parser("add")
    to = ma.add_mutually_exclusive_group()
    to.add_argument("--region")
    to.add_argument("--group")
    ma.add_argument("--days", type=int, default=30)
    ms.add_parser("delete").add_argument("id", type=int)
    rr = sub.add_parser("research").add_subparsers(dest="action")
    rr.add_parser("list")
    rr.add_parser("key").add_argument("research_id")
    rr.add_parser("deliver").add_argument("research_id")
    rr.add_parser("keep").add_argument("research_id")
    rr.add_parser("earlier").add_argument("research_id")
    mc = sub.add_parser("matrix-codes").add_subparsers(dest="action")
    mc.add_parser("add")
    mc.add_parser("count")
    args = parser.parse_args(argv)

    settings = load()
    with psycopg.connect(settings.database_url) as conn:
        if args.cmd == "invites":
            for _ in range(args.count):
                code = crypto.new_invite_code()
                conn.execute(
                    "INSERT INTO invites (code_hmac, expires_at) VALUES (%s, now() + make_interval(days => %s))",
                    (crypto.keyed_hash(settings.hmac_key, crypto.normalize_invite_code(code)), args.days),
                )
                print(code)
        elif args.cmd == "settings":
            if args.key and args.value is not None:
                if args.key not in ("account_cap", "redeem_paused", "user_invites", "monthly_quota_gb", "pickup_open",
                                    "research_open", "research_slots", "matrix_codes_open"):
                    sys.exit(f"unknown setting {args.key}")
                if args.key in ("redeem_paused", "pickup_open", "research_open", "matrix_codes_open") and \
                        args.value not in ("true", "false"):
                    sys.exit(f"{args.key} is true or false")
                if args.key in ("account_cap", "user_invites", "monthly_quota_gb", "research_slots") and not args.value.isdigit():
                    sys.exit(f"{args.key} is a number")
                if args.key == "monthly_quota_gb" and int(args.value) <= 0:
                    sys.exit("monthly_quota_gb must be above zero")
                conn.execute("UPDATE settings SET value = %s WHERE key = %s", (args.value, args.key))
            for key, value in conn.execute("SELECT key, value FROM settings ORDER BY key"):
                print(f"{key} = {value}")
        elif args.cmd == "regions":
            if args.action == "set":
                # leaving out --exit-ip keeps the one already set
                conn.execute(
                    "INSERT INTO regions (id, node_host, is_open, exit_ip) VALUES (%s, %s, %s, %s) "
                    "ON CONFLICT (id) DO UPDATE SET node_host = EXCLUDED.node_host, is_open = EXCLUDED.is_open, "
                    "exit_ip = coalesce(EXCLUDED.exit_ip, regions.exit_ip)",
                    (args.id, args.node_host, args.is_open, args.exit_ip),
                )
            elif args.action == "move":
                with conn.transaction():
                    moved = conn.execute(
                        # the same host again changes the last day and keeps the old host
                        "UPDATE regions SET previous_node_host = CASE WHEN node_host = %s THEN previous_node_host "
                        "ELSE node_host END, previous_exit_ip = CASE WHEN node_host = %s THEN previous_exit_ip "
                        "ELSE exit_ip END, previous_until = %s, node_host = %s, exit_ip = %s WHERE id = %s "
                        "RETURNING id",
                        (args.node_host, args.node_host, args.until, args.node_host, args.exit_ip, args.id),
                    ).fetchone()
                    if moved is None:
                        raise SystemExit(f"no region {args.id}")
                    # what was still waiting for the old host goes to both; from here on the trigger sees to it
                    # (migration 051)
                    conn.execute(
                        "INSERT INTO jobs (region_id, device_id, action, previous) "
                        "SELECT j.region_id, j.device_id, j.action, true FROM jobs j WHERE j.region_id = %s "
                        "AND j.status = 'queued' AND NOT j.previous AND j.action IN ('remove', 'throttle', 'unthrottle') "
                        "AND %s::date >= current_date AND NOT EXISTS (SELECT 1 FROM jobs p WHERE p.device_id = j.device_id "
                        "AND p.action = j.action AND p.previous AND p.status = 'queued')",
                        (args.id, args.until),
                    )
                    # a device made through a relay keeps the relay's address: once the relay forwards to the new
                    # host, its config works as it is
                    n = conn.execute(
                        "UPDATE devices SET moved = true WHERE region_id = %s AND NOT moved AND relay_id IS NULL",
                        (args.id,),
                    ).rowcount
                print(f"{args.id}: {n} devices asked for a new config, the old host until {args.until}")
                # a relay forwards to the node's public address, set on the relay itself, outside this repo
                for (rid,) in conn.execute("SELECT id FROM relays WHERE region_id = %s ORDER BY id", (args.id,)):
                    print(f"relay {rid} forwards to {args.id}: point its forward at {args.exit_ip} by hand")
            for rid, host, is_open, exit_ip, prev, until in conn.execute(
                "SELECT id, node_host, is_open, exit_ip, previous_exit_ip, previous_until FROM regions ORDER BY id"
            ):
                line = f"{rid}  {host}  {'open' if is_open else 'closed'}  exit {exit_ip or '-'}"
                print(line + (f"  previous {prev} until {until}" if prev and until else ""))
        elif args.cmd == "pickups":
            pickups(conn, args)
        elif args.cmd == "stats":
            queries = {
                "accounts": "SELECT count(*) FROM accounts",
                "invites unused": "SELECT count(*) FROM invites WHERE redeemed_at IS NULL AND expires_at > now()",
                "invites redeemed": "SELECT count(*) FROM invites WHERE redeemed_at IS NOT NULL",
                "invites expired": "SELECT count(*) FROM invites WHERE redeemed_at IS NULL AND expires_at <= now()",
                "devices": "SELECT count(*) FROM devices",
            }
            for label, sql in queries.items():
                print(f"{label}: {conn.execute(sql).fetchone()[0]}")
        elif args.cmd == "report":
            report(conn, args.days)
        elif args.cmd == "daily":
            print(json.dumps(daily(conn), ensure_ascii=False))
        elif args.cmd == "probes":
            probes(conn, args.days, args.csv)
        elif args.cmd == "reach":
            reach(conn, args.days, args.csv)
        elif args.cmd == "probe-controls":
            probe_controls(conn, args)
        elif args.cmd == "notices":
            notices(conn, args)
        elif args.cmd == "messages":
            messages(conn, args)
        elif args.cmd == "relays":
            relays(conn, args)
        elif args.cmd == "groups":
            groups(conn, args, settings.hmac_key)
        elif args.cmd == "research":
            research(conn, args)
        elif args.cmd == "matrix-codes":
            if args.action == "add":
                add_matrix_codes(conn)
            else:
                print(matrix_codes.usable(conn))


# what the Matrix spec allows in a registration token: 1 to 64 of [A-Za-z0-9._~-]
MATRIX_CODE = re.compile(r"^[A-Za-z0-9._~-]{1,64}$")


def add_matrix_codes(conn: psycopg.Connection) -> None:
    """Codes from stdin, `CODE EXPIRES_AT` a line, into the pool (app/matrix_codes.py). Nothing is added unless every
    line reads; the codes themselves are never printed, so they stay out of the host's terminal and logs."""
    rows = []
    for n, line in enumerate(sys.stdin, 1):
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 2 or not MATRIX_CODE.fullmatch(parts[0]):
            sys.exit(f"line {n}: expected CODE EXPIRES_AT")
        try:
            expires_at = datetime.fromisoformat(parts[1])
        except ValueError:
            sys.exit(f"line {n}: EXPIRES_AT is not an ISO 8601 time")
        if expires_at.tzinfo is None:
            sys.exit(f"line {n}: EXPIRES_AT needs a time zone, such as Z or +00:00")
        rows.append((parts[0], expires_at))
    with conn.transaction():
        added = sum(
            conn.execute(
                "INSERT INTO matrix_codes (code, expires_at) VALUES (%s, %s) ON CONFLICT (code) DO NOTHING", row
            ).rowcount
            for row in rows
        )
    print(f"added {added}, {matrix_codes.usable(conn)} may be given out")


ENDPOINT = re.compile(r"^(\[[0-9A-Fa-f:]+\]|[A-Za-z0-9.-]+):([0-9]{1,5})$")


def relays(conn: psycopg.Connection, args: argparse.Namespace) -> None:
    if args.action == "set":
        m = ENDPOINT.fullmatch(args.endpoint)
        if not m or not 0 < int(m.group(2)) < 65536:
            sys.exit(f"{args.endpoint} is not host:port")
        if not conn.execute("SELECT 1 FROM regions WHERE id = %s", (args.region,)).fetchone():
            sys.exit(f"no region {args.region}")
        conn.execute(
            "INSERT INTO relays (id, region_id, endpoint, is_open) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (id) DO UPDATE SET region_id = EXCLUDED.region_id, endpoint = EXCLUDED.endpoint, "
            "is_open = EXCLUDED.is_open",
            (args.id, args.region, args.endpoint, args.is_open),
        )
    for rid, region, endpoint, is_open in conn.execute(
        "SELECT id, region_id, endpoint, is_open FROM relays ORDER BY id"
    ):
        devices = one(conn, "SELECT count(*) FROM devices WHERE relay_id = %s AND status <> 'revoking'", (rid,))
        print(f"{rid}  -> {region}  {endpoint}  {'open' if is_open else 'closed'}  {devices} devices")


GROUP_CODE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
GROUP_ENDING_DAYS = 30


def remove_leader(conn: psycopg.Connection, args: argparse.Namespace) -> None:
    """Leaders cannot remove each other from the group's page, so one under someone's control cannot lock the other out.
    Replacing a leader is the maintainer's: it deletes the account, so the alias is typed twice."""
    if args.confirm != args.label:
        sys.exit(f"this deletes the account and its devices; repeat the alias with --confirm {args.label}")
    with conn.transaction():
        row = conn.execute(
            "SELECT id FROM accounts WHERE group_code = %s AND group_label = %s AND group_role = 'leader'",
            (args.code, args.label),
        ).fetchone()
        if row is None:
            sys.exit(f"{args.code} has no leader called {args.label}")
        auth.remove_account(conn, row[0])
    left = one(conn, "SELECT count(*) FROM accounts WHERE group_code = %s AND group_role = 'leader'", (args.code,))
    print(f"{args.code}: removed {args.label}, {left} leaders left; the worker takes its devices off the nodes")
    if left == 0:
        print(f"nobody can manage {args.code} now: `groups leader-invite {args.code} --label ALIAS` for a new leader")


def close_group(conn: psycopg.Connection, args: argparse.Namespace, closing_on: date | None, ends_on: date) -> None:
    move_devices = (
        "UPDATE devices SET expires_on = %s WHERE status <> 'revoking' "
        "AND account_id IN (SELECT id FROM accounts WHERE group_code = %s)"
    )
    if args.cancel:
        if closing_on is None:
            sys.exit(f"{args.code} is not closing")
        with conn.transaction():
            conn.execute("UPDATE groups SET closing_on = NULL WHERE code = %s", (args.code,))
            conn.execute(move_devices, (ends_on, args.code))
        print(f"{args.code}: goes on until {ends_on.isoformat()}; invites voided when it was closed do not come back")
        return
    if args.now:
        # everyone in the group loses their connection within seconds: the code typed twice is the second look
        if args.confirm != args.code:
            sys.exit(f"--now deletes its accounts at once; repeat the group with --confirm {args.code}")
        day = date.today()
    else:
        day = args.until or date.today() + timedelta(days=policy.GROUP_CLOSE_DAYS)
        if day <= date.today():
            sys.exit("--until is a later day; --now closes it today")
    with conn.transaction():
        conn.execute("UPDATE groups SET closing_on = %s WHERE code = %s", (day, args.code))
        conn.execute("DELETE FROM invites WHERE group_code = %s", (args.code,))
        conn.execute(move_devices, (day, args.code))
    print(f"{args.code}: closes on {day.isoformat()}, unused invites voided; the worker deletes its accounts that day")
    print(f"when it is gone, delete {args.code}.age from the file of who each code is")


def groups(conn: psycopg.Connection, args: argparse.Namespace, hmac_key: str) -> None:
    """Totals only, for the maintainer: the aliases, device names and states belong to the group's own page."""
    for name in ("accounts", "devices", "quota_gb"):
        value = getattr(args, name, None)
        if value is not None and value <= 0:
            sys.exit(f"--{name.replace('_', '-')} must be above zero")
    if getattr(args, "inspections", None) is not None and args.inspections < 0:
        sys.exit("--inspections is 0 or more")
    state = None
    if args.action in ("set", "leader-invite", "close", "remove-leader"):
        state = conn.execute("SELECT closing_on, ends_on FROM groups WHERE code = %s", (args.code,)).fetchone()
        if state is None:
            sys.exit(f"no group {args.code}")
    if args.action == "close":
        close_group(conn, args, *state)
        return
    if args.action == "remove-leader":
        remove_leader(conn, args)
        return
    if state and state[0] and (args.action == "leader-invite" or args.ends_on):
        sys.exit(f"{args.code} closes on {state[0].isoformat()}: `groups close {args.code} --cancel` first")
    if args.action == "create":
        if not GROUP_CODE.fullmatch(args.code):
            sys.exit(f"{args.code}: a code is lowercase letters, digits and dashes, up to 32")
        if conn.execute("SELECT 1 FROM groups WHERE code = %s", (args.code,)).fetchone():
            sys.exit(f"group {args.code} already exists")
        conn.execute(
            "INSERT INTO groups (code, account_limit, device_limit, monthly_quota_bytes, ends_on, inspection_limit) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (args.code, args.accounts, args.devices,
             args.quota_gb * 10**9 if args.quota_gb else policy.personal_quota(conn), args.ends_on, args.inspections),
        )
    elif args.action == "set":
        with conn.transaction():
            conn.execute(
                "UPDATE groups SET account_limit = coalesce(%s, account_limit), device_limit = coalesce(%s, device_limit), "
                "monthly_quota_bytes = coalesce(%s, monthly_quota_bytes), ends_on = coalesce(%s, ends_on), "
                "inspection_limit = coalesce(%s, inspection_limit) WHERE code = %s",
                (args.accounts, args.devices, args.quota_gb * 10**9 if args.quota_gb else None, args.ends_on,
                 args.inspections, args.code),
            )
            if args.ends_on:
                conn.execute(
                    "UPDATE devices SET expires_on = %s WHERE status <> 'revoking' "
                    "AND account_id IN (SELECT id FROM accounts WHERE group_code = %s)",
                    (args.ends_on, args.code),
                )
    elif args.action == "leader-invite":
        label = args.label.strip()
        if not 1 <= len(label) <= 40:
            sys.exit("--label is 1 to 40 characters")
        if args.days <= 0:
            sys.exit("--days must be above zero")
        if conn.execute("SELECT 1 FROM accounts WHERE group_code = %s AND group_label = %s", (args.code, label)).fetchone():
            sys.exit(f"{args.code} already has an account called {label}")
        code = crypto.new_invite_code()
        with conn.transaction():
            # the code itself cannot be shown again, so issuing it again replaces the one not used yet
            conn.execute("DELETE FROM invites WHERE group_code = %s AND group_label = %s", (args.code, label))
            conn.execute(
                "INSERT INTO invites (code_hmac, expires_at, group_code, group_role, group_label) "
                "VALUES (%s, now() + make_interval(days => %s), %s, 'leader', %s)",
                (crypto.keyed_hash(hmac_key, crypto.normalize_invite_code(code)), args.days, args.code, label),
            )
        print(code)
        return
    for code, account_limit, device_limit, quota, ends_on, closing_on, inspections, members, leaders, devices, used in conn.execute(
        "SELECT g.code, g.account_limit, g.device_limit, g.monthly_quota_bytes, g.ends_on, g.closing_on, g.inspection_limit, "
        "(SELECT count(*) FROM accounts a WHERE a.group_code = g.code AND a.group_role = 'member'), "
        "(SELECT count(*) FROM accounts a WHERE a.group_code = g.code AND a.group_role = 'leader'), "
        "(SELECT count(*) FROM devices d JOIN accounts a ON a.id = d.account_id "
        " WHERE a.group_code = g.code AND d.status <> 'revoking'), "
        "(SELECT coalesce(sum(u.rx_bytes + u.tx_bytes), 0) FROM account_usage u JOIN accounts a ON a.id = u.account_id "
        f" WHERE a.group_code = g.code AND u.period = {MONTH}) "
        "FROM groups g ORDER BY g.ends_on, g.code"
    ):
        left = (ends_on - date.today()).days
        note = (f"  CLOSING {closing_on.isoformat()}" if closing_on
                else "  ENDED" if left < 0 else f"  ends in {left} days" if left <= GROUP_ENDING_DAYS else "")
        print(f"{code}  members {members}/{account_limit}  leaders {leaders}  devices {devices} ({device_limit} each)  "
              f"quota {size(quota)}  this month {size(used)}  inspections {inspections}  until {ends_on.isoformat()}{note}")


def notices(conn: psycopg.Connection, args: argparse.Namespace) -> None:
    if args.action == "add":
        region = None if args.region == "all" else args.region
        start = args.start or "now"
        row = conn.execute(
            "INSERT INTO notices (region_id, kind, starts_at, ends_at) VALUES (%s, %s, %s::timestamptz, "
            "CASE WHEN %s::int IS NULL THEN NULL ELSE %s::timestamptz + make_interval(mins => %s::int) END) RETURNING id",
            (region, args.kind, start, args.minutes, start, args.minutes),
        ).fetchone()
        print(f"added notice {row[0]}")
    elif args.action == "end":
        if conn.execute(
            "UPDATE notices SET ends_at = %s::timestamptz WHERE id = %s", (args.at or "now", args.id)
        ).rowcount == 0:
            sys.exit(f"no notice {args.id}")
    elif args.action == "delete":
        conn.execute("DELETE FROM notices WHERE id = %s", (args.id,))
    for nid, region, kind, start, end in conn.execute(
        "SELECT id, region_id, kind, starts_at, ends_at FROM notices ORDER BY starts_at DESC LIMIT 20"
    ):
        until = end.isoformat(timespec="minutes") if end else "ongoing"
        print(f"{nid}  {region or 'all'}  {kind}  {start.isoformat(timespec='minutes')}  {until}")


def message_texts(text: str) -> dict:
    """The announcement's words from TOML: a table per language, each with a title and a body."""
    try:
        parsed = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        sys.exit(f"not TOML: {e}")
    if "zh-TW" not in parsed:
        sys.exit("[zh-TW] is needed; the other languages fall back to it")
    texts = {}
    for locale, table in parsed.items():
        if locale not in inbox.LOCALES:
            sys.exit(f"unknown language [{locale}], one of {', '.join(inbox.LOCALES)}")
        if not isinstance(table, dict) or set(table) != {"title", "body"}:
            sys.exit(f"[{locale}] has a title and a body, nothing else")
        title, body = (str(table["title"]).strip(), str(table["body"]).strip())
        if not title or not body:
            sys.exit(f"[{locale}] has an empty title or body")
        if len(title) > inbox.TITLE_MAX or len(body) > inbox.BODY_MAX:
            sys.exit(f"[{locale}] is too long: title up to {inbox.TITLE_MAX}, body up to {inbox.BODY_MAX} characters")
        texts[locale] = {"title": title, "body": body}
    return texts


def messages(conn: psycopg.Connection, args: argparse.Namespace) -> None:
    if args.action == "add":
        if not 1 <= args.days <= 365:
            sys.exit("--days is 1 to 365")
        if args.region and not conn.execute("SELECT 1 FROM regions WHERE id = %s", (args.region,)).fetchone():
            sys.exit(f"no region {args.region}")
        if args.group and not conn.execute("SELECT 1 FROM groups WHERE code = %s", (args.group,)).fetchone():
            sys.exit(f"no group {args.group}")
        texts = message_texts(sys.stdin.read())
        row = conn.execute(
            "INSERT INTO messages (region_id, group_code, texts, expires_on) VALUES (%s, %s, %s, current_date + %s) "
            "RETURNING id",
            (args.region, args.group, Jsonb(texts), args.days),
        ).fetchone()
        print(f"added message {row[0]}")
    elif args.action == "delete" and conn.execute("DELETE FROM messages WHERE id = %s", (args.id,)).rowcount == 0:
        sys.exit(f"no message {args.id}")
    # what a group's leaders wrote to their group is theirs: listed, never shown here, like the rest of a group
    for mid, region, group, leader, title, created, until in conn.execute(
        "SELECT id, region_id, group_code, from_leader, texts -> 'zh-TW' ->> 'title', created_at, expires_on "
        "FROM messages ORDER BY id DESC LIMIT 20"
    ):
        to = f"region {region}" if region else f"group {group}" if group else "all"
        print(f"{mid}  {to}  {created.date()} to {until}  {'(by its leaders)' if leader else title}")


RESEARCH_ID = re.compile(r"^[0-9a-f]{16}$")
AGE_MAGIC = b"age-encryption.org/v1\n"
RESEARCH_REPORT_MAX = 2_000_000  # bytes of the sealed report as it comes in: a long report is a few hundred KB
RESEARCH_BASELINE_MAX = 1_000_000  # and of a sealed comparison summary: a site and two numbers a line


def research_row(conn: psycopg.Connection, rid: str) -> tuple[str, bool]:
    """(public key, has a research report) of the ended research inspection that kept `rid`, while its report is kept."""
    if not RESEARCH_ID.fullmatch(rid):
        sys.exit("a research id is 16 hex digits, as in the analysis host's research/<id>/")
    row = conn.execute(
        "SELECT public_key, research_report IS NOT NULL FROM device_inspections WHERE research_id = %s AND research "
        "AND NOT research_early AND status = 'ended' AND report_until >= current_date",
        (rid,),
    ).fetchone()
    if row is None:
        sys.exit(f"no ended research inspection {rid} whose report is still kept")
    return row


def sealed_research(text: str, public_key: str) -> dict:
    """What `research.py seal` printed, checked to be sealed to this kind of key and to be no more than that: the
    portal stores it as it is, and the person's browser opens it."""
    try:
        sealed = json.loads(text)
    except ValueError:
        sys.exit("not JSON: pipe in what research.py seal printed")
    def b64(value, size=None) -> bytes:
        try:
            raw = base64.b64decode(value, validate=True) if isinstance(value, str) else b""
        except ValueError:
            raw = b""
        if not raw or (size is not None and len(raw) != size):
            sys.exit("not a sealed research report")
        return raw
    if public_key.startswith("age1pq1"):
        if not isinstance(sealed, dict) or set(sealed) != {"v", "age"} or sealed["v"] != 2 \
                or not b64(sealed["age"]).startswith(AGE_MAGIC):
            sys.exit("not sealed to this inspection's post-quantum key: seal it with research.py seal --to <its key>")
    elif not isinstance(sealed, dict) or set(sealed) != {"epk", "iv", "ct"} or not (b64(sealed["epk"], 32) and b64(sealed["iv"], 12) and b64(sealed["ct"])):
        sys.exit("not sealed to this inspection's X25519 key: seal it with research.py seal --to <its key>")
    return sealed


def sealed_baseline(text: str) -> dict:
    """What `research.py baseline make` printed: an age file sealed to the maintainers' post-quantum keys, and no more
    than that. The portal never opens it, and only `research earlier` hands it back."""
    try:
        sealed = json.loads(text)
    except ValueError:
        sys.exit("not JSON: pipe in what research.py baseline make printed")
    try:
        raw = base64.b64decode(sealed["age"], validate=True) if isinstance(sealed, dict) and isinstance(sealed.get("age"), str) else b""
    except ValueError:
        raw = b""
    if set(sealed if isinstance(sealed, dict) else ()) != {"v", "age"} or sealed["v"] != 2 or not raw.startswith(AGE_MAGIC):
        sys.exit("not a sealed comparison summary: make it with research.py baseline make")
    return sealed


def research(conn: psycopg.Connection, args: argparse.Namespace) -> None:
    """Research reports (toomore/anoni-net-ws#559): which ended research inspections are waiting for one, the key to seal
    one to, and putting a sealed one on the person's inspection page. Nothing here reads a report: it comes sealed."""
    if args.action == "key":
        print(research_row(conn, args.research_id)[0])
        return
    if args.action == "deliver":
        public_key, had = research_row(conn, args.research_id)
        text = sys.stdin.read(RESEARCH_REPORT_MAX + 1)
        if len(text.encode()) > RESEARCH_REPORT_MAX:
            sys.exit(f"over {RESEARCH_REPORT_MAX} bytes: not a research report")
        conn.execute("UPDATE device_inspections SET research_report = %s WHERE research_id = %s",
                     (Jsonb(sealed_research(text, public_key)), args.research_id))
        print(f"{'replaced' if had else 'delivered'} the research report of {args.research_id}")
        return
    if args.action == "keep":
        # only for one where the person ticked 「之後想再檢一次」, and only while its report is kept
        research_row(conn, args.research_id)
        device_id, again = conn.execute("SELECT device_id, research_again FROM device_inspections WHERE research_id = %s",
                                        (args.research_id,)).fetchone()
        if not again:
            sys.exit(f"{args.research_id}: the person did not ask for another inspection; keep no comparison summary")
        text = sys.stdin.read(RESEARCH_BASELINE_MAX + 1)
        if len(text.encode()) > RESEARCH_BASELINE_MAX:
            sys.exit(f"over {RESEARCH_BASELINE_MAX} bytes: not a comparison summary")
        until = conn.execute(
            "INSERT INTO research_baselines (device_id, research_id, sealed, kept_until) VALUES (%s, %s, %s, current_date + %s) "
            "ON CONFLICT (device_id) DO UPDATE SET research_id = EXCLUDED.research_id, sealed = EXCLUDED.sealed, "
            "kept_until = EXCLUDED.kept_until RETURNING kept_until",
            (device_id, args.research_id, Jsonb(sealed_baseline(text)), policy.RESEARCH_BASELINE_DAYS),
        ).fetchone()[0]
        print(f"kept the comparison summary of {args.research_id} until {until}")
        return
    if args.action == "earlier":
        # the summary kept from an earlier inspection of the same device, for research.py baseline open
        if not RESEARCH_ID.fullmatch(args.research_id):
            sys.exit("a research id is 16 hex digits, as in the analysis host's research/<id>/")
        row = conn.execute(
            "SELECT b.sealed FROM research_baselines b JOIN device_inspections i ON i.device_id = b.device_id "
            "WHERE i.research_id = %s AND b.research_id <> %s AND b.kept_until >= current_date",
            (args.research_id, args.research_id),
        ).fetchone()
        if row is None:
            sys.exit(f"no comparison summary kept from an earlier inspection of the device of {args.research_id}")
        print(json.dumps(row[0]))
        return
    # what is waiting, newest first: the research id, when the inspection ended, until when it and its data are kept
    # and of the comparison summaries: one to keep from this inspection, or one from an earlier one to compare it with
    # and whether the person asked for the maintainers alone to read it: then nothing of it goes to Claude
    for rid, ended, until, done, again, kept, earlier, no_claude in conn.execute(
        "SELECT i.research_id, coalesce(i.stopped_at, i.ends_at)::date, i.report_until, i.research_report IS NOT NULL, "
        "i.research_again, b.research_id = i.research_id, b.research_id <> i.research_id, i.research_no_claude "
        "FROM device_inspections i LEFT JOIN research_baselines b ON b.device_id = i.device_id AND b.kept_until >= current_date "
        "WHERE i.research AND NOT i.research_early AND i.status = 'ended' AND i.research_id IS NOT NULL "
        "AND i.report_until >= current_date ORDER BY i.report_until"
    ):
        notes = ["delivered" if done else "waiting for its report"]
        if no_claude:
            notes.append("maintainers only, no Claude")
        if again:
            notes.append("summary kept" if kept else "summary to keep")
        if earlier:
            notes.append("compare with the earlier summary")
        print(f"{rid}  ended {ended}  kept until {until}  {', '.join(notes)}")


def size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1000
    return f"{n:.1f} TB"


def one(conn: psycopg.Connection, sql: str, params: tuple = ()) -> int:
    return conn.execute(sql, params).fetchone()[0]


def counts(conn: psycopg.Connection, sql: str) -> str:
    return ", ".join(f"{k} {v}" for k, v in conn.execute(sql).fetchall()) or "-"


MONTH = "date_trunc('month', current_date)"


def pickups(conn: psycopg.Connection, args: argparse.Namespace) -> None:
    """The requests on /pickup/ waiting for a decision, oldest first, and deciding them (app/pickups.py). Deciding deletes
    what the person wrote: once decided there is nothing left to read."""
    if args.action in ("approve", "decline"):
        state = "approved" if args.action == "approve" else "declined"
        with conn.transaction():
            done = [r[0] for r in conn.execute(
                "UPDATE invites SET pickup_state = %s, expires_at = now() + make_interval(days => %s) "
                "WHERE id = ANY(%s) AND pickup_state = 'waiting' AND expires_at > now() RETURNING id",
                (state, policy.PICKUP_KEEP_DAYS, args.ids),
            ).fetchall()]
            conn.execute("DELETE FROM pickup_requests WHERE invite_id = ANY(%s)", (done,))
        missed = sorted(set(args.ids) - set(done))
        print(f"{state}: {' '.join(map(str, sorted(done))) or '-'}"
              + (f"; not waiting (decided already, run out, or no such request): {' '.join(map(str, missed))}" if missed else ""))
        return
    rows = conn.execute(
        "SELECT i.id, i.created_at::date, r.purpose, r.network, r.note FROM invites i "
        "JOIN pickup_requests r ON r.invite_id = i.id WHERE i.pickup_state = 'waiting' AND i.expires_at > now() "
        "ORDER BY i.id"
    ).fetchall()
    for rid, day, purpose, network, note in rows:
        print(f"{rid}  {day.isoformat()}  {purpose:11}  {network:11}  {note}")
    print(f"{len(rows)} waiting; requests {'open' if auth.setting(conn, 'pickup_open') == 'true' else 'closed'}")


def connected_lately(conn: psycopg.Connection, seconds: int = 86400) -> tuple[int, list[str]]:
    """How many accounts have a device whose last handshake, as its node tells it now, is within `seconds`; and the
    regions whose node could not be read. Read from the nodes when asked, as the worker does for the daily stats:
    no handshake time is kept for a device."""
    owner = dict(conn.execute("SELECT id, account_id FROM devices").fetchall())
    node, since, accounts, unread = get_node(), time.time() - seconds, set(), []
    for region, host in conn.execute("SELECT id, node_host FROM regions ORDER BY id").fetchall():
        try:
            peers = node.usage(host)["peers"]
        except NodeError:
            unread.append(region)
            continue
        accounts |= {owner[p["name"]] for p in peers if p["name"] in owner and p.get("latest_handshake", 0) >= since}
    return len(accounts), unread


def report(conn: psycopg.Connection, days: int) -> None:
    """Totals only, for the weekly review of the test: nothing here names or singles out an account or device."""
    accounts = one(conn, "SELECT count(*) FROM accounts")
    new = one(conn, "SELECT count(*) FROM accounts WHERE created_on > current_date - 7")
    print(f"accounts: {accounts} (new in the last 7 days: {new})")
    print("last used the portal: " + counts(
        conn,
        "SELECT CASE WHEN last_login_on > current_date - 7 THEN 'within 7 days' "
        "WHEN last_login_on > current_date - 30 THEN 'within 30 days' ELSE 'longer ago' END AS k, count(*) "
        "FROM accounts GROUP BY k ORDER BY k DESC",
    ))
    state = ("SELECT CASE WHEN redeemed_at IS NOT NULL THEN 'redeemed' WHEN expires_at <= now() THEN 'expired' "
             "ELSE 'unused' END AS k, count(*) FROM invites WHERE {} GROUP BY k ORDER BY k")
    print("invites from maintainers: " + counts(conn, state.format("NOT from_account AND pickup_state IS NULL")))
    print("invites from accounts: " + counts(conn, state.format("from_account")))
    # pickup numbers (app/pickups.py): the worker deletes those that run out, so only the ones still there
    print("pickup numbers: " + counts(
        conn,
        "SELECT CASE WHEN redeemed_at IS NOT NULL THEN 'redeemed' ELSE pickup_state END AS k, count(*) FROM invites "
        "WHERE pickup_state IS NOT NULL GROUP BY k ORDER BY k",
    ))
    made = one(conn, "SELECT count(*) FROM invites WHERE from_account")
    if made:
        redeemed = one(conn, "SELECT count(*) FROM invites WHERE from_account AND redeemed_at IS NOT NULL")
        print(f"  redeemed {redeemed} of {made} ({redeemed * 100 // made}%)")
    print(f"devices: {one(conn, 'SELECT count(*) FROM devices')}")
    for label, column in (("by region", "region_id"), ("by filter", "dns_filter"), ("by status", "status")):
        print(f"  {label}: " + counts(conn, f"SELECT {column}, count(*) FROM devices GROUP BY 1 ORDER BY 1"))
    idle = one(
        conn,
        "SELECT count(*) FROM devices d WHERE d.created_on < current_date AND d.status <> 'revoking' "
        "AND NOT EXISTS (SELECT 1 FROM device_usage u WHERE u.device_id = d.id "
        f"AND u.period = {MONTH} AND u.rx_bytes + u.tx_bytes > 0)",
    )
    print(f"devices older than a day with no traffic this month: {idle}")
    live = "status <> 'revoking'"
    ever = one(conn, f"SELECT count(*) FROM devices WHERE {live} AND connected")
    total = one(conn, f"SELECT count(*) FROM devices WHERE {live}")
    week = "created_on > current_date - 7"
    ever_new = one(conn, f"SELECT count(*) FROM devices WHERE {live} AND {week} AND connected")
    total_new = one(conn, f"SELECT count(*) FROM devices WHERE {live} AND {week}")
    print(f"devices that have connected at least once: {ever} of {total} (created in the last 7 days: {ever_new} of {total_new})")
    with_device = one(conn, f"SELECT count(DISTINCT account_id) FROM devices WHERE {live}")
    connected = one(conn, f"SELECT count(DISTINCT account_id) FROM devices WHERE {live} AND connected")
    print(f"accounts: with a device {with_device}, with a device that connected {connected}, of {accounts}")
    used = one(conn, f"SELECT count(*) FROM account_usage WHERE period = {MONTH} AND rx_bytes + tx_bytes > 0")
    recent, unread = connected_lately(conn)
    print(f"active accounts: with traffic this month {used}, connected in the last 24 hours {recent}"
          + (f" (nodes not read: {', '.join(unread)})" if unread else ""))
    rows = conn.execute(
        "SELECT d.region_id, sum(u.rx_bytes + u.tx_bytes) FROM device_usage u JOIN devices d ON d.id = u.device_id "
        f"WHERE u.period = {MONTH} GROUP BY 1 ORDER BY 1"
    ).fetchall()
    by_region = ", ".join(f"{region} {size(b)}" for region, b in rows) or "-"
    print(f"traffic this month: {by_region} (total {size(sum(b for _, b in rows))})")
    full = one(
        conn,
        "SELECT count(*) FROM account_usage u JOIN accounts a ON a.id = u.account_id "
        "LEFT JOIN groups g ON g.code = a.group_code "
        f"WHERE u.period = {MONTH} AND u.rx_bytes + u.tx_bytes >= coalesce(g.monthly_quota_bytes, %s)",
        (policy.personal_quota(conn),),
    )
    print(f"accounts at the monthly quota: {full}")
    # whether the filters do anything: the devices in use by their filter, and the lookups blocked each month
    # (account_usage, kept a year), malware and scam lists / ad list
    print("devices with traffic this month by filter: " + counts(
        conn,
        "SELECT d.dns_filter, count(*) FROM devices d JOIN device_usage u ON u.device_id = d.id "
        f"WHERE u.period = {MONTH} AND u.rx_bytes + u.tx_bytes > 0 GROUP BY 1 ORDER BY 1",
    ))
    months = conn.execute(
        "SELECT period, sum(blocked), sum(blocked_ads) FROM account_usage GROUP BY 1 ORDER BY 1"
    ).fetchall()
    print("blocked lookups by month (malware and scams / ads): "
          + (", ".join(f"{p:%Y-%m} {b} / {a}" for p, b, a in months) or "-"))
    # BitTorrent on each open node since its container started (node/start.sh, node_totals): packets that look like it,
    # and the bytes of the connections they were in; whole-node totals and lower bounds, since encryption hides some
    bt = {}
    for region, name, value in conn.execute(
        "SELECT t.region_id, t.name, t.value FROM node_totals t JOIN regions r ON r.id = t.region_id "
        "WHERE r.is_open AND t.name LIKE 'bt-%%' ORDER BY 1"
    ):
        bt.setdefault(region, {})[name] = value
    if bt:
        print("BitTorrent since each node started: " + "; ".join(
            f"{region} dht {c.get('bt-dht', 0)}, handshake {c.get('bt-handshake', 0)}, tracker {c.get('bt-tracker', 0)}"
            + (f", up {size(c['bt-up-bytes'])}, down {size(c['bt-down-bytes'])}"
               if "bt-up-bytes" in c and "bt-down-bytes" in c else "")
            for region, c in bt.items()))
    print(f"daily, UTC, last {days} days (active: devices with a handshake that day; failing: the most devices at once"
          " whose handshakes reached the node without a connection being made; blocked: lookups the malware and scam"
          " lists blocked; ads: lookups the ad list blocked):")
    print(f"  {'day':10}  {'region':6}  {'active':>6}  {'traffic':>9}  {'expired':>7}  {'failing':>7}  {'blocked':>7}"
          f"  {'ads':>7}")
    for day, region, active, rx, tx, expired, stuck, blocked, ads in conn.execute(
        "SELECT day, region_id, active_devices, rx_bytes, tx_bytes, expired_devices, failing_devices, blocked, "
        "blocked_ads FROM daily_stats WHERE day > current_date - %s ORDER BY day, region_id",
        (days,),
    ):
        print(f"  {day.isoformat():10}  {region:6}  {active:6}  {size(rx + tx):>9}  {expired:7}  {stuck:7}  {blocked:7}"
              f"  {ads:7}")


# the counts of probe_hours in the daily summary (handshake_sources: addresses that sent a packet as long as a handshake)
DAILY_PROBES = ("probe_packets", "handshake_sources", "handshake_china", "china", "dropped", "tcp_sources")


def daily(conn: psycopg.Connection) -> dict:
    """What deploy/daily_report.py sends each morning, as totals only: nothing names an account, a device or what a
    pickup request says. `day` is the last UTC day that ended and `before` the one before it, so a run just after
    midnight UTC reads whole days. Probes are the last 24 hours that ended, by the hour, and the 24 before, since the
    node's last hour of a day may not be read yet just after midnight. `reach` is each open node whose latest check is
    fresh, with the sites it found not ok (none when all were); a node missing from it has not checked lately.
    `reach_changed` is the sites whose state on a node changed in the last 24 hours."""
    today = conn.execute("SELECT current_date").fetchone()[0]
    day, before = today - timedelta(days=1), today - timedelta(days=2)
    open_regions = [r[0] for r in conn.execute("SELECT id FROM regions WHERE is_open ORDER BY id")]
    stats = {r: {} for r in open_regions}
    for d, region, active, traffic, expired, failing in conn.execute(
        "SELECT day, region_id, active_devices, rx_bytes + tx_bytes, expired_devices, failing_devices FROM daily_stats "
        "WHERE day IN (%s, %s) ORDER BY 1, 2",
        (day, before),
    ):
        if region in stats:
            stats[region]["day" if d == day else "before"] = {
                "active": active, "traffic": int(traffic), "expired": expired, "failing": failing}
    probe = {}
    sums = ", ".join(f"sum({c})" for c in DAILY_PROBES)
    for region, control, recent, hours, *values in conn.execute(
        # hours are named by their start: the last 24 that ended, and the 24 before them
        f"SELECT p.region_id, p.control, p.hour > now() - interval '25 hours', count(*), {sums} FROM probe_hours p "
        "JOIN regions r ON r.id = p.region_id WHERE r.is_open AND p.hour > now() - interval '49 hours' GROUP BY 1, 2, 3"
    ):
        counts = {"hours": hours, **{c: None if v is None else int(v) for c, v in zip(DAILY_PROBES, values, strict=True)}}
        probe.setdefault(region + ("-control" if control else ""), {})["day" if recent else "before"] = counts
    reach: dict[str, dict] = {}
    for region, site, state in conn.execute(
        "SELECT r.region_id, r.site, r.state FROM reach r JOIN regions g ON g.id = r.region_id WHERE g.is_open "
        "AND r.checked_at > now() - make_interval(hours => %s) ORDER BY 1, 2",
        (REACH_STALE_HOURS,),
    ):
        sites = reach.setdefault(region, {})
        if state != "ok":
            sites[site] = state
    changed: dict[str, list] = {}
    for region, site in conn.execute(
        "SELECT h.region_id, h.site FROM reach_history h JOIN regions g ON g.id = h.region_id WHERE g.is_open "
        "AND h.checked_at > now() - interval '24 hours' GROUP BY 1, 2 HAVING count(DISTINCT h.state) > 1 ORDER BY 1, 2"
    ):
        changed.setdefault(region, []).append(site)
    recent, unread = connected_lately(conn)
    return {
        "day": day.isoformat(),
        "before": before.isoformat(),
        "accounts": one(conn, "SELECT count(*) FROM accounts"),
        "accounts_new_7d": one(conn, "SELECT count(*) FROM accounts WHERE created_on > current_date - 7"),
        "active_month": one(conn, f"SELECT count(*) FROM account_usage WHERE period = {MONTH} AND rx_bytes + tx_bytes > 0"),
        "active_24h": recent,
        "nodes_unread": unread,
        "at_quota": one(
            conn,
            "SELECT count(*) FROM account_usage u JOIN accounts a ON a.id = u.account_id "
            "LEFT JOIN groups g ON g.code = a.group_code "
            f"WHERE u.period = {MONTH} AND u.rx_bytes + u.tx_bytes >= coalesce(g.monthly_quota_bytes, %s)",
            (policy.personal_quota(conn),),
        ),
        "regions": stats,
        "probes": probe,
        "notices": [
            {"id": nid, "region": region, "kind": kind, "starts_at": start.isoformat(),
             "ends_at": end.isoformat() if end else None}
            for nid, region, kind, start, end in conn.execute(
                "SELECT id, region_id, kind, starts_at, ends_at FROM notices ORDER BY id DESC LIMIT 20")
        ],
        "reach": reach,
        "reach_changed": changed,
        "pickups_waiting": one(
            conn,
            "SELECT count(*) FROM invites WHERE pickup_state = 'waiting' AND redeemed_at IS NULL AND expires_at > now()",
        ),
    }


def probes(conn: psycopg.Connection, days: int, csv: bool) -> None:
    """What reached each node's AWG port from addresses that are not a device's (probe_hours), counts only. Per day and
    region, or with csv every hour as the node wrote it. A day's sources add up each hour's, so an address seen in
    three hours counts three times. `-` is a count the node did not have yet. tcp and control are what else reached the
    node, to compare with: addresses that tried TCP on the port's number, and addresses that sent to a UDP port with no
    service, each with how many are registered in China. A region's control, a host without Vessel in the same place
    (probe_controls), is listed after its node as `<region>-control` (`+` after the region in the daily table)."""
    source = "region_id || CASE WHEN control THEN '{}' ELSE '' END"
    if csv:
        print("region,hour," + ",".join(jobs.PROBE_COLUMNS))
        for region, hour, *values in conn.execute(
            f"SELECT {source.format('-control')}, hour, {', '.join(jobs.PROBE_COLUMNS)} FROM probe_hours "
            "WHERE hour > now() - make_interval(days => %s) ORDER BY hour, 1",
            (days,),
        ):
            print(f"{region},{hour.astimezone(UTC):%Y-%m-%dT%H:00Z}," + ",".join("" if v is None else str(v) for v in values))
        return
    shown = ("probe_packets", "handshake_sources", "handshake_china", "sources", "china", "dropped",
             "tcp_sources", "tcp_china", "control_sources", "control_china")
    print(f"daily, UTC, last {days} days (hours: how many of the day's hours the node counted; handshake: addresses "
          "that sent a packet as long as a handshake; all but sources leave the devices out):")
    print(f"  {'day':10}  {'region':6}  {'hours':>5}  {'packets':>9}  {'handshake':>9}  {'(china)':>7}  {'sources':>7}  {'china':>6}  {'dropped':>7}"
          f"  {'tcp':>7}  {'(china)':>7}  {'control':>7}  {'(china)':>7}")
    for day, region, hours, *values in conn.execute(
        f"SELECT (hour AT TIME ZONE 'UTC')::date, {source.format('+')}, count(*), "
        + ", ".join(f"sum({c})" for c in shown)
        + " FROM probe_hours WHERE hour > now() - make_interval(days => %s) GROUP BY 1, 2 ORDER BY 1, 2",
        (days,),
    ):
        packets, shakes, shakes_china, sources, china, dropped, tcp, tcp_china, control, control_china = (
            "-" if v is None else int(v) for v in values)
        print(f"  {day.isoformat():10}  {region:6}  {hours:5}  {packets:>9}  {shakes:>9}  {shakes_china:>7}  {sources:>7}  {china:>6}  {dropped:>7}"
              f"  {tcp:>7}  {tcp_china:>7}  {control:>7}  {control_china:>7}")


def reach(conn: psycopg.Connection, days: int, csv: bool) -> None:
    """How each node's hourly check of common sites came out (reach_daily), per UTC day, region and site: how many
    checks were ok, a challenge or blocked. Without csv, the sites a node could not always open over the last N days,
    with each region's checks first: a node checks every hour, so fewer than 24 a day are checks it missed or the
    worker could not read. With csv, every site per day, for a report. Sites and results only."""
    if csv:
        print("day,region,site,ok,challenge,blocked")
        for day, region, site, ok, challenge, blocked in conn.execute(
            "SELECT day, region_id, site, ok, challenge, blocked FROM reach_daily "
            "WHERE day > current_date - %s ORDER BY 1, 2, 3",
            (days,),
        ):
            print(f"{day.isoformat()},{region},{site},{ok},{challenge},{blocked}")
        return
    print(f"checks per region, UTC, last {days} days (a node checks every site every hour; a day before today with "
          "fewer than 24 checks had hours the node missed or the worker could not read):")
    print(f"  {'region':6}  {'days':>4}  {'short':>5}")
    for region, n_days, short in conn.execute(
        "SELECT region_id, count(*), count(*) FILTER (WHERE day < current_date AND checks < 24) FROM "
        "(SELECT region_id, day, max(ok + challenge + blocked) AS checks FROM reach_daily "
        "WHERE day > current_date - %s GROUP BY 1, 2) d GROUP BY 1 ORDER BY 1",
        (days,),
    ):
        print(f"  {region:6}  {n_days:4}  {short:5}")
    print("sites a node could not always open (checks that were a challenge or blocked, of all its checks):")
    print(f"  {'region':6}  {'site':12}  {'days':>4}  {'checks':>6}  {'challenge':>9}  {'blocked':>7}")
    for region, site, n_days, checks, challenge, blocked in conn.execute(
        "SELECT region_id, site, count(*), sum(ok + challenge + blocked), sum(challenge), sum(blocked) "
        "FROM reach_daily WHERE day > current_date - %s GROUP BY 1, 2 "
        "HAVING sum(challenge + blocked) > 0 ORDER BY 1, sum(blocked) DESC, sum(challenge) DESC, 2",
        (days,),
    ):
        print(f"  {region:6}  {site:12}  {n_days:4}  {checks:6}  {challenge:9}  {blocked:7}")


def probe_controls(conn: psycopg.Connection, args: argparse.Namespace) -> None:
    """The hosts without Vessel that count what reaches them next to a region's node. Their addresses are in the
    database only."""
    if args.action == "set":
        if not ADDRESS.fullmatch(args.host) or (args.jump and not JUMP.fullmatch(args.jump)):
            sys.exit("the host is an address or a name, the jump host user@host")
        if not conn.execute("SELECT 1 FROM regions WHERE id = %s", (args.region,)).fetchone():
            sys.exit(f"no region {args.region}")
        conn.execute(
            "INSERT INTO probe_controls (region_id, host, jump) VALUES (%s, %s, %s) "
            "ON CONFLICT (region_id) DO UPDATE SET host = EXCLUDED.host, jump = EXCLUDED.jump",
            (args.region, args.host, args.jump),
        )
        # read it on the next round, not half an hour after the last try
        conn.execute("DELETE FROM heartbeats WHERE name = %s", (f"probe-control:{args.region}",))
        print(f"{args.region}: set")
        return
    if args.action == "remove":
        gone = conn.execute("DELETE FROM probe_controls WHERE region_id = %s", (args.region,)).rowcount
        print(f"{args.region}: {'removed, its hours stay' if gone else 'has none'}")
        return
    for region, host, jump, hours, last in conn.execute(
        "SELECT c.region_id, c.host, c.jump, count(p.hour), max(p.hour) FROM probe_controls c LEFT JOIN probe_hours p "
        "ON p.region_id = c.region_id AND p.control GROUP BY 1, 2, 3 ORDER BY 1"
    ):
        through = f" through {jump}" if jump else ""
        print(f"{region}\t{host}{through}\thours: {hours}\tlast: {last.astimezone(UTC):%Y-%m-%dT%H:00Z}" if last
              else f"{region}\t{host}{through}\tnot read yet")


if __name__ == "__main__":
    main()
