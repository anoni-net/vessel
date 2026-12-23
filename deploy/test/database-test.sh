#!/usr/bin/env bash
# deploy/docker-compose.yml with a database of its own: the API works with an account that cannot change the tables, only
# the migrations have the owner's password, the database has no way out, and a host set up with one account for
# everything moves to two with its data where it was. Uses the images docker compose builds, in a project that goes away.
# usage: deploy/test/database-test.sh        needs Docker and the network
set -euo pipefail
cd "$(dirname "$0")/.."
WORK=$(mktemp -d) PORT=${PORT:-18093}
export VESSEL_API_PORT=$PORT COMPOSE_PROJECT_NAME=vessel-database-test
sed -e "s#/etc/vessel#$WORK/etc#g" -e "s#build: \.\./api#build: $PWD/../api#; s#build: postgres#build: $PWD/postgres#" \
    -e 's#image: vessel-api#image: vessel-api:database-test#; s#image: vessel-db:.*#image: vessel-db:database-test#' docker-compose.yml > "$WORK/docker-compose.yml"
dc() { docker compose -f "$WORK/docker-compose.yml" "$@"; }
cleanup() { dc --profile migrate down -v --timeout 3 >/dev/null 2>&1 || true; rm -r "$WORK"; }
trap cleanup EXIT
fail() { echo "FAIL: $*" >&2; dc logs --tail 15 api db >&2 || true; exit 1; }
ok() { echo "ok    $*"; }

mkdir -p "$WORK/etc/ssh"; touch "$WORK/etc/ssh/key" "$WORK/etc/ssh/known_hosts"
owner=owner-$RANDOM$RANDOM app=app-$RANDOM$RANDOM
echo "POSTGRES_PASSWORD=$owner" > "$WORK/etc/db.env"
api_env() { printf 'VESSEL_DATABASE_URL=postgresql://%s@db/vessel\nVESSEL_ACCOUNT_PEPPER=p\nVESSEL_HMAC_KEY=k\n' "$1" > "$WORK/etc/api.env"; }
sql() { dc exec -T db psql -qAtU vessel -d vessel -c "$1"; }  # as the host's backup connects: in the container, as the owner
# as deploy.sh does it
deploy() { dc up -d --wait db >/dev/null 2>&1; dc run --rm --no-deps migrate 2>/dev/null | tail -1; dc up -d api worker >/dev/null 2>&1; }
answers() {
  for _ in $(seq 60); do curl -fsS -o "$WORK/status" "http://127.0.0.1:$PORT/api/status" 2>/dev/null && return; sleep 0.5; done
  fail "the API does not answer"
}
user() { dc exec -T "$1" python -c 'from app.db import connection
with connection() as c: print(*c.execute("SELECT current_user, (SELECT rolsuper FROM pg_roles WHERE rolname = current_user)").fetchone())' 2>/dev/null; }

dc build -q db api worker >/dev/null 2>&1 || fail "the images do not build"

# a host from before: one account for everything
api_env "vessel:$owner"
deploy | grep -q 'is not set' || fail "migrate did not say there is one account"
answers
[ "$(user api)" = "vessel True" ] || fail "the API should still connect as the owner"
dc exec -T api python -m app.admin settings account_cap 41 >/dev/null 2>&1
ok "with one account it deploys as before"

# two accounts
api_env "vessel_app:$app"
echo "VESSEL_OWNER_DATABASE_URL=postgresql://vessel:$owner@db/vessel" > "$WORK/etc/owner.env"
deploy | grep -q 'vessel_app can read and write' || fail "migrate did not set up the app's account"
answers
for s in api worker; do [ "$(user $s)" = "vessel_app False" ] || fail "$s connects as: $(user $s)"; done
dc exec -T api python -m app.admin settings account_cap 2>/dev/null | grep -q 41 || fail "the settings from before are gone"
dc exec -T api python -m app.admin settings account_cap 42 >/dev/null 2>&1 && [ "$(sql "SELECT value FROM settings WHERE key = 'account_cap'")" = 42 ] || fail "app.admin cannot write"
ok "the API, the worker and app.admin work with the app's account, and the data stayed"
for _ in $(seq 40); do [ -n "$(sql "SELECT 1 FROM heartbeats WHERE name = 'worker' LIMIT 1")" ] && break; sleep 0.5; done
[ -n "$(sql "SELECT 1 FROM heartbeats WHERE name = 'worker'")" ] || fail "the worker finished no round"
ok "the worker finishes its rounds"
if dc exec -T api sh -c 'env; cat /proc/1/environ' 2>/dev/null | tr '\0' '\n' | grep -qE "$owner|OWNER"; then fail "the API has the owner's password"; fi
if dc exec -T worker sh -c env | grep -qE "$owner|OWNER"; then fail "the worker has the owner's password"; fi
if dc logs db 2>&1 | grep -qE "$owner|$app"; then fail "a password is in the database's log"; fi
ok "only the migrations have the owner's password"

if dc exec -T db sh -c 'nc -z -w 3 1.1.1.1 443' 2>/dev/null; then fail "the database reaches the internet"; fi
dc exec -T api python -c 'import socket; socket.create_connection(("1.1.1.1", 443), 5)' || fail "the API does not reach the internet"
ok "the database has no way out, the API has"
dc exec -T db sh -c 'pg_dumpall -U "${POSTGRES_USER:-postgres}"' > "$WORK/dump" && grep -q 'CREATE ROLE vessel_app' "$WORK/dump" && grep -q 'COPY public.settings' "$WORK/dump" \
  || fail "the host's backup does not work"
ok "the backup has the data and both accounts"
echo "database: ok"
