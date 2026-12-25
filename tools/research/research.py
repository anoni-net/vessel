#!/usr/bin/env python3
"""A maintainer's side of a research inspection (toomore/anoni-net-ws#535), run on the maintainer's own computer.

  research.py keygen --out PATH     make a post-quantum age key with age-keygen; PATH may be - to pipe it to gpg, and
                                    the public key is printed
  research.py open --key PATH --in DIR --out DIR
  research.py table --dir DIR       destinations.csv again, from what is already opened in DIR
  research.py check --in FILE       whether a research report (JSON, web/src/research-report.ts) has the shape the
                                    inspection page draws
  research.py seal --to KEY --in FILE [--out FILE]
                                    check it, then seal it to the key the person's browser made (`python -m app.admin
                                    research key <id>` on the portal host), for `research deliver <id>`
  research.py findings --dir DIR [--lists DIR] [--out FILE]
                                    the checks an ordinary inspection makes (analyze.py's lists, lookups around
                                    Vessel, steady timers), made again over what `open` wrote, for the report's
                                    checklist: into DIR/findings.json, or --out for a folder `open` did not write
  research.py done --dir DIR [--also FILE ...]
                                    delete what `open` wrote to DIR, and the files given (the report and its drafts),
                                    once the research report is on the person's page
  research.py diff --before FILE --after FILE [--before-hours N] [--after-hours N] [--out FILE]
                                    compare two inspections of one device, for the report's 「跟上次比較」
                                    (tools/research/REPORT.md): --after a destinations.csv, --before another or
                                    the summary `baseline open` wrote
  research.py baseline make --dir DIR --to KEY [KEY ...] [--hours N] [--out FILE]
                                    the comparison summary of what `open` wrote to DIR, sealed to the maintainers'
                                    keys, for `python -m app.admin research keep <id>` where the person ticked
                                    「之後想再檢一次」
  research.py baseline open --key PATH --in FILE --out FILE
                                    open the summary `research earlier <id>` printed, for diff --before
  research.py lists --out DIR      download the lists the analysis host compares (MVT's spyware indicators, AssoEchap's
                                    stalkerware, HaGeZi, DNSBunker) into DIR/lists/, for ioc
  research.py ioc --dir DIR --lists DIR [--ended DAY] [--out FILE]
                                    the spyware screening of what `open` wrote to DIR (tools/research/REPORT.md,
                                    「間諜軟體初篩」): every name or address a device reached that a list holds, with
                                    tools/research/indicators.csv added to the spyware, and what is worth an expert's
                                    look without being on a list. --ended is the inspection's last day: a row whose
                                    source was published after it says so. Nothing is looked up online
  research.py apps --dir DIR --report FILE [--out DIR]
                                    which app reached each destination, from the iPhone's App Privacy Report
                                    (toomore/anoni-net-ws#581) next to what `open` wrote to DIR: apps.csv,
                                    app-domains.csv and app-access.csv into DIR, or --out. Nothing is looked up online
  research.py services --dir DIR [--report FILE] [--tz ZONE] [--out DIR]
                                    which services the device reached, by tools/research/services.csv, for the report's
                                    「連往的服務」 (tools/research/REPORT.md): services-used.csv, and services-used.json
                                    with the report's blocks, into DIR, or --out. --report adds the apps an App Privacy
                                    Report names, --tz is the reader's time zone (Asia/Taipei). Nothing is looked up online

`open` reads the files copied from the analysis host's research/<id>/ and writes the captures and Zeek's rows in the
clear to --out, with destinations.csv: each destination's connections, bytes up and down, and when they were. The
bytes are added up from the IP headers in the captures, Zeek's own counts leave out the packets the node cut short.
--key - reads the private key from stdin, for one kept with gpg: gpg -d key.gpg | research.py open --key - ...

The key is an age identity (AGE-SECRET-KEY-PQ-1...), which opens the .age files with the age command (1.3.0 or later),
or an X25519 key made before, which opens the .sealed ones with the `cryptography` package. A folder sealed before and
after the keys were changed holds both; each key opens its own and counts the others as not for it. Open both into the
same --out: destinations.csv is made from everything opened there.

The private key never goes to a host, nor to a file here: age reads it from stdin.

What this writes is for the maintainer alone: files are made readable by their owner only, and a key, an opened folder
or a sealed report is not written inside a git repository, where one `git add` would publish it. `open` writes into a
new folder, or one it opened into before.

`diff` puts a destination's names under the domain it was registered as (a.example.com and b.example.com are
example.com; an address stays as it is), and compares connections per hour of data, as the two inspections seldom have
as many hours: gone (none this time), reduced (half or less), more (twice or more), new, or remains. The hours are
the span from the first connection to the last unless they are given, as the report's 「這次看到的範圍」 has them.

The comparison summary holds, per site as `diff` reads them, the connections and the bytes, and the hours of data:
no names under a site, no times, no ports and no packets. It is sealed with age to every maintainer's post-quantum
key (VESSEL_INSPECT_RESEARCH_KEYS), so that any of them can open it when the device is inspected again; the portal keeps
it 90 days and never opens it.

`apps` joins the two by name and by time. The App Privacy Report has one line for an app and a domain, with the first
and the last time and a count, not one for each connection: a connection at a time none of a domain's apps covers is
counted as out of time rather than given to one of them. The file comes from someone's phone, by way of whoever held
it: a value that is not the name, time or number it should be is left out and counted, never written on. What it
prints is counts alone.

`services` adds destinations.csv up by service. A name belongs to the longest domain of services.csv it is under, so a
service is what the device reached, not which app did: only an App Privacy Report says that. A domain many services or
apps share (a cloud host, an SDK) is marked so, an address without a name belongs to nobody, and a domain that is not
in services.csv is listed as itself, never guessed. What it prints is counts alone.

A research report is sealed as the analysis host seals an inspection's report (inspect/analyze.py, `sealed_output`),
with its own kind, so that one cannot pass for the other: the portal stores only what this prints. `done` deletes a
folder only where `open` left its mark in it."""

import argparse
import base64
import bisect
import collections
import contextlib
import csv
import datetime as dt
import gzip
import hashlib
import ipaddress
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import zoneinfo
from pathlib import Path

INFO = b"vessel-inspection-research"  # analyze.py's RESEARCH_INFO
PQ_PUBLIC = re.compile(r"age1pq1[qpzry9x8gf2tvdw0s3jn54khce6mua7l]{1952}")  # analyze.py's PQ_KEY
NOT_MINE = "no identity matched any of the recipients"  # what age says of a file sealed to other keys only
OPENED_MARK = ".vessel-research-opened"  # left by `open` in its --out, for `done` to know the folder for one of its own
SECTION_ID = re.compile(r"[a-z][a-z0-9-]{0,31}")  # web/src/research-report.ts, SECTION_ID
TEXT_MAX, LIST_MAX = 8000, 2000  # and its limits
SECOND_LEVELS = {"com", "net", "org", "gov", "edu", "ac", "co", "or", "ne", "go"}  # analyze.py's SECOND_LEVELS
DIFF_ORDER = ("gone", "reduced", "more", "new", "remains")  # what changed first, in diff.csv


def raw_public(private):
    from cryptography.hazmat.primitives import serialization

    return private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def fingerprint(raw):
    return hashlib.sha256(raw).hexdigest()[:16]


def outside_repo(path, what):
    """Stop before writing a key or what a key opened into a git work tree: this repository is public."""
    here = Path(path).resolve()
    for folder in (here, *here.parents):
        if (folder / ".git").exists():
            raise SystemExit(f"research: {path} is inside the git repository at {folder}: keep {what} outside any repository")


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
SUBNET = "10.8.1."  # analyze.py's SUBNET
PROTOS = {"tcp": 6, "udp": 17}


def flow_key(proto, a, b):
    """analyze.py's flow_key: a TCP or UDP connection, the same whichever way a packet goes."""
    return (proto, *sorted((a, b)))


def ip_packet(link, data):
    """analyze.py's ip_packet: the IP packet in a record of a raw (101) or NFLOG (239) capture."""
    if link == 101:
        return data
    if link == 239:
        i = 4
        while i + 4 <= len(data):
            size, kind = struct.unpack("<HH", data[i:i + 4])
            if kind == 9:
                return data[i + 4:i + size]
            if size < 4:
                return None
            i += (size + 3) & ~3
    return None


