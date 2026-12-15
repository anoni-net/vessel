#!/bin/bash
# vessel-tailnet-guard.sh in two network namespaces: a host with an interface named tailscale0, and its peers (a node,
# the analysis host and another device) behind it. Needs root, iptables and python3.
#   sudo bash deploy/tailnet-guard/test/netns-test.sh
set -euo pipefail
cd "$(dirname "$0")/.."
[ "$(id -u)" = 0 ] || { echo "netns-test: run as root" >&2; exit 1; }
H=vtg-host-$$ P=vtg-peer-$$ T=$(mktemp -d) pids=()
HOST=100.64.0.1 NODE=100.64.0.2 INSPECT=100.64.0.3 OTHER=100.64.0.4
cleanup() {
  local p
  for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done
  ip netns del "$H" 2>/dev/null || true
  ip netns del "$P" 2>/dev/null || true
  rm -rf "$T"
}
trap cleanup EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }

ip netns add "$H"; ip netns add "$P"
ip -n "$H" link add tailscale0 type veth peer name eth0 netns "$P"
ip -n "$H" addr add $HOST/24 dev tailscale0; ip -n "$H" link set tailscale0 up; ip -n "$H" link set lo up
for a in $NODE $INSPECT $OTHER; do ip -n "$P" addr add $a/24 dev eth0; done
ip -n "$P" link set eth0 up; ip -n "$P" link set lo up

# listens on every port given, and accepts
cat > "$T/listen.py" <<'PY'
import selectors, socket, sys
sel = selectors.DefaultSelector()
for port in sys.argv[2:]:
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind((sys.argv[1], int(port))); s.listen(); sel.register(s, selectors.EVENT_READ)
while True:
    for key, _ in sel.select():
        key.fileobj.accept()[0].close()
PY
ip netns exec "$H" python3 "$T/listen.py" $HOST 53 5300 5432 8090 9400 & pids+=($!)
ip netns exec "$P" python3 "$T/listen.py" $NODE 45876 & pids+=($!)
# $1: the namespace, $2: from, $3: to, $4: the port
reach() { ip netns exec "$1" python3 -c 'import socket,sys; socket.create_connection((sys.argv[2], int(sys.argv[3])), 2, (sys.argv[1], 0))' "$2" "$3" "$4" 2>/dev/null; }
for _ in $(seq 50); do reach "$P" $OTHER $HOST 8090 && reach "$H" $HOST $NODE 45876 && break; sleep 0.1; done
yes() { reach "$P" "$1" $HOST "$2" || fail "$3"; }
no() { ! reach "$P" "$1" $HOST "$2" || fail "$3"; }

printf 'NODES="%s"\nINSPECT="%s"\n' $NODE $INSPECT > "$T/conf"
guard() { ip netns exec "$H" env VESSEL_TAILNET_GUARD_CONF="$T/conf" bash ./vessel-tailnet-guard.sh "$1"; }
rules() { ip netns exec "$H" iptables -t mangle -S | grep -c VESSEL-TS- || true; }

yes $NODE 5432 "before the guard, the node does not reach the host"
guard start
yes $NODE 5300 "the node does not reach the zones"
yes $NODE 53 "the node does not reach the resolver"
no $NODE 5432 "the node reaches the database's port"
no $NODE 8090 "the node reaches another port"
yes $INSPECT 53 "the analysis host does not reach the resolver"
no $INSPECT 5300 "the analysis host reaches the zones"
no $INSPECT 5432 "the analysis host reaches the database's port"
yes $OTHER 5432 "a device that is neither is held back"
reach "$H" $HOST $NODE 45876 || fail "the host no longer reaches the node"
# again: the same rules, not twice
n=$(rules); guard start; [ "$(rules)" = "$n" ] || fail "a second start left $(rules) rules, not $n"
no $NODE 5432 "after a second start the node reaches the database's port"
# as on the analysis host: the nodes reach the port the captures go to, and nothing else
printf 'NODES="%s"\nNODE_PORTS="9400"\n' $NODE > "$T/conf"
guard start
yes $NODE 9400 "on the analysis host, the node does not reach the captures' port"
no $NODE 53 "on the analysis host, the node reaches the resolver's port"
no $NODE 5300 "on the analysis host, the node reaches another port"
yes $INSPECT 5432 "a host the configuration no longer names is still held back"
# as on a node: the other nodes and the analysis host open nothing
printf 'NODES="%s"\nINSPECT="%s"\nNODE_PORTS=""\nINSPECT_PORTS=""\n' $NODE $INSPECT > "$T/conf"
guard start
for port in 53 5300 5432 9400; do
  no $NODE $port "on a node, another node reaches $port"
  no $INSPECT $port "on a node, the analysis host reaches $port"
done
yes $OTHER 5432 "on a node, a device that is neither is held back"
reach "$H" $HOST $NODE 45876 || fail "on a node, what the host opens is held back"
# the chain of the first version is cleared with the rest
ip netns exec "$H" iptables -t mangle -N VESSEL-TS-PEER
guard stop
[ "$(rules)" = 0 ] || fail "stop left rules"
yes $NODE 5432 "after stop the node does not reach the host"
echo "tailnet-guard netns-test: ok"
