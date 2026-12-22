#!/bin/bash
# awgctl against a stand-in docker, in a temporary node directory: changes made at once get their own addresses, a
# remove or suspend whose apply failed applies again when tried again, a removed address has its flows dropped, and
# neither an inspection nor a speed limit follows an address to its next device.
# Run by CI (.github/workflows).
set -euo pipefail
cd "$(dirname "$0")/.."
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
N=$TMP/node
mkdir -p "$TMP/bin" "$N/server" "$N/peers" "$N/conf" "$N/clients"
: > "$TMP/mangle"; : > "$TMP/filter"
sed "s|^D=/opt/vessel-node|D=$N|" awgctl > "$TMP/awgctl"
chmod +x "$TMP/awgctl"
printf 'NODE_IP=192.0.2.1\nLISTEN_PORT=443\n' > "$N/node.env"
printf '[Interface]\nPrivateKey = x\n' > "$N/server/interface.conf"
printf 'S1 = 10\n' > "$N/server/client-params.conf"
# the stand-in logs every call; syncconf is slow, so changes made at once overlap, and fails while $TMP/fail exists
cat > "$TMP/bin/docker" <<SH
#!/bin/bash
echo "\$*" >> "$TMP/docker.log"
case "\$*" in
  *"iptables -t mangle -S"*) [ ! -e "$TMP/ipt-fail" ] || exit 1; sed -E 's/--comment (vessel-inspect:[0-9.]+)/--comment "\\1"/' "$TMP/mangle" ;;
  *"iptables -t mangle -A"*) a="\$*"; r="\${a#*mangle }"; [ ! -e "$TMP/ipt-add-fail" ] || exit 1; echo "\$r" >> "$TMP/mangle" ;;
  *"iptables -t mangle -D"*) a="\$*"; r="\${a#*mangle }"; [ ! -e "$TMP/ipt-fail" ] || exit 1; grep -vxF -- "-A \${r#-D }" "$TMP/mangle" > "$TMP/mangle.new" || true; mv "$TMP/mangle.new" "$TMP/mangle" ;;
  *"iptables -t filter -S VESSEL-THROTTLE"*) [ ! -e "$TMP/ipt-fail" ] && [ -e "$TMP/chain" ] || exit 1; echo "-N VESSEL-THROTTLE"; sed -E 's/--comment (vessel-throttle:[0-9.]+)/--comment "\\1"/' "$TMP/filter" ;;
  *"iptables -t filter -N VESSEL-THROTTLE"*) touch "$TMP/chain" ;;
  *"iptables -t filter -C FORWARD -j VESSEL-THROTTLE"*) [ -e "$TMP/jump" ] ;;
  *"iptables -t filter -I FORWARD 1 -j VESSEL-THROTTLE"*) echo jump >> "$TMP/jump" ;;
  *"iptables -t filter -A"*) a="\$*"; r="\${a#*filter }"; [ ! -e "$TMP/ipt-add-fail" ] || exit 1; echo "\$r" >> "$TMP/filter" ;;
  *"iptables -t filter -D"*) a="\$*"; r="\${a#*filter }"; [ ! -e "$TMP/ipt-fail" ] || exit 1; grep -vxF -- "-A \${r#-D }" "$TMP/filter" > "$TMP/filter.new" || true; mv "$TMP/filter.new" "$TMP/filter" ;;
  *"awg show awg0 dump"*) echo "x	x	443	off"; for f in "$N"/peers/*.conf; do [ -e "\$f" ] || continue; printf '%s\t(none)\t(none)\t%s\t0\t0\t0\toff\n' "\$(awk '/^PublicKey/ {print \$3}' "\$f")" "\$(awk '/^AllowedIPs/ {print \$3 \$4}' "\$f")"; done ;;
  *"resolver-*.exits"*) [ -e "$TMP/exits" ] || exit 1; cat "$TMP/exits" ;;
  *"iptables -nvxL VESSEL-NEW"*) printf 'Chain VESSEL-NEW (1 references)\n    pkts      bytes target     prot opt in     out     source               destination\n      40     2400 RETURN     0    --  *      *       0.0.0.0/0            0.0.0.0/0            /* new-connections */\n' ;;
  *"iptables -nvxL VESSEL-P2P-BYTES"*) [ -e "$TMP/p2p" ] || exit 1; printf 'Chain VESSEL-P2P-BYTES (1 references)\n    pkts      bytes target     prot opt in     out     source               destination\n      40     5200 RETURN     0    --  awg0   *       0.0.0.0/0            0.0.0.0/0            /* bt-up-bytes */\n      90   120000 RETURN     0    --  *      awg0    0.0.0.0/0            0.0.0.0/0            /* bt-down-bytes */\n' ;;
  *"iptables -nvxL VESSEL-P2P"*) [ -e "$TMP/p2p" ] || exit 1; printf 'Chain VESSEL-P2P (1 references)\n    pkts      bytes target     prot opt in     out     source               destination\n       3      180 CONNMARK   17   --  *      *       0.0.0.0/0            0.0.0.0/0            STRING match  "d1:ad2:id20:" ALGO name bm TO 100 CONNMARK or 0x10000\n       3      180 RETURN     17   --  *      *       0.0.0.0/0            0.0.0.0/0            STRING match  "d1:ad2:id20:" ALGO name bm TO 100 /* bt-dht */\n       0        0 RETURN     6    --  *      *       0.0.0.0/0            0.0.0.0/0            STRING match  "BitTorrent protocol" ALGO name bm TO 100 /* bt-handshake */\n' ;;
  *public-key*) echo AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA= ;;
  *syncconf*) sleep 0.3; [ ! -e "$TMP/fail" ] ;;