def flow_bytes(capture):
    """analyze.py's flow_bytes, from a capture's bytes: what each address sent on each TCP and UDP connection, by the
    length in the IP headers. Zeek's *_ip_bytes leave out the packets the node cut to their start, nearly all of a
    download."""
    flows = collections.defaultdict(collections.Counter)
    if len(capture) < 24:
        return flows
    link, at = struct.unpack("<I", capture[20:24])[0], 24
    while at + 16 <= len(capture):
        length = struct.unpack("<I", capture[at + 8:at + 12])[0]
        ip = ip_packet(link, capture[at + 16:at + 16 + length])
        at += 16 + length
        if not ip or len(ip) < 20 or ip[0] >> 4 != 4:
            continue
        head = (ip[0] & 15) * 4
        if ip[9] not in (6, 17) or len(ip) < head + 4 or struct.unpack(">H", ip[6:8])[0] & 0x1fff:
            continue
        src, dst = ".".join(map(str, ip[12:16])), ".".join(map(str, ip[16:20]))
        sport, dport = struct.unpack(">HH", ip[head:head + 4])
        flows[flow_key(ip[9], (src, sport), (dst, dport))][src] += struct.unpack(">H", ip[2:4])[0]
    return flows


def up_down(row, flows, counted):
    """(bytes the device sent, bytes it got) on a connection: from the capture's packets where they are there, the
    first of Zeek's rows for a flow taking them all, else Zeek's own counts."""
    proto = PROTOS.get(row.get("proto"))
    orig, resp = row.get("id.orig_h"), row.get("id.resp_h")
    key = None
    if proto is not None and row.get("id.orig_p") is not None and row.get("id.resp_p") is not None:
        key = flow_key(proto, (orig, row["id.orig_p"]), (resp, row["id.resp_p"]))
    if key not in flows:
        return row.get("orig_ip_bytes") or 0, row.get("resp_ip_bytes") or 0
    if key in counted:
        return 0, 0
    counted.add(key)
    sent = flows[key]
    device = orig if (orig or "").startswith(SUBNET) else resp
    return sent[device], sum(sent.values()) - sent[device]


def named_connections(rows_by_capture):
    """(the capture's rows, a connection's row, the name of its destination, whether only a lookup names it) for every
    connection past the node's own resolver, one capture after another. Named by SNI, HTTP Host or the lookup that
    answered with its address, else the address. The lookups carry over from one capture to the next in time order, as
    the device keeps their answers a while."""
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
            shaken = named.get(row.get("uid"))
            name = shaken or answered.get(ip) or ip
            if name:
                yield logs, row, name, not shaken and name != ip


def destinations(rows_by_capture):
    """One row per destination, as named_connections names them. A capture's "flows" (flow_bytes) give the bytes;
    without them, Zeek's counts."""
    table = collections.defaultdict(lambda: {"connections": 0, "up": 0, "down": 0, "first": None, "last": None,
                                             "hours": set(), "ports": set(), "lookup": 0})
    capture, counted = None, set()
    for logs, row, name, by_lookup in named_connections(rows_by_capture):
        if logs is not capture:
            capture, counted = logs, set()
        entry = table[name]
        ts = row.get("ts") or 0
        entry["connections"] += 1
        entry["lookup"] += by_lookup
        up, down = up_down(row, logs.get("flows") or {}, counted)
        entry["up"] += up
        entry["down"] += down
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
    # a new folder, or one `open` wrote before (the other key's half): never among files that are something else's
    if out.exists() and not (out / OPENED_MARK).is_file() and (not out.is_dir() or any(out.iterdir())):
        raise SystemExit(f"research: {out} is there already and is not a folder research.py open wrote: name a new one")
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    (out / OPENED_MARK).write_text(f"opened from {source.resolve()} by research.py open; research.py done deletes it\n")
    opened, skipped = 0, 0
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
            name += ".json"
        (out / name).write_bytes(body)
        opened += 1
    table = write_table(out)
    print(f"opened {opened}, not sealed to this key {skipped}, destinations {len(table)}", file=sys.stderr)


def captures_in(folder):
    """The Zeek rows of every capture opened into the folder, in time order, each with its packets' bytes ("flows")."""
    captures = collections.defaultdict(dict)
    for path in sorted(folder.glob("*.logs.json")):
        captures[path.name.removesuffix(".logs.json")].update(json.loads(path.read_bytes()))
    for path in sorted(folder.glob("*.pcap")):
        captures[path.name.removesuffix(".pcap")]["flows"] = flow_bytes(path.read_bytes())
    return [captures[name] for name in sorted(captures)]


def write_table(out):
    """destinations.csv from every capture opened into the folder so far: a folder sealed before and after the keys
    were changed is opened once with each key, into the same folder, and the table holds both."""
    table = destinations(captures_in(out))
    with (out / "destinations.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["destination", "connections", "up_bytes", "down_bytes", "first_utc", "last_utc", "hours", "ports"])
        for name, e in sorted(table.items(), key=lambda kv: -(kv[1]["up"] + kv[1]["down"])):
            w.writerow([name, e["connections"], e["up"], e["down"], stamp(e["first"]), stamp(e["last"]), len(e["hours"]),
                        " ".join(sorted(e["ports"]))])
    return table


def site_of(name):
    """The domain a name was registered as (example.com, example.com.tw), as analyze.py's registered_label reads
    names: an address, or a name with no dot, is its own."""
    try:
        ipaddress.ip_address(name)
        return name
    except ValueError:
        pass
    labels = name.lower().rstrip(".").split(".")
    if len(labels) < 2:
        return name
    keep = 3 if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in SECOND_LEVELS else 2
    return ".".join(labels[-keep:])


def read_destinations(path):
    """A destinations.csv by site: its connections, bytes and names, and the hours from the first connection to the
    last, at least one."""
    sites = collections.defaultdict(lambda: {"connections": 0, "bytes": 0, "names": set()})
    first, last = None, None
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        missing = {"destination", "connections", "up_bytes", "down_bytes", "first_utc", "last_utc"} - set(reader.fieldnames or ())
        if missing:
            raise SystemExit(f"research: {path} is not a destinations.csv: no {', '.join(sorted(missing))}")
        for row in reader:
            site = sites[site_of(row["destination"])]
            site["connections"] += int(row["connections"])
            site["bytes"] += int(row["up_bytes"]) + int(row["down_bytes"])
            site["names"].add(row["destination"])
            for value in (row["first_utc"], row["last_utc"]):
                if value:
                    t = dt.datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.UTC)
                    first, last = min(first or t, t), max(last or t, t)
    hours = max(1, -(-int((last - first).total_seconds()) // 3600)) if first else 1
    return sites, hours


def change(before, after):
    """What happened to a site between two inspections, by its connections per hour of data."""
    if not after:
        return "gone"
    if not before:
        return "new"
    if after <= before / 2:
        return "reduced"
    if after >= before * 2:
        return "more"
    return "remains"


def write_diff(before_path, after_path, before_hours, after_hours, out):
    before, span_before = read_before(before_path)
    after, span_after = read_destinations(after_path)
    before_hours, after_hours = before_hours or span_before, after_hours or span_after
    rows = []
    for site in set(before) | set(after):
        b, a = before.get(site), after.get(site)
        b_rate = b["connections"] / before_hours if b else 0
        a_rate = a["connections"] / after_hours if a else 0
        rows.append([site, change(b_rate, a_rate), b["connections"] if b else 0, a["connections"] if a else 0,
                     f"{b_rate:.2f}", f"{a_rate:.2f}", b["bytes"] if b else 0, a["bytes"] if a else 0,
                     " ".join(sorted((b["names"] if b else set()) | (a["names"] if a else set())))])
    rows.sort(key=lambda r: (DIFF_ORDER.index(r[1]), -(r[6] + r[7]), r[0]))
    w = csv.writer(out)
    w.writerow(["site", "change", "before_connections", "after_connections", "before_per_hour", "after_per_hour",
                "before_bytes", "after_bytes", "names"])
    w.writerows(rows)
    counts = collections.Counter(r[1] for r in rows)
    print(f"hours {before_hours} before, {after_hours} after; " + ", ".join(f"{k} {counts[k]}" for k in DIFF_ORDER),
          file=sys.stderr)
    return rows


def read_before(path):
    """--before of diff: a destinations.csv, or the summary `baseline open` wrote (its sites have no names)."""
    if not path.read_text().lstrip().startswith("{"):
        return read_destinations(path)
    summary = check_baseline(json.loads(path.read_text()), path)
    return ({site: {**counts, "names": set()} for site, counts in summary["sites"].items()}, summary["hours"])


def check_baseline(summary, where):
    def count(v):
        return isinstance(v, int) and not isinstance(v, bool) and v >= 0
    if not (isinstance(summary, dict) and set(summary) == {"hours", "sites"} and count(summary["hours"]) and summary["hours"] >= 1
            and isinstance(summary["sites"], dict)
            and all(isinstance(site, str) and isinstance(c, dict) and set(c) == {"connections", "bytes"}
                    and count(c["connections"]) and count(c["bytes"]) for site, c in summary["sites"].items())):
        raise SystemExit(f"research: {where} is not a comparison summary")
    return summary


def make_baseline(folder, hours_given):
    """The comparison summary of an opened folder: by site, connections and bytes, and the hours of data."""
    table = folder / "destinations.csv"
    if not table.is_file():
        raise SystemExit(f"research: {folder} has no destinations.csv: open the inspection into it first")
    sites, span = read_destinations(table)
    return {"hours": hours_given or span,
            "sites": {site: {"connections": e["connections"], "bytes": e["bytes"]} for site, e in sorted(sites.items())}}


def seal_baseline(summary, recipients):
    """Sealed with age to the maintainers' keys, as the analysis host seals what it keeps, of its own kind."""
    if not recipients or not all(PQ_PUBLIC.fullmatch(r) for r in recipients):
        raise SystemExit("research: --to takes the maintainers' post-quantum keys (age1pq1...), as in VESSEL_INSPECT_RESEARCH_KEYS")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "inspect"))
    import analyze

    plain = json.dumps({"kind": "baseline", "data": summary}, ensure_ascii=False).encode()
    try:
        return {"v": 2, "age": base64.b64encode(analyze.age_seal(plain, recipients)).decode()}
    except analyze.AgeError as e:
        raise SystemExit(f"research: {e}") from e


