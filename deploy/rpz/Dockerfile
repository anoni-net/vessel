FROM alpine:3.25@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e
# apk add installs what is missing and leaves the base image's own packages (libssl3, zlib) as they are, so upgrade
# them first. Build without the cache (README.md), or this layer keeps the packages of the first build.
RUN apk upgrade --no-cache && apk add --no-cache nsd
