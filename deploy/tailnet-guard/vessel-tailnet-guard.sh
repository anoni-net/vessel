#!/bin/bash
# The portal's host, the nodes and the analysis host are on one tailnet, and Tailscale's own rule (ts-input) accepts
# everything from the tailnet before ufw sees it. On any of these hosts, this drops the NEW connections the other
# Vessel hosts named in its configuration open to it, except to the ports listed for them. What this host opens to
# them (the portal's ssh, monitoring) is not touched, nor is any other device of the tailnet. In mangle PREROUTING:
# before Docker's DNAT, so one place covers the host's own ports and the published ones, by the port the peer asked for.
#   vessel-tailnet-guard start|stop|status
# /etc/vessel/tailnet-guard.conf (tailnet-guard.conf.example): NODES and INSPECT, the peers' tailnet addresses, v4 and
# v6; NODE_PORTS and INSPECT_PORTS, what each may open here, TCP and UDP. Without them, the portal's: DNS for both (the
# host may be the tailnet's resolver) and the blocklist zones on 5300 (deploy/rpz) for the nodes.
set -euo pipefail
NODES="" INSPECT="" NODE_PORTS="53 5300" INSPECT_PORTS="53"
# shellcheck source=/dev/null
. "${VESSEL_TAILNET_GUARD_CONF:-/etc/vessel/tailnet-guard.conf}"
ipt() { case $1 in *:*) echo ip6tables ;; *) echo iptables ;; esac; }
clear_rules() {
  local t c
  for t in iptables ip6tables; do
    $t -t mangle -S PREROUTING | { grep -- "-j VESSEL-TS-" || true; } | sed 's/^-A/-D/' | while read -r rule; do
      # shellcheck disable=SC2086
      $t -t mangle $rule
    done
    # VESSEL-TS-PEER: the chain of this script's first version
    for c in VESSEL-TS-NODE VESSEL-TS-INSPECT VESSEL-TS-PEER; do $t -t mangle -F $c 2>/dev/null || true; done
    for c in VESSEL-TS-NODE VESSEL-TS-INSPECT VESSEL-TS-PEER; do $t -t mangle -X $c 2>/dev/null || true; done
  done
}
# $1: iptables or ip6tables, $2: the chain, $3: the ports its peers may open
chain() {
  local icmp=icmp p
  [ "$1" = ip6tables ] && icmp=ipv6-icmp
  "$1" -t mangle -N "$2"
  "$1" -t mangle -A "$2" -m conntrack ! --ctstate NEW -j RETURN
  "$1" -t mangle -A "$2" -p $icmp -j RETURN
  for p in $3; do
    "$1" -t mangle -A "$2" -p tcp --dport "$p" -j RETURN
    "$1" -t mangle -A "$2" -p udp --dport "$p" -j RETURN
  done
  "$1" -t mangle -A "$2" -j DROP
}
case ${1:-} in
  start)
    clear_rules
    for t in iptables ip6tables; do
      chain $t VESSEL-TS-NODE "$NODE_PORTS"
      chain $t VESSEL-TS-INSPECT "$INSPECT_PORTS"
    done
    for a in $NODES; do $(ipt "$a") -t mangle -A PREROUTING -i tailscale0 -s "$a" -j VESSEL-TS-NODE; done
    for a in $INSPECT; do $(ipt "$a") -t mangle -A PREROUTING -i tailscale0 -s "$a" -j VESSEL-TS-INSPECT; done
    ;;
  stop) clear_rules ;;
  status)
    for t in iptables ip6tables; do
      $t -t mangle -L PREROUTING -nvx | grep VESSEL-TS- || true
      for c in VESSEL-TS-NODE VESSEL-TS-INSPECT; do $t -t mangle -L $c -nvx 2>/dev/null | tail -n +3 || true; done
    done
    ;;
  *) echo "usage: $0 start|stop|status" >&2; exit 2 ;;
esac