esac
SH
chmod +x "$TMP/bin/docker"
export PATH=$TMP/bin:$PATH
awgctl() { "$TMP/awgctl" "$@"; }
key() { python3 -c 'import base64, os; print(base64.b64encode(os.urandom(32)).decode())'; }
fail() { echo "FAIL: $*" >&2; exit 1; }
syncs() { grep -c syncconf "$TMP/docker.log" || true; }

for i in 1 2 3 4 5 6; do awgctl add-pubkey "d-$i" "$(key)" "$(key)" malware > /dev/null & done
wait
[ "$(grep -h '^AllowedIPs' "$N"/peers/*.conf | sort -u | wc -l)" = 6 ] || fail "two peers share an address"

# before anything is suspended: there is no suspended/ yet, and an empty answer is still an answer
[ "$(awgctl inspect status --json)" = "[]" ] || fail "status with nothing being inspected"

ip=$(awk '/^AllowedIPs/ { sub("/32,", "", $3); print $3 }' "$N/peers/d-1.conf")
touch "$TMP/fail"
awgctl remove d-1 2> /dev/null && fail "remove passed although apply failed"
rm "$TMP/fail"; : > "$TMP/docker.log"
awgctl remove d-1 2> /dev/null && fail "remove of a missing peer passed"
[ "$(syncs)" = 1 ] || fail "remove tried again did not apply"
awgctl add-pubkey d-7 "$(key)" "$(key)" none > /dev/null
grep -q "sh $ip " "$TMP/docker.log" || fail "the reused address $ip kept its flows"

touch "$TMP/fail"
awgctl suspend d-2 2> /dev/null && fail "suspend passed although apply failed"
rm "$TMP/fail"; : > "$TMP/docker.log"
awgctl suspend d-2 > /dev/null
[ "$(syncs)" = 1 ] || fail "suspend tried again did not apply"
awgctl add-pubkey d-2 "$(key)" "$(key)" none 2> /dev/null && fail "add reused a suspended peer's name"
pub=$(awk '/^PublicKey/ { print $3 }' "$N/suspended/d-2.conf")
awgctl add-pubkey d-8 "$pub" "$(key)" none 2> /dev/null && fail "add reused a suspended peer's key"