def open_baseline(identity, source):
    """What `research earlier <id>` printed, opened with a maintainer's age identity."""
    if not isinstance(identity, str):
        raise SystemExit("research: a comparison summary opens with an age identity (AGE-SECRET-KEY-PQ-1...)")
    try:
        sealed = json.loads(source.read_text())
        raw = base64.b64decode(sealed["age"], validate=True)
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise SystemExit(f"research: {source} is not what research earlier printed") from e
    # age reads the identity from stdin, so the sealed file goes in as a file: it is ciphertext, a temporary one does
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".age") as f:
        f.write(raw)
        f.flush()
        plain = age_open(identity, Path(f.name))
    if plain is None:
        raise SystemExit("research: the summary is not sealed to this key")
    body = json.loads(plain)
    if not isinstance(body, dict) or body.get("kind") != "baseline":
        raise SystemExit(f"research: {source} is not a comparison summary")
    return check_baseline(body.get("data"), source)


INDICATORS = Path(__file__).resolve().parent / "indicators.csv"  # the investigations MVT's index has not got
LIST_KINDS = ("spyware", "stalkerware", "malware", "cti")  # what `ioc` compares, in this order
LIST_SOURCES = {
    "stalkerware": ("AssoEchap stalkerware-indicators", "https://github.com/AssoEchap/stalkerware-indicators"),
    "malware": ("HaGeZi Threat Intelligence Feeds (mini)", "https://github.com/hagezi/dns-blocklists"),
    "cti": ("DNSBunker CTI", "https://github.com/DNSBunker/CTI"),
}
IOC_FIELDS = ("category", "kind", "how", "indicator", "seen", "name", "published", "source", "url", "lookups",
              "connections", "first_utc", "last_utc", "after_end")
IOC_ORDER = ("spyware", "stalkerware", "malware", "cti")  # hits first, by weight; then the signals
SIGNALS = ("self_signed", "cert_mismatch", "tls_to_address", "address_unusual_port", "steady", "random_name")


def analyze_module():
    """inspect/analyze.py, for its lists and the way it reads them: the screening compares what the automatic report
    compares, with the same exclusions."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "inspect"))
    import analyze

    return analyze


@contextlib.contextmanager
def lists_home(home):
    """analyze.py reads and writes its lists under its HOME: here, the maintainer's folder for them, for a while."""
    analyze = analyze_module()
    before, analyze.HOME = analyze.HOME, Path(home)
    try:
        yield analyze
    finally:
        analyze.HOME = before


def list_names(analyze):
    return [f"{kind}.txt" for kind in LIST_KINDS[1:]] + [f"{analyze.APPS}.csv", f"{analyze.SPYWARE}.csv"]


def fetch_lists(home):
    """The lists `ioc` compares, downloaded as update-lists does on the analysis host, into home/lists/: nothing about
    the person goes out, only the same requests the host makes every six hours."""
    with lists_home(home) as analyze:
        files = {**{f"{kind}.txt": analyze.SOURCES[kind] for kind in LIST_KINDS[1:]},
                 f"{analyze.APPS}.csv": analyze.APPS_SOURCE, f"{analyze.SPYWARE}.csv": analyze.SPYWARE_INDEX}
        failed = analyze.update_lists(files)
    if failed:
        raise SystemExit(f"research: could not download {', '.join(failed)}; the copies from before, if any, stay")
    print(f"lists in {home / 'lists'}: {', '.join(sorted(files))}", file=sys.stderr)


def read_indicators(path=INDICATORS):
    """indicators.csv: (name to its sources, address to its sources). Every row says where it was published and when,
    and an indicator several reports name has each of them."""
    names, addresses = collections.defaultdict(list), collections.defaultdict(list)
    analyze = analyze_module()
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            source = {k: row[k] for k in ("family", "published", "source", "url", "note")}
            if row["type"] == "domain" and (name := analyze.clean(row["indicator"])):
                names[name].append(source)
            elif row["type"] == "ipv4" and (ip := analyze.address(row["indicator"])):
                addresses[ip].append(source)
            else:
                raise SystemExit(f"research: {path}: not a domain or an address on the internet: {row['indicator']}")
    return names, addresses


def lists_for_ioc(home):
    """analyze.py's lists from home/lists/, with indicators.csv added to its spyware. Every list must be there: a
    screening that silently compared fewer would read as one with no hits."""
    folder = Path(home) / "lists"
    with lists_home(home) as analyze:
        wanted = list_names(analyze)
        missing = [name for name in wanted if not (folder / name).is_file()]
        if missing:
            raise SystemExit(f"research: {folder} has no {', '.join(missing)}: run research.py lists --out {home} first")
        lists = analyze.load_lists()
    names, addresses = read_indicators()
    excluded = {analyze.clean(p[0]) for p in analyze.words(analyze.EXCLUDE)} if analyze.EXCLUDE.exists() else set()
    lists["extra"], lists["extra_addresses"] = {n: s for n, s in names.items() if n not in excluded}, addresses
    lists["spyware"] = lists["spyware"] | set(lists["extra"])
    lists["at"] = min(int((folder / name).stat().st_mtime) for name in wanted)
    return lists


def read_opened(folder):
    """The Zeek rows of every capture `open` wrote to the folder, in time order."""
    captures = sorted(folder.glob("*.logs.json"))
    if not captures:
        raise SystemExit(f"research: {folder} has no Zeek rows: open the inspection into it first")
    return [json.loads(path.read_bytes()) for path in captures]


def screen(captures, lists, ended=None):
    """The rows of ioc.csv: each list entry or address a device reached (hits), and what is worth an expert's look
    without being on any list (signals). Nothing is looked up anywhere: only the downloaded lists."""
    analyze = analyze_module()
    seen = collections.defaultdict(lambda: {"lookups": 0, "connections": 0, "times": [], "names": set()})
    signals = collections.defaultdict(lambda: {"lookups": 0, "connections": 0, "times": [], "names": set(), "ports": set()})
    answered = {}
    starts = collections.defaultdict(list)  # destination to its connection times, for steady
    for logs in captures:
        named = {}
        for log, field in (("ssl", "server_name"), ("quic", "server_name"), ("http", "host")):
            for row in logs.get(log, ()):
                if row.get(field) and row.get("uid"):
                    named.setdefault(row["uid"], row[field].lower().split(":")[0])
        for row in sorted(logs.get("dns", ()), key=lambda r: r.get("ts") or 0):
            query = (row.get("query") or "").lower().rstrip(".")
            if query and not analyze.system_name(query):
                entry = seen[("name", query)]
                entry["lookups"] += 1
                entry["times"].append(row.get("ts") or 0)
            for answer in row.get("answers") or ():
                answered[answer] = query
        tls = {row["uid"]: row for log in ("ssl", "quic") for row in logs.get(log, ()) if row.get("uid")}
        for row in logs.get("conn", ()):
            ip, ts = row.get("id.resp_h") or "", row.get("ts") or 0
            if not ip or ip in RESOLVERS or analyze.is_local(ip):
                continue
            name = named.get(row.get("uid")) or answered.get(ip)
            for key in ([("name", name)] if name else []) + [("address", ip)]:
                entry = seen[key]
                entry["connections"] += 1
                entry["times"].append(ts)
                if name:
                    entry["names"].add(name if key[0] == "address" else ip)
            starts[name or ip].append(ts)
            port, proto = row.get("id.resp_p"), row.get("proto")
            shake = tls.get(row.get("uid"))
            found = []
            if shake and "self signed" in (shake.get("validation_status") or ""):
                found.append("self_signed")
            if shake and shake.get("sni_matches_cert") is False:
                found.append("cert_mismatch")
            if shake and not name:
                found.append("tls_to_address")
            if not name and proto == "tcp" and row.get("conn_state") in analyze.TCP_MADE and port not in analyze.USUAL_TCP_PORTS:
                found.append("address_unusual_port")
            for kind in found:
                entry = signals[(kind, name or ip)]
                entry["connections"] += 1
                entry["times"].append(ts)
                entry["ports"].add(f"{proto}/{port}")
                if name:
                    entry["names"].add(ip)
    for destination, times in starts.items():
        if any(destination == s or destination.endswith("." + s) for s in analyze.TIMER_SERVICES):
            continue
        if (interval := analyze.steady(sorted(times))) is not None:
            entry = signals[("steady", destination)]
            entry["connections"], entry["times"] = len(times), times
            entry["ports"].add(f"every {round(interval)} s")
    for how, value in list(seen):
        if how == "name" and analyze.random_looking(value):
            entry, source = signals[("random_name", value)], seen[(how, value)]
            entry["lookups"], entry["connections"], entry["times"] = source["lookups"], source["connections"], source["times"]
    return hit_rows(seen, lists, ended) + signal_rows(signals)


