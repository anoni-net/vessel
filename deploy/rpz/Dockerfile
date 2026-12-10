FROM alpine:3.25@sha256:69447917796609cfd4bc55d0e4989e311549510ca3c5ee4eb768e25dce5f78bc
# apk add installs what is missing and leaves the base image's own packages (libssl3, zlib) as they are, so upgrade
# them first. Build without the cache (README.md), or this layer keeps the packages of the first build.
RUN apk upgrade --no-cache && apk add --no-cache nsd