# inspection: the rules name their address, and end by themselves
addr() { awk '/^AllowedIPs/ { sub("/32,", "", $3); print $3 }' "$N/peers/$1.conf"; }
rules() { grep -c "vessel-inspect:$1 " "$TMP/mangle" || true; }
until=$(( $(date +%s) + 3600 ))
code=ABCDEFGH23456789
awgctl add-pubkey i-1 "$(key)" "$(key)" none > /dev/null
ip=$(addr i-1)
# the node starts only for a device that confirmed the code itself, within the hour
mkdir -p "$N/inspect-confirm"
awgctl inspect on i-1 "$until" "$code" 2> /dev/null && fail "inspect on passed without a confirmation"
awgctl inspect on i-1 "$until" 2> /dev/null && fail "inspect on passed without a code"
echo -n ZZZZZZZZ23456789 > "$N/inspect-confirm/$ip"
awgctl inspect on i-1 "$until" "$code" 2> /dev/null && fail "inspect on passed with another code confirmed"
rm "$N/inspect-confirm/$ip"; echo -n "$code" > "$N/inspect-confirm/${ip}0"
awgctl inspect on i-1 "$until" "$code" 2> /dev/null && fail "inspect on passed with the code confirmed from another address"
rm "$N/inspect-confirm/${ip}0"; echo -n "$code" > "$N/inspect-confirm/$ip"; touch -d "2 hours ago" "$N/inspect-confirm/$ip"
awgctl inspect on i-1 "$until" "$code" 2> /dev/null && fail "inspect on passed with an old confirmation"
awgctl inspect on i-1 "$until" "../$ip" 2> /dev/null && fail "inspect on took a path for a code"
[ "$(rules "$ip")" = 0 ] || fail "a refused inspect on left rules"
confirm() { echo -n "$code" > "$N/inspect-confirm/$ip"; }
confirm
awgctl inspect on i-1 "$until" "$code" > /dev/null
[ "$(rules "$ip")" = 4 ] || fail "inspect on did not add four rules for $ip"
grep -q -- "-s $ip/32 .*--nflog-group 42" "$TMP/mangle" || fail "no rule for packets from the device"
grep -q -- "-d $ip/32 .*--nflog-group 42" "$TMP/mangle" || fail "no rule for packets to the device"
grep -q -- "--datestop .*--nflog-size 128" "$TMP/mangle" || fail "the rules do not cut packets, or have no end time"
[ "$(grep -c -- '--datestop' "$TMP/mangle")" = 4 ] || fail "a rule has no end time"
# a try whose answer was lost is made again with the same code
awgctl inspect on i-1 "$until" "$code" > /dev/null
[ "$(rules "$ip")" = 4 ] || fail "turning inspection on twice doubled the rules"
awgctl inspect status --json | python3 -c 'import json,sys; r=json.load(sys.stdin); assert len(r)==1 and r[0]["name"]=="i-1" and r[0]["active"] is True' || fail "status"
# after the portal's ack the code starts nothing more
awgctl inspect ack "$code"
awgctl inspect on i-1 "$until" "$code" 2> /dev/null && fail "inspect on passed with a code already acked"
confirm

awgctl inspect on i-1 1000 "$code" 2> /dev/null && fail "accepted an end time in the past"
awgctl inspect on i-1 "$(( $(date +%s) + 90 * 86400 ))" "$code" 2> /dev/null && fail "accepted an end time months away"
awgctl inspect on i-1 "1;reboot" "$code" 2> /dev/null && fail "accepted a malformed end time"
awgctl inspect on nobody "$until" "$code" 2> /dev/null && fail "accepted a device that does not exist"

# off stops this address only, also where one address starts with the other (.2 and .20)
echo "-A PREROUTING -i awg0 -s ${ip}0/32 -m comment --comment vessel-inspect:${ip}0 -m time --datestop 2030-01-01T00:00:00 -j NFLOG --nflog-group 42" >> "$TMP/mangle"
awgctl inspect off i-1 > /dev/null
[ "$(rules "$ip")" = 0 ] || fail "inspect off left rules"
[ "$(rules "${ip}0")" = 1 ] || fail "inspect off removed another address's rule"
sed -i "/vessel-inspect:${ip}0 /d" "$TMP/mangle"

# one direction alone would be a wrong report: a failed add leaves nothing
touch "$TMP/ipt-add-fail"
awgctl inspect on i-1 "$until" "$code" 2> /dev/null && fail "inspect on passed although adding failed"
rm "$TMP/ipt-add-fail"
[ "$(rules "$ip")" = 0 ] || fail "a failed inspect on left rules"

# the address goes to the next device: removing clears, and a removal that could not clear can be tried again
awgctl inspect on i-1 "$until" "$code" > /dev/null
touch "$TMP/ipt-fail"
awgctl remove i-1 2> /dev/null && fail "remove passed although clearing the rules failed"
rm "$TMP/ipt-fail"
[ -e "$N/peers/i-1.conf" ] || fail "a failed remove lost the address it has to clear"
awgctl remove i-1 > /dev/null
[ "$(rules "$ip")" = 0 ] || fail "remove left the inspection rules of $ip"