def hit_rows(seen, lists, ended):
    analyze = analyze_module()
    hits = {}
    for (how, value), entry in seen.items():
        for kind in LIST_KINDS:
            sources = []
            if how == "name":
                indicator = analyze.entry_of(value, lists.get(kind, ()))
                if indicator is None:
                    continue
                if kind == "spyware":
                    sources = [{"family": lists["names"]["spyware"][indicator], "published": "", "source":
                                "MVT mvt-indicators: " + lists["names"]["spyware"][indicator], "url": analyze.SPYWARE_INDEX}] \
                        if indicator in lists["names"]["spyware"] else []
                    sources += lists["extra"].get(indicator, [])
                elif kind == "stalkerware":
                    app = analyze.app_of(value, lists["names"]["stalkerware"])
                    sources = [{"family": app or "", "published": "", "source": LIST_SOURCES[kind][0], "url": LIST_SOURCES[kind][1]}]
            else:
                indicator = value
                if kind == "spyware":
                    if value in lists["addresses"]["spyware"]:
                        campaign = lists["addresses"]["spyware"][value] or ""
                        sources.append({"family": campaign, "published": "", "source": "MVT mvt-indicators: " + campaign,
                                        "url": analyze.SPYWARE_INDEX})
                    sources += lists["extra_addresses"].get(value, [])
                    if not sources:
                        continue
                elif kind == "stalkerware" and value in lists["addresses"]["stalkerware"]:
                    sources = [{"family": lists["addresses"]["stalkerware"][value] or "", "published": "",
                                "source": LIST_SOURCES[kind][0], "url": LIST_SOURCES[kind][1]}]
                else:
                    continue
            if kind in ("malware", "cti"):
                sources = [{"family": "", "published": "", "source": LIST_SOURCES[kind][0], "url": LIST_SOURCES[kind][1]}]
            key = (kind, how, indicator)
            row = hits.setdefault(key, {"seen": set(), "lookups": 0, "connections": 0, "times": [], "sources": []})
            row["seen"].add(value)
            row["seen"] |= entry["names"]
            row["lookups"] += entry["lookups"]
            row["connections"] += entry["connections"]
            row["times"] += entry["times"]
            row["sources"] += [s for s in sources if s not in row["sources"]]
    rows = []
    for (kind, how, indicator), row in hits.items():
        published = sorted(s["published"] for s in row["sources"] if s.get("published"))
        times = [t for t in row["times"] if t]
        rows.append({"category": "hit", "kind": kind, "how": how, "indicator": indicator,
                     "seen": " ".join(sorted(row["seen"])),
                     "name": " | ".join(sorted({s["family"] for s in row["sources"] if s.get("family")})),
                     "published": published[0] if published else "",
                     "source": " | ".join(s["source"] for s in row["sources"]),
                     "url": " ".join(dict.fromkeys(s["url"] for s in row["sources"] if s.get("url"))),
                     "lookups": row["lookups"], "connections": row["connections"],
                     "first_utc": stamp(min(times)) if times else "", "last_utc": stamp(max(times)) if times else "",
                     # published after the inspection ended: found when the lists were compared again, before deletion
                     "after_end": "" if not (published and ended) else "yes" if published[0] > ended else "no"})
    rows.sort(key=lambda r: (IOC_ORDER.index(r["kind"]), r["how"] != "name", -r["connections"], r["indicator"]))
    return rows


def signal_rows(signals):
    rows = []
    for (kind, destination), entry in signals.items():
        times = [t for t in entry["times"] if t]
        rows.append({"category": "signal", "kind": kind, "how": "", "indicator": destination,
                     "seen": " ".join(sorted(entry["names"] | entry.get("ports", set()))), "name": "", "published": "",
                     "source": "", "url": "", "lookups": entry["lookups"], "connections": entry["connections"],
                     "first_utc": stamp(min(times)) if times else "", "last_utc": stamp(max(times)) if times else "",
                     "after_end": ""})
    rows.sort(key=lambda r: (SIGNALS.index(r["kind"]), -r["connections"], r["indicator"]))
    return rows


def write_ioc(folder, home, ended, out):
    lists = lists_for_ioc(home)
    rows = screen(read_opened(folder), lists, ended)
    w = csv.DictWriter(out, fieldnames=IOC_FIELDS)
    w.writeheader()
    w.writerows(rows)
    hits = collections.Counter(r["kind"] for r in rows if r["category"] == "hit")
    marks = collections.Counter(r["kind"] for r in rows if r["category"] == "signal")
    print(f"lists from {stamp(lists['at'])} UTC; hits: " + (", ".join(f"{k} {hits[k]}" for k in LIST_KINDS if hits[k]) or "none")
          + "; signals: " + (", ".join(f"{k} {marks[k]}" for k in SIGNALS if marks[k]) or "none"), file=sys.stderr)
    return rows


# The iPhone's App Privacy Report, exported from Settings as lines of JSON (developer.apple.com/documentation/network/
# inspecting-app-activity-data). What may stand in the tables made from it: nothing else a line holds is copied.
APP_ID = re.compile(r"[A-Za-z0-9/][A-Za-z0-9._/-]{0,254}")  # a bundle ID; for an access also a system program's path
HOST_NAME = re.compile(r"[a-z0-9_](?:[a-z0-9._-]{0,251}[a-z0-9])?")
ACCESS_KIND = re.compile(r"[A-Za-z]{1,40}")  # location, microphone, ...
STARTED_BY = {"AppInitiated": "app", "NonAppInitiated": "person"}
APP_SLACK = 60  # seconds a connection may lie outside an app's first and last time: two clocks, two ideas of "when"
ACCESS_AFTER = 300  # seconds after an access whose uploads are put next to it: a recording is sent once it is made
APPS_FIELDS = ("destination", "match", "apps", "connections", "one_app", "several_apps", "out_of_time", "named_by_lookup",
               "up_bytes", "down_bytes", "first_utc", "last_utc", "websites")
APP_DOMAINS_FIELDS = ("app", "domain", "website", "started_by", "tracker", "hits", "first_utc", "last_utc", "first_was",
                      "last_was", "vessel_connections", "vessel_lookups")
APP_ACCESS_FIELDS = ("app", "kind", "begin_utc", "end_utc", "seconds", "was", "app_up_bytes", "app_destinations",
                     "all_up_bytes")


def moment(value):
    """A time of the App Privacy Report in seconds: ISO 8601 with its offset, in this century, or None."""
    try:
        t = dt.datetime.fromisoformat(value)
        return t.timestamp() if t.tzinfo and 2000 < t.year < 2100 else None
    except (TypeError, ValueError, OverflowError):
        return None


def host_name(value):
    """A name or address as named_connections writes them, or None for anything else."""
    if not isinstance(value, str):
        return None
    name = value.lower().rstrip(".")
    if HOST_NAME.fullmatch(name):
        return name
    try:
        return str(ipaddress.ip_address(name))
    except ValueError:
        return None


