#!/usr/bin/env python3
"""A maintainer's side of a research inspection (toomore/anoni-net-ws#535), run on the maintainer's own computer.

  research.py keygen --out PATH     make a post-quantum age key with age-keygen; PATH may be - to pipe it to gpg, and
                                    the public key is printed
  research.py open --key PATH --in DIR --out DIR

`open` reads the files copied from the analysis host's research/<id>/ and writes the captures and Zeek's rows in the
clear to --out, with destinations.csv: each destination's connections, bytes up and down, and when they were.
--key - reads the private key from stdin, for one kept with gpg: gpg -d key.gpg | research.py open --key - ...

The key is an age identity (AGE-SECRET-KEY-PQ-1...), which opens the .age files with the age command (1.3.0 or later),
or an X25519 key made before, which opens the .sealed ones with the `cryptography` package. A folder sealed before and
after the keys were changed holds both; each key opens its own and counts the others as not for it.

The private key never goes to a host, nor to a file here: age reads it from stdin."""

import argparse
import base64
import collections
import csv
import datetime as dt
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

INFO = b"vessel-inspection-research"  # analyze.py's RESEARCH_INFO
PQ_PUBLIC = re.compile(r"age1pq1[qpzry9x8gf2tvdw0s3jn54khce6mua7l]{1952}")  # analyze.py's PQ_KEY
NOT_MINE = "no identity matched any of the recipients"  # what age says of a file sealed to other keys only


def raw_public(private):
    from cryptography.hazmat.primitives import serialization

    return private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def fingerprint(raw):
    return hashlib.sha256(raw).hexdigest()[:16]


def command(name):
    path = shutil.which(name)
    if not path:
        raise SystemExit(f"research: {name} not found: install age 1.4.0 (https://github.com/FiloSottile/age/releases)")
    return path


def keygen(out):
    """A post-quantum age key, from age-keygen. -pq asks for one from age 1.3 too, where it was not yet the default."""
    # never over a key that is already there: the data sealed to it would be lost with it
    fd = None if out == "-" else os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        made = subprocess.run([command("age-keygen"), "-pq"], capture_output=True, text=True, check=False)
        public = next((line.split(": ", 1)[1] for line in made.stdout.splitlines() if line.startswith("# public key: ")), "")
        if made.returncode != 0 or not PQ_PUBLIC.fullmatch(public):
            raise SystemExit(f"research: age-keygen made no post-quantum key: {made.stderr.strip()}")
    except BaseException:
        if fd is not None:
            os.close(fd)
            os.unlink(out)
        raise
    if fd is None:
        sys.stdout.write(made.stdout)
    else:
        with os.fdopen(fd, "w") as f:
            f.write(made.stdout)
    print(f"VESSEL_INSPECT_RESEARCH_KEYS={public}", file=sys.stderr)


def read_key(where):
    """An age identity as its text, for age to read from stdin; an X25519 key made before as the key itself."""
    text = sys.stdin.read() if where == "-" else Path(where).read_text()
    if "AGE-SECRET-KEY-" in text:
        return text
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

    return X25519PrivateKey.from_private_bytes(base64.b64decode(text.strip(), validate=True))


def age_open(identity, path):
    """The file opened with age, the identity on its stdin; None where the file was sealed to other keys only."""
    opened = subprocess.run([command("age"), "--decrypt", "-i", "-", str(path)], input=identity.encode(),
                            capture_output=True, check=False)
    if opened.returncode != 0:
        why = opened.stderr.decode(errors="replace").strip()
        if NOT_MINE in why:
            return None
        raise SystemExit(f"research: {path.name}: {why}")
    return opened.stdout


def unseal(private, box):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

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


def open_dir(key, source, out):
    """Open what is sealed to the key: .age files with an age identity, .sealed ones with an X25519 key."""
    pq = isinstance(key, str)
    mine = None if pq else fingerprint(raw_public(key))
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    rows, opened, skipped = [], 0, 0
    for path in sorted([*source.glob("*.sealed"), *source.glob("*.age")]):
        if pq != (path.suffix == ".age"):
            skipped += 1
            continue
        if pq:
            # the name is the capture's and the kind: <capture>.<pcap|logs>.age
            name = path.name.removesuffix(".age")
            kind = name.rsplit(".", 1)[-1]
            sealed = age_open(key, path)
        else:
            box = json.loads(path.read_text())
            name, kind = path.name.removesuffix(".sealed"), box["kind"]
            box = next((b for b in box["boxes"] if b["key"] == mine), None)
            sealed = None if box is None else unseal(key, box)
        if sealed is None:
            skipped += 1
            continue
        body = gzip.decompress(sealed)
        if kind == "logs":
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
