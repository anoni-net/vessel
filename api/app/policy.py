"""Service limits shown to users and enforced by the backend (#433)."""

from dataclasses import dataclass
from datetime import date

DEVICE_LIMIT = 3
# Devices an account may make within an hour, or twice as many as it may have when that is more (groups): each one made,
# and later removed, is work on a node with one CPU. Removing is never refused: a lost phone has to go at once, and there
# is nothing to remove beyond what was made (app/devices.py)
DEVICE_CREATES_PER_HOUR = 10
NODE_PEER_LIMIT = 248       # a node hands out 10.8.1.2 to .249 (node/awgctl, next_ip); a suspended peer keeps its address
# personal accounts' monthly quota while the setting monthly_quota_gb is missing or not a positive number (personal_quota)
MONTHLY_QUOTA_BYTES = 50 * 10**9
DEVICE_DAYS = 30            # a device expires this many days after the account's last sign-in
SESSION_DAYS = 30
INVITE_DAYS = 30
USER_INVITE_DAYS = 7        # an invite an account makes works this long (toomore/anoni-net-ws#458)
INVITE_AFTER_DAYS = 14      # and an account may make them this many days after it was made
# Pickup numbers (app/pickups.py, toomore/anoni-net-ws#441): how long a request waits for a decision, and how long an
# approved or declined number stays before the worker deletes it
PICKUP_WAIT_DAYS = 30
PICKUP_KEEP_DAYS = 14
# requests taken in a day, and waiting at once, before new ones are turned away: one maintainer reads them all
PICKUP_DAILY = 20
PICKUP_WAITING = 50
PICKUP_NOTE = 200
PICKUP_PURPOSES = ("travel", "school_work", "public_wifi", "privacy", "other")
PICKUP_NETWORKS = ("home", "mobile", "school_work", "public", "other")
# Matrix registration codes (app/matrix_codes.py): one given out has at least this many days left before the homeserver
# stops taking it
MATRIX_CODE_MIN_DAYS = 14
PASSKEY_LIMIT = 5           # passkeys per account: a phone, a computer, a security key, and spares
# Adding or removing a passkey and deleting the account need a person who just proved it is them: signing in counts
# for this long, then they confirm again with a passkey or the account number (app/auth.py, require_recent)
VERIFY_MINUTES = 10
INSPECT_DAYS = 7              # how long a device inspection runs
INSPECT_REPORT_DAYS = 7       # how long its report is kept after the end
INSPECT_CONFIRM_MINUTES = 30  # to open the confirmation link on the device
INSPECT_CONSENT_VERSION = "2026-11-14g"
# one level below anoni.net, which Cloudflare's certificate covers: the authority that signs the page's certificate comes
# through there (app/acme.py). The other is its name before 2027, used until a node has a certificate for this one
INSPECT_CONFIRM_HOST = "vessel-confirm.anoni.net"
INSPECT_CONFIRM_HOST_BEFORE = "confirm.vessel.anoni.net"
# The consent for an inspection a group's leader asked for: it also says what the leaders see (toomore/anoni-net-ws#483).
# A change to what the leaders see changes this, the group consent page (pages/inspect.tsx) and the privacy policy.
GROUP_INSPECT_CONSENT_VERSION = "2026-11-10g"
GROUP_INSPECT_REQUEST_DAYS = 7  # a leader's request waits this long for the member, and a no stays on the page as long
# A research inspection (toomore/anoni-net-ws#535, #559): the person turns it on from the device page, and the analysis
# host keeps that device's packets and Zeek's logs sealed to the maintainers' keys for a closer reading. Its own consent:
# a change to what is kept or who reads it changes this, the research consent page (pages/inspect.tsx) and the privacy
# policy. Offered only while `settings research_open` is true and `research_slots` has places left.
RESEARCH_CONSENT_VERSION = "2026-12-19r"
RESEARCH_REPORT_DAYS = 30     # its report is kept this long after the end, and the analysis host keeps the data as long;
                              # one ended early keeps its report INSPECT_REPORT_DAYS, its data deleted at once
RESEARCH_AT_ONCE = 10         # research inspections waiting for the device or running at once. The analysis host keeps
                              # each one's data for RESEARCH_REPORT_DAYS after the end, so its disk holds about all of the
                              # `research_slots` whatever this is; deploy/health_warn.py warns when the disk fills
# the comparison summary a person may ask to keep for a later research inspection of the device (「之後想再檢一次」,
# migrations/045_research_baselines.sql): this long from when the maintainers put it here
RESEARCH_BASELINE_DAYS = 90
# an account this old at least, and a device that has connected before: a research inspection is not for an account made
# on the spot to have someone else's phone copied
RESEARCH_ACCOUNT_DAYS = 14
GROUP_CLOSE_DAYS = 30        # how long a closing group goes on, unless the maintainer gives another day
GROUP_MESSAGES = 5           # announcements a group's leaders can have up at once (app/groups.py)
GROUP_MESSAGE_DAYS = 30      # and how long each stays in the members' inboxes
GROUP_BLOCKED_ALERT = 100    # malware lookups in a month that mark a group's device for checking (toomore/anoni-net-ws#464)


@dataclass(frozen=True)
class Limits:
    devices: int
    monthly_quota_bytes: int
    device_expires_on: date  # for a device made today


def personal_quota(conn) -> int:
    """A personal account's monthly quota in bytes: the setting monthly_quota_gb, which the maintainer changes with
    `python -m app.admin settings monthly_quota_gb N`, or MONTHLY_QUOTA_BYTES."""
    row = conn.execute("SELECT value FROM settings WHERE key = 'monthly_quota_gb'").fetchone()
    value = row[0].strip() if row else ""
    return int(value) * 10**9 if value.isdigit() and int(value) > 0 else MONTHLY_QUOTA_BYTES


def limits_of(conn, account_id: int) -> Limits:
    """What applies to an account: its group's settings (toomore/anoni-net-ws#464), or the values above for a personal
    account (the quota from the settings, personal_quota). A group's devices last until the group ends, however rarely
    their people sign in."""
    row = conn.execute(
        "SELECT coalesce(g.device_limit, %s), coalesce(g.monthly_quota_bytes, %s), coalesce(g.closing_on, g.ends_on, current_date + %s) "
        "FROM accounts a LEFT JOIN groups g ON g.code = a.group_code WHERE a.id = %s",
        (DEVICE_LIMIT, personal_quota(conn), DEVICE_DAYS, account_id),
    ).fetchone()
    return Limits(*row)
