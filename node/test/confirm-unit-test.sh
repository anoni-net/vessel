#!/bin/bash
# The confirmation page under its real unit (host/vessel-inspect-confirm.service), with systemd and Docker: it starts
# inside the sandbox, answers in the container's network namespace, writes a confirmation where awgctl looks for it, and
# by then is not root and has no capability left. A stand-in container has the tunnel's address.
#   sudo bash node/test/confirm-unit-test.sh
# It installs the unit and /opt/vessel-node on the machine it runs on, so it runs only where neither is there: CI's
# throwaway host, not a node.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 2; }
[ ! -e /opt/vessel-node ] && ! docker inspect vessel-node >/dev/null 2>&1 || { echo "this machine has a node on it" >&2; exit 2; }
cd "$(dirname "$0")/.."
D=/opt/vessel-node U=vessel-inspect-confirm
cleanup() { systemctl stop $U 2>/dev/null || true; rm -rf $D /run/systemd/system/$U.service; systemctl daemon-reload; docker rm -f vessel-node >/dev/null 2>&1 || true; }
trap cleanup EXIT
fail() { echo "FAIL: $*" >&2; journalctl -u $U --no-pager -n 30 -o cat >&2 || true; exit 1; }

docker run -d --name vessel-node --cap-add NET_ADMIN alpine:3.24 sh -c 'ip addr add 10.8.1.1/32 dev lo && sleep 600' >/dev/null
mkdir -p $D/host; install -d -m 700 $D/confirm
install -m 755 host/$U.sh $D/host/; install -m 644 host/$U.py $D/host/
openssl req -x509 -newkey rsa:2048 -nodes -keyout $D/confirm/privkey.pem -out $D/confirm/fullchain.pem -subj /CN=confirm.vessel.anoni.net -days 1 2>/dev/null
chmod 600 $D/confirm/privkey.pem
# as on a node from before: the directory was root's
install -d -m 700 $D/inspect-confirm
install -m 644 host/$U.service /run/systemd/system/
systemctl daemon-reload
systemctl start $U || fail "the unit did not start"

ns() { nsenter -t "$(docker inspect -f '{{.State.Pid}}' vessel-node)" -n "$@"; }
page() { ns curl -sk --max-time 5 "$@"; }
C=ABCDEFGH23456789
for _ in $(seq 20); do page -o /dev/null https://10.8.1.1/ && break; sleep 0.5; done
token=$(page https://10.8.1.1/c/$C | sed -n 's/.*name="token" value="\([^"]*\)".*/\1/p')
[ -n "$token" ] || fail "the page did not answer"
[ "$(page -o /dev/null -w '%{http_code}' -d "token=$token" --interface 10.8.1.1 https://10.8.1.1/c/$C)" = 200 ] || fail "the confirmation was not taken"
[ "$(cat $D/inspect-confirm/10.8.1.1)" = $C ] || fail "the confirmation is not where awgctl reads it"

pid=$(systemctl show -p MainPID --value $U)
[ "$(awk '/^Uid:/ { print $2, $3, $4, $5 }' "/proc/$pid/status")" = "61180 61180 61180 61180" ] || fail "it still runs as root"
for c in CapInh CapPrm CapEff CapAmb; do
  [ "$(awk -v c="$c:" '$1 == c { print $2 }' "/proc/$pid/status")" = 0000000000000000 ] || fail "it kept a capability in $c"
done
[ "$(awk '/^NoNewPrivs:/ { print $2 }' "/proc/$pid/status")" = 1 ] || fail "NoNewPrivileges is not set"
# as its user, in its view of the files: the key is closed to it, and only its own directory is writable
as() { nsenter -t "$pid" -m setpriv --reuid 61180 --regid 61180 --clear-groups "$@"; }
if as cat $D/confirm/privkey.pem >/dev/null 2>&1; then fail "its user can read the certificate's key"; fi
if nsenter -t "$pid" -m touch $D/host/x 2>/dev/null; then fail "the files outside its directory are writable"; fi
as sh -c "touch $D/inspect-confirm/x && rm $D/inspect-confirm/x" || fail "its directory is not writable"
# a second start finds the directory as it left it
systemctl restart $U && sleep 1 && [ "$(systemctl is-active $U)" = active ] || fail "it did not start again"
echo "confirm unit: all checks passed ($(systemd-analyze security $U --no-pager 2>/dev/null | tail -1 | sed 's/^[^A-Z]*//'))"
