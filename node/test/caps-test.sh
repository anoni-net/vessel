#!/bin/bash
# The node container with the capabilities, security options and read-only files run.sh gives it, taken from run.sh
# itself: it comes up
# (the tunnel, its three addresses, the forwarding rules, two resolvers that answer and run as unbound), and what awgctl
# does to it from the host still works (peers, iptables in every table, conntrack, a HUP to the resolvers). A
# capability run.sh leaves out that the node needs fails here, not on a node.
#   node/test/caps-test.sh [image]     the image defaults to a build of node/
# Needs Docker and /dev/net/tun. The keys are made for the run and go with the container.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
IMAGE=${1:-$(docker build -q "$ROOT/node")}
NAME=vessel-caps-test
WORK=$(mktemp -d)
cleanup() { docker rm -f $NAME >/dev/null 2>&1 || true; rm -rf "$WORK"; }
trap cleanup EXIT
fail() { echo "FAIL: $*" >&2; docker logs $NAME 2>&1 | tail -20 >&2 || true; exit 1; }
docker rm -f $NAME >/dev/null 2>&1 || true

# what run.sh grants: every --cap-*, --security-opt, --device and --tmpfs flag and --read-only, as written there
# (without its quotes, and with unbound's ids in this image where run.sh has $uid and $gid)
uid=$(docker run --rm --network none --entrypoint id "$IMAGE" -u unbound)
gid=$(docker run --rm --network none --entrypoint id "$IMAGE" -g unbound)
mapfile -t GRANTS < <(grep -oE -- '--(cap-add|cap-drop|security-opt|device|tmpfs) [^ ]+|--read-only' "$ROOT/node/run.sh" |
  sed "s/\"//g; s/\\\$uid/$uid/; s/\\\$gid/$gid/" | tr ' ' '\n')
