"""The certificate of each node's confirmation page (node/host/vessel-inspect-confirm.py), kept from running out. The
node makes the key and a request, the portal has it signed (app/acme.py) and brings the certificate back; the node takes
it only if it fits (node/host/vessel-confirm-cert.py). The worker does one node a round, so a slow authority holds up
the rest for less than a minute."""

import datetime as dt
import sys

from app import acme, policy
from app.nodes import NodeError, get_analysis, get_node

CHECK_HOURS = 6
# after a certificate that was signed but not put in place: the authority signs few for one name in a week
SIGNED_HOURS = 36


def moment(seconds: object) -> dt.datetime | None:
    if seconds is None:
        return None
    if type(seconds) is not int or not 0 < seconds < 2**33:
        raise ValueError("not a time")
    return dt.datetime.fromtimestamp(seconds, dt.UTC)


def due(begins: dt.datetime | None, ends: dt.datetime | None, now: dt.datetime) -> bool:
    """With a third of its time left, whatever that time is: Let's Encrypt is shortening it from 90 days to 45."""
    return begins is None or ends is None or ends - now < (ends - begins) / 3


def save(conn, region: str, host: str, begins, ends, hours: int = CHECK_HOURS, error: str | None = None) -> None:
    conn.execute(
        "INSERT INTO confirm_certs (region_id, node_host, not_before, not_after, next_check, last_error) "
        "VALUES (%s, %s, %s, %s, now() + make_interval(hours => %s), %s) ON CONFLICT (region_id) DO UPDATE SET "
        "node_host = EXCLUDED.node_host, not_before = EXCLUDED.not_before, not_after = EXCLUDED.not_after, next_check = EXCLUDED.next_check, "
        "last_error = EXCLUDED.last_error",
        (region, host, begins, ends, hours, error),
    )


def tick(conn) -> None:
    if get_analysis() is None:
        return  # no inspections, so no confirmation page
    row = conn.execute(
        "SELECT r.id, r.node_host, c.not_before, c.not_after FROM regions r LEFT JOIN confirm_certs c "
        "ON c.region_id = r.id AND c.node_host = r.node_host "
        "WHERE r.is_open AND coalesce(c.next_check, now()) <= now() ORDER BY c.next_check NULLS FIRST, r.id LIMIT 1"
    ).fetchone()
    if row is None:
        return
    region, host, begins, ends = row
    node, hours = get_node(), CHECK_HOURS
    try:
        state = node.confirm_status(host)
        if state["name"] != policy.INSPECT_CONFIRM_HOST:
            raise ValueError("another name")
        begins, ends = moment(state["not_before"]), moment(state["not_after"])
        if due(begins, ends, dt.datetime.now(dt.UTC)):
            signed = acme.issue(conn, node.confirm_csr(host), policy.INSPECT_CONFIRM_HOST)
            hours = SIGNED_HOURS
            state = node.confirm_install(host, signed)
            begins, ends, hours = moment(state["not_before"]), moment(state["not_after"]), CHECK_HOURS
        save(conn, region, host, begins, ends)
    except (NodeError, acme.AcmeError, KeyError, TypeError, ValueError) as e:
        why = f"{type(e).__name__}: {e}"[:300].replace("\0", "")
        print(f"certs: {region}: {why}", file=sys.stderr)
        save(conn, region, host, begins, ends, hours, why)


def confirm_host(conn, region: str) -> str:
    """Where a device of this region confirms: the page's name, once its node has a certificate for it."""
    good = conn.execute(
        "SELECT 1 FROM confirm_certs c JOIN regions r ON r.id = c.region_id AND r.node_host = c.node_host "
        "WHERE r.id = %s AND c.not_after > now()", (region,)).fetchone()
    return policy.INSPECT_CONFIRM_HOST if good else policy.INSPECT_CONFIRM_HOST_BEFORE


def days_left(conn) -> dict[str, float | None]:
    """For /internal/health: days until each open region's certificate ends, None when the node has none or could not be
    asked. A region the worker has not come to yet is left out."""
    return {region: None if left is None else round(left, 1) for region, left in conn.execute(
        "SELECT c.region_id, (extract(epoch FROM c.not_after - now()) / 86400)::float FROM confirm_certs c "
        "JOIN regions r ON r.id = c.region_id AND r.node_host = c.node_host WHERE r.is_open ORDER BY 1"
    )}