# and a rule left behind some other way does not follow the address to its next owner
echo "-A PREROUTING -i awg0 -s $ip/32 -m comment --comment vessel-inspect:$ip -m time --datestop 2030-01-01T00:00:00 -j NFLOG --nflog-group 42" >> "$TMP/mangle"
awgctl add-pubkey i-2 "$(key)" "$(key)" none > /dev/null
[ "$(addr i-2)" = "$ip" ] || fail "the test expected the address to be reused"
[ "$(rules "$ip")" = 0 ] || fail "a new device got the previous holder's inspection"

# a new device is not created while that cannot be guaranteed
awgctl remove i-2 > /dev/null
touch "$TMP/ipt-fail"
awgctl add-pubkey i-3 "$(key)" "$(key)" none > /dev/null 2>&1 && fail "add passed although clearing the rules failed"
rm "$TMP/ipt-fail"
[ ! -e "$N/peers/i-3.conf" ] || fail "a failed add left a peer"

# a container restart loses the rules: the node's own record puts them back, with the same end time, and nothing else
awgctl add-pubkey r-1 "$(key)" "$(key)" none > /dev/null
ip=$(addr r-1)
confirm
awgctl inspect on r-1 "$until" "$code" > /dev/null
[ -f "$N/inspecting/$ip" ] || fail "inspect on kept no record"
[ "$(stat -c %a "$N/inspecting")" = 700 ] && [ "$(stat -c %a "$N/inspecting/$ip")" = 600 ] || fail "the records can be read by others"
stop=$(cat "$N/inspecting/$ip")
[ -z "$(awgctl inspect restore)" ] || fail "restore said something with nothing to do"
sed -i "/vessel-inspect:$ip /d" "$TMP/mangle"
[ "$(awgctl inspect restore)" = "inspections: put back 1, recorded 0, forgot 0, failed 0" ] || fail "restore after a restart"
[ "$(rules "$ip")" = 4 ] || fail "restore did not put back four rules"
[ "$(grep "vessel-inspect:$ip " "$TMP/mangle" | grep -c -- "--datestop $stop ")" = 4 ] || fail "restore moved the end time"
# half of them is started over
sed -i "0,/vessel-inspect:$ip /{/vessel-inspect:$ip /d}" "$TMP/mangle"
awgctl inspect restore > /dev/null
[ "$(rules "$ip")" = 4 ] || fail "restore did not start a half over"
# a failed restore keeps the record for the next try, and leaves no half
sed -i "/vessel-inspect:$ip /d" "$TMP/mangle"
touch "$TMP/ipt-add-fail"
awgctl inspect restore > /dev/null 2>&1 && fail "restore passed although adding failed"
rm "$TMP/ipt-add-fail"
[ "$(rules "$ip")" = 0 ] && [ -f "$N/inspecting/$ip" ] || fail "a failed restore left a half or lost the record"
awgctl inspect restore > /dev/null
[ "$(rules "$ip")" = 4 ] || fail "the next restore did not put it back"
# rules from before the records get one
rm "$N/inspecting/$ip"
[ "$(awgctl inspect restore)" = "inspections: put back 0, recorded 1, forgot 0, failed 0" ] || fail "restore did not record running rules"
[ "$(cat "$N/inspecting/$ip")" = "$stop" ] || fail "the recorded end time is not the rules' one"
# past its end, for an address no device has, or not read right: forgotten, and its rules cleared
echo 2020-01-01T00:00:00 > "$N/inspecting/$ip"
awgctl inspect restore > /dev/null
[ ! -e "$N/inspecting/$ip" ] && [ "$(rules "$ip")" = 0 ] || fail "restore kept an inspection past its end"
echo "$stop" > "$N/inspecting/10.8.1.250"
echo "next week" > "$N/inspecting/$ip"
[ "$(awgctl inspect restore)" = "inspections: put back 0, recorded 0, forgot 2, failed 0" ] || fail "restore kept a record without a device or that does not read"
[ "$(rules "10.8.1.250")" = 0 ] && [ "$(rules "$ip")" = 0 ] || fail "restore added rules for a record it should forget"
echo "$(date -u -d "@$(( $(date +%s) + 30 * 86400 ))" +%Y-%m-%dT%H:%M:%S)" > "$N/inspecting/$ip"
awgctl inspect restore > /dev/null
[ "$(rules "$ip")" = 0 ] || fail "restore took an end time past the longest inspection"
# a container that is not running has nothing to restore, and that is not a failure
touch "$TMP/ipt-fail"
awgctl inspect restore 2> /dev/null || fail "restore failed while the container was down"
rm "$TMP/ipt-fail"
# off and remove forget it with the rules
confirm
awgctl inspect on r-1 "$until" "$code" > /dev/null
awgctl inspect off r-1 > /dev/null
[ ! -e "$N/inspecting/$ip" ] || fail "inspect off kept the record"
confirm
awgctl inspect on r-1 "$until" "$code" > /dev/null
awgctl remove r-1 > /dev/null
[ ! -e "$N/inspecting/$ip" ] || fail "remove kept the record"
[ -z "$(awgctl inspect restore)" ] || fail "restore found something after remove"