def read_app_report(path):
    """(network lines, accesses, lines left out) of an exported App Privacy Report. The begin and the end of an access
    are two lines with one identifier; one without its end, or a single event, has no end here."""
    network, accesses, begun, left_out = [], [], {}, 0
    try:
        # not splitlines(): JSON may hold U+2028 and U+0085 as they are, in a name, and it would end the line there
        lines = path.read_text(encoding="utf-8-sig").split("\n")
    except UnicodeDecodeError:
        raise SystemExit(f"research: {path} is not an App Privacy Report: not text") from None
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except (ValueError, RecursionError):
            row = None
        if not isinstance(row, dict):
            raise SystemExit(f"research: {path} is not an App Privacy Report: line {number} is not a JSON object")
        if "_marker" in row:  # iOS 15's first exports put a heading before each part
            continue
        at = moment(row.get("timeStamp"))
        if row.get("type") == "networkActivity":
            app, domain, first, hits = row.get("bundleID"), host_name(row.get("domain")), moment(row.get("firstTimeStamp")), row.get("hits")
            if not (isinstance(app, str) and APP_ID.fullmatch(app) and domain and at is not None and first is not None
                    and first <= at and type(hits) is int and hits >= 0):
                left_out += 1
                continue
            network.append({"app": app, "domain": domain, "website": host_name(row.get("context")) or "", "first": first,
                            "last": at, "hits": hits, "started_by": STARTED_BY.get(str(row.get("initiatedType")), ""),
                            "tracker": "yes" if row.get("domainType") == 1 else ""})
        elif row.get("type") == "access":
            accessor = row.get("accessor")
            app = accessor.get("identifier") if isinstance(accessor, dict) else None
            kind, step, which = row.get("category"), row.get("kind"), str(row.get("identifier"))
            if not (isinstance(app, str) and APP_ID.fullmatch(app) and isinstance(kind, str) and ACCESS_KIND.fullmatch(kind)
                    and at is not None):
                left_out += 1
                continue
            if step == "intervalEnd":
                # its beginning, or none in the file: then it began before the seven days the phone keeps
                access = begun.pop((app, kind, which), None)
                if access is None:
                    accesses.append({"app": app, "kind": kind, "begin": None, "end": at})
                elif at >= access["begin"]:
                    access["end"] = at
                else:
                    left_out += 1
                continue
            access = {"app": app, "kind": kind, "begin": at, "end": None}
            accesses.append(access)
            if step == "intervalBegin":
                begun[(app, kind, which)] = access
        else:
            left_out += 1
    if not network and not accesses:
        raise SystemExit(f"research: {path} is not an App Privacy Report: no app's network activity or access in it")
    return network, accesses, left_out


def begins(row, shaken):
    """Whether a connection's row is its beginning, as far as Zeek can tell. A capture is minutes long, and a
    connection open across several has a row in each: TCP without its SYN, or QUIC without its handshake."""
    if row.get("proto") == "tcp":
        return (row.get("history") or "S").startswith("S")
    return not (row.get("proto") == "udp" and row.get("id.resp_p") == 443) or row.get("uid") in shaken


def app_connections(captures, network):
    """Every connection Vessel saw, with the apps that name its destination in the App Privacy Report and those of
    them whose time covers it. Its time is when it began, in whichever capture that was."""
    of_name = collections.defaultdict(list)
    for line in network:
        of_name[line["domain"]].append(line)
    seen, began = [], {}
    capture, counted, shaken = None, set(), set()
    for logs, row, name, by_lookup in named_connections(captures):
        if logs is not capture:
            capture, counted = logs, set()
            shaken = {r.get("uid") for r in logs.get("quic", ())}
        ts = row.get("ts") or 0
        flow = (row.get("proto"), row.get("id.orig_h"), row.get("id.orig_p"), row.get("id.resp_h"), row.get("id.resp_p"))
        start = began[flow] = ts if begins(row, shaken) else began.get(flow, ts)
        up, down = up_down(row, logs.get("flows") or {}, counted)
        lines = of_name.get(host_name(name) or name, ())
        seen.append({"name": name, "ts": ts, "end": ts + (row.get("duration") or 0), "up": up, "down": down,
                     "by_lookup": by_lookup, "apps": {line["app"] for line in lines},
                     "in_time": {line["app"] for line in lines if line["first"] - APP_SLACK <= start <= line["last"] + APP_SLACK}})
    return seen


def app_rows(seen, network):
    """apps.csv: a row per destination of Vessel's, named as in destinations.csv."""
    websites = collections.defaultdict(set)
    for line in network:
        if line["website"]:
            websites[line["domain"]].add(line["website"])
    table = {}
    for c in seen:
        entry = table.setdefault(c["name"], {"apps": c["apps"], "fit": collections.Counter(), "first": c["ts"], "last": c["ts"],
                                             **dict.fromkeys(("connections", "one", "several", "out", "lookup", "up", "down"), 0)})
        entry["connections"] += 1
        entry["fit"].update(c["in_time"])
        if c["apps"]:
            entry["one" if len(c["in_time"]) == 1 else "several" if c["in_time"] else "out"] += 1
        entry["lookup"] += c["by_lookup"]
        entry["up"] += c["up"]
        entry["down"] += c["down"]
        entry["first"], entry["last"] = min(entry["first"], c["ts"]), max(entry["last"], c["ts"])
    rows = []
    for name, e in sorted(table.items(), key=lambda kv: (-(kv[1]["up"] + kv[1]["down"]), kv[0])):
        rows.append({"destination": name, "match": "none" if not e["apps"] else "one" if len(e["apps"]) == 1 else "several",
                     "apps": " ".join(sorted(e["apps"], key=lambda app: (-e["fit"][app], app))),
                     "connections": e["connections"], "one_app": e["one"], "several_apps": e["several"], "out_of_time": e["out"],
                     "named_by_lookup": e["lookup"], "up_bytes": e["up"], "down_bytes": e["down"],
                     "first_utc": stamp(e["first"]), "last_utc": stamp(e["last"]),
                     "websites": " ".join(sorted(websites[host_name(name) or name]))})
    return rows


