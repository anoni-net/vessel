#!/usr/bin/env bash
# app/acme.py against Pebble, Let's Encrypt's ACME server for tests, which also refuses some good nonces on purpose.
# usage: VESSEL_TEST_DATABASE_URL=... deploy/test/acme-test.sh        needs Docker, uv and the ports 5002 and 14000
set -euo pipefail
cd "$(dirname "$0")/../../api"
IMAGE=ghcr.io/letsencrypt/pebble:2.10.0
T=$(mktemp -d)
cleanup() { docker rm -f vessel-pebble-test >/dev/null 2>&1 || true; rm -r "$T"; }
trap cleanup EXIT
docker run -d --name vessel-pebble-test --network host --add-host vessel-confirm.anoni.net:127.0.0.1 -e PEBBLE_VA_NOSLEEP=1 \
  -e PEBBLE_WFE_NONCEREJECT=30 "$IMAGE" -config test/config/pebble-config.json >/dev/null
docker cp vessel-pebble-test:/test/certs/pebble.minica.pem "$T/ca.pem" >/dev/null
for _ in $(seq 40); do curl -fsS --cacert "$T/ca.pem" -o /dev/null https://localhost:14000/dir 2>/dev/null && break; sleep 0.25; done
VESSEL_TEST_PEBBLE=https://localhost:14000/dir VESSEL_ACME_CA=$T/ca.pem uv run pytest -q -p no:cacheprovider tests/test_certs.py -k acme_server -rs | tee "$T/out"
grep -q '1 passed' "$T/out"
