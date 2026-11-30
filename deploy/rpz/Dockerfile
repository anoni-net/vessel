FROM alpine:3.24@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf
# apk add installs what is missing and leaves the base image's own packages (libssl3, zlib) as they are, so upgrade
# them first. Build without the cache (README.md), or this layer keeps the packages of the first build.
RUN apk upgrade --no-cache && apk add --no-cache nsd
