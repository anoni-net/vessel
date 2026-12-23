#!/bin/bash
# deploy/nginx/vessel.anoni.net.conf and vessel-confirm.anoni.net.conf against a real nginx and a stand-in for the API: what the API is told about who is
# asking, and the limit on signing in. Needs nginx, python3, openssl and curl; runs as you, in a temporary directory.
#   deploy/test/nginx-test.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
command -v nginx >/dev/null || { echo "nginx-test: needs nginx" >&2; exit 1; }
T=$(mktemp -d); pids=()
cleanup() {
  local p
  for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done
  wait 2>/dev/null
  rm -rf "$T"
}
trap cleanup EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }

# the stand-in API answers every request with the CF-Connecting-IP it was sent
cat > "$T/api.py" <<'PY'
import http.server, sys
class H(http.server.BaseHTTPRequestHandler):
    def answer(self):
        self.rfile.read(int(self.headers.get("content-length") or 0))
        body = (self.headers.get("cf-connecting-ip") or "none").encode()
        self.send_response(200); self.send_header("content-length", str(len(body))); self.end_headers(); self.wfile.write(body)
    do_GET = do_POST = answer
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
PY
python3 "$T/api.py" 18190 & pids+=($!)
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=vessel.anoni.net -keyout "$T/key.pem" -out "$T/cert.pem" 2>/dev/null
mkdir -p "$T/web" "$T/logs"; echo home > "$T/web/index.html"

# $1: the port, $2: "direct" for the file as it is (this test connects from 127.0.0.1, which counts as around
# Cloudflare), "cloudflare" to take that line out, so the connection counts as Cloudflare's
serve() {
  local d="$T/$2"; mkdir -p "$d"
  # this test's own certificate, port, directories and API; no allow list; "http2 on" is newer than some nginx
  sed -e "s#/etc/ssl/vessel/origin.pem#$T/cert.pem#; s#/etc/ssl/vessel/origin.key#$T/key.pem#" \
      -e "s#listen 443 ssl;#listen 127.0.0.1:$1 ssl;#; /http2 on;/d; /cloudflare-allow.conf/d" \
      -e "s#root /srv/vessel/web;#root $T/web;#; s#127.0.0.1:8090#127.0.0.1:18190#" \
      -e "s#error_log /var/log/nginx/vessel-error.log crit;#error_log $d/vessel-error.log crit;#" \
      deploy/nginx/vessel.anoni.net.conf deploy/nginx/vessel-confirm.anoni.net.conf > "$d/vessel.conf"
  [ "$2" = direct ] || sed -i.bak '/127.0.0.0\/8 /d' "$d/vessel.conf"
  cat > "$d/nginx.conf" <<CONF
pid $d/nginx.pid; error_log $d/error.log; daemon off;
events {}
http {
  access_log off;
  client_body_temp_path $d/body; proxy_temp_path $d/proxy; fastcgi_temp_path $d/f; uwsgi_temp_path $d/u; scgi_temp_path $d/s;
  include $d/vessel.conf;
}
CONF
  nginx -t -q -c "$d/nginx.conf" -p "$d" 2>"$d/test.err" || { cat "$d/test.err" >&2; fail "nginx does not accept the file ($2)"; }
  nginx -c "$d/nginx.conf" -p "$d" 2>/dev/null & pids+=($!)
}
serve 18443 direct
serve 18444 cloudflare
get() { curl -sk --max-time 5 --resolve "vessel.anoni.net:$1:127.0.0.1" "${@:3}" "https://vessel.anoni.net:$1$2"; }
for _ in $(seq 50); do get 18443 /api/health >/dev/null 2>&1 && get 18444 /api/health >/dev/null 2>&1 && break; sleep 0.1; done

# not through Cloudflare: the API is told "direct", with or without the header
[ "$(get 18443 /api/me -H 'CF-Connecting-IP: 203.0.113.9')" = direct ] || fail "a direct connection with the header is not 'direct'"
[ "$(get 18443 /api/me)" = direct ] || fail "a direct connection without the header is not 'direct'"
# from Cloudflare: its header reaches the API as it is
[ "$(get 18444 /api/me -H 'CF-Connecting-IP: 203.0.113.9')" = 203.0.113.9 ] || fail "Cloudflare's CF-Connecting-IP did not reach the API"

