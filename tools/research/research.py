#!/usr/bin/env python3
"""A maintainer's side of a research inspection (toomore/anoni-net-ws#535), run on the maintainer's own computer.

  research.py keygen --out PATH     make a key; PATH may be - to pipe it to gpg, and the public key is printed
  research.py open --key PATH --in DIR --out DIR

`open` reads the sealed files copied from the analysis host's research/<id>/ and writes the captures and Zeek's rows
in the clear to --out, with destinations.csv: each destination's connections, bytes up and down, and when they were.
--key - reads the private key from stdin, for one kept with gpg: gpg -d key.gpg | research.py open --key - ...

The private key never goes to a host. Needs the `cryptography` package."""

import argparse
import base64
import collections
import csv
import datetime as dt
import gzip
import hashlib
import json
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

INFO = b"vessel-inspection-research"  # analyze.py's RESEARCH_INFO


def raw_public(private):
    return private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def fingerprint(raw):
    return hashlib.sha256(raw).hexdigest()[:16]


def keygen(out):
    private = X25519PrivateKey.generate()
    text = base64.b64encode(private.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                                  serialization.NoEncryption())).decode() + "\n"
    if out == "-":
        sys.stdout.write(text)
    else:
        # never over a key that is already there: the data sealed to it would be lost with it
        fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(text)
    raw = raw_public(private)
    print(f"VESSEL_INSPECT_RESEARCH_KEYS={base64.b64encode(raw).decode()}", file=sys.stderr)
    print(f"fingerprint {fingerprint(raw)}", file=sys.stderr)


def read_key(where):
    text = sys.stdin.read() if where == "-" else Path(where).read_text()
    return X25519PrivateKey.from_private_bytes(base64.b64decode(text.strip(), validate=True))


def unseal(private, box):
    shared = private.exchange(X25519PublicKey.from_public_bytes(base64.b64decode(box["epk"])))
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=INFO).derive(shared)
    return AESGCM(key).decrypt(base64.b64decode(box["iv"]), base64.b64decode(box["ct"]), None)


RESOLVERS = {"10.8.1.1", "10.8.1.253", "10.8.1.254"}  # the node's own; analyze.py's RESOLVERS


def destinations(rows_by_capture):
    """One row per destination: named by SNI, HTTP Host or the lookup that answered with its address, else the address.
    The lookups carry over from one capture to the next in time order, as the device keeps their answers a while."""
    table = collections.defaultdict(lambda: {"connections": 0, "up": 0, "down": 0, "first": None, "last": None,
                                             "hours": set(), "ports": set()})
    answered = {}
    for logs in rows_by_capture:
        named = {}
        for log, field in (("ssl", "server_name"), ("quic", "server_name"), ("http", "host")):
            for row in logs.get(log, ()):
                if row.get(field) and row.get("uid"):
                    named.setdefault(row["uid"], row[field].lower().split(":")[0])
        for row in sorted(logs.get("dns", ()), key=lambda r: r.get("ts") or 0):
            for answer in row.get("answers") or ():
                answered[answer] = (row.get("query") or "").lower()
        for row in logs.get("conn", ()):
            ip = row.get("id.resp_h")
            if ip in RESOLVERS:
                continue
            name = named.get(row.get("uid")) or answered.get(ip) or ip
            if not name:
                continue
            entry = table[name]
            ts = row.get("ts") or 0
            entry["connections"] += 1
            entry["up"] += row.get("orig_ip_bytes") or 0
            entry["down"] += row.get("resp_ip_bytes") or 0
            entry["first"] = min(entry["first"] or ts, ts)
            entry["last"] = max(entry["last"] or ts, ts)
            entry["hours"].add(dt.datetime.fromtimestamp(ts, dt.UTC).strftime("%Y-%m-%dT%H"))
            entry["ports"].add(f"{row.get('proto')}/{row.get('id.resp_p')}")
    return table


def stamp(ts):
    return dt.datetime.fromtimestamp(ts, dt.UTC).strftime("%Y-%m-%d %H:%M:%S") if ts else ""


def open_dir(private, source, out):
    mine = fingerprint(raw_public(private))
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    rows, opened, skipped = [], 0, 0
    for path in sorted(source.glob("*.sealed")):
        sealed = json.loads(path.read_text())
        box = next((b for b in sealed["boxes"] if b["key"] == mine), None)
        if box is None:
            skipped += 1
            continue
        body = gzip.decompress(unseal(private, box))
        name = path.name.removesuffix(".sealed")
        if sealed["kind"] == "logs":
            rows.append(json.loads(body))
            name += ".json"
        (out / name).write_bytes(body)
        opened += 1
    table = destinations(rows)
    with (out / "destinations.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["destination", "connections", "up_bytes", "down_bytes", "first_utc", "last_utc", "hours", "ports"])
        for name, e in sorted(table.items(), key=lambda kv: -(kv[1]["up"] + kv[1]["down"])):
            w.writerow([name, e["connections"], e["up"], e["down"], stamp(e["first"]), stamp(e["last"]), len(e["hours"]),
                        " ".join(sorted(e["ports"]))])
    print(f"opened {opened}, not sealed to this key {skipped}, destinations {len(table)}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("keygen").add_argument("--out", required=True)
    o = sub.add_parser("open")
    o.add_argument("--key", required=True)
    o.add_argument("--in", dest="source", required=True, type=Path)
    o.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.cmd == "keygen":
        keygen(args.out)
    else:
        open_dir(read_key(args.key), args.source, args.out)


if __name__ == "__main__":
    main()
