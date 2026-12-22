#!/bin/bash
# Update the portal on the web host from the checked-out repo: build the web, publish it, rebuild and restart
# the backend, run migrations. Run from anywhere as the user that owns the checkout.
set -euo pipefail
cd "$(dirname "$0")/.."
# the containers read these files as a user of their own: what the pull writes has to be readable, whatever the shell's umask
umask 022
WEB_ROOT=${VESSEL_WEB_ROOT:-/srv/vessel/web}
# the onion build (anoni-net/vessel#147, nginx/vessel-onion.conf)
ONION_ROOT=${VESSEL_ONION_ROOT:-/srv/vessel/web-onion}

# bash reads a script as it runs, so after a pull that changes this file, start over with the new version
if [ "${VESSEL_DEPLOY_PULLED:-}" != 1 ]; then
  git pull --ff-only
  VESSEL_DEPLOY_PULLED=1 exec "$0" "$@"
fi
# build in a container, so the host needs no particular Node.js version
# (the container has no git, so pass the commit for the footer's REV cell)
# the build leaves web/.lastmod-*.json in this checkout, the sitemap's dates for the next deploy; keep it
# The container has no capabilities and no way to gain any, and runs as you. It still has the network and writes web/,
# so a package's install script could change the site about to be published: npm runs none (--ignore-scripts). No
# package the build uses needs one; CI installs the same way (.github/workflows/ci.yml), so one that starts to fails there
docker run --rm -u "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges:true -e npm_config_cache=/tmp/.npm -e VESSEL_REV="$(git rev-parse HEAD)" -v "$PWD/web:/web" -w /web node:22.24-alpine@sha256:2dcba0c1231f6aeb65339ab6c76a46f4c1e5f697de5a48243abdcbf50edbc498 \
  sh -c 'npm ci --ignore-scripts --no-audit --no-fund && npm run build && npm run build:onion'
rsync -a --delete web/dist/ "$WEB_ROOT/"
rsync -a --delete web/dist-onion/ "$ONION_ROOT/"
# The API and the worker run as uid 10001 (api/Dockerfile), and read the SSH key for the nodes from /etc/vessel/ssh:
# that directory and the two files they use belong to the same uid, readable by it and root only
sudo chown 10001:10001 /etc/vessel/ssh /etc/vessel/ssh/key /etc/vessel/ssh/known_hosts
sudo chmod 700 /etc/vessel/ssh
sudo chmod 600 /etc/vessel/ssh/key /etc/vessel/ssh/known_hosts
# compose reads the root-only env files in /etc/vessel, so it runs as root
cd deploy
sudo docker compose build
sudo docker compose up -d --wait db
# migrate before the API and the worker start on the new code
sudo docker compose run --rm --no-deps api python -m app.migrate
sudo docker compose up -d
cd ..
echo "deployed $(git rev-parse --short HEAD)"