# $1: the path, $2: how many, $3: "same" for one visitor, "each" for a different visitor every time. All at once, so the
# result does not depend on how fast this machine is. Prints "<passed> <turned away>".
burst() {
  seq "$2" | xargs -P "$2" -I{} curl -sk --max-time 10 --resolve "vessel.anoni.net:18444:127.0.0.1" -o /dev/null -w '%{http_code}\n' \
    -X POST -H "CF-Connecting-IP: $([ "$3" = same ] && echo 203.0.113.9 || echo '198.51.100.{}')" "https://vessel.anoni.net:18444$1" > "$T/codes"
  [ "$(grep -cvE '^(200|429)$' "$T/codes")" = 0 ] || fail "$1: an answer that is neither 200 nor 429: $(sort -u "$T/codes" | tr '\n' ' ')"
  echo "$(grep -c 200 "$T/codes") $(grep -c 429 "$T/codes")"
}
# one visitor: a burst of 10 on top of 20 a minute, so of 40 at once 11 pass, a few more on a slow machine
read -r ok no <<< "$(burst /api/login 40 same)"
[ "$ok" -ge 1 ] && [ "$ok" -le 15 ] && [ "$no" -ge 25 ] || fail "40 sign-ins at once from one visitor: $ok passed, $no turned away"
# the answer is the API's own, which the page knows how to show
[ "$(get 18444 /api/login -X POST -H 'CF-Connecting-IP: 203.0.113.9')" = '{"error":"too_many_attempts"}' ] || fail "the 429 is not the API's JSON"
get 18444 /api/login -X POST -H 'CF-Connecting-IP: 203.0.113.9' -o /dev/null -D - | grep -qi '^content-type: application/json' || fail "the 429 is not application/json"
# another visitor is not held back by the first
[ "$(get 18444 /api/login -X POST -H 'CF-Connecting-IP: 203.0.113.10')" = 203.0.113.10 ] || fail "one visitor's limit held another back"
# other paths are not limited, for the visitor who was just turned away either
read -r ok no <<< "$(burst /api/devices 40 same)"
[ "$ok" = 40 ] || fail "a path other than sign-in was limited: $ok passed, $no turned away"
# everyone together: a burst of 20 on top of 5 a second, so of 80 visitors at once about 21 pass. The sign-ins above
# counted toward it too: wait until they no longer do
sleep 4
read -r ok no <<< "$(burst /api/redeem 80 each)"
[ "$ok" -ge 15 ] && [ "$ok" -le 45 ] && [ "$no" -ge 35 ] || fail "80 visitors redeeming at once: $ok passed, $no turned away"
# the requests turned away leave nothing in the error log
[ ! -s "$T/cloudflare/vessel-error.log" ] || fail "the error log has a record: $(head -c 200 "$T/cloudflare/vessel-error.log")"
# the confirmation page's name outside the tunnel: the proof the certificate authority asks for comes from the API, and
# anyone else is told to connect first, whatever the link, which goes no further
conf() { curl -sk --max-time 5 --resolve "vessel-confirm.anoni.net:18444:127.0.0.1" "${@:2}" "https://vessel-confirm.anoni.net:18444$1"; }
[ "$(conf /.well-known/acme-challenge/abc -H 'CF-Connecting-IP: 203.0.113.9')" = 203.0.113.9 ] || fail "the authority's request does not reach the API"
for p in / /c/ABCDEFGH23456789 /api/me; do conf $p | grep -q '請先連上 Vessel' || fail "$p outside the tunnel does not say to connect first"; done
conf / -D - -o /dev/null | grep -qi '^content-type: text/html; charset=utf-8' || fail "the page outside the tunnel is not marked as UTF-8 HTML"
echo "nginx-test: ok"
