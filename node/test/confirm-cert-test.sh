#!/bin/bash
# host/vessel-confirm-cert.py in a temporary node directory, with an authority made for the test and stand-ins for
# docker, nsenter and systemctl: the page's certificate is replaced only by one for the node's own key and name, from an
# authority it trusts, that lasts longer, and that the page then answers with; anything else leaves the files as they were.
set -euo pipefail
cd "$(dirname "$0")/.."
T=$(mktemp -d); trap 'rm -r "$T"' EXIT
export VESSEL_NODE_DIR=$T/node VESSEL_CONFIRM_CA=$T/ca.pem PATH=$T/bin:$PATH
mkdir -p "$T/bin" "$T/node"; C=$T/node/confirm
fail() { echo "FAIL: $*" >&2; exit 1; }
echo 'echo 1' > "$T/bin/docker"
echo "echo \"\$*\" >> $T/restarts; [ -e $T/broken ] || cp $C/tls.pem $T/served" > "$T/bin/systemctl"
echo "cat $T/served" > "$T/bin/nsenter"
for f in docker systemctl nsenter; do sed -i '1i #!/bin/sh' "$T/bin/$f"; chmod +x "$T/bin/$f"; done
cert() { python3 -I host/vessel-confirm-cert.py "$@"; }
q() { "$@" 2>/dev/null; }

ca() { q openssl req -x509 -newkey rsa:2048 -nodes -keyout "$T/$1.key" -out "$T/$1.pem" -subj "/CN=$1" -days 30; }
ca ca; ca other
sign() { # request, days, [authority], [name]
  q openssl x509 -req -in "$1" -CA "$T/${3:-ca}.pem" -CAkey "$T/${3:-ca}.key" -days "$2" -extfile <(echo "subjectAltName=DNS:${4:-vessel-confirm.anoni.net}")
}
state() { (cd "$C" && find . -type f ! -name .lock -exec sha256sum {} + | sort); }
refused() { # what, file
  local before; before=$(state)
  if cert install < "$2" 2> "$T/err"; then fail "took $1"; fi
  [ "$(state)" = "$before" ] || fail "$1: the files changed"
}

[ "$(cert status | python3 -c 'import json,sys; print(json.load(sys.stdin)["not_after"])')" = None ] || fail "status without a certificate"
cert csr > "$T/a.csr"; cert csr > "$T/a2.csr"
openssl req -in "$T/a.csr" -noout -verify -text 2>/dev/null | grep -q DNS:vessel-confirm.anoni.net || fail "the request is not for the page's name"
[ "$(openssl req -in "$T/a.csr" -noout -pubkey)" = "$(openssl req -in "$T/a2.csr" -noout -pubkey)" ] || fail "a second request before the answer has another key"
[ "$(stat -c %a "$C/next.key")" = 600 ] || fail "the key is readable by others"
grep -q PRIVATE "$T/a.csr" && fail "the request holds the key"

sign "$T/a.csr" 5 > "$T/good.pem"
: > "$T/empty"; refused "nothing" "$T/empty"
{ cat "$T/good.pem"; echo hello; } > "$T/more"; refused "certificates with something else" "$T/more"
sign "$T/a.csr" 5 other > "$T/bad"; refused "one from an authority the system does not trust" "$T/bad"
sign "$T/a.csr" 5 ca example.org > "$T/bad"; refused "one for another name" "$T/bad"
q openssl req -new -newkey rsa:2048 -nodes -keyout "$T/x.key" -subj / -out "$T/x.csr"
sign "$T/x.csr" 5 > "$T/bad"; refused "one for another key" "$T/bad"; grep -q 'not for the key' "$T/err" || fail "$(cat "$T/err")"
[ ! -e "$T/restarts" ] || fail "restarted the page for a certificate it refused"
echo "ok: refuses what is not for this node, and changes nothing"

touch "$T/broken"; echo > "$T/served"; refused "the first one, which the page did not start with" "$T/good.pem"
[ ! -e "$C/tls.pem" ] || fail "left a certificate the page does not start with"
rm "$T/broken"; cert install < "$T/good.pem" > "$T/out"
[ "$(python3 -c 'import json,sys,time; d=json.load(open(sys.argv[1])); print(round((d["not_after"]-time.time())/86400))' "$T/out")" = 5 ] || fail "install does not say when it ends: $(cat "$T/out")"
[ "$(stat -c %a "$C/tls.pem")" = 600 ] && [ ! -e "$C/next.key" ] || fail "the files after an install"
python3 -I -c 'import ssl,sys; ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(sys.argv[1])' "$C/tls.pem" || fail "the page cannot load it"
echo "ok: installs its own"

cert csr > "$T/b.csr"
[ "$(openssl req -in "$T/b.csr" -noout -pubkey)" != "$(openssl req -in "$T/a.csr" -noout -pubkey)" ] || fail "the next one has the same key"
sign "$T/b.csr" 3 > "$T/bad"; refused "one that ends sooner" "$T/bad"
sign "$T/b.csr" 9 > "$T/next.pem"; touch "$T/broken"
refused "a renewal the page did not start with" "$T/next.pem"; grep -q 'the one from before is back' "$T/err" || fail "$(cat "$T/err")"
rm "$T/broken"; cert install < "$T/next.pem" | grep -q not_after || fail "the renewal"
[ ! -e "$C/tls.pem.previous" ] && [ ! -e "$C/chain.new" ] || fail "left files behind"
echo "ok: renews with a new key, and goes back when the page does not start"

# through the portal's forced command: these three and nothing more
sed "s#/opt/vessel-node/host/#$PWD/host/#" awgctl-remote > "$T/remote"
SSH_ORIGINAL_COMMAND='confirm-cert status' bash "$T/remote" | grep -q not_after || fail "status through awgctl-remote"
for c in 'confirm-cert' 'confirm-cert sh' 'confirm-cert status x' 'confirm-cert ;id'; do
  if SSH_ORIGINAL_COMMAND=$c bash "$T/remote" >/dev/null 2>&1; then fail "awgctl-remote ran: $c"; fi
done
echo "confirm certificate: all checks passed"
