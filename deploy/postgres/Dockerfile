# The official PostgreSQL image with one layer more. Its Alpine packages (libssl3, libxml2) are those of the day it was
# built, and Alpine's fixes since then come in only when the image is rebuilt upstream: upgrade them here. The data
# directory and the postgres user (uid 70, docker-compose.yml) are the image's own; nothing else changes.
# Build without the cache to pick up new fixes (deploy/README.md), or this layer keeps the packages of the first build.
FROM postgres:18.7-alpine3.24@sha256:ac1095d3d8f13389d89c7e136adc59e9052b550bb5be1cd5f32348e81502a35a
RUN apk upgrade --no-cache
