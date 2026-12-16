# The Zeek that reads every captured packet (inspect/analyze.py), with one layer more. The official image holds the
# Debian packages of the day it was built (OpenSSL, glibc and the rest), and Debian's fixes since then come in only
# when it is built again upstream: upgrade them here. Zeek itself is the image's own; the digest keeps a moved tag
# from changing it. Zeek 9.0.2, what the lts tag was on 2026-12-15.
# Build without the cache to pick up new fixes (inspect/README.md), or this layer keeps the packages of the first build.
FROM zeek/zeek@sha256:3e411089767bdcb3c5e6c07c1326d8bbad95a7a5515c7fc345ca48373ca66366
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get -y upgrade \
 && rm -rf /var/lib/apt/lists/*