# confirmations: what the page wrote, a file per address holding the code, read once, and gone after an ack
[ "$(awgctl inspect confirms --json)" = "[]" ] || fail "confirms with nothing written"
mkdir -p "$N/inspect-confirm"; echo -n ABCDEFGH23456789 > "$N/inspect-confirm/10.8.1.7"; touch "$N/inspect-confirm/.tmpx"
# what is not a code, or not under an address, is left out
echo -n '$(id)' > "$N/inspect-confirm/10.8.1.8"; echo -n ABCDEFGH23456789 > "$N/inspect-confirm/OLDFORMAT2345678"
awgctl inspect confirms --json | python3 -c 'import json,sys; assert json.load(sys.stdin)==[{"code":"ABCDEFGH23456789","address":"10.8.1.7"}]' || fail "confirms"
rm "$N/inspect-confirm/10.8.1.8" "$N/inspect-confirm/OLDFORMAT2345678"
awgctl inspect ack "../../etc" 2> /dev/null && fail "ack took a path"
echo -n ZZZZZZZZ23456789 > "$N/inspect-confirm/10.8.1.9"
awgctl inspect ack ABCDEFGH23456789
[ ! -e "$N/inspect-confirm/10.8.1.7" ] || fail "ack did not forget the code"
[ -e "$N/inspect-confirm/10.8.1.9" ] || fail "ack forgot another device's code"
touch -d "2 hours ago" "$N/inspect-confirm/10.8.1.9"
awgctl inspect confirms --json > /dev/null
[ ! -e "$N/inspect-confirm/10.8.1.9" ] || fail "an old confirmation stayed"
# a confirmation does not pass to whoever gets the address next
awgctl add-pubkey c-1 "$(key)" "$(key)" none > /dev/null
cip=$(grep -oE '10\.8\.1\.[0-9]+' "$N/peers/c-1.conf" | head -1)
echo -n ABCDEFGH23456789 > "$N/inspect-confirm/$cip"
awgctl remove c-1 > /dev/null
[ ! -e "$N/inspect-confirm/$cip" ] || fail "a removed device's confirmation stayed"

# over the quota: both directions of the device's address are held to a rate, and only while it has the address
trules() { grep -c "vessel-throttle:$1 " "$TMP/filter" || true; }
awgctl add-pubkey t-1 "$(key)" "$(key)" none > /dev/null
ip=$(addr t-1)
awgctl throttle on t-1 > /dev/null
[ "$(trules "$ip")" = 2 ] || fail "throttle on did not add two rules for $ip"
grep -q -- "-i awg0 -s $ip/32 .*--hashlimit-above 256kb/s .*-j DROP" "$TMP/filter" || fail "no limit on what the device sends"
grep -q -- "-o awg0 -d $ip/32 .*--hashlimit-above 256kb/s .*-j DROP" "$TMP/filter" || fail "no limit on what the device receives"
awgctl throttle on t-1 > /dev/null
[ "$(trules "$ip")" = 2 ] || fail "throttling twice doubled the rules"
[ "$(wc -l < "$TMP/jump")" = 1 ] || fail "FORWARD jumps to the chain other than once"
awgctl usage --json | python3 -c '
import json, sys
p = {r["name"]: r["throttled"] for r in json.load(sys.stdin)["peers"]}
assert p.pop("t-1") is True and not any(p.values()), p' || fail "usage does not say which peers are throttled"
awgctl throttle off t-1 > /dev/null
[ "$(trules "$ip")" = 0 ] || fail "throttle off left rules"

