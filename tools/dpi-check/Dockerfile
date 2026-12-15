# Analysis tools for tools/dpi-check: nDPI's ndpiReader built from source (Debian's package is years behind),
# tshark and tcpdump.
# The tag moves; the digest is what was reviewed. Dependabot proposes the next one
FROM debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0
# a tag can be moved to another commit, so the commit the 6.0 tag named when it was reviewed is checked after the clone
ARG NDPI_VERSION=6.0
ARG NDPI_COMMIT=1a5293396337f9a72dfee1fa070b2c4b0a0a3aaf
ARG DEBIAN_MIRROR
RUN if [ -n "$DEBIAN_MIRROR" ]; then sed -i "s#http://deb.debian.org/debian#$DEBIAN_MIRROR#g" /etc/apt/sources.list.d/debian.sources; fi \
    && apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      tshark tcpdump ca-certificates git build-essential autoconf automake libtool pkg-config libpcap-dev libjson-c-dev \
    && rm -rf /var/lib/apt/lists/*
# autogen.sh no longer runs configure by itself
RUN git clone --depth 1 --branch "$NDPI_VERSION" https://github.com/ntop/nDPI.git /src/nDPI \
    && cd /src/nDPI && [ "$(git rev-parse HEAD)" = "$NDPI_COMMIT" ] && ./autogen.sh >/dev/null && ./configure >/dev/null && make -j"$(nproc)" >/dev/null \
    && cp example/ndpiReader /usr/local/bin/ && rm -rf /src