def vessel_hours(captures):
    """The hours (since 1970) with any connection of the device's in them, its lookups included."""
    hours = set()
    for logs in captures:
        for row in logs.get("conn", ()):
            if ts := row.get("ts"):
                hours.update(range(int(ts // 3600), int((ts + (row.get("duration") or 0)) // 3600) + 1))
    return hours


def was(ts, hours):
    """What Vessel has of the hour a time of the phone's is in: data, a gap (none, between hours that have), or before
    or after all of it."""
    if ts is None or not hours:
        return ""
    hour = int(ts // 3600)
    return "data" if hour in hours else "before" if hour < min(hours) else "after" if hour > max(hours) else "gap"


def app_domain_rows(network, seen, captures, hours):
    """app-domains.csv: a line per line of the App Privacy Report, with what Vessel saw of the domain. None at all is
    a connection made while Vessel was off, before or after the inspection, or a name its filter blocked."""
    connections = collections.Counter(host_name(c["name"]) or c["name"] for c in seen)
    lookups = collections.Counter((row.get("query") or "").lower().rstrip(".") for logs in captures for row in logs.get("dns", ()))
    return [{"app": line["app"], "domain": line["domain"], "website": line["website"], "started_by": line["started_by"],
             "tracker": line["tracker"], "hits": line["hits"], "first_utc": stamp(line["first"]), "last_utc": stamp(line["last"]),
             "first_was": was(line["first"], hours), "last_was": was(line["last"], hours),
             "vessel_connections": connections[line["domain"]], "vessel_lookups": lookups[line["domain"]]}
            for line in sorted(network, key=lambda n: (n["app"], -n["hits"], n["domain"], n["website"]))]


def app_access_rows(accesses, seen, hours):
    """app-access.csv: a line per access to the location, the microphone and the rest, with what was sent from its
    beginning until ACCESS_AFTER past its end: over connections that only this app fits, and over all of them. A
    connection counts whole, however little of it lies within: near in time, not proof of what was in it."""
    rows = []
    seen = sorted(seen, key=lambda c: c["ts"])
    times, longest = [c["ts"] for c in seen], max((c["end"] - c["ts"] for c in seen), default=0)
    for a in sorted(accesses, key=lambda a: (a["begin"] or a["end"], a["app"], a["kind"])):
        begin = a["begin"] if a["begin"] is not None else a["end"]
        until = (a["end"] or begin) + ACCESS_AFTER
        near = [c for c in seen[bisect.bisect_left(times, begin - longest):bisect.bisect_right(times, until)] if c["end"] >= begin]
        own = [c for c in near if c["in_time"] == {a["app"]}]
        rows.append({"app": a["app"], "kind": a["kind"], "begin_utc": stamp(a["begin"]), "end_utc": stamp(a["end"]),
                     "seconds": round(a["end"] - a["begin"]) if None not in (a["begin"], a["end"]) else "",
                     "was": was(begin, hours), "app_up_bytes": sum(c["up"] for c in own),
                     "app_destinations": " ".join(sorted({c["name"] for c in own})), "all_up_bytes": sum(c["up"] for c in near)})
    return rows


def write_apps(folder, report, out):
    network, accesses, left_out = read_app_report(report)
    captures = captures_in(folder)
    if not any(logs.get("conn") for logs in captures):
        raise SystemExit(f"research: {folder} has no connections: open the inspection into it first")
    seen, hours = app_connections(captures, network), vessel_hours(captures)
    tables = {"apps.csv": (APPS_FIELDS, app_rows(seen, network)),
              "app-domains.csv": (APP_DOMAINS_FIELDS, app_domain_rows(network, seen, captures, hours)),
              "app-access.csv": (APP_ACCESS_FIELDS, app_access_rows(accesses, seen, hours))}
    for name, (fields, rows) in tables.items():
        with (out / name).open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
    rows, domains = tables["apps.csv"][1], tables["app-domains.csv"][1]
    total = {k: sum(r[k] for r in rows) for k in ("connections", "one_app", "several_apps", "out_of_time")}
    gaps = sum("gap" in (d["first_was"], d["last_was"]) for d in domains)
    print(f"connections {total['connections']}: one app {total['one_app']}, several {total['several_apps']}, out of time "
          f"{total['out_of_time']}, not in the report {total['connections'] - total['one_app'] - total['several_apps'] - total['out_of_time']}",
          file=sys.stderr)
    print(f"the report: {len({n['app'] for n in network})} apps, {len(network)} network lines ({sum(not d['vessel_connections'] for d in domains)} "
          f"Vessel saw no connection of, {gaps} at a time it had no data), {len(accesses)} accesses, {left_out} lines left out",
          file=sys.stderr)
    if not any(was(t, hours) in ("data", "gap") for n in network for t in (n["first"], n["last"])) and network:
        print("the report and the inspection are not of the same days: is it the right file?", file=sys.stderr)
    return tables


# Which service a domain belongs to: written for this, each row with the page or certificate that says so. Not an app:
# what a device reached may be the service's app, its site in a browser, or a piece of it inside another app (shared).
SERVICES = Path(__file__).resolve().parent / "services.csv"
SERVICES_FIELDS = ("domain", "service", "service_en", "service_cn", "category", "shared", "company", "basis", "source", "checked")
CATEGORIES = {"messaging": "通訊", "social": "社群", "video": "影音", "music": "音樂", "game": "遊戲", "shopping": "購物",
              "food": "餐飲與外送", "travel": "交通與旅遊", "finance": "金融與支付", "telecom": "電信",
              "learning": "學習", "gov": "政府服務", "news": "新聞", "ai": "AI 服務", "work": "工作與檔案",
              "web": "搜尋與網路服務", "security": "安全與驗證", "system": "手機與電腦系統", "analytics": "使用統計與回報",
              "ads": "廣告", "hosting": "共用的主機"}
USED = "services-used"  # .csv and .json, what `services` writes
USED_FIELDS = ("service", "category", "shared", "domains", "connections", "named_by_lookup", "up_bytes", "down_bytes", "days",
               "hours", "first_utc", "last_utc", "apps", "apps_maybe", "destinations")
LOCAL, ADDRESS, UNKNOWN = "local", "address", "unknown"  # categories of its own: the local network, no name, not in services.csv
LOCAL_NETWORKS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]  # analyze.py's is_local
USED_NAMES = 3  # domains or names written out in a row of the report's table
USED_UNKNOWN = 100  # rows of domains not in services.csv; the rest are one row, with their number


def load_services(path=SERVICES):
    with path.open(newline="", encoding="utf-8") as f:
        return {row["domain"]: row for row in csv.DictReader(f)}


def service_of(name, services):
    """The row of services.csv for the longest domain a name is, or is under; None for a name under none of them."""
    labels = name.lower().rstrip(".").split(".")
    return next((services[d] for i in range(len(labels)) if (d := ".".join(labels[i:])) in services), None)


def service_group(name, services):
    """(service, category, the domain it is known by, shared) of a destination as destinations.csv names it."""
    try:
        address = ipaddress.ip_address(name)
    except ValueError:
        row = service_of(name, services)
        if row:
            return row["service"], row["category"], row["domain"], row["shared"]
        return "", UNKNOWN, site_of(name), ""
    return "", LOCAL if any(address in net for net in LOCAL_NETWORKS) else ADDRESS, name, ""


def service_rows(table, services, seen, zone):
    """services-used.csv from destinations()'s table: a row per service, one for the local network, one for addresses
    without a name, and one per domain that is not in services.csv. Its bytes and connections are the table's, added up.
    seen: app_connections()'s, for the apps an App Privacy Report names."""
    alone, among = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    for c in seen:
        (alone if len(c["in_time"]) == 1 else among)[c["name"]].update(c["in_time"])
    groups = {}
    for name, e in table.items():
        service, category, domain, shared = service_group(name, services)
        # an unknown domain is a row of its own; the addresses are one
        key = (service, category, domain if category == UNKNOWN else "")
        g = groups.setdefault(key, {"shared": "", "domains": collections.Counter(), "names": {}, "hours": set(), "first": e["first"],
                                    "last": e["last"], "alone": collections.Counter(), "among": collections.Counter(),
                                    **dict.fromkeys(("connections", "lookup", "up", "down"), 0)})
        for k in ("connections", "lookup", "up", "down"):
            g[k] += e[k]
        g["shared"] = g["shared"] or shared
        g["domains"][domain] += e["up"] + e["down"]
        g["names"][name] = e["up"] + e["down"]
        g["hours"] |= e["hours"]
        g["first"], g["last"] = min(g["first"], e["first"]), max(g["last"], e["last"])
        g["alone"] += alone[name]
        g["among"] += among[name]

    def most(counts):
        return " ".join(sorted(counts, key=lambda k: (-counts[k], k)))

    rows = []
    for (service, category, _), g in sorted(groups.items(), key=lambda kv: (-(kv[1]["up"] + kv[1]["down"]), kv[0])):
        days = {dt.datetime.strptime(h, "%Y-%m-%dT%H").replace(tzinfo=dt.UTC).astimezone(zone).date() for h in g["hours"]}
        rows.append({"service": service, "category": category, "shared": g["shared"], "domains": most(g["domains"]),
                     "connections": g["connections"], "named_by_lookup": g["lookup"], "up_bytes": g["up"], "down_bytes": g["down"],
                     "days": len(days), "hours": len(g["hours"]), "first_utc": stamp(g["first"]), "last_utc": stamp(g["last"]),
                     "apps": most(g["alone"]), "apps_maybe": most({a: n for a, n in g["among"].items() if a not in g["alone"]}),
                     "destinations": most(g["names"])})
    return rows


def size_text(n):
    for unit, by in (("GB", 10**9), ("MB", 10**6), ("KB", 10**3)):
        if n >= by:
            return f"{n / by:.1f}".removesuffix(".0") + f" {unit}"
    return f"{n} B"


def service_blocks(rows):
    """The report's 「連往的服務」 as blocks of web/src/research-report.ts, for the maintainer to read through and put into
    the report: the services, then the domains nobody has looked up yet."""
    def names(value):
        listed = value.split(" ")
        # a name is what the device sent: nothing in it may end the `code` it is written in
        text = "、".join(f"`{n.replace('`', '')[:253]}`" for n in listed[:USED_NAMES])
        return text + (f" 等 {len(listed)} 個" if len(listed) > USED_NAMES else "")

    def what(r):
        return {LOCAL: "區域網路", ADDRESS: "只有 IP 位址、沒有名稱的連線"}.get(r["category"]) or f"{r['service']}（{CATEGORIES[r['category']]}）"

    def basis(r):
        said = [names(r["destinations"] if r["category"] == "hosting" else r["domains"])]
        if r["category"] == "hosting":
            said.append("很多服務共用，單看名稱無法確定是哪一個")
        elif r["shared"]:
            said.append("其他 App 與網站也會連到這裡")
        if r["named_by_lookup"] * 2 > r["connections"]:
            said.append("多數連線的名稱只從 DNS 查詢推得，比較不確定")
        if r["apps"]:
            said.append(f"App 隱私權報告對上 {names(r['apps'])}")
        elif r["apps_maybe"]:
            said.append(f"App 隱私權報告裡可能是 {names(r['apps_maybe'])} 其中一個或幾個")
        return "。".join(said)

    def cells(r):
        return [size_text(r["down_bytes"]), size_text(r["up_bytes"]), f"{r['connections']:,} 次，{r['days']} 天裡的 {r['hours']} 個小時"]

    known = [r for r in rows if r["category"] != UNKNOWN]
    unknown = [r for r in rows if r["category"] == UNKNOWN]
    blocks = [{"h": "連往的服務", "id": "services"},
              {"p": "下表依流量由多到少，列出這台裝置連往的服務。服務是從網域判斷的，連到某個服務不代表裝了它的 App，也可能是用瀏覽器打開網站，或其他 App 內建了它的功能。"}]
    if known:
        blocks.append({"table": {"head": ["服務", "下載", "上傳", "連線", "判斷的依據"], "rows": [[what(r), *cells(r), basis(r)] for r in known]}})
    if unknown:
        blocks.append({"p": f"另外有 {len(unknown):,} 個網域還沒有查證屬於哪個服務，照原樣列出："})
        listed, rest = unknown[:USED_UNKNOWN], unknown[USED_UNKNOWN:]
        body = [[basis(r), *cells(r)] for r in listed]
        if rest:
            body.append([f"其餘 {len(rest):,} 個網域", *(size_text(sum(r[k] for r in rest)) for k in ("down_bytes", "up_bytes")),
                         f"{sum(r['connections'] for r in rest):,} 次"])
        blocks.append({"table": {"head": ["網域", "下載", "上傳", "連線"], "rows": body}})
    return blocks


def write_services(folder, report, zone, out):
    captures = captures_in(folder)
    table = destinations(captures)
    if not table:
        raise SystemExit(f"research: {folder} has no connections: open the inspection into it first")
    seen = app_connections(captures, read_app_report(report)[0]) if report else []
    rows = service_rows(table, load_services(), seen, zone)
    with (out / f"{USED}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=USED_FIELDS)
        w.writeheader()
        w.writerows(rows)
    (out / f"{USED}.json").write_text(json.dumps(service_blocks(rows), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    count, size = collections.Counter(), collections.Counter()
    for r in rows:
        kind = r["category"] if r["category"] in (LOCAL, ADDRESS, UNKNOWN) else "hosting" if r["category"] == "hosting" else "known"
        count[kind] += 1
        size[kind] += r["up_bytes"] + r["down_bytes"]
    total = sum(size.values()) or 1
    print(f"services {count['known']}, {size['known'] / total:.0%} of the traffic; shared hosts {size['hosting'] / total:.0%}; "
          f"domains not in services.csv {count[UNKNOWN]}, {size[UNKNOWN] / total:.0%}; addresses without a name {size[ADDRESS] / total:.0%}",
          file=sys.stderr)
    return rows


def report_problems(report):
    """What keeps a research report from being drawn, as web/src/research-report.ts reads it: none for one that is."""
    problems = []

    def text(value, where):
        if not isinstance(value, str) or len(value) > TEXT_MAX:
            problems.append(f"{where}: text of up to {TEXT_MAX} characters")

    def texts(value, where):
        if not isinstance(value, list) or len(value) > LIST_MAX:
            problems.append(f"{where}: a list of up to {LIST_MAX} texts")
            return
        for i, v in enumerate(value):
            text(v, f"{where}[{i}]")

    def keys(value, where, need, may=()):
        if not isinstance(value, dict):
            problems.append(f"{where}: an object")
            return False
        extra = set(value) - set(need) - set(may)
        missing = set(need) - set(value)
        if extra or missing:
            problems.append(f"{where}: keys {sorted(need)}" + (f", may have {sorted(may)}" if may else "")
                            + (f"; not {sorted(extra)}" if extra else "") + (f"; missing {sorted(missing)}" if missing else ""))
            return False
        return True

    if not keys(report, "report", ["device", "period", "read_on", "verdict", "blocks"]):
        return problems
    for k in ("device", "period", "read_on"):
        text(report[k], k)
    if keys(report["verdict"], "verdict", ["kind", "label"]):
        if report["verdict"]["kind"] not in ("clean", "check", "threat"):
            problems.append("verdict.kind: clean, check or threat")
        text(report["verdict"]["label"], "verdict.label")
    blocks = report["blocks"]
    if not isinstance(blocks, list) or not blocks or len(blocks) > LIST_MAX:
        problems.append(f"blocks: a list of 1 to {LIST_MAX} blocks")
        return problems
    if not (isinstance(blocks[0], dict) and "h" in blocks[0]):
        problems.append("blocks[0]: a heading, {\"h\": ...}")
    for i, b in enumerate(blocks):
        where = f"blocks[{i}]"
        kind = next((k for k in ("h", "p", "ul", "table", "item") if isinstance(b, dict) and k in b), None)
        if kind == "h":
            if keys(b, where, ["h"], ["id"]):
                text(b["h"], f"{where}.h")
                if "id" in b and not (isinstance(b["id"], str) and SECTION_ID.fullmatch(b["id"])):
                    problems.append(f"{where}.id: a-z first, then a-z, 0-9 and -, up to 32")
        elif kind == "p":
            if keys(b, where, ["p"]):
                text(b["p"], f"{where}.p")
        elif kind == "ul":
            if keys(b, where, ["ul"]):
                texts(b["ul"], f"{where}.ul")
        elif kind == "table":
            if keys(b, where, ["table"]) and keys(b["table"], f"{where}.table", ["head", "rows"]):
                head, rows = b["table"]["head"], b["table"]["rows"]
                texts(head, f"{where}.table.head")
                if not head:
                    problems.append(f"{where}.table.head: at least one column")
                if not isinstance(rows, list) or len(rows) > LIST_MAX:
                    problems.append(f"{where}.table.rows: a list of up to {LIST_MAX} rows")
                else:
                    for j, row in enumerate(rows):
                        texts(row, f"{where}.table.rows[{j}]")
                        if isinstance(row, list) and isinstance(head, list) and len(row) != len(head):
                            problems.append(f"{where}.table.rows[{j}]: as many cells as the head has")
        elif kind == "item":
            if keys(b, where, ["item"]) and keys(b["item"], f"{where}.item", ["title", "happened", "means", "todo", "tech"],
                                                 ["before"]):
                item = b["item"]
                for k in ("title", "happened", "means", "tech", *(["before"] if "before" in item else [])):
                    text(item[k], f"{where}.item.{k}")
                (texts if isinstance(item["todo"], list) else text)(item["todo"], f"{where}.item.todo")
        else:
            problems.append(f"{where}: one of h, p, ul, table, item")
    return problems


def read_report(path):
    try:
        report = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SystemExit(f"research: {path}: {e}") from e
    problems = report_problems(report)
    if problems:
        raise SystemExit("research: not a research report the page can draw:\n  " + "\n  ".join(problems[:30]))
    return report


def seal_report(report, public_key):
    """The report sealed as the analysis host seals an inspection's (inspect/analyze.py, sealed_output), as research."""
    analyze = analyze_module()
    try:
        return analyze.sealed_output("research", report, public_key.strip())
    except analyze.AgeError as e:
        raise SystemExit(f"research: {e}") from e
    except ValueError as e:
        raise SystemExit(f"research: not a key the inspection made: {e}") from e


FINDINGS = "findings.json"  # what `findings` writes into a folder `open` wrote, for `done` to delete with it
FINDINGS_NODE = "research"  # the name the checks are kept under, in a folder of their own that goes when they are done


def analyze_module():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "inspect"))
    import analyze

    return analyze


def findings(folder, lists_dir=None):
    """The checks an ordinary inspection makes, made again over what `open` wrote to the folder, for a research
    report's checklist: inspect/analyze.py's own code, run on this computer, so that the lists, the names it gives a
    connection and what counts as a lookup around Vessel are the analysis host's. The lists are downloaded into
    lists_dir where it lacks them, else into a folder that goes once the checks are done; their date is in each
    report (lists_at). Returns analyze.py's report for each device in the folder."""
    import tempfile

    analyze = analyze_module()
    names = sorted(path.name.removesuffix(".logs.json") for path in folder.glob("*.logs.json"))
    if not names:
        raise SystemExit(f"research: {folder} has no *.logs.json: open the research data into it first")
    before = analyze.HOME
    with tempfile.TemporaryDirectory() as home:
        try:
            analyze.HOME = Path(home)
            if lists_dir is not None:
                lists_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
                (analyze.HOME / "lists").symlink_to(lists_dir.resolve(), target_is_directory=True)
            # as fresh as the analysis host's, which downloads them every day
            at = analyze.lists_at()
            if at is None or at < dt.datetime.now(dt.UTC).timestamp() - 86400:
                failed = analyze.update_lists()
                if analyze.lists_at() is None:
                    raise SystemExit(f"research: lists not downloaded: {', '.join(failed)}")
            lists = analyze.load_lists()
            # in the order they were captured, as the analysis host took them: the lookups and timers carry over
            for name in names:
                logs = json.loads((folder / f"{name}.logs.json").read_bytes())
                logs = {log: logs.get(log) or [] for log in analyze.LOGS}
                capture = folder / f"{name}.pcap"
                if capture.is_file():
                    flows, totals, blocked = analyze.flow_bytes(capture), analyze.traffic(capture), analyze.blocked_answers(capture)
                else:
                    flows, totals, blocked = {}, {}, set()
                analyze.merge(FINDINGS_NODE, totals, {**logs, "blocked": blocked, "flows": flows}, lists)
            states = sorted((analyze.HOME / "state" / FINDINGS_NODE).glob("*.json"))
            return [analyze.report(FINDINGS_NODE, path.stem) for path in states]
        finally:
            analyze.HOME = before


def done(folder, also):
    """Delete what `open` wrote, and the report files given. Only a folder `open` marked: never one named by mistake."""
    if not (folder / OPENED_MARK).is_file():
        raise SystemExit(f"research: {folder} has no {OPENED_MARK}: not a folder research.py open wrote; delete it by hand")
    for path in also:
        if not path.is_file():
            raise SystemExit(f"research: {path} is not a file")
    count = sum(1 for p in folder.rglob("*") if p.is_file())
    shutil.rmtree(folder)
    for path in also:
        path.unlink()
    print(f"deleted {folder} ({count} files)" + "".join(f", {p}" for p in also), file=sys.stderr)


def hours(value):
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("hours of data: 1 or more")
    return n


def zone(value):
    """--tz: a time zone by its name in the IANA database."""
    try:
        return zoneinfo.ZoneInfo(value)
    except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError):
        raise argparse.ArgumentTypeError("a time zone, as Asia/Taipei") from None


def day(value):
    """--ended: the day the inspection ended, as the portal shows it."""
    try:
        return dt.date.fromisoformat(value).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError("a day: YYYY-MM-DD") from None


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("keygen").add_argument("--out", required=True)
    o = sub.add_parser("open")
    o.add_argument("--key", required=True)
    o.add_argument("--in", dest="source", required=True, type=Path)
    o.add_argument("--out", required=True, type=Path)
    sub.add_parser("table").add_argument("--dir", required=True, type=Path)
    fi = sub.add_parser("findings")
    fi.add_argument("--dir", required=True, type=Path)
    fi.add_argument("--lists", type=Path)
    fi.add_argument("--out", type=Path)
    sub.add_parser("check").add_argument("--in", dest="source", required=True, type=Path)
    se = sub.add_parser("seal")
    se.add_argument("--to", required=True)
    se.add_argument("--in", dest="source", required=True, type=Path)
    se.add_argument("--out", type=Path)
    dn = sub.add_parser("done")
    dn.add_argument("--dir", required=True, type=Path)
    dn.add_argument("--also", nargs="*", default=[], type=Path)
    df = sub.add_parser("diff")
    df.add_argument("--before", required=True, type=Path)
    df.add_argument("--after", required=True, type=Path)
    df.add_argument("--before-hours", type=hours)
    df.add_argument("--after-hours", type=hours)
    df.add_argument("--out", type=Path)
    bl = sub.add_parser("baseline").add_subparsers(dest="action", required=True)
    bm = bl.add_parser("make")
    bm.add_argument("--dir", required=True, type=Path)
    bm.add_argument("--to", required=True, nargs="+")
    bm.add_argument("--hours", type=hours)
    bm.add_argument("--out", type=Path)
    ls = sub.add_parser("lists")
    ls.add_argument("--out", required=True, type=Path)
    ic = sub.add_parser("ioc")
    ic.add_argument("--dir", required=True, type=Path)
    ic.add_argument("--lists", required=True, type=Path)
    ic.add_argument("--ended", type=day)
    ic.add_argument("--out", type=Path)
    ap = sub.add_parser("apps")
    ap.add_argument("--dir", required=True, type=Path)
    ap.add_argument("--report", required=True, type=Path)
    ap.add_argument("--out", type=Path)
    sv = sub.add_parser("services")
    sv.add_argument("--dir", required=True, type=Path)
    sv.add_argument("--report", type=Path)
    sv.add_argument("--tz", type=zone, default="Asia/Taipei")
    sv.add_argument("--out", type=Path)
    bo = bl.add_parser("open")
    bo.add_argument("--key", required=True)
    bo.add_argument("--in", dest="source", required=True, type=Path)
    bo.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    if args.cmd == "keygen":
        if args.out != "-":
            outside_repo(args.out, "the key")
        keygen(args.out)
    elif args.cmd == "check":
        report = read_report(args.source)
        items = sum(1 for b in report["blocks"] if "item" in b)
        print(f"a research report: {sum(1 for b in report['blocks'] if 'h' in b)} sections, {items} findings", file=sys.stderr)
    elif args.cmd == "seal":
        sealed = json.dumps(seal_report(read_report(args.source), args.to))
        if args.out:
            outside_repo(args.out, "the report")
            args.out.write_text(sealed + "\n")
        else:
            print(sealed)
    elif args.cmd == "done":
        done(args.dir, args.also)
    elif args.cmd == "diff":
        if args.out:
            outside_repo(args.out, "the comparison")
            with args.out.open("w", newline="") as f:
                write_diff(args.before, args.after, args.before_hours, args.after_hours, f)
        else:
            write_diff(args.before, args.after, args.before_hours, args.after_hours, sys.stdout)
    elif args.cmd == "baseline" and args.action == "make":
        if args.out:
            outside_repo(args.out, "the summary")
        summary = make_baseline(args.dir, args.hours)
        sealed = json.dumps(seal_baseline(summary, args.to))
        if args.out:
            args.out.write_text(sealed + "\n")
        else:
            print(sealed)
        print(f"a comparison summary: {len(summary['sites'])} sites, {summary['hours']} hours", file=sys.stderr)
    elif args.cmd == "baseline":
        outside_repo(args.out, "the summary")
        summary = open_baseline(read_key(args.key), args.source)
        args.out.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
        print(f"opened a comparison summary: {len(summary['sites'])} sites, {summary['hours']} hours", file=sys.stderr)
    elif args.cmd == "lists":
        outside_repo(args.out, "the lists")
        fetch_lists(args.out)
    elif args.cmd == "ioc":
        if args.out:
            outside_repo(args.out, "the screening")
            with args.out.open("w", newline="") as f:
                write_ioc(args.dir, args.lists, args.ended, f)
        else:
            write_ioc(args.dir, args.lists, args.ended, sys.stdout)
    elif args.cmd in ("apps", "services"):
        # as `findings`: into the folder `done` will delete, or one named, never a mark on a folder that has none
        if args.out is None and not (args.dir / OPENED_MARK).is_file():
            raise SystemExit(f"research: {args.dir} has no {OPENED_MARK}: name a folder with --out, outside any repository")
        out = args.out or args.dir
        outside_repo(out, "what the device reached")
        out.mkdir(parents=True, exist_ok=True, mode=0o700)
        if args.cmd == "apps":
            write_apps(args.dir, args.report, out)
        else:
            write_services(args.dir, args.report, args.tz, out)
    elif args.cmd == "table":
        print(f"destinations {len(write_table(args.dir))}", file=sys.stderr)
    elif args.cmd == "findings":
        # what the person's device did: next to the opened data, for `done` to delete with it, or where --out says,
        # outside any repository. Never a mark on a folder `open` did not write, which `done` would then delete
        out = args.out
        if out is None:
            if not (args.dir / OPENED_MARK).is_file():
                raise SystemExit(f"research: {args.dir} has no {OPENED_MARK}: name a file with --out, outside any repository")
            out = args.dir / FINDINGS
        outside_repo(out, "the findings")
        if args.lists is not None:
            outside_repo(args.lists, "the lists")
        reports = findings(args.dir, args.lists)
        out.write_text(json.dumps(reports, indent=1, ensure_ascii=False) + "\n")
        print(f"devices {len(reports)}; " + "; ".join(
            f"{r['address']}: " + ", ".join(f"{c['id']} {c['count']}" for c in r.get("checks", [])) for r in reports)
            + f"; written to {out}", file=sys.stderr)
    else:
        outside_repo(args.out, "what the key opens")
        open_dir(read_key(args.key), args.source, args.out)


if __name__ == "__main__":
    main()