# usage carries the node's totals; a chain the node does not have yet is left out, and list has none
awgctl usage --json | python3 -c '
import json, sys
assert json.load(sys.stdin)["totals"] == {"new-connections": 40}' || fail "usage totals without VESSEL-P2P"
touch "$TMP/p2p"
awgctl usage --json | python3 -c '
import json, sys
assert json.load(sys.stdin)["totals"] == {"bt-dht": 3, "bt-down-bytes": 120000, "bt-handshake": 0, "bt-up-bytes": 5200,
                                         "new-connections": 40}' || fail "usage totals"
awgctl list --json | python3 -c 'import json, sys; assert isinstance(json.load(sys.stdin), list)' || fail "list with totals around"
[ "$(awgctl p2p | tail -n +2)" = "$(printf 'bt-dht\t3\nbt-down-bytes\t120000\nbt-handshake\t0\nbt-up-bytes\t5200\nnew-connections\t40')" ] || fail "p2p"
rm "$TMP/p2p"
# the last line of each resolver's record: how many times it stopped, when, the exit code and the reason
printf '2 2026-12-22T13:56:51Z 1 could not open autotrust file for writing\n1 2026-12-22T13:56:52Z 137 \n' > "$TMP/exits"
awgctl usage --json | python3 -c '
import json, sys
assert json.load(sys.stdin)["totals"] == {"new-connections": 40, "resolver-exits": 3}' || fail "usage totals with resolver exits"
rm "$TMP/exits"
awgctl throttle on nobody 2> /dev/null && fail "throttled a device that does not exist"
awgctl throttle on "t-1;reboot" 2> /dev/null && fail "accepted a malformed name"
# a suspended peer keeps its address and can be throttled before it comes back
awgctl suspend t-1 > /dev/null
awgctl throttle on t-1 > /dev/null
[ "$(trules "$ip")" = 2 ] || fail "a suspended peer could not be throttled"
awgctl resume t-1 > /dev/null
awgctl throttle off t-1 > /dev/null
# one direction alone is not a speed limit: a failed add leaves nothing
touch "$TMP/ipt-add-fail"
awgctl throttle on t-1 2> /dev/null && fail "throttle on passed although adding failed"
rm "$TMP/ipt-add-fail"
[ "$(trules "$ip")" = 0 ] || fail "a failed throttle on left rules"
# removing clears it, and a rule left behind some other way does not slow down the next holder
awgctl throttle on t-1 > /dev/null
awgctl remove t-1 > /dev/null
[ "$(trules "$ip")" = 0 ] || fail "remove left the speed limit of $ip"
echo "-A VESSEL-THROTTLE -o awg0 -d $ip/32 -m comment --comment vessel-throttle:$ip -m hashlimit --hashlimit-above 256kb/s -j DROP" >> "$TMP/filter"
awgctl add-pubkey t-2 "$(key)" "$(key)" none > /dev/null
[ "$(addr t-2)" = "$ip" ] || fail "the test expected the address to be reused"
[ "$(trules "$ip")" = 0 ] || fail "a new device got the previous holder's speed limit"

# the preshared key from stdin, through the portal's forced command too, and in no process's arguments
psk=$(key); pub=$(key)
sed "s|/usr/local/sbin/awgctl|$TMP/awgctl|g" awgctl-remote > "$TMP/awgctl-remote"
: > "$TMP/docker.log"
SSH_ORIGINAL_COMMAND="add-pubkey s-1 $pub - ads" bash "$TMP/awgctl-remote" <<< "$psk" > "$TMP/s1.json" || fail "add with the key on stdin"
grep -qxF "PresharedKey = $psk" "$N/peers/s-1.conf" || fail "the key from stdin is not the peer's"
grep -qF "$psk" "$TMP/docker.log" "$TMP/s1.json" && fail "the preshared key was passed on or printed"
awgctl add-pubkey s-2 "$(key)" - none < /dev/null 2> /dev/null && fail "add passed with nothing on stdin"
awgctl add-pubkey s-2 "$(key)" - none <<< "not a key" 2> /dev/null && fail "add took something that is not a key"
[ ! -e "$N/peers/s-2.conf" ] || fail "a refused add left a peer"
awgctl remove s-1 > /dev/null

echo "awgctl: all checks passed"