[ ${#GRANTS[@]} -gt 0 ] || fail "no capability flags in run.sh"
echo "run.sh grants: ${GRANTS[*]}"

# a node's directory as setup.sh leaves it, with a primary for the lists that is not there
key() { docker run --rm --entrypoint awg "$IMAGE" genkey </dev/null; }
mkdir -p "$WORK/conf" "$WORK/unbound" "$WORK/rpz-sub"
cat > "$WORK/conf/awg0.conf" <<C
[Interface]
PrivateKey = $(key)
Address = 10.8.1.1/24
ListenPort = 51820
Jc = 5
Jmin = 10
Jmax = 50
$(sed -n '/^SHARED="/,/"$/p' "$ROOT/node/setup.sh" | sed '1s/^SHARED="//; $s/"$//' | sed "s|\$HPK|$(key)|")
C
chmod 600 "$WORK/conf/awg0.conf"  # as setup.sh leaves it (umask 077)
cp "$ROOT"/node/unbound/*.conf "$ROOT/node/unbound/vessel.zone" "$WORK/unbound/"
sed "s/RPZ_PRIMARY/127.0.0.9/" "$ROOT/node/unbound/rpz-zones.conf.example" > "$WORK/unbound/rpz-zones.conf"
ln -s forward-quad9.conf "$WORK/unbound/forward.conf"
chmod 755 "$WORK" "$WORK/unbound" "$WORK/rpz-sub"
docker run --rm -v "$WORK/rpz-sub:/r" alpine:3.24 chown "$uid:$gid" /r

docker run -d --name $NAME "${GRANTS[@]}" \
  --sysctl net.ipv4.ip_forward=1 --sysctl net.ipv4.conf.all.src_valid_mark=1 --sysctl net.ipv6.conf.all.forwarding=1 \
  -e NODE_IP=192.0.2.10 -v "$WORK/conf:/etc/amnezia/amneziawg" -v "$WORK/unbound:/etc/unbound/conf.d:ro" \
  -v "$WORK/rpz-sub:/var/lib/unbound-rpz" "$IMAGE" >/dev/null
x() { docker exec $NAME "$@"; }

for _ in $(seq 90); do [ "$(x sh -c 'pgrep -x unbound | wc -l' 2>/dev/null || echo 0)" = 2 ] && break; sleep 1; done
[ "$(x sh -c 'pgrep -x unbound | wc -l')" = 2 ] || fail "the two resolvers did not start"
[ "$(docker inspect -f '{{.State.Running}}' $NAME)" = true ] || fail "the container stopped"
ok() { echo "ok    $*"; }

addrs=$(x ip -4 addr show awg0)
for a in 10.8.1.1/24 10.8.1.253/32 10.8.1.254/32; do grep -q "inet $a " <<<"$addrs" || fail "awg0 has no $a"; done
ok "the tunnel is up with its three addresses"
x pgrep -x amneziawg-go >/dev/null || fail "amneziawg-go is not running"
[ "$(x iptables -S FORWARD | grep -c -- '-A FORWARD')" -ge 5 ] || fail "the forwarding rules are missing"
x iptables -t nat -S POSTROUTING | grep -q MASQUERADE || fail "no MASQUERADE"
ok "the forwarding rules are in place"
[ "$(x sh -c "ps -o user,comm | awk '\$2 == \"unbound\" { print \$1 }' | sort -u")" = unbound ] || fail "the resolvers do not run as unbound"
for a in 10.8.1.1 10.8.1.253 10.8.1.254; do
  x nslookup -timeout=3 localhost "$a" >/dev/null || fail "no answer from $a"
done
ok "both resolvers answer on the three addresses, as unbound"
# unbound replaces the root key when it first looks it up and stops when it cannot write there; it writes the lists it
# receives to the other directory. The lookups after that need the internet: without it they fail and nothing is proved,
# with it a resolver that cannot write is gone
for d in /var/lib/unbound /var/lib/unbound-rpz; do
  x su -s /bin/sh unbound -c "touch $d/test && rm $d/test" || fail "unbound cannot write to $d"
done
for a in 10.8.1.1 10.8.1.254; do x nslookup -timeout=5 -type=a example.com "$a" >/dev/null 2>&1 || echo "note  no answer for example.com from $a"; done
sleep 3
[ "$(x sh -c 'pgrep -x unbound | wc -l')" = 2 ] || fail "a resolver stopped after its first lookup"
ok "the resolvers write to their directories and are still there after a lookup"

# what awgctl does to a running node from the host (node/awgctl), with docker exec
peer=$(docker run --rm -i --entrypoint awg "$IMAGE" pubkey <<<"$(key)")
x awg set awg0 peer "$peer" allowed-ips 10.8.1.9/32 || fail "awg set refused a peer"
x awg show awg0 peers | grep -qF "$peer" || fail "the peer is not on awg0"
x awg set awg0 peer "$peer" remove || fail "awg set refused to remove the peer"
ok "peers are added and removed"
x iptables -t filter -N VESSEL-THROTTLE && x iptables -t filter -A VESSEL-THROTTLE -i awg0 -s 10.8.1.9/32 \
  -m comment --comment vessel-throttle:10.8.1.9 -m hashlimit --hashlimit-above 250kb/s --hashlimit-mode srcip \
  --hashlimit-name t9 -j DROP || fail "a throttle rule was refused"
x iptables -t mangle -A PREROUTING -s 10.8.1.9/32 -m comment --comment test -j RETURN || fail "a mangle rule was refused"
# an inspection copies a device's packets to the host with NFLOG (awgctl inspect, node/host/vessel-inspect-stream.sh)
x iptables -t mangle -A PREROUTING -s 10.8.1.9/32 -j NFLOG --nflog-group 42 || fail "an NFLOG rule was refused"
x iptables -nvxL VESSEL-NEW >/dev/null || fail "the counters could not be read"
x iptables -Z VESSEL-NEW || fail "the counters could not be reset"
x conntrack -L >/dev/null 2>&1 || fail "conntrack could not list the table"
x sh -c 'conntrack -D -s 10.8.1.9 2>&1; true' | grep -qiE 'not permitted|denied' && fail "conntrack could not delete"
ok "iptables in the filter and mangle tables, counters and conntrack work"
x sh -c 'f=$(mktemp) && awg-quick strip /etc/amnezia/amneziawg/awg0.conf > "$f" && awg syncconf awg0 "$f"; r=$?; rm -f "$f"; exit $r' \
  || fail "awg syncconf failed"
ok "awg syncconf applies the configuration file"
x unbound-control -c /etc/unbound/conf.d/filter.conf status >/dev/null || fail "unbound-control cannot reach the filter resolver"
for c in filter none; do x unbound-checkconf /etc/unbound/conf.d/$c.conf >/dev/null || fail "unbound-checkconf $c.conf"; done
ok "unbound-control and unbound-checkconf work"
# a device of its own, over the real tunnel: what it may reach in the container, and what nobody may. Its own network
# namespace on the same bridge stands in for the internet
CLIENT=$NAME-client
trap 'docker rm -f $CLIENT >/dev/null 2>&1 || true; cleanup' EXIT
[ "$(x iptables -S INPUT | head -1)" = "-P INPUT DROP" ] && [ "$(x ip6tables -S INPUT | head -1)" = "-P INPUT DROP" ] || fail "INPUT is not closed"
srv=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' $NAME)
priv=$(key)
x awg set awg0 peer "$(docker run --rm -i --entrypoint awg "$IMAGE" pubkey <<<"$priv")" allowed-ips 10.8.1.8/32
mkdir -p "$WORK/client"
{ printf '[Interface]\nPrivateKey = %s\nAddress = 10.8.1.8/32\n' "$priv"
  sed -n '/^Jc = /,/^$/p' "$WORK/conf/awg0.conf" | grep -vE '^(PostUp|PostDown|$)'
  printf '[Peer]\nPublicKey = %s\nAllowedIPs = 10.8.1.0/24\nEndpoint = %s:51820\n' "$(x awg show awg0 public-key)" "$srv"
} > "$WORK/client/awg0.conf"
chmod 600 "$WORK/client/awg0.conf"
docker run -d --name $CLIENT --cap-add NET_ADMIN --device /dev/net/tun -v "$WORK/client:/etc/amnezia/amneziawg" \
  --entrypoint sh "$IMAGE" -c 'awg-quick up /etc/amnezia/amneziawg/awg0.conf && sleep 300' >/dev/null
c() { docker exec $CLIENT "$@"; }
for _ in $(seq 20); do c nslookup -timeout=2 localhost 10.8.1.253 >/dev/null 2>&1 && break; sleep 1; done
c nslookup -timeout=3 localhost 10.8.1.253 >/dev/null || fail "a device cannot connect, or gets no DNS through the tunnel"
ok "a device connects through the closed INPUT and gets DNS"
x sh -c 'nc -lk -p 8088 -e true >/dev/null 2>&1 & nc -lk -p 443 -e true >/dev/null 2>&1 &'; sleep 1
c nc -z -w 3 10.8.1.1 443 || fail "a device cannot reach the confirmation page's port"
if c nc -z -w 3 10.8.1.1 8088; then fail "a device reaches another port of the node"; fi
for p in 443 8088; do if c nc -z -w 3 "$srv" $p; then fail "port $p is open from outside the tunnel"; fi; done
x nc -z -w 3 127.0.0.1 8088 || fail "the container cannot reach itself"
ok "from the tunnel only DNS and the confirmation page answer, from outside nothing but the tunnel's port"
docker rm -f $CLIENT >/dev/null

x pkill -HUP -x unbound || fail "the resolvers could not be sent a HUP"
sleep 3
[ "$(x sh -c 'pgrep -x unbound | wc -l')" = 2 ] || fail "a resolver went away after the HUP"
x nslookup -timeout=3 localhost 10.8.1.253 >/dev/null || fail "no answer after the HUP"
ok "the resolvers reload on a HUP"

# a resolver that stops comes back by itself; a stop with an error is counted with its reason, one that was asked for is not
two() { for _ in $(seq 30); do sleep 1; [ "$(x sh -c 'pgrep -x unbound | wc -l')" = 2 ] && return; done; return 1; }
[ -z "$(x sh -c 'cat /run/resolver-*.exits 2>/dev/null')" ] || fail "a resolver stopped with an error during the test: $(x sh -c 'cat /run/resolver-*.exits')"
x sh -c 'kill "$(cat /run/unbound-none.pid)"'; sleep 1; two || fail "the resolver did not come back after a stop"
x test ! -e /run/resolver-none.exits || fail "a stop that was asked for was counted"
x sh -c 'kill -9 "$(cat /run/unbound-filter.pid)"'; sleep 1; two || fail "the resolver did not come back after it was killed"
x grep -qE '^1 [0-9TZ:-]+ 137 ?$' /run/resolver-filter.exits || fail "the killed resolver was not counted: $(x cat /run/resolver-filter.exits)"
for _ in $(seq 10); do x nslookup -timeout=2 localhost 10.8.1.253 >/dev/null 2>&1 && break; sleep 1; done
x nslookup -timeout=3 localhost 10.8.1.253 >/dev/null || fail "no answer from the resolver that came back"
# as on 2026-12-22: unbound cannot write its root key
x sh -c 'chown root:root /var/lib/unbound; kill "$(cat /run/unbound-none.pid)"'; sleep 4
x sh -c 'for i in 1 2 3 4 5 6; do nslookup -timeout=2 -type=a example.com 10.8.1.1 >/dev/null 2>&1; [ -e /run/resolver-none.exits ] && break; sleep 1; done; true'
if x test -e /run/resolver-none.exits; then
  x grep -q 'could not open autotrust file' /run/resolver-none.exits || fail "the reason was not kept: $(x cat /run/resolver-none.exits)"
  ok "the reason a resolver gave is kept"
else echo "note  the resolver did not look up the root key (no internet?), so its reason was not checked"; fi
x chown unbound:unbound /var/lib/unbound; two || fail "the resolver did not come back once it could write"
ok "a resolver that stops is started again and counted"
if [[ " ${GRANTS[*]} " == *" --read-only "* ]]; then
  for f in /usr/bin/x /etc/x /var/lib/x /opt/x; do x sh -c "touch $f" 2>/dev/null && fail "$f is writable"; done
  [ "$(x stat -c %U /var/lib/unbound/root-filter.key)" = unbound ] || fail "the filter resolver's root key is not unbound's"
  ok "the image's files are read-only; the node writes only to memory and its volumes"
fi
began=$(date +%s); docker stop -t 20 $NAME >/dev/null
[ $(($(date +%s) - began)) -lt 15 ] && [ "$(docker inspect -f '{{.State.ExitCode}}' $NAME)" = 0 ] || fail "the container did not stop in order"
ok "the container stops in order"
echo "caps: ok"
