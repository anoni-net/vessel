#!/bin/bash
# On the portal's host. Vessel's nodes and analysis host are on the tailnet with it, and Tailscale's own rule (ts-input)
# accepts everything from the tailnet before ufw sees it. This drops the NEW connections those hosts open to this host,
# except the ones they need: DNS (the host may be the tailnet's resolver) and, for the nodes, the blocklist zones on
# 5300 (deploy/rpz).
# What this host opens to them (ssh, monitoring) is not touched. In mangle PREROUTING: before Docker's DNAT, so one
# place covers the host's own ports and the published ones, by the port the peer asked for.
#   vessel-tailnet-guard start|stop|status      addresses: /etc/vessel/tailnet-guard.conf (NODES=, INSPECT=, v4 and v6)
set -euo pipefail
# shellcheck source=/dev/null
. "${VESSEL_TAILNET_GUARD_CONF:-/etc/vessel/tailnet-guard.conf}"
ipt() { case $1 in *:*) echo ip6tables ;; *) echo iptables ;; esac; }
clear_rules() {
  local t
  for t in iptables ip6tables; do
    $t -t mangle -S PREROUTING | { grep -- "-j VESSEL-TS-" || true; } | sed 's/^-A/-D/' | while read -r rule; do
      # shellcheck disable=SC2086
      $t -t mangle $rule
    done
    for c in VESSEL-TS-NODE VESSEL-TS-PEER; do $t -t mangle -F $c 2>/dev/null || true; $t -t mangle -X $c 2>/dev/null || true; done
  done
}
case ${1:-} in
  start)
    clear_rules
    for t in iptables ip6tables; do
      icmp=icmp; [ $t = ip6tables ] && icmp=ipv6-icmp
      $t -t mangle -N VESSEL-TS-PEER
      $t -t mangle -A VESSEL-TS-PEER -m conntrack ! --ctstate NEW -j RETURN
      $t -t mangle -A VESSEL-TS-PEER -p $icmp -j RETURN
      $t -t mangle -A VESSEL-TS-PEER -p udp --dport 53 -j RETURN
      $t -t mangle -A VESSEL-TS-PEER -p tcp --dport 53 -j RETURN
      $t -t mangle -A VESSEL-TS-PEER -j DROP
      $t -t mangle -N VESSEL-TS-NODE
      $t -t mangle -A VESSEL-TS-NODE -p tcp --dport 5300 -j RETURN
      $t -t mangle -A VESSEL-TS-NODE -p udp --dport 5300 -j RETURN
      $t -t mangle -A VESSEL-TS-NODE -j VESSEL-TS-PEER
    done
    for a in $NODES; do $(ipt "$a") -t mangle -A PREROUTING -i tailscale0 -s "$a" -j VESSEL-TS-NODE; done
    for a in $INSPECT; do $(ipt "$a") -t mangle -A PREROUTING -i tailscale0 -s "$a" -j VESSEL-TS-PEER; done
    ;;
  stop) clear_rules ;;
  status) for t in iptables ip6tables; do $t -t mangle -L PREROUTING -nvx | grep VESSEL-TS- || true; $t -t mangle -L VESSEL-TS-PEER -nvx 2>/dev/null | tail -n +3 || true; done ;;
  *) echo "usage: $0 start|stop|status" >&2; exit 2 ;;
esac
