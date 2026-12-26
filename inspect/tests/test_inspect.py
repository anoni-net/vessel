import asyncio
import base64
import csv
import io
import json
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import analyze
import recv

# other tests swap analyze.zeek_logs for a stand-in; this is the real one
ZEEK_LOGS = analyze.zeek_logs

T0 = 1794220032


def ip(src, dst, size):
    a = bytes(map(int, src.split(".")))
    b = bytes(map(int, dst.split(".")))
    return bytes([0x45, 0]) + struct.pack(">H", size) + bytes(5) + bytes([6]) + bytes(2) + a + b


def segment(src, sport, dst, dport, size, proto=6, fragment=0):
    """The start of a TCP or UDP packet as the node cuts it: the IP header with the length of the whole, and the ports."""
    head = bytes([0x45, 0]) + struct.pack(">HHHBBH", size, 0, fragment, 64, proto, 0)
    return head + bytes(map(int, src.split("."))) + bytes(map(int, dst.split("."))) + struct.pack(">HH", sport, dport)


def nflog(packet):
    body = struct.pack("<HH", 4 + len(packet), 9) + packet
    return bytes([2, 0, 0, 42]) + body


def pcap(link, records):
    out = struct.pack("<IHHiIII", 0xa1b2c3d4, 2, 4, 0, 0, 262144, link)
    for ts, data in records:
        out += struct.pack("<IIII", ts, 0, len(data), len(data)) + data
    return out


# age 1.3.0 or later, for the post-quantum keys: CI installs 1.4.0 and checks its version before the tests
AGE = shutil.which("age")
AGE_KEYGEN = shutil.which("age-keygen")
needs_age = unittest.skipUnless(AGE and AGE_KEYGEN, "needs age and age-keygen 1.3.0 or later")


def age_keypair():
    """(identity, public key) of a new post-quantum age key."""
    identity = subprocess.run([AGE_KEYGEN, "-pq"], capture_output=True, text=True, check=True).stdout
    public = subprocess.run([AGE_KEYGEN, "-y"], input=identity, capture_output=True, text=True, check=True).stdout.strip()
    return identity, public


def age_open(identity, sealed):
    """What a browser or a maintainer does with an age file: open it with the identity."""
    with tempfile.NamedTemporaryFile(suffix=".age") as f:
        f.write(sealed)
        f.flush()
        return subprocess.run([AGE, "--decrypt", "-i", "-", f.name], input=identity.encode(), capture_output=True,
                              check=True).stdout


def old_age(folder, version="v1.2.1"):
    """A stand-in age that is too old for post-quantum keys."""
    path = Path(folder) / "age"
    path.write_text(f"#!/bin/sh\necho {version}\n")
    path.chmod(0o755)
    return str(path)


def logs(**kw):
    return {name: kw.get(name, []) for name in ("conn", "dns", "ssl", "quic", "http")}


def dns(query, ts=T0, rcode="NOERROR", who="10.8.1.3"):
    return {"ts": ts, "id.orig_h": who, "query": query, "rcode_name": rcode}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        analyze.HOME = recv.HOME = Path(self.tmp.name)
        analyze.EXCLUDE = analyze.HOME / "exclude.txt"
        analyze.EXCLUDE.write_text("# why\nshared.example\n")
        (analyze.HOME / "lists").mkdir()
        (analyze.HOME / "lists" / "stalkerware.txt").write_text("0.0.0.0 tracker.example\n0.0.0.0 shared.example\n")
        (analyze.HOME / "lists" / "malware.txt").write_text("bad.example CNAME .\n")
        (analyze.HOME / "lists" / "cti.txt").write_text("evil.example\n")
        (analyze.HOME / "lists" / "ads.txt").write_text("ad.example CNAME .\n")
        (analyze.HOME / "lists" / "stalkerware-apps.csv").write_text("type,indicator,app\n")
        (analyze.HOME / "lists" / "spyware.csv").write_text(
            "type,indicator,app\ndomain,spy.example,FakeGroup Spy\ndomain,shared.example,FakeGroup Spy\nipv4,203.0.113.99,OtherSpy\n")
        (analyze.HOME / "lists" / "doh.txt").write_text(
            "$TTL 3600\n@ SOA localhost. root.localhost. 1 2 3 4 5\n  NS  localhost.\n; a comment\n"
            "doh.example CNAME .\n*.doh.example CNAME .\ndoh.dns.apple.com CNAME .\nmask.icloud.com CNAME .\n")
        (analyze.HOME / "lists" / "doh-ips.txt").write_text("# a comment\n192.0.2.53\n17.132.82.11\n2001:db8::53\n")
        # dynamic DNS and hosting that is often abused: empty unless a test fills them
        for name in ("dyndns.txt", "hoster.txt"):
            (analyze.HOME / "lists" / name).write_text("; nothing listed\n")
        self.lists = analyze.load_lists()
        # a batch stops the Zeek containers that are running: not the ones of the machine the tests run on
        self.stop_zeek = analyze.stop_zeek
        stop = mock.patch.object(analyze, "stop_zeek")
        self.stopped = stop.start()
        self.addCleanup(stop.stop)

    def tearDown(self):
        self.tmp.cleanup()


class Traffic(Base):
    def write(self, link, records):
        path = analyze.HOME / "t.pcap"
        path.write_bytes(pcap(link, records))
        return analyze.traffic(path)

    def test_header_length_counts_even_when_the_packet_was_cut(self):
        cut = ip("10.8.1.3", "1.1.1.1", 1400)[:28]
        hour = analyze.hour_of(T0)
        self.assertEqual(self.write(239, [(T0, nflog(cut))])[("10.8.1.3", hour)], [1400, 0])

    def test_direction_goes_by_the_device(self):
        got = self.write(101, [(T0, ip("10.8.1.3", "1.1.1.1", 100)), (T0, ip("1.1.1.1", "10.8.1.3", 900))])
        self.assertEqual(got[("10.8.1.3", analyze.hour_of(T0))], [100, 900])

    def test_the_nodes_own_addresses_are_not_devices(self):
        got = self.write(101, [(T0, ip("10.8.1.1", "10.8.1.3", 300))])
        self.assertEqual(list(got), [("10.8.1.3", analyze.hour_of(T0))])

    def flows(self, records):
        path = analyze.HOME / "f.pcap"
        path.write_bytes(pcap(239, [(T0, nflog(r)) for r in records]))
        return analyze.flow_bytes(path)

    def test_a_connection_counts_its_cut_packets_by_their_headers_both_ways(self):
        got = self.flows([segment("10.8.1.3", 50000, "1.1.1.1", 443, 52), segment("1.1.1.1", 443, "10.8.1.3", 50000, 4912),
                          segment("1.1.1.1", 443, "10.8.1.3", 50000, 1280)])
        self.assertEqual(got, {(6, ("1.1.1.1", 443), ("10.8.1.3", 50000)): {"10.8.1.3": 52, "1.1.1.1": 6192}})
        row = {"proto": "tcp", "id.orig_h": "10.8.1.3", "id.orig_p": 50000, "id.resp_h": "1.1.1.1", "id.resp_p": 443}
        self.assertIn(analyze.row_flow(row), got)

    def test_udp_on_the_same_ports_is_another_flow_and_later_fragments_and_icmp_are_not_counted(self):
        got = self.flows([segment("10.8.1.3", 50000, "1.1.1.1", 443, 100), segment("10.8.1.3", 50000, "1.1.1.1", 443, 200, 17),
                          segment("10.8.1.3", 50000, "1.1.1.1", 443, 300, 17, fragment=185),
                          segment("10.8.1.3", 0, "1.1.1.1", 0, 84, 1)])
        self.assertEqual(sorted((k[0], dict(v)) for k, v in got.items()), [(6, {"10.8.1.3": 100}), (17, {"10.8.1.3": 200})])


class Checks(Base):
    def run_one(self, **kw):
        analyze.merge("n1", {("10.8.1.3", analyze.hour_of(T0)): [10, 20]}, logs(**kw), self.lists)
        return analyze.report("n1", "10.8.1.3")

    def test_a_stalkerware_name_is_a_threat_and_marks_the_hour(self):
        r = self.run_one(dns=[dns("api.tracker.example")])
        self.assertEqual(r["findings"][0]["severity"], "threat")
        self.assertEqual(r["findings"][0]["name"], "tracker.example")
        self.assertEqual(r["hours"][0]["mark"], "x")

    def test_the_subdomains_of_a_listed_name_are_one_line(self):
        r = self.run_one(dns=[dns(f"x{i}.cdn.tracker.example", ts=T0 + 60 * i) for i in range(500)])
        self.assertEqual(len(r["findings"]), 1)
        self.assertEqual((r["findings"][0]["name"], r["findings"][0]["count"]), ("tracker.example", 500))

    def test_a_report_lists_the_most_frequent_of_each_kind_and_counts_all_of_them(self):
        (analyze.HOME / "lists" / "cti.txt").write_text("".join(f"e{i}.example\n" for i in range(40)))
        (analyze.HOME / "lists" / "malware.txt").write_text("".join(f"m{i}.example\n" for i in range(3)))
        self.lists = analyze.load_lists()
        queries = [dns(f"e{i}.example", ts=T0 + 60 * j) for i in range(40) for j in range(i + 1)] + [dns("m0.example")]
        r = self.run_one(dns=queries)
        cti = [f for f in r["findings"] if f["kind"] == "cti"]
        self.assertEqual(len(cti), analyze.MAX_FINDINGS)
        self.assertEqual((cti[0]["name"], cti[-1]["name"]), ("e39.example", "e10.example"))
        self.assertEqual(r["more"], {"cti": 10})
        self.assertEqual({c["id"]: c["count"] for c in r["checks"]}["cti"], sum(range(1, 41)))
        self.assertEqual(len([f for f in r["findings"] if f["kind"] == "malware"]), 1)

    def test_other_lists_ask_for_a_check(self):
        r = self.run_one(ssl=[{"ts": T0, "id.orig_h": "10.8.1.3", "server_name": "bad.example"}])
        self.assertEqual((r["findings"][0]["severity"], r["findings"][0]["how"]), ("check", "SNI"))
        self.assertEqual(r["hours"][0]["mark"], "!")

    def test_excluded_names_do_not_count(self):
        self.assertEqual(self.run_one(dns=[dns("shared.example")])["findings"], [])

    def test_a_name_is_not_matched_by_its_tail_of_letters(self):
        self.assertEqual(self.run_one(dns=[dns("nottracker.example")])["findings"], [])

    def test_dns_to_someone_else_is_a_bypass_and_to_the_node_is_not(self):
        conn = [{"ts": T0, "id.orig_h": "10.8.1.3", "id.resp_h": "8.8.8.8", "id.resp_p": 53},
                {"ts": T0, "id.orig_h": "10.8.1.3", "id.resp_h": "10.8.1.1", "id.resp_p": 53}]
        r = self.run_one(conn=conn)
        self.assertEqual([c["count"] for c in r["checks"] if c["id"] == "bypass_dns"], [1])

    def bypasses(self, **kw):
        return next(c["count"] for c in self.run_one(**kw)["checks"] if c["id"] == "bypass_dns")

    def test_a_connection_to_an_encrypted_dns_server_is_a_bypass_once(self):
        tls = {"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "id.resp_h": "192.0.2.53", "id.resp_p": 443, "server_name": "dns.doh.example"}
        conn = [{"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "id.resp_h": "192.0.2.53", "id.resp_p": 443}]
        # by its name, and not again by its address or for the same connection seen twice
        self.assertEqual(self.bypasses(ssl=[tls], quic=[tls], conn=conn), 1)

    def test_it_marks_the_hour_and_names_no_site(self):
        tls = {"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "server_name": "doh.example"}
        r = self.run_one(ssl=[tls])
        self.assertEqual(r["findings"], [{"severity": "check", "kind": "bypass_dns", "count": 1, "hours": [analyze.hour_of(T0)], "last": T0}])
        self.assertEqual(r["hours"][0]["mark"], "!")
        self.assertNotIn("doh.example", json.dumps(r) + (analyze.HOME / "state" / "n1" / "10.8.1.3.json").read_text())

    def test_the_hours_of_lookups_around_vessel_are_not_in_a_leaders_summary(self):
        self.run_one(ssl=[{"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "server_name": "doh.example"}])
        s = analyze.summary("n1", "10.8.1.3")
        self.assertEqual(s["kinds"], [{"kind": "bypass_dns", "severity": "check"}])
        self.assertNotIn(analyze.hour_of(T0), json.dumps(s))

    def old_state(self, **change):
        """The state as it was kept before the hours of lookups around Vessel: a count, and the hour marked."""
        path = analyze.state_path("n1", "10.8.1.3")
        old = json.loads(path.read_text())
        del old["bypass_hours"], old["bypass_last"], old["bypass_filled"]
        old.update(change)
        path.write_text(json.dumps(old))
        return path

    def test_a_state_from_before_the_hours_of_lookups_around_vessel_finds_them_in_its_marks(self):
        self.run_one(ssl=[{"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "server_name": "doh.example"}])
        path = self.old_state()
        # the hour it marked is the lookup's, so there is something to draw; when the last one was is not known
        self.assertEqual(analyze.report("n1", "10.8.1.3")["findings"],
                         [{"severity": "check", "kind": "bypass_dns", "count": 1, "hours": [analyze.hour_of(T0)]}])
        # the next capture adds its own hour and the time, and the state is not searched again
        later = T0 + 5 * 3600
        self.run_one(ssl=[{"ts": later, "uid": "C2", "id.orig_h": "10.8.1.3", "server_name": "doh.example"}])
        self.assertEqual(analyze.report("n1", "10.8.1.3")["findings"],
                         [{"severity": "check", "kind": "bypass_dns", "count": 2, "hours": [analyze.hour_of(T0), analyze.hour_of(later)], "last": later}])
        self.assertIs(json.loads(path.read_text())["bypass_filled"], True)

    def test_an_hour_marked_for_a_listed_site_is_not_taken_for_a_lookup_around_vessel(self):
        site = T0 + 3 * 3600
        self.run_one(ssl=[{"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "server_name": "doh.example"}],
                     dns=[{"ts": site, "id.orig_h": "10.8.1.3", "query": "bad.example", "rcode_name": "NOERROR"}])
        state = json.loads(analyze.state_path("n1", "10.8.1.3").read_text())
        self.assertEqual(state["marks"], {analyze.hour_of(T0): "!", analyze.hour_of(site): "!"})
        self.old_state()
        bypass = analyze.report("n1", "10.8.1.3")["findings"][-1]
        self.assertEqual((bypass["kind"], bypass["hours"]), ("bypass_dns", [analyze.hour_of(T0)]))

    def test_a_state_with_no_lookups_around_vessel_gets_no_hours_from_its_marks(self):
        self.run_one(dns=[{"ts": T0, "id.orig_h": "10.8.1.3", "query": "bad.example", "rcode_name": "NOERROR"}])
        # a site that is no longer in the state leaves its mark behind: with no lookup counted, it is not one
        self.old_state(hits={})
        self.assertEqual(analyze.report("n1", "10.8.1.3")["findings"], [])
        self.run_one(ssl=[{"ts": T0 + 7200, "uid": "C1", "id.orig_h": "10.8.1.3", "server_name": "doh.example"}])
        self.assertEqual(analyze.report("n1", "10.8.1.3")["findings"][-1]["hours"], [analyze.hour_of(T0 + 7200)])

    def test_an_address_of_one_counts_only_without_a_name(self):
        conn = [{"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "id.resp_h": "192.0.2.53", "id.resp_p": 443},
                {"ts": T0, "uid": "C2", "id.orig_h": "10.8.1.3", "id.resp_h": "192.0.2.53", "id.resp_p": 443},
                {"ts": T0, "uid": "C3", "id.orig_h": "10.8.1.3", "id.resp_h": "192.0.2.53", "id.resp_p": 8443},
                {"ts": T0, "uid": "C4", "id.orig_h": "10.8.1.3", "id.resp_h": "192.0.2.54", "id.resp_p": 443}]
        # C2 asked for a site that shares the address; C3 is another port, C4 another address
        site = {"ts": T0, "uid": "C2", "id.orig_h": "10.8.1.3", "server_name": "blog.example"}
        self.assertEqual(self.bypasses(conn=conn, ssl=[site]), 1)

    def test_apples_own_resolvers_and_private_relay_are_not_a_bypass(self):
        rows = [{"ts": T0, "uid": f"C{i}", "id.orig_h": "10.8.1.3", "server_name": name}
                for i, name in enumerate(["doh.dns.apple.com", "mask.icloud.com", "a.mask.icloud.com"])]
        conn = [{"ts": T0, "uid": "C9", "id.orig_h": "10.8.1.3", "id.resp_h": "17.132.82.11", "id.resp_p": 443}]
        self.assertEqual(self.bypasses(ssl=rows, conn=conn), 0)

    def test_without_the_list_of_servers_only_the_dns_ports_count(self):
        (analyze.HOME / "lists" / "doh.txt").unlink()
        (analyze.HOME / "lists" / "doh-ips.txt").unlink()
        self.lists = analyze.load_lists()
        tls = {"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "server_name": "doh.example"}
        conn = [{"ts": T0, "uid": "C2", "id.orig_h": "10.8.1.3", "id.resp_h": "192.0.2.53", "id.resp_p": 443},
                {"ts": T0, "uid": "C3", "id.orig_h": "10.8.1.3", "id.resp_h": "192.0.2.53", "id.resp_p": 853}]
        self.assertEqual(self.bypasses(ssl=[tls], conn=conn), 1)

    def test_a_name_the_nodes_lists_stopped_is_not_a_name_that_does_not_exist(self):
        rows = [dns("blocked.example", rcode="NXDOMAIN"), dns("gone.example", rcode="NXDOMAIN"), dns("a.example")]
        analyze.merge("n1", {("10.8.1.3", analyze.hour_of(T0)): [10, 20]},
                      {**logs(dns=rows), "blocked": {("10.8.1.3", "blocked.example")}}, self.lists)
        r = analyze.report("n1", "10.8.1.3")
        self.assertEqual((r["dns"]["total"], r["dns"]["nx_share"]), (3, 1 / 3))

    def test_a_name_on_a_list_still_counts_when_the_node_stopped_it(self):
        rows = [dns("api.tracker.example", rcode="NXDOMAIN")]
        analyze.merge("n1", {("10.8.1.3", analyze.hour_of(T0)): [10, 20]},
                      {**logs(dns=rows), "blocked": {("10.8.1.3", "api.tracker.example")}}, self.lists)
        r = analyze.report("n1", "10.8.1.3")
        self.assertEqual(r["findings"][0]["name"], "tracker.example")
        self.assertEqual(r["dns"]["nx_share"], 0)

    def test_the_name_the_ad_list_points_to_is_not_counted(self):
        r = self.run_one(dns=[dns("blocked.vessel", rcode="NXDOMAIN"), dns("a.example")])
        self.assertEqual(r["dns"]["nx_share"], 0)
        self.assertEqual(r["dns"]["total"], 1)

    def test_shares(self):
        r = self.run_one(dns=[dns("ad.example"), dns("x.example", rcode="NXDOMAIN"), dns("a.example"), dns("b.example")])
        self.assertEqual((r["dns"]["ads_share"], r["dns"]["nx_share"]), (0.25, 0.25))

    def test_the_sites_visited_are_not_in_the_state_or_the_report(self):
        r = self.run_one(dns=[dns("private-site.example")], ssl=[{"ts": T0, "id.orig_h": "10.8.1.3", "server_name": "secret.example"}])
        text = json.dumps(r) + analyze.state_path("n1", "10.8.1.3").read_text()
        self.assertNotIn("private-site", text)
        self.assertNotIn("secret.example", text)

    def test_the_hours_stay_in_utc(self):
        two_am = 1794247200  # 18:00 UTC, 02:00 in Taipei: the reader's browser puts it on the reader's clock
        analyze.merge("n1", {("10.8.1.3", analyze.hour_of(two_am)): [30, 70]}, logs(), self.lists)
        r = analyze.report("n1", "10.8.1.3")
        self.assertEqual([h["hour"] for h in r["hours"]], ["2026-11-09T18"])
        self.assertNotIn("idle_share", r)

    def test_connections_without_encryption_are_counted_once_each_and_not_where_they_went(self):
        rows = [{"ts": T0, "id.orig_h": "10.8.1.3", "uid": "C1", "host": "news.example", "uri": "/"},
                {"ts": T0 + 1, "id.orig_h": "10.8.1.3", "uid": "C1", "host": "news.example", "uri": "/style.css"},
                {"ts": T0 + 2, "id.orig_h": "10.8.1.3", "uid": "C2", "host": "shop.example:8080", "uri": "/"},
                {"ts": T0 + 3, "id.orig_h": "10.8.1.4", "uid": "C3", "host": "news.example", "uri": "/"}]
        r = self.run_one(http=rows)
        self.assertEqual(r["plain"], 2)
        text = json.dumps(r) + analyze.state_path("n1", "10.8.1.3").read_text()
        self.assertNotIn("news.example", text)
        self.assertNotIn("shop.example", text)
        self.assertNotIn("plain", json.dumps(analyze.summary("n1", "10.8.1.3")))

    def test_what_the_system_sends_without_encryption_by_design_is_not_counted(self):
        rows = [{"ts": T0, "id.orig_h": "10.8.1.3", "uid": f"C{i}", "host": host, "uri": uri} for i, (host, uri) in enumerate([
            ("ocsp.apple.com", "/ocsp04-apple"), ("ocsp2.digicert.com", "/"), ("crl3.digicert.com", "/x.crl"),
            ("r11.o.lencr.org", "/"), ("c.pki.goog", "/r/r1.crl"), ("captive.apple.com", "/hotspot-detect.html"),
            ("connectivitycheck.gstatic.com", "/generate_204"), ("www.google.com", "/generate_204?x=1"),
            ("www.msftconnecttest.com", "/connecttest.txt"),
            ("ocspsite.example", "/"), ("notpki.goog.example", "/"), ("[2001:db8::1]", "/"), (None, "/")])]
        self.assertEqual(self.run_one(http=rows)["plain"], 4)

    def test_no_connection_without_encryption_is_none(self):
        self.assertEqual(self.run_one(dns=[dns("a.example")])["plain"], 0)

    def test_a_state_from_before_they_were_counted_does_not_say(self):
        self.run_one(dns=[dns("a.example")])
        path = analyze.state_path("n1", "10.8.1.3")
        old = json.loads(path.read_text())
        del old["plain"]
        path.write_text(json.dumps(old))
        r = self.run_one(http=[{"ts": T0, "id.orig_h": "10.8.1.3", "uid": "C1", "host": "news.example", "uri": "/"}])
        self.assertNotIn("plain", r)

    def test_connections_on_an_old_tls_are_counted_once_each_and_not_where_they_went(self):
        rows = [{"ts": T0, "id.orig_h": "10.8.1.3", "uid": f"C{i}", "server_name": f"old{i}.example", "version": v}
                for i, v in enumerate(["TLSv10", "TLSv11", "SSLv3", "TLSv12", "TLSv13", "DTLSv10", None])]
        rows += [{**rows[0], "ts": T0 + 1}, {**rows[0], "id.orig_h": "10.8.1.4", "uid": "C9"}]
        r = self.run_one(ssl=rows)
        self.assertEqual(r["old_tls"], 3)
        text = json.dumps(r) + analyze.state_path("n1", "10.8.1.3").read_text()
        self.assertNotIn("old0.example", text)
        self.assertNotIn("old_tls", json.dumps(analyze.summary("n1", "10.8.1.3")))

    def test_no_old_tls_is_none_and_a_state_from_before_does_not_say(self):
        self.assertEqual(self.run_one(dns=[dns("a.example")])["old_tls"], 0)
        path = analyze.state_path("n1", "10.8.1.3")
        old = json.loads(path.read_text())
        del old["old_tls"]
        path.write_text(json.dumps(old))
        self.assertNotIn("old_tls", self.run_one(ssl=[{"ts": T0, "id.orig_h": "10.8.1.3", "uid": "C1", "version": "TLSv10"}]))

    def ads_traffic(self, flows=None, **kw):
        analyze.merge("n1", {("10.8.1.3", analyze.hour_of(T0)): [600, 400]}, {**logs(**kw), "flows": flows}, self.lists)
        return analyze.report("n1", "10.8.1.3")

    @staticmethod
    def conn(uid, ip, up, down, who="10.8.1.3"):
        return {"ts": T0, "id.orig_h": who, "uid": uid, "id.resp_h": ip, "id.resp_p": 443, "orig_ip_bytes": up, "resp_ip_bytes": down}

    def test_the_traffic_to_ad_services_is_a_share_of_all(self):
        r = self.ads_traffic(
            ssl=[{"ts": T0, "id.orig_h": "10.8.1.3", "uid": "C1", "server_name": "cdn.ad.example"},
                 {"ts": T0, "id.orig_h": "10.8.1.3", "uid": "C2", "server_name": "news.example"}],
            http=[{"ts": T0, "id.orig_h": "10.8.1.3", "uid": "C3", "host": "ad.example:8080", "uri": "/"}],
            # by the address a lookup in the same capture answered with
            dns=[{**dns("pixel.ad.example"), "answers": ["track.cdn.example", "198.51.100.9"]}],
            conn=[self.conn("C1", "198.51.100.1", 100, 50), self.conn("C2", "198.51.100.2", 300, 300),
                  self.conn("C3", "198.51.100.3", 20, 30), self.conn("C4", "198.51.100.9", 25, 25),
                  self.conn("C5", "198.51.100.4", 40, 40), self.conn("C6", "198.51.100.9", 999, 999, who="10.8.1.4")])
        self.assertEqual(r["ads_traffic_share"], 0.25)
        self.assertNotIn("ads_traffic", json.dumps(analyze.summary("n1", "10.8.1.3")))

    def test_the_traffic_to_ad_services_comes_from_the_packets_not_zeeks_counts(self):
        # Zeek's counts leave out the packets the node cut to their start: 10 bytes here, 200 in the headers
        path = analyze.HOME / "f.pcap"
        path.write_bytes(pcap(239, [(T0, nflog(segment("10.8.1.3", 50000, "198.51.100.1", 443, 50))),
                                    (T0, nflog(segment("198.51.100.1", 443, "10.8.1.3", 50000, 150)))]))
        row = {**self.conn("C1", "198.51.100.1", 5, 5), "proto": "tcp", "id.orig_p": 50000}
        ssl = [{"ts": T0, "id.orig_h": "10.8.1.3", "uid": uid, "server_name": "cdn.ad.example"} for uid in ("C1", "C2")]
        # the port used again within the capture: Zeek has two rows, the packets are one flow and count once
        r = self.ads_traffic(ssl=ssl, conn=[row, {**row, "uid": "C2"}], flows=analyze.flow_bytes(path))
        self.assertEqual(r["ads_traffic_share"], 0.2)

    def test_no_traffic_to_ad_services_is_none_and_a_state_from_before_does_not_say(self):
        self.assertEqual(self.ads_traffic(conn=[self.conn("C1", "198.51.100.1", 100, 50)])["ads_traffic_share"], 0)
        path = analyze.state_path("n1", "10.8.1.3")
        old = json.loads(path.read_text())
        del old["ads_bytes"]
        path.write_text(json.dumps(old))
        self.assertNotIn("ads_traffic_share", self.ads_traffic(conn=[self.conn("C1", "198.51.100.1", 100, 50)]))

    def reached(self, *names, at=T0, up=100, who="10.8.1.3"):
        """The traffic part of a report on connections to these names (None: no name seen), `up` bytes up and 100 down each."""
        rows = [{**self.conn(f"C{i}-{at}", f"198.51.100.{i + 1}", up, 100, who=who), "ts": at, "proto": "tcp", "id.orig_p": 50000 + i}
                for i in range(len(names))]
        ssl = [{"ts": at, "id.orig_h": who, "uid": r["uid"], "server_name": n} for r, n in zip(rows, names, strict=True) if n]
        analyze.merge("n1", {(who, analyze.hour_of(at)): [up * len(names), 100 * len(names)]}, logs(conn=rows, ssl=ssl), self.lists)
        return analyze.report("n1", who)["traffic"]

    def test_the_services_and_the_sites_a_device_reached(self):
        self.reached("obs.line-scdn.net", "gateway.line.me", "www.esunbank.com.tw", "a.unknown.example", "b.unknown.example")
        got = self.reached("gateway.line.me", at=T0 + 7200)
        line, bank = got["services"]
        self.assertEqual(line, {"name": "LINE", "kind": "messaging", "domains": ["line-scdn.net", "line.me"], "count": 3, "up": 300,
                                "down": 300, "hours": 2, "first": T0, "last": T0 + 7200})
        # the name in the other languages, where it is not the same
        self.assertEqual((bank["name"], bank["en"], bank["cn"], bank["kind"]), ("玉山銀行", "E.SUN Bank", "玉山银行", "finance"))
        # a name nobody has looked up is its registered domain, and not the whole name
        self.assertEqual([(r["name"], r["count"]) for r in got["sites"]], [("unknown.example", 2)])
        self.assertNotIn("a.unknown", json.dumps(got) + analyze.state_path("n1", "10.8.1.3").read_text())
        self.assertEqual(got["kinds"], {"messaging": 0.5, "finance": 0.167})
        self.assertNotIn("more", got)

    def test_everything_reached_adds_up_to_the_connections(self):
        self.lists["ads"] = {"log.shopee.tw"}
        got = self.reached("line.me", "log.shopee.tw", "cf.shopee.tw", "x.cloudfront.net", "one.example", None, "203.0.113.7", up=50)
        rows = [*got["services"], *got["sites"], got["unnamed"]]
        self.assertEqual([sum(r[k] for r in rows) for k in ("count", "up", "down")], [7, 350, 700])
        self.assertEqual({r["name"] for r in got["sites"]}, {"one.example", "203.0.113.7"})
        # a service's names on the ad list are its traffic, and ads in the kinds
        self.assertEqual(next(r["up"] for r in got["services"] if r["name"] == "蝦皮購物"), 100)
        self.assertEqual(got["kinds"], {"ads": 0.143, "hosting": 0.143, "messaging": 0.143, "shopping": 0.143})

    def test_the_companies_sent_the_most_are_named_and_the_others_are_one_sum(self):
        got = self.reached("events.appsflyersdk.com", "t.appsflyer.com", "api3.siftscience.com", "o1.ingest.sentry.io", "api.amplitude.com",
                           "app.adjust.com", "api.mixpanel.com", "cdn.ad.example")
        self.assertEqual(got["kinds"], {"ads": 1})
        self.assertEqual(got["companies"], [{"name": "AppsFlyer", "up": 200}] + [{"name": n, "up": 100} for n in ("Adjust", "Amplitude", "Mixpanel", "Sentry")])
        self.assertEqual(got["others"], 200)

    def test_a_connection_longer_than_a_capture_keeps_its_site_and_is_one(self):
        self.reached("r1.googlevideo.com")
        # the same connection in the captures after, without its handshake, and one never seen with a name
        self.reached(None, at=T0 + 300)
        got = self.reached(None, None, at=T0 + 600)
        self.assertEqual((got["services"][0]["name"], got["services"][0]["count"], got["services"][0]["up"]), ("YouTube", 1, 300))
        self.assertEqual(got["unnamed"], {"count": 1, "up": 100, "down": 100})
        kept = json.loads(analyze.state_path("n1", "10.8.1.3").read_text())
        self.assertEqual([f[0] for f in kept["flows"].values()], ["googlevideo.com"])
        self.assertTrue(all(len(tag) == 32 for tag in kept["flows"]))
        self.assertNotIn("198.51.100", json.dumps(kept))
        # forgotten an hour after it was last seen: a port used again later is another connection
        self.reached("x.example", at=T0 + 600 + analyze.FLOW_SECONDS)
        self.assertEqual(self.reached(None, at=T0 + 700 + analyze.FLOW_SECONDS)["services"][0]["up"], 300)

    def test_what_a_device_sends_as_a_name_is_kept_only_if_it_is_one(self):
        got = self.reached("<script>.example", "a b.example", "x" * 80, "=1+1", "printer.local")
        self.assertEqual((got["services"], got["sites"], got["unnamed"]["count"]), ([], [], 5))
        for name, site in (("WWW.Example.COM.TW.", "example.com.tw"), ("a.b.example", "b.example"), ("notline.me", "notline.me"),
                           ("mail.google.com", "mail.google.com"), ("www.google.com", "google.com")):
            self.assertEqual(analyze.site_of(name, self.lists[analyze.SERVICES]), site)

    def test_the_local_network_and_the_resolver_are_not_places_reached(self):
        rows = [self.conn("C1", "192.168.1.5", 10, 10), self.conn("C2", "10.8.1.1", 10, 10)]
        analyze.merge("n1", {}, logs(conn=rows), self.lists)
        self.assertEqual(analyze.report("n1", "10.8.1.3")["traffic"], {"kinds": {}, "companies": [], "others": 0, "services": [], "sites": []})

    def test_a_long_list_of_sites_says_how_many_more(self):
        with mock.patch.object(analyze, "SITES_LISTED", 2), mock.patch.object(analyze, "SITES_MAX", 4):
            got = self.reached(*(f"site{i}.example" for i in range(6)))
        self.assertEqual((len(got["sites"]), got["more"]), (2, {"sites": 2, "count": 2, "up": 200, "down": 200}))
        self.assertEqual(got["unnamed"]["count"], 2)

    def test_an_inspection_from_before_has_no_sites(self):
        self.reached("line.me")
        path = analyze.state_path("n1", "10.8.1.3")
        old = json.loads(path.read_text())
        for k in ("sites", "flows"):
            del old[k]
        path.write_text(json.dumps(old))
        self.assertIsNone(analyze.load_state("n1", "10.8.1.3")["sites"])
        analyze.merge("n1", {}, logs(conn=[self.conn("C9", "198.51.100.1", 1, 1)]), self.lists)
        self.assertNotIn("traffic", analyze.report("n1", "10.8.1.3"))

    def test_a_broken_table_of_services_does_not_stop_the_lists(self):
        broken = analyze.HOME / "services.csv"
        for text in (b"domain,service\nline.me,LINE\n", b"domain,category,company\n\xff\xfe", b""):
            broken.write_bytes(text)
            with self.subTest(text=text), mock.patch.object(analyze, "SERVICES_FILES", (broken,)), redirect_stderr(io.StringIO()) as said:
                self.lists = analyze.load_lists()
                self.assertEqual((self.lists[analyze.SERVICES], analyze.status()["services"]), ({}, 0))
                analyze.clear("n1", "10.8.1.3")
                analyze.merge("n1", {}, logs(dns=[dns("tracker.example")]), self.lists)
                self.assertEqual([f["name"] for f in analyze.report("n1", "10.8.1.3")["findings"]], ["tracker.example"])
                # what was reached is still listed, by its domain
                self.assertEqual([r["name"] for r in self.reached("gateway.line.me")["sites"]], ["line.me"])
                self.assertNotIn("line.me", said.getvalue())
        self.assertGreater(analyze.status()["services"], 400)

    def test_a_leaders_summary_has_nothing_of_what_was_reached(self):
        self.reached("t.appsflyer.com", "line.me", "one.example")
        text = json.dumps(analyze.summary("n1", "10.8.1.3"))
        for word in ("traffic", "AppsFlyer", "LINE", "example", "messaging"):
            self.assertNotIn(word, text)

    @staticmethod
    def tcp(ip, port, state="SF", who="10.8.1.3", proto="tcp"):
        return {"ts": T0, "id.orig_h": who, "uid": f"{ip}:{port}:{state}", "id.resp_h": ip, "id.resp_p": port,
                "proto": proto, "conn_state": state}

    def test_how_the_connections_went_is_counted_and_not_where_they_went(self):
        rows = [self.tcp("198.51.100.1", 443), self.tcp("198.51.100.2", 6881), self.tcp("198.51.100.3", 22),
                self.tcp("198.51.100.4", 4444, "S0"), self.tcp("198.51.100.5", 443, "REJ"), self.tcp("198.51.100.6", 25565, "OTH"),
                # UDP to any port is calls and games: not counted
                self.tcp("198.51.100.7", 40000, "SF", proto="udp"),
                # to a local network, whatever came of it; the shared space, link-local and multicast are not
                self.tcp("192.168.1.20", 8009, "S0"), self.tcp("10.8.1.7", 80, "REJ"), self.tcp("172.20.0.1", 53, "SF", proto="udp"),
                self.tcp("100.100.100.100", 53, "SF", proto="udp"), self.tcp("169.254.1.1", 80, "S0"), self.tcp("224.0.0.251", 5353, "S0", proto="udp"),
                # the node's own resolvers, and another device
                self.tcp("10.8.1.1", 53, "SF", proto="udp"), self.tcp("198.51.100.8", 6881, who="10.8.1.4")]
        # the state holds a random key in hex, which now and then has a port's digits in it: a fixed one here
        with mock.patch.object(analyze.secrets, "token_hex", return_value="ab" * 32):
            r = self.run_one(conn=rows)
        self.assertEqual((r["odd_ports"], r["local"], r["tcp"]), (2, 3, {"total": 7, "failed": 3}))
        text = json.dumps(r) + analyze.state_path("n1", "10.8.1.3").read_text()
        for port in ("6881", "25565", "4444"):
            self.assertNotIn(port, text)
        self.assertNotIn("odd_ports", json.dumps(analyze.summary("n1", "10.8.1.3")))

    def test_a_state_from_before_the_connections_were_counted_does_not_say(self):
        self.run_one(dns=[dns("a.example")])
        path = analyze.state_path("n1", "10.8.1.3")
        old = json.loads(path.read_text())
        for key in ("odd_ports", "local", "tcp"):
            del old[key]
        path.write_text(json.dumps(old))
        r = self.run_one(conn=[self.tcp("198.51.100.2", 6881)])
        self.assertFalse({"odd_ports", "local", "tcp"} & set(r))

    def test_a_made_up_name_is_told_by_its_registered_label(self):
        for name in ("kqzvxjtrwplm.com", "x7k2p9q4r1m3.net", "api.qwrtzpsdfghk.com.tw"):
            self.assertTrue(analyze.random_looking(name), name)
        for name in ("stackoverflow.com", "wikipedia.org", "d1a2b3c4e5f6g7.cloudfront.net", "xn--fiqs8s.example",
                     "my-own-domain-here.com", "12345678901.com", "short.io", "localhostname", "cloudflare.com"):
            self.assertFalse(analyze.random_looking(name), name)

    def test_made_up_names_count_only_when_they_do_not_exist_and_vessel_did_not_block_them(self):
        rows = [dns("kqzvxjtrwplm.com", rcode="NXDOMAIN"), dns("x7k2p9q4r1m3.net", rcode="NXDOMAIN"),
                dns("bzxqvtrplkmn.com"), dns("wqzxjkvbnmtr.org", rcode="NXDOMAIN"), dns("gone.example", rcode="NXDOMAIN")]
        analyze.merge("n1", {("10.8.1.3", analyze.hour_of(T0)): [10, 20]},
                      {**logs(dns=rows), "blocked": {("10.8.1.3", "wqzxjkvbnmtr.org")}}, self.lists)
        r = analyze.report("n1", "10.8.1.3")
        self.assertEqual(r["random_nx"], 2)
        text = json.dumps(r) + analyze.state_path("n1", "10.8.1.3").read_text()
        self.assertNotIn("kqzvxjtrwplm", text)
        self.assertNotIn("random_nx", json.dumps(analyze.summary("n1", "10.8.1.3")))

    def test_lookups_that_may_carry_data_are_counted_once_each(self):
        long_name = "a" * 40 + "." + "b" * 40 + "." + "c" * 30 + ".example"
        rows = [{**dns("t.example"), "qtype_name": "TXT"}, dns(long_name), dns("x" * 55 + ".example"),
                {**dns("x" * 55 + ".example"), "qtype_name": "TXT"}, dns("normal.example"), {**dns("lb._dns-sd._udp.0.1.168.192.in-addr.arpa"), "qtype_name": "TXT"}]
        r = self.run_one(dns=rows)
        self.assertEqual(r["carry"], 4)
        self.assertNotIn("x" * 55, json.dumps(r) + analyze.state_path("n1", "10.8.1.3").read_text())

    def test_a_state_from_before_the_lookups_were_looked_at_does_not_say(self):
        self.run_one(dns=[dns("a.example")])
        path = analyze.state_path("n1", "10.8.1.3")
        old = json.loads(path.read_text())
        del old["random_nx"], old["carry"]
        path.write_text(json.dumps(old))
        r = self.run_one(dns=[dns("kqzvxjtrwplm.com", rcode="NXDOMAIN")])
        self.assertFalse({"random_nx", "carry"} & set(r))

    def caution_lists(self):
        (analyze.HOME / "lists" / "dyndns.txt").write_text("$TTL 3600\n@ SOA localhost. root.localhost. 1 2 3 4 5\n  NS  localhost.\n"
                                                          "; a comment\nduck.example CNAME .\n*.duck.example CNAME .\nshared.example CNAME .\n")
        (analyze.HOME / "lists" / "hoster.txt").write_text("freehost.example CNAME .\n*.freehost.example CNAME .\n")
        self.lists = analyze.load_lists()

    def test_visits_to_dynamic_dns_and_abused_hosting_are_counted_and_not_named(self):
        self.caution_lists()
        self.assertEqual(self.lists["caution"], {"dyndns": {"duck.example"}, "hoster": {"freehost.example"}})
        rows = [dns("nas.duck.example"), dns("nas.duck.example", ts=T0 + 1), dns("nas.duck.example", ts=T0 + 120),
                dns("cam.duck.example", ts=T0 + 2), dns("shared.example"), dns("other.example")]
        r = self.run_one(dns=rows, ssl=[sni("nas.duck.example", ts=T0 + 3), sni("phish.freehost.example")],
                         http=[{"ts": T0 + 500, "id.orig_h": "10.8.1.3", "uid": "C1", "host": "phish.freehost.example:80", "uri": "/"},
                               {"ts": T0, "id.orig_h": "10.8.1.4", "uid": "C2", "host": "x.freehost.example", "uri": "/"}])
        # the dynamic DNS entry twice a minute apart and once more; the hosting once, then again later
        self.assertEqual((r["dyndns"], r["hoster"]), (2, 2))
        text = json.dumps(r) + analyze.state_path("n1", "10.8.1.3").read_text()
        for name in ("duck.example", "freehost", "nas."):
            self.assertNotIn(name, text)
        self.assertNotIn("dyndns", json.dumps(analyze.summary("n1", "10.8.1.3")))

    def test_with_the_two_lists_empty_nothing_is_counted_and_a_state_from_before_does_not_say(self):
        self.assertEqual(self.run_one(dns=[dns("nas.duck.example")])["dyndns"], 0)
        path = analyze.state_path("n1", "10.8.1.3")
        old = json.loads(path.read_text())
        del old["dyndns"], old["hoster"]
        path.write_text(json.dumps(old))
        self.caution_lists()
        self.assertFalse({"dyndns", "hoster"} & set(self.run_one(dns=[dns("nas.duck.example")])))

    def test_clear_means_a_reused_address_starts_empty(self):
        self.run_one(dns=[dns("api.tracker.example")])
        analyze.state_path("n1", "10.8.1.3").unlink()
        self.assertTrue(analyze.report("n1", "10.8.1.3")["empty"])


def sni(name, ts=T0, who="10.8.1.3"):
    return {"ts": ts, "id.orig_h": who, "server_name": name}


class BorneOut(Base):
    """A row counts for a device only where the capture has a packet of that connection from the device."""

    def rows(self, records, conn, **kw):
        path = analyze.HOME / "f.pcap"
        path.write_bytes(pcap(101, [(T0, r) for r in records]))
        return analyze.borne_out(logs(conn=conn, **kw), analyze.flow_bytes(path))

    def conn(self, uid, orig, orig_p, resp, resp_p, proto="udp", **more):
        return {"ts": T0, "uid": uid, "id.orig_h": orig, "id.orig_p": orig_p, "id.resp_h": resp, "id.resp_p": resp_p,
                "proto": proto, **more}

    def test_a_devices_own_connection_is_kept_in_every_log(self):
        got = self.rows([segment("10.8.1.3", 40001, "10.8.1.1", 53, 65, proto=17), segment("10.8.1.3", 50000, "1.1.1.1", 443, 100)],
                        [self.conn("C1", "10.8.1.3", 40001, "10.8.1.1", 53), self.conn("C2", "10.8.1.3", 50000, "1.1.1.1", 443, "tcp")],
                        dns=[{**dns("tracker.example"), "uid": "C1"}], ssl=[{**sni("tracker.example"), "uid": "C2"}])
        self.assertEqual([r["uid"] for r in got["conn"]], ["C1", "C2"])
        self.assertEqual((len(got["dns"]), len(got["ssl"])), (1, 1))

    def test_a_packet_from_a_servers_port_is_not_the_other_ends_lookup(self):
        # 10.8.1.4 sends from port 53 to 10.8.1.3, and Zeek turns the two ends around: the row says 10.8.1.3 asked
        records = [segment("10.8.1.4", 53, "10.8.1.3", 40000, 100, proto=17)]
        conn = [self.conn("C1", "10.8.1.3", 40000, "10.8.1.4", 53, history="^d", orig_ip_bytes=0, resp_ip_bytes=100)]
        got = self.rows(records, conn, dns=[{**dns("tracker.example"), "uid": "C1"}])
        self.assertEqual((got["conn"], got["dns"]), ([], []))
        analyze.merge("n1", {}, got, self.lists)
        self.assertTrue(analyze.report("n1", "10.8.1.3").get("empty"))

    def test_a_connection_inside_a_tunnel_is_not_the_inner_addresss(self):
        # 10.8.1.4 sends VXLAN; inside, a lookup and a request written as 10.8.1.3's
        records = [segment("10.8.1.4", 40003, "198.51.100.7", 4789, 115, proto=17)]
        conn = [self.conn("C1", "10.8.1.4", 40003, "198.51.100.7", 4789),
                self.conn("C2", "10.8.1.3", 40002, "9.9.9.9", 53, tunnel_parents=["C1"]),
                self.conn("C3", "10.8.1.3", 40005, "203.0.113.9", 80, "tcp", tunnel_parents=["C1"])]
        got = self.rows(records, conn, dns=[{**dns("tracker.example"), "uid": "C2"}],
                        http=[{"ts": T0, "uid": "C3", "id.orig_h": "10.8.1.3", "host": "tracker.example"}])
        self.assertEqual(([r["uid"] for r in got["conn"]], got["dns"], got["http"]), (["C1"], [], []))

    def test_a_tunnels_row_is_left_out_even_where_the_ports_match_a_real_connection(self):
        records = [segment("10.8.1.3", 40002, "9.9.9.9", 53, 65, proto=17)]
        conn = [self.conn("C1", "10.8.1.3", 40002, "9.9.9.9", 53), self.conn("C2", "10.8.1.3", 40002, "9.9.9.9", 53, tunnel_parents=["C9"])]
        self.assertEqual([r["uid"] for r in self.rows(records, conn)["conn"]], ["C1"])

    def test_a_row_without_ports_or_an_id_is_left_out_and_what_is_not_a_log_is_kept(self):
        records = [segment("10.8.1.3", 40002, "9.9.9.9", 53, 65, proto=17)]
        conn = [{"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "id.resp_h": "9.9.9.9", "proto": "icmp"},
                {**self.conn("", "10.8.1.3", 40002, "9.9.9.9", 53), "uid": None}]
        path = analyze.HOME / "f.pcap"
        path.write_bytes(pcap(101, [(T0, r) for r in records]))
        got = analyze.borne_out({**logs(conn=conn, dns=[dns("tracker.example")]), "blocked": {"x"}}, analyze.flow_bytes(path))
        self.assertEqual((got["conn"], got["dns"], got["blocked"]), ([], [], {"x"}))

    def test_the_batch_counts_only_what_the_capture_bears_out(self):
        spool = analyze.HOME / "spool" / "n1"
        spool.mkdir(parents=True)
        (spool / "a.pcap").write_bytes(pcap(101, [(T0, segment("10.8.1.4", 53, "10.8.1.3", 40000, 100, proto=17)),
                                                  (T0, segment("10.8.1.4", 40001, "10.8.1.1", 53, 65, proto=17))]))
        zeek = analyze.zeek_logs
        self.addCleanup(setattr, analyze, "zeek_logs", zeek)
        analyze.zeek_logs = lambda path: logs(
            conn=[self.conn("C1", "10.8.1.3", 40000, "10.8.1.4", 53), self.conn("C2", "10.8.1.4", 40001, "10.8.1.1", 53)],
            dns=[{**dns("tracker.example"), "uid": "C1"}, {**dns("tracker.example", who="10.8.1.4"), "uid": "C2"}])
        analyze.batch()
        self.assertTrue(analyze.report("n1", "10.8.1.3").get("empty"))
        self.assertEqual([f["name"] for f in analyze.report("n1", "10.8.1.4")["findings"]], ["tracker.example"])


class Visits(Base):
    def merge_one(self, **kw):
        analyze.merge("n1", {}, logs(**kw), self.lists)
        return analyze.report("n1", "10.8.1.3")

    def hit(self, r):
        return next(f for f in r["findings"] if f["kind"] != "bypass_dns")

    def test_one_visit_counts_once_across_lookups_and_sni(self):
        rows = [dns("api.tracker.example", ts=T0 + i) for i in range(3)] + [dns("cdn.tracker.example", ts=T0 + 5)]
        r = self.merge_one(dns=rows, ssl=[sni("api.tracker.example", ts=T0 + 2)], quic=[sni("api.tracker.example", ts=T0 + 59)])
        self.assertEqual((self.hit(r)["count"], self.hit(r)["how"]), (1, "DNS"))
        self.assertEqual({c["id"]: c["count"] for c in r["checks"]}["stalkerware"], 1)

    def test_a_visit_a_minute_later_counts_again(self):
        r = self.merge_one(dns=[dns("api.tracker.example", ts=T0), dns("api.tracker.example", ts=T0 + 30),
                          dns("api.tracker.example", ts=T0 + 60), dns("api.tracker.example", ts=T0 + 3600)])
        self.assertEqual(self.hit(r)["count"], 3)

    def test_the_minute_runs_on_across_captures(self):
        analyze.merge("n1", {}, logs(dns=[dns("api.tracker.example", ts=T0)]), self.lists)
        analyze.merge("n1", {}, logs(ssl=[sni("api.tracker.example", ts=T0 + 20)]), self.lists)
        r = self.merge_one(dns=[dns("api.tracker.example", ts=T0 + 80)])
        self.assertEqual(self.hit(r)["count"], 2)

    def test_hours_and_last_whatever_the_order_of_the_rows(self):
        times = [T0 + 7200, T0, T0 + 30, T0 + 3600, T0 + 7230]
        rows = [dns("api.tracker.example", ts=t) for t in times]
        forward = self.merge_one(dns=rows)
        analyze.state_path("n1", "10.8.1.3").unlink()
        backward = self.merge_one(dns=rows[::-1])
        for r in (forward, backward):
            hit = self.hit(r)
            self.assertEqual((hit["count"], hit["first"], hit["last"]), (3, T0, T0 + 7230))
            self.assertEqual(hit["hours"], sorted({analyze.hour_of(t) for t in times}))
            self.assertEqual(len(hit["hours"]), 3)

    def test_a_finding_has_exactly_the_reported_fields(self):
        r = self.merge_one(dns=[dns("api.tracker.example")], conn=[{"ts": T0, "id.orig_h": "10.8.1.3", "id.resp_h": "8.8.8.8", "id.resp_p": 53}])
        self.assertEqual(set(self.hit(r)), {"severity", "kind", "name", "how", "count", "first", "last", "hours", "lists", "blocked"})
        self.assertEqual(r["findings"][-1], {"severity": "check", "kind": "bypass_dns", "count": 1, "hours": [analyze.hour_of(T0)], "last": T0})

    def merge_stopped(self, stopped, **kw):
        analyze.merge("n1", {}, {**logs(**kw), "blocked": {("10.8.1.3", name) for name in stopped}}, self.lists)
        return self.hit(analyze.report("n1", "10.8.1.3"))

    def test_a_visit_whose_lookups_the_node_stopped_is_blocked(self):
        hit = self.merge_stopped({"api.tracker.example"}, dns=[dns("api.tracker.example", ts=T0 + i) for i in range(3)])
        self.assertEqual((hit["count"], hit["blocked"]), (1, 1))

    def test_a_visit_that_connected_after_a_stopped_lookup_went_through(self):
        hit = self.merge_stopped({"api.tracker.example"}, dns=[dns("api.tracker.example")], ssl=[sni("api.tracker.example", ts=T0 + 3)])
        self.assertEqual((hit["count"], hit["blocked"]), (1, 0))

    def test_one_lookup_answered_and_the_visit_went_through(self):
        hit = self.merge_stopped({"api.tracker.example"}, dns=[dns("api.tracker.example"), dns("cdn.tracker.example", ts=T0 + 1)])
        self.assertEqual((hit["count"], hit["blocked"]), (1, 0))

    def test_each_visit_is_blocked_or_not_on_its_own(self):
        rows = [dns("api.tracker.example", ts=T0), dns("cdn.tracker.example", ts=T0 + 120), dns("api.tracker.example", ts=T0 + 240)]
        hit = self.merge_stopped({"api.tracker.example"}, dns=rows)
        self.assertEqual((hit["count"], hit["blocked"]), (3, 2))

    def test_a_visit_goes_on_into_the_next_capture(self):
        self.merge_stopped({"api.tracker.example"}, dns=[dns("api.tracker.example")])
        hit = self.merge_stopped(set(), ssl=[sni("api.tracker.example", ts=T0 + 20)])
        self.assertEqual((hit["count"], hit["blocked"]), (1, 0))

    def test_without_the_nodes_answers_nothing_is_blocked(self):
        hit = self.merge_stopped(set(), dns=[dns("api.tracker.example")])
        self.assertEqual((hit["count"], hit["blocked"]), (1, 0))

    def test_whether_vessel_blocked_it_is_not_in_a_leaders_summary(self):
        self.merge_stopped({"api.tracker.example"}, dns=[dns("api.tracker.example")])
        self.assertNotIn("blocked", json.dumps(analyze.summary("n1", "10.8.1.3")))

    def test_an_older_state_file_still_loads(self):
        hour = analyze.hour_of(T0)
        old = {"node": "n1", "address": "10.8.1.3", "hours": {hour: [1, 2]}, "marks": {hour: "x"},
               "dns": {"total": 4, "nx": 2, "ads": 0}, "nx_names": {"printer.lan": 2},
               "hits": {"stalkerware|tracker.example": {"kind": "stalkerware", "name": "tracker.example", "how": "DNS",
                                                        "count": 24, "first": T0}},
               "bypass": 0, "first": T0, "last": T0}
        path = analyze.state_path("n1", "10.8.1.3")
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(old))
        hit = self.hit(analyze.report("n1", "10.8.1.3"))
        self.assertEqual((hit["count"], hit["last"], hit["hours"]), (24, T0, [hour]))
        # which other lists its names were on is not known: only its own
        self.assertEqual(hit["lists"], ["stalkerware"])
        # nor how many of its visits were blocked, before or after
        self.assertNotIn("blocked", hit)
        r = self.merge_one(dns=[dns("api.tracker.example", ts=T0 + 10), dns("api.tracker.example", ts=T0 + 4000)])
        self.assertEqual((self.hit(r)["count"], self.hit(r)["last"]), (25, T0 + 4000))
        self.assertNotIn("blocked", self.hit(r))
        self.assertNotIn("nx_names", r)
        self.assertNotIn("nx_names", path.read_text())
        self.assertNotIn("printer.lan", path.read_text())


class HitLists(Base):
    """Every list a hit's names are on, the ad list included (toomore/anoni-net-ws#480)."""

    def setUp(self):
        super().setUp()
        (analyze.HOME / "lists" / "cti.txt").write_text("evil.example\nnet.example\n")
        (analyze.HOME / "lists" / "malware.txt").write_text("bad.example CNAME .\nevil.example CNAME .\n")
        (analyze.HOME / "lists" / "ads.txt").write_text("ad.example CNAME .\nevil.example CNAME .\ncdn.net.example CNAME .\n"
                                                        "tracker.example CNAME .\n")
        self.lists = analyze.load_lists()

    def report(self, *batches):
        for kw in batches:
            analyze.merge("n1", {}, logs(**kw), self.lists)
        return {f["name"]: f for f in analyze.report("n1", "10.8.1.3")["findings"] if f["kind"] != "bypass_dns"}

    def test_a_name_on_a_flagged_list_and_the_ad_list_says_both(self):
        (analyze.HOME / "lists" / "malware.txt").write_text("bad.example CNAME .\n")
        self.lists = analyze.load_lists()
        hit = self.report({"dns": [dns("x.evil.example")]})["evil.example"]
        self.assertEqual((hit["kind"], hit["lists"]), ("cti", ["ads", "cti"]))

    def test_every_list_is_named_once_in_order_with_its_own_kind(self):
        hit = self.report({"dns": [dns("evil.example")], "ssl": [sni("evil.example", ts=T0 + 1)]})["evil.example"]
        # malware comes first among the flagged lists, so the hit is a malware one, also on the other two
        self.assertEqual((hit["kind"], hit["lists"]), ("malware", ["ads", "cti", "malware"]))

    def test_a_name_on_one_list_only_has_only_that_one(self):
        self.assertEqual(self.report({"dns": [dns("bad.example")]})["bad.example"]["lists"], ["malware"])

    def test_the_subdomains_of_an_entry_add_up_to_their_lists(self):
        # net.example is on the threat list; only cdn.net.example is also on the ad list
        rows = [dns("www.net.example"), dns("img.cdn.net.example", ts=T0 + 120)]
        hit = self.report({"dns": rows})["net.example"]
        self.assertEqual((hit["count"], hit["lists"]), (2, ["ads", "cti"]))
        self.assertEqual(self.report()["net.example"]["lists"], ["ads", "cti"])

    def test_the_lists_add_up_across_captures(self):
        first = self.report({"dns": [dns("www.net.example")]})["net.example"]
        self.assertEqual(first["lists"], ["cti"])
        later = self.report({"quic": [sni("a.cdn.net.example", ts=T0 + 3600)]})["net.example"]
        self.assertEqual(later["lists"], ["ads", "cti"])
        # seen again without the ad list's name, what it was on stays
        again = self.report({"dns": [dns("www.net.example", ts=T0 + 7200)]})["net.example"]
        self.assertEqual(again["lists"], ["ads", "cti"])

    def test_stalkerware_says_its_other_lists_and_stays_a_threat(self):
        hit = self.report({"dns": [dns("api.tracker.example")]})["tracker.example"]
        self.assertEqual((hit["severity"], hit["lists"]), ("threat", ["ads", "stalkerware"]))
        self.assertEqual(analyze.load_state("n1", "10.8.1.3")["marks"], {analyze.hour_of(T0): "x"})

    def test_a_lookup_around_the_node_has_no_lists(self):
        conn = [{"ts": T0, "id.orig_h": "10.8.1.3", "id.resp_h": "8.8.8.8", "id.resp_p": 53}]
        analyze.merge("n1", {}, logs(conn=conn, dns=[dns("evil.example")]), self.lists)
        bypass = analyze.report("n1", "10.8.1.3")["findings"][-1]
        self.assertEqual(bypass, {"severity": "check", "kind": "bypass_dns", "count": 1, "hours": [analyze.hour_of(T0)], "last": T0})

    def test_an_ad_name_alone_is_not_a_finding(self):
        self.assertEqual(self.report({"dns": [dns("ad.example")]}), {})


class StalkerwareApps(Base):
    """Which stalkerware a hit belongs to, from Echap's network.csv (toomore/anoni-net-ws#480)."""

    CSV = ("type,indicator,app\n"
           "domain,tracker.example,FakeSpy\n"
           "domain,api.tracker.example,FakeSpy Pro\n"
           "ipv4,192.0.2.1,FakeSpy\n"
           "domain,collect.example,<b>Spy</b>\n"
           "domain,other.example,OtherSpy\n")

    def setUp(self):
        super().setUp()
        (analyze.HOME / "lists" / "stalkerware.txt").write_text("0.0.0.0 tracker.example\n0.0.0.0 collect.example\n"
                                                                "0.0.0.0 unnamed.example\n0.0.0.0 shared.example\n")
        (analyze.HOME / "lists" / "stalkerware-apps.csv").write_text(self.CSV)
        (analyze.HOME / "lists" / "cti.txt").write_text("other.example\n")
        self.lists = analyze.load_lists()

    def report(self, rows):
        analyze.merge("n1", {}, logs(dns=rows), self.lists)
        return {f["name"]: f for f in analyze.report("n1", "10.8.1.3")["findings"]}

    def test_only_the_domains_of_the_table_are_kept(self):
        self.assertEqual(analyze.load_apps(), {"tracker.example": "FakeSpy", "api.tracker.example": "FakeSpy Pro",
                                               "collect.example": "<b>Spy</b>", "other.example": "OtherSpy"})

    def test_a_stalkerware_hit_says_which_app_from_its_most_specific_domain(self):
        r = self.report([dns("x.cdn.tracker.example"), dns("collect.example", ts=T0 + 1)])
        self.assertEqual(r["tracker.example"]["app"], "FakeSpy")
        # the name as the table has it, whatever it has in it: the page shows it as text
        self.assertEqual(r["collect.example"]["app"], "<b>Spy</b>")
        analyze.state_path("n1", "10.8.1.3").unlink()
        self.assertEqual(self.report([dns("v2.api.tracker.example")])["tracker.example"]["app"], "FakeSpy Pro")

    def test_a_hit_not_in_the_table_has_no_app(self):
        hit = self.report([dns("unnamed.example")])["unnamed.example"]
        self.assertNotIn("app", hit)
        self.assertEqual(hit["severity"], "threat")

    def test_only_stalkerware_hits_have_an_app(self):
        self.assertNotIn("app", self.report([dns("other.example")])["other.example"])

    def test_without_the_table_there_is_no_app(self):
        (analyze.HOME / "lists" / "stalkerware-apps.csv").unlink()
        self.lists = analyze.load_lists()
        hit = self.report([dns("tracker.example")])["tracker.example"]
        self.assertEqual((hit["severity"], "app" in hit), ("threat", False))

    def test_an_older_state_gets_its_app_when_the_site_is_seen_again(self):
        old = {"node": "n1", "address": "10.8.1.3", "hours": {}, "marks": {}, "dns": {"total": 0, "nx": 0, "ads": 0},
               "hits": {"stalkerware|tracker.example": {"kind": "stalkerware", "name": "tracker.example", "how": "DNS",
                                                        "count": 2, "first": T0}},
               "bypass": 0, "first": T0, "last": T0}
        path = analyze.state_path("n1", "10.8.1.3")
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(old))
        self.assertNotIn("app", analyze.report("n1", "10.8.1.3")["findings"][0])
        self.assertEqual(self.report([dns("tracker.example", ts=T0 + 600)])["tracker.example"]["app"], "FakeSpy")

    def test_a_failed_download_keeps_the_table_it_had(self):
        with mock.patch.object(analyze.urllib.request, "urlopen", side_effect=OSError("offline")), \
                mock.patch.object(analyze.sys, "stderr"):
            analyze.update_lists()
        self.assertEqual((analyze.HOME / "lists" / "stalkerware-apps.csv").read_text(), self.CSV)
        self.assertEqual(analyze.load_apps()["tracker.example"], "FakeSpy")

    def test_a_download_replaces_the_table(self):
        fresh = self.CSV.replace("FakeSpy\n", "RenamedSpy\n") + "".join(f"domain,d{i}.example,Filler\n" for i in range(60))

        def urlopen(url, timeout):
            body = fresh if url == analyze.APPS_SOURCE else "0.0.0.0 tracker.example\n" * 60
            return io.BytesIO(body.encode())

        with mock.patch.object(analyze.urllib.request, "urlopen", side_effect=urlopen):
            analyze.update_lists()
        self.assertEqual(analyze.load_apps()["tracker.example"], "RenamedSpy")


class Addresses(Base):
    """Servers a list knows by address: a device may reach one without looking a name up."""

    CSV = ("type,indicator,app\n"
           "domain,tracker.example,FakeSpy\n"
           "ipv4,203.0.113.7,FakeSpy\n"
           "ipv4,203.0.113.8,\n"
           "ipv4,192.168.1.1,HomeSpy\n"
           "ipv4,203.0.113.0/24,RangeSpy\n"
           "ipv6,2001:db8::7,FakeSpy\n")

    def setUp(self):
        super().setUp()
        (analyze.HOME / "lists" / "stalkerware-apps.csv").write_text(self.CSV)
        self.lists = analyze.load_lists()

    def conn(self, ip, ts=T0, port=443):
        return {"ts": ts, "uid": f"C{ts}{ip}", "id.orig_h": "10.8.1.3", "id.resp_h": ip, "id.resp_p": port}

    def report(self, **kw):
        analyze.merge("n1", {}, logs(**kw), self.lists)
        return analyze.report("n1", "10.8.1.3")

    def test_only_addresses_on_the_internet_are_read(self):
        self.assertEqual(self.lists[analyze.ADDRESSES]["stalkerware"], {"203.0.113.7": "FakeSpy", "203.0.113.8": None})
        for word in ("10.0.0.1", "172.16.0.1", "192.168.0.1", "127.0.0.1", "169.254.1.1", "100.64.0.1", "224.0.0.1", "0.0.0.0",
                     "1.2.3", "1.2.3.4.5", "256.1.1.1", "1.2.3.4/32", "a.b.c.d", ""):
            self.assertIsNone(analyze.address(word), word)
        self.assertEqual(analyze.address(" 203.000.113.007 "), "203.0.113.7")

    def test_a_connection_to_a_listed_address_is_a_threat_with_its_app(self):
        r = self.report(conn=[self.conn("203.0.113.7", port=8080)])
        self.assertEqual(r["findings"], [{"severity": "threat", "kind": "stalkerware", "name": "203.0.113.7", "how": "IP", "count": 1,
                                          "first": T0, "last": T0, "hours": [analyze.hour_of(T0)], "lists": ["stalkerware"], "app": "FakeSpy", "blocked": 0}])
        self.assertEqual([c["count"] for c in r["checks"] if c["id"] == "stalkerware"], [1])
        self.assertEqual(analyze.load_state("n1", "10.8.1.3")["marks"], {analyze.hour_of(T0): "x"})

    def test_an_address_without_a_name_in_the_table_has_no_app(self):
        self.assertNotIn("app", self.report(conn=[self.conn("203.0.113.8")])["findings"][0])

    def test_connections_a_minute_apart_count_again(self):
        r = self.report(conn=[self.conn("203.0.113.7"), self.conn("203.0.113.7", T0 + 30), self.conn("203.0.113.7", T0 + 90)])
        self.assertEqual(r["findings"][0]["count"], 2)

    def test_the_address_behind_a_listed_name_is_the_same_visit(self):
        r = self.report(dns=[dns("api.tracker.example")], conn=[self.conn("203.0.113.7", T0 + 1)])
        self.assertEqual([(f["name"], f["count"]) for f in r["findings"]], [("tracker.example", 1)])

    def test_an_address_reached_long_after_the_name_is_listed_too(self):
        r = self.report(dns=[dns("api.tracker.example")], conn=[self.conn("203.0.113.7", T0 + 600)])
        self.assertEqual(sorted(f["name"] for f in r["findings"]), ["203.0.113.7", "tracker.example"])

    def test_other_addresses_are_not_kept(self):
        r = self.report(conn=[self.conn("198.51.100.9"), self.conn("192.168.1.1")])
        self.assertEqual(r["findings"], [])
        self.assertNotIn("198.51.100.9", (analyze.HOME / "state" / "n1" / "10.8.1.3.json").read_text())

    def test_someone_elses_connection_is_not_this_devices(self):
        row = {**self.conn("10.8.1.3"), "id.orig_h": "203.0.113.7"}
        analyze.merge("n1", {}, logs(conn=[row]), self.lists)
        self.assertEqual(list(analyze.HOME.rglob("203.0.113.7*")), [])
        with self.assertRaises(ValueError):
            analyze.report("n1", "203.0.113.7")

    def test_what_is_not_a_devices_address_names_no_file(self):
        outside = analyze.HOME.parent / "vessel-test-outside"
        self.addCleanup(lambda: [p.unlink() for p in outside.parent.glob("vessel-test-outside*")])
        odd = ["10.8.1.3/../../../../vessel-test-outside", "10.8.1./x", "10.8.1.03", "10.8.1.256", "10.8.1.3 ", "10.8.1", "",
               None, 7, ["10.8.1.3"]]
        for address in odd:
            self.assertFalse(analyze.is_device(address), address)
            with self.assertRaises(ValueError):
                analyze.state_path("n1", address)
        for node in ("../n1", "", "n1/x", ".n1"):
            with self.assertRaises(ValueError):
                analyze.state_path(node, "10.8.1.3")
        # rows with such addresses among a device's own: the device's are counted, nothing is written for the rest
        rows = [{**self.conn("10.8.1.3"), "id.orig_h": a} for a in odd if isinstance(a, str)] + [self.conn("10.8.1.3")]
        totals = {("10.8.1.3", analyze.hour_of(T0)): [10, 20], ("10.8.1.3/../../../../vessel-test-outside", analyze.hour_of(T0)): [1, 1]}
        analyze.merge("n1", totals, logs(conn=rows, dns=[{**dns("tracker.example"), "id.orig_h": "10.8.1./x"}]), self.lists)
        self.assertEqual([p.name for p in (analyze.HOME / "state").rglob("*") if p.is_file()], ["10.8.1.3.json"])
        self.assertEqual(list(outside.parent.glob("vessel-test-outside*")), [])
        self.assertEqual(analyze.report("n1", "10.8.1.3")["hours"][0]["up"], 10)

    def test_without_the_table_no_address_is_compared(self):
        (analyze.HOME / "lists" / "stalkerware-apps.csv").unlink()
        self.lists = analyze.load_lists()
        self.assertEqual(self.report(conn=[self.conn("203.0.113.7")])["findings"], [])

    def test_a_leaders_summary_has_the_kind_and_not_the_address(self):
        self.report(conn=[self.conn("203.0.113.7")])
        summary = analyze.summary("n1", "10.8.1.3")
        self.assertEqual((summary["verdict"], summary["kinds"]), ("threat", [{"kind": "stalkerware", "severity": "threat"}]))
        self.assertNotIn("203.0.113.7", json.dumps(summary))


class Spyware(Base):
    """Mercenary spyware, from the investigations the Mobile Verification Toolkit's index lists."""

    INDEX = """indicators:
  -
    type: github
    name: FakeGroup Spy Indicators of Compromise
    sources:
      - Somebody
    references:
      - https://example.org/report
    github:
      owner: mvt-project
      repo: mvt-indicators
      branch: main
      path: fake/fakegroup.stix2

  -
    type: github
    name: Stalkerware Indicators of Compromise
    github:
      owner: AssoEchap
      repo: stalkerware-indicators
      branch: master
      path: generated/stalkerware.stix2

  -
    type: github
    name: "OtherSpy Indicators of Compromise"
    github:
      owner: AmnestyTech
      repo: investigations
      branch: master
      path: 2024-01-01_other/other.stix2
"""
    FILES = {
        "https://raw.githubusercontent.com/mvt-project/mvt-indicators/main/fake/fakegroup.stix2":
            [f"[domain-name:value='c{i}.spy.example']" for i in range(120)] + ["[domain-name:value='Spy.Example.']", "[file:path='/tmp/x']",
                                                                           "[process:name='spyd']", "[domain-name:value='not a name']"],
        "https://raw.githubusercontent.com/AmnestyTech/investigations/master/2024-01-01_other/other.stix2":
            ["[ipv4-addr:value='203.0.113.99']", "[ipv4-addr:value='10.0.0.1']", "[domain-name:value='other.example']"],
    }

    @classmethod
    def urlopen(cls, url, timeout):
        if url == analyze.SPYWARE_INDEX:
            return io.BytesIO(cls.INDEX.encode())
        objects = [{"type": "malware", "name": "x"}, *({"type": "indicator", "pattern": p} for p in cls.FILES[url])]
        return io.BytesIO(json.dumps({"type": "bundle", "objects": objects}).encode())

    def report(self, **kw):
        analyze.merge("n1", {}, logs(**kw), self.lists)
        return analyze.report("n1", "10.8.1.3")

    def test_the_index_names_each_investigation_and_its_file_and_leaves_out_stalkerware(self):
        self.assertEqual(analyze.spyware_sources(self.INDEX), [("FakeGroup Spy", next(iter(self.FILES))), ("OtherSpy", list(self.FILES)[1])])

    def test_an_index_that_points_somewhere_else_is_refused(self):
        for path in ("../../../evil/repo/main/x.stix2", "a/../b.stix2", "x.stix2?token=1", "a b.stix2", "/etc/passwd"):
            with self.assertRaises(ValueError, msg=path):
                analyze.spyware_sources(self.INDEX.replace("fake/fakegroup.stix2", path))
        with self.assertRaises(ValueError):
            analyze.spyware_sources(self.INDEX.replace("owner: mvt-project", "owner: evil.example/x"))

    def test_the_table_has_the_domains_and_addresses_with_the_investigations_name(self):
        with mock.patch.object(analyze.urllib.request, "urlopen", side_effect=self.urlopen):
            rows = analyze.spyware_rows(analyze.SPYWARE_INDEX)
        self.assertEqual(len(rows), 123)
        self.assertIn(("domain", "spy.example", "FakeGroup Spy"), rows)
        self.assertEqual(rows[-2:], [("ipv4", "203.0.113.99", "OtherSpy"), ("domain", "other.example", "OtherSpy")])

    def test_one_investigation_missing_keeps_the_table_it_had(self):
        before = (analyze.HOME / "lists" / "spyware.csv").read_text()

        def urlopen(url, timeout):
            if "AmnestyTech" in url:
                raise OSError("offline")
            return self.urlopen(url, timeout) if url == analyze.SPYWARE_INDEX or url.endswith(".stix2") else io.BytesIO(b"0.0.0.0 a.example\n" * 80)

        with mock.patch.object(analyze.urllib.request, "urlopen", side_effect=urlopen), mock.patch.object(analyze.sys, "stderr"):
            self.assertEqual(analyze.update_lists(), ["spyware.csv"])
        self.assertEqual((analyze.HOME / "lists" / "spyware.csv").read_text(), before)

    def test_a_download_replaces_the_table(self):
        def urlopen(url, timeout):
            return self.urlopen(url, timeout) if url == analyze.SPYWARE_INDEX or url.endswith(".stix2") else io.BytesIO(b"0.0.0.0 a.example\n" * 80)

        with mock.patch.object(analyze.urllib.request, "urlopen", side_effect=urlopen):
            self.assertEqual(analyze.update_lists(), [])
        lists = analyze.load_lists()
        self.assertIn("other.example", lists["spyware"])
        self.assertEqual(lists[analyze.NAMES]["spyware"]["c7.spy.example"], "FakeGroup Spy")

    def test_a_spyware_name_is_a_threat_named_after_its_investigation_and_comes_first(self):
        r = self.report(dns=[dns("api.tracker.example"), dns("c2.spy.example", ts=T0 + 5)])
        self.assertEqual([(f["kind"], f["severity"], f["name"], f.get("app")) for f in r["findings"]],
                         [("spyware", "threat", "spy.example", "FakeGroup Spy"), ("stalkerware", "threat", "tracker.example", None)])
        self.assertEqual([c["id"] for c in r["checks"]], ["spyware", "stalkerware", "malware", "cti", "bypass_dns"])
        self.assertEqual(r["findings"][0]["lists"], ["spyware"])
        self.assertEqual(analyze.load_state("n1", "10.8.1.3")["marks"], {analyze.hour_of(T0): "x"})

    def test_a_spyware_server_is_known_by_its_address(self):
        conn = [{"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "id.resp_h": "203.0.113.99", "id.resp_p": 443}]
        hit = self.report(conn=conn)["findings"][0]
        self.assertEqual((hit["kind"], hit["name"], hit["how"], hit["app"]), ("spyware", "203.0.113.99", "IP", "OtherSpy"))

    def test_excluded_names_do_not_count(self):
        self.assertEqual(self.report(dns=[dns("shared.example")])["findings"], [])

    def test_without_the_table_nothing_is_spyware(self):
        (analyze.HOME / "lists" / "spyware.csv").unlink()
        self.lists = analyze.load_lists()
        r = self.report(dns=[dns("spy.example")])
        self.assertEqual(r["findings"], [])
        self.assertEqual(r["checks"][0], {"id": "spyware", "count": 0})

    def test_a_leaders_summary_has_the_kind_alone(self):
        self.report(dns=[dns("spy.example")])
        summary = analyze.summary("n1", "10.8.1.3")
        self.assertEqual((summary["verdict"], summary["kinds"]), ("threat", [{"kind": "spyware", "severity": "threat"}]))
        self.assertNotIn("FakeGroup", json.dumps(summary))


class SystemNames(Base):
    NAMES = ["lb._dns-sd._udp.0.1.168.192.in-addr.arpa", "_dns.resolver.arpa", "b.a.ip6.arpa", "router.home.arpa",
             "iPhone.local", "nas.localdomain", "db.internal", "printer.lan", "box.home", "x.invalid", "a.test",
             "abc.onion", "laptop.tail1234.ts.net", "wpad", "Router."]

    def merge_one(self, rows):
        analyze.merge("n1", {("10.8.1.3", analyze.hour_of(T0)): [10, 20]}, logs(dns=rows), self.lists)
        return analyze.report("n1", "10.8.1.3")

    def test_system_and_private_names_are_left_out_of_the_counts(self):
        rows = [dns(n, rcode="NXDOMAIN") for n in self.NAMES] + [dns("gone.example", rcode="NXDOMAIN"), dns("a.example")]
        r = self.merge_one(rows)
        self.assertEqual((r["dns"]["total"], r["dns"]["nx_share"]), (2, 0.5))
        self.assertNotIn("nx_names", r)
        text = json.dumps(r) + analyze.state_path("n1", "10.8.1.3").read_text()
        for name in ("in-addr", "ts.net", "printer", "gone.example"):
            self.assertNotIn(name, text)

    def test_only_whole_labels_count_as_system_names(self):
        for name in ("example.com", "local.example", "tailnet.example", "arpa.example", "notlocal.com", "mytest.com"):
            self.assertFalse(analyze.system_name(name), name)
        for name in self.NAMES:
            self.assertTrue(analyze.system_name(name), name)

    def test_a_system_name_is_not_compared_with_the_lists(self):
        (analyze.HOME / "lists" / "cti.txt").write_text("evil.example\nevil.lan\n")
        (analyze.HOME / "lists" / "ads.txt").write_text("ads.local\n")
        self.lists = analyze.load_lists()
        analyze.merge("n1", {}, logs(dns=[dns("x.evil.lan"), dns("t.ads.local")], ssl=[sni("evil.lan")]), self.lists)
        r = analyze.report("n1", "10.8.1.3")
        self.assertEqual((r["findings"], r["dns"]["ads_share"], r["dns"]["total"]), ([], 0, 0))


class Timers(Base):
    """Connections that come back at a steady interval, kept hashed with the inspection's key (toomore/anoni-net-ws#480)."""

    def merge(self, conn=(), ssl=(), quic=()):
        analyze.merge("n1", {("10.8.1.3", analyze.hour_of(T0)): [10, 20]}, logs(conn=list(conn), ssl=list(ssl), quic=list(quic)), self.lists)
        return analyze.report("n1", "10.8.1.3")

    @staticmethod
    def start(ts, ip, uid, history="ShADd", who="10.8.1.3"):
        return {"ts": ts, "id.orig_h": who, "uid": uid, "id.resp_h": ip, "id.resp_p": 443, "proto": "tcp", "history": history}

    def every(self, seconds, n, ip, name=None, history="ShADd", first=T0):
        conn = [self.start(first + i * seconds, ip, f"{ip}-{i}", history) for i in range(n)]
        ssl = [{"ts": c["ts"], "id.orig_h": "10.8.1.3", "uid": c["uid"], "server_name": name} for c in conn] if name else []
        return conn, ssl

    def test_a_destination_that_comes_back_on_time_is_counted_with_its_interval_and_not_named(self):
        c2, c2_ssl = self.every(300, 10, "198.51.100.10", "c2.example")
        apple, apple_ssl = self.every(300, 10, "198.51.100.11", "gateway.icloud.com")
        # a connection that runs on through the next captures: no handshake there, not a start
        long, _ = self.every(300, 10, "198.51.100.12", history="Dd")
        odd = [self.start(T0 + t, "198.51.100.13", f"odd-{t}") for t in (0, 40, 700, 720, 3000, 3100, 9000, 9100, 15000)]
        quic = [{"ts": T0 + i * 900, "id.orig_h": "10.8.1.3", "uid": f"q{i}", "id.resp_h": "198.51.100.14", "server_name": "poll.example"}
                for i in range(9)]
        r = self.merge(conn=c2 + apple + long + odd, ssl=c2_ssl + apple_ssl, quic=quic)
        self.assertEqual(r["timers"], {"count": 2, "minutes": 10})
        # the times are kept beside a hash, not beside the sites the state lists
        state = json.loads(analyze.state_path("n1", "10.8.1.3").read_text())
        self.assertTrue(state["timers"] and all(len(tag) == 32 for tag in state["timers"]))
        self.assertNotIn("198.51.100.10", json.dumps(state))
        key = state["key"]
        self.assertNotIn(key, json.dumps(r))
        self.assertNotIn("timers", json.dumps(analyze.summary("n1", "10.8.1.3")))

    def test_the_times_add_up_across_captures_and_each_inspection_has_its_own_key(self):
        conn, ssl = self.every(600, 10, "198.51.100.10", "c2.example")
        self.merge(conn=conn[:5], ssl=ssl[:5])
        r = self.merge(conn=conn[5:], ssl=ssl[5:])
        self.assertEqual(r["timers"], {"count": 1, "minutes": 10})
        first = json.loads(analyze.state_path("n1", "10.8.1.3").read_text())["key"]
        analyze.state_path("n1", "10.8.1.3").unlink()
        self.merge(conn=conn, ssl=ssl)
        second = json.loads(analyze.state_path("n1", "10.8.1.3").read_text())
        self.assertNotEqual(second["key"], first)
        self.assertEqual(len(second["timers"]), 1)
        self.assertEqual(len(next(iter(second["timers"].values()))), 10)

    def test_a_night_asleep_does_not_hide_a_steady_interval(self):
        times = [T0 + i * 300 for i in range(20)]
        times += [times[-1] + 8 * 3600 + i * 300 for i in range(20)]
        self.assertEqual(analyze.steady(times), 300)
        # a few starts, bursts of a page loading, or nothing steady: none
        self.assertIsNone(analyze.steady(times[:7]))
        self.assertIsNone(analyze.steady([T0 + i for i in range(20)]))
        self.assertIsNone(analyze.steady([T0 + t for t in (0, 100, 900, 950, 3000, 3100, 7000, 9000, 9100, 15000)]))

    def test_only_the_last_starts_and_so_many_destinations_are_kept(self):
        conn, ssl = self.every(60, analyze.TIMER_STARTS + 10, "198.51.100.10", "c2.example")
        self.merge(conn=conn, ssl=ssl)
        state = analyze.load_state("n1", "10.8.1.3")
        self.assertEqual(next(iter(state["timers"].values())), [c["ts"] for c in conn][-analyze.TIMER_STARTS:])
        with mock.patch.object(analyze, "TIMER_MAX", 1):
            self.merge(conn=[self.start(T0, "198.51.100.20", "new")])
        state = analyze.load_state("n1", "10.8.1.3")
        self.assertEqual((len(state["timers"]), state["timers_full"]), (1, True))

    def test_a_state_from_before_the_times_were_kept_does_not_say(self):
        self.merge()
        path = analyze.state_path("n1", "10.8.1.3")
        old = json.loads(path.read_text())
        for key in ("key", "timers", "timers_full"):
            del old[key]
        path.write_text(json.dumps(old))
        conn, ssl = self.every(300, 10, "198.51.100.10", "c2.example")
        r = self.merge(conn=conn, ssl=ssl)
        self.assertNotIn("timers", r)
        self.assertNotIn("key", path.read_text())


class Summary(Base):
    def run_one(self, **kw):
        analyze.merge("n1", {("10.8.1.3", analyze.hour_of(T0)): [10, 20]}, logs(**kw), self.lists)
        return analyze.summary("n1", "10.8.1.3")

    def test_nothing_seen_is_empty(self):
        self.assertEqual(analyze.summary("n1", "10.8.1.3"), {"empty": True})

    def test_nothing_found_is_clean(self):
        r = self.run_one(dns=[dns("example.org")])
        self.assertEqual((r["verdict"], r["kinds"]), ("clean", []))
        self.assertEqual(r["coverage"], {"active_hours": 1, "total_hours": 1})

    def test_a_threat_comes_first_and_decides_the_verdict(self):
        r = self.run_one(dns=[dns("bad.example"), dns("bad.example", ts=T0 + 120), dns("tracker.example")],
                         conn=[{"ts": T0, "id.orig_h": "10.8.1.3", "id.resp_h": "9.9.9.9", "id.resp_p": 53}])
        self.assertEqual(r["verdict"], "threat")
        self.assertEqual(r["kinds"][0], {"kind": "stalkerware", "severity": "threat"})
        self.assertEqual({k["kind"] for k in r["kinds"]}, {"stalkerware", "malware", "bypass_dns"})

    def test_a_check_alone_is_a_check(self):
        r = self.run_one(dns=[dns("evil.example")])
        self.assertEqual((r["verdict"], r["kinds"]), ("check", [{"kind": "cti", "severity": "check"}]))

    def test_no_sites_counts_hours_or_traffic(self):
        r = self.run_one(dns=[dns("api.tracker.example")])
        self.assertEqual(set(r), {"verdict", "kinds", "coverage"})
        self.assertEqual(set(r["coverage"]), {"active_hours", "total_hours"})
        text = json.dumps(r)
        for leak in ("tracker", "10.8.1.3", "n1", "count", "\"hours\"", "\"app\"", "\"up\"", "\"first\"", "\"last\"", str(T0)[:6]):
            self.assertNotIn(leak, text)


class Seal(Base):
    def test_only_the_private_key_opens_it(self):
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF

        def opened(private, box):
            shared = private.exchange(X25519PublicKey.from_public_bytes(base64.b64decode(box["epk"])))
            key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"vessel-inspection-report").derive(shared)
            return AESGCM(key).decrypt(base64.b64decode(box["iv"]), base64.b64decode(box["ct"]), None)

        mine = X25519PrivateKey.generate()
        public = base64.b64encode(mine.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
        box = analyze.seal(b'{"report": 1}', public)
        self.assertEqual(opened(mine, box), b'{"report": 1}')
        self.assertNotIn("report", json.dumps(box))
        with self.assertRaises(InvalidTag):
            opened(X25519PrivateKey.generate(), box)

    def test_a_summary_does_not_open_as_a_report(self):
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF

        def opened(private, box, info):
            shared = private.exchange(X25519PublicKey.from_public_bytes(base64.b64decode(box["epk"])))
            key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=info).derive(shared)
            return AESGCM(key).decrypt(base64.b64decode(box["iv"]), base64.b64decode(box["ct"]), None)

        mine = X25519PrivateKey.generate()
        public = base64.b64encode(mine.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
        box = analyze.seal(b'{"verdict": "clean"}', public, analyze.SUMMARY_INFO)
        self.assertEqual(opened(mine, box, b"vessel-inspection-summary"), b'{"verdict": "clean"}')
        with self.assertRaises(InvalidTag):
            opened(mine, box, b"vessel-inspection-report")


@needs_age
class SealPQ(Base):
    """Reports and summaries to a post-quantum age key: {"v": 2, "age": ...} around {"kind", "data"}."""

    def setUp(self):
        super().setUp()
        analyze._age_checked.clear()
        self.identity, self.public = age_keypair()
        analyze.merge("n1", {("10.8.1.3", analyze.hour_of(T0)): [10, 20]}, logs(dns=[dns("tracker.example")]), self.lists)

    def run_main(self, *argv):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["analyze.py", *argv]), redirect_stdout(out):
            analyze.main()
        return out.getvalue()

    def opened(self, printed):
        sealed = json.loads(printed)
        self.assertEqual(set(sealed), {"v", "age"})
        self.assertEqual(sealed["v"], 2)
        raw = base64.b64decode(sealed["age"], validate=True)
        self.assertTrue(raw.startswith(b"age-encryption.org/v1\n-> mlkem768x25519 "))
        return json.loads(age_open(self.identity, raw))

    def test_a_report_opens_with_the_identity_as_a_report(self):
        printed = self.run_main("report", "--node", "n1", "--address", "10.8.1.3", "--seal", self.public)
        self.assertNotIn("tracker", printed)
        plain = self.opened(printed)
        self.assertEqual(plain["kind"], "report")
        self.assertEqual(plain["data"], json.loads(json.dumps(analyze.report("n1", "10.8.1.3"))))
        self.assertEqual(plain["data"]["findings"][0]["name"], "tracker.example")

    def test_a_summary_opens_as_a_summary(self):
        plain = self.opened(self.run_main("summary", "--node", "n1", "--address", "10.8.1.3", "--seal", self.public))
        self.assertEqual(plain, {"kind": "summary", "data": analyze.summary("n1", "10.8.1.3")})

    def test_another_identity_does_not_open_it(self):
        printed = self.run_main("report", "--node", "n1", "--address", "10.8.1.3", "--seal", self.public)
        other, _ = age_keypair()
        with self.assertRaises(subprocess.CalledProcessError):
            age_open(other, base64.b64decode(json.loads(printed)["age"]))

    def test_an_x25519_key_still_gets_the_old_format(self):
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF

        mine = X25519PrivateKey.generate()
        public = base64.b64encode(mine.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
        for cmd, info, made in (("report", b"vessel-inspection-report", analyze.report),
                                ("summary", b"vessel-inspection-summary", analyze.summary)):
            box = json.loads(self.run_main(cmd, "--node", "n1", "--address", "10.8.1.3", "--seal", public))
            self.assertEqual(set(box), {"epk", "iv", "ct"})
            shared = mine.exchange(X25519PublicKey.from_public_bytes(base64.b64decode(box["epk"])))
            key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=info).derive(shared)
            plain = AESGCM(key).decrypt(base64.b64decode(box["iv"]), base64.b64decode(box["ct"]), None)
            self.assertEqual(json.loads(plain), json.loads(json.dumps(made("n1", "10.8.1.3"))))

    def test_without_a_usable_age_nothing_is_printed(self):
        with tempfile.TemporaryDirectory() as tmp:
            for env in ({"VESSEL_INSPECT_AGE": str(Path(tmp) / "missing")}, {"VESSEL_INSPECT_AGE": old_age(tmp)},
                        {"VESSEL_INSPECT_AGE": old_age(tmp, "(devel)")}, {"VESSEL_INSPECT_AGE": "", "PATH": tmp + "/none"}):
                analyze._age_checked.clear()
                out, err = io.StringIO(), io.StringIO()
                with mock.patch.dict(os.environ, env), mock.patch.object(sys, "argv", [
                        "analyze.py", "report", "--node", "n1", "--address", "10.8.1.3", "--seal", self.public]), \
                        redirect_stdout(out), redirect_stderr(err), self.assertRaises(SystemExit) as stop:
                    analyze.main()
                self.assertEqual(out.getvalue(), "")
                self.assertIn("age", str(stop.exception))

    def test_age_is_checked_once(self):
        real = subprocess.run
        calls = []
        with mock.patch.dict(os.environ, {"VESSEL_INSPECT_AGE": AGE}), \
                mock.patch.object(analyze.subprocess, "run", lambda cmd, **kw: calls.append(cmd[1]) or real(cmd, **kw)):
            analyze.age_seal(b"one", [self.public])
            analyze.age_seal(b"two", [self.public])
        self.assertEqual(calls, ["--version", "--encrypt", "--encrypt"])

    def test_a_key_of_neither_kind_is_refused(self):
        bad = [self.public.upper(), self.public[:-1], self.public[:-1] + "b", self.public + "q", "age1" + "q" * 58]
        for key in bad:
            with self.assertRaises((analyze.AgeError, ValueError)):
                analyze.sealed_output("report", {"x": 1}, key)


class GivenKeys(Base):
    """The keys an inspection's results are sealed to are the ones given when it started."""

    def setUp(self):
        super().setUp()
        self.mine, self.leader, self.other = (base64.b64encode(bytes([n]) * 32).decode() for n in (1, 2, 3))
        self.sealed = mock.patch.object(analyze, "sealed_output", lambda kind, data, key: {"kind": kind, "to": key})
        self.sealed.start()
        self.addCleanup(self.sealed.stop)

    def run_main(self, *argv):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["analyze.py", *argv]), redirect_stdout(out), redirect_stderr(io.StringIO()):
            analyze.main()
        return out.getvalue()

    def ask(self, kind, key, address="10.8.1.3"):
        return json.loads(self.run_main(kind, "--node", "n1", "--address", address, "--seal", key))

    def counted(self, address="10.8.1.3"):
        state = analyze.load_state("n1", address)
        state["first"] = T0
        analyze.save_state(state)

    def test_report_and_summary_take_the_keys_given_at_the_start_and_no_other(self):
        self.run_main("start", "--node", "n1", "--address", "10.8.1.3", "--report-key", self.mine, "--summary-key", self.leader)
        self.counted()
        self.assertEqual(self.ask("report", self.mine)["to"], self.mine)
        self.assertEqual(self.ask("summary", self.leader)["to"], self.leader)
        # another key, a leader's key for the report, the person's own for a summary
        for kind, key in (("report", self.other), ("report", self.leader), ("summary", self.other), ("summary", self.mine)):
            with self.assertRaises(SystemExit) as stopped:
                self.ask(kind, key)
            self.assertIn("not the key given", str(stopped.exception.code))
        # before anything is counted too
        self.run_main("start", "--node", "n1", "--address", "10.8.1.9", "--report-key", self.mine)
        self.assertEqual(self.ask("report", self.mine, "10.8.1.9")["to"], self.mine)
        with self.assertRaises(SystemExit):
            self.ask("report", self.other, "10.8.1.9")
        with self.assertRaises(SystemExit):
            self.ask("summary", self.leader, "10.8.1.9")

    def test_a_batch_leaves_the_keys_as_they_are(self):
        analyze.start("n1", "10.8.1.3", self.mine, [self.leader])
        spool = analyze.HOME / "spool" / "n1"
        spool.mkdir(parents=True)
        (spool / "a.pcap").write_bytes(pcap(101, [(T0, ip("10.8.1.3", "1.1.1.1", 100))]))
        with mock.patch.object(analyze, "zeek_logs", lambda path: {name: [] for name in ("conn", "dns", "ssl", "quic", "http")}):
            analyze.batch()
        self.assertTrue(analyze.state_path("n1", "10.8.1.3").exists())
        self.assertEqual(analyze.registered("n1", "10.8.1.3"), {"report": self.mine, "summary": [self.leader]})

    def test_start_clears_what_was_counted_and_the_keys_of_the_inspection_before(self):
        analyze.start("n1", "10.8.1.3", self.mine, [self.leader])
        self.counted()
        analyze.start("n1", "10.8.1.3", self.other)
        self.assertFalse(analyze.state_path("n1", "10.8.1.3").exists())
        self.assertEqual(analyze.registered("n1", "10.8.1.3"), {"report": self.other, "summary": []})

    def test_clear_takes_the_keys_with_it(self):
        analyze.start("n1", "10.8.1.3", self.mine)
        self.counted()
        self.run_main("clear", "--node", "n1", "--address", "10.8.1.3")
        self.assertEqual(list((analyze.HOME / "state" / "n1").iterdir()), [])

    def test_an_inspection_that_began_without_keys_is_sealed_to_the_key_asked_for(self):
        self.counted()
        self.assertEqual(self.ask("report", self.other)["to"], self.other)
        self.assertEqual(self.ask("summary", self.other)["to"], self.other)

    def test_once_keys_are_required_nothing_is_sealed_without_them(self):
        analyze.start("n1", "10.8.1.3", self.mine, [self.leader])
        self.counted()
        self.counted("10.8.1.4")
        with mock.patch.dict(os.environ, {"VESSEL_INSPECT_REQUIRE_KEYS": "1"}):
            for kind in ("report", "summary"):
                with self.assertRaises(SystemExit):
                    self.ask(kind, self.other, "10.8.1.4")
            # cleared, then counted again by the next capture: still no key is taken
            self.run_main("clear", "--node", "n1", "--address", "10.8.1.3")
            self.counted()
            for kind, key in (("report", self.mine), ("report", self.other), ("summary", self.leader)):
                with self.assertRaises(SystemExit):
                    self.ask(kind, key)
            analyze.start("n1", "10.8.1.3", self.mine, [self.leader])
            self.assertEqual(self.ask("report", self.mine)["to"], self.mine)
            self.assertEqual(self.ask("summary", self.leader)["to"], self.leader)

    def test_keys_that_cannot_be_read_seal_to_none(self):
        analyze.start("n1", "10.8.1.3", self.mine)
        for text in ("", "[]", '{"report": 1, "summary": []}', '{"report": "x"}'):
            analyze.keys_path("n1", "10.8.1.3").write_text(text)
            for kind in ("report", "summary"):
                with self.assertRaises(SystemExit):
                    self.ask(kind, self.mine)

    def test_start_takes_public_keys_only(self):
        pq = "age1pq1" + ("qpzry9x8gf2tvdw0s3jn54khce6mua7l" * 61)[:1952]
        analyze.start("n1", "10.8.1.3", pq, [self.leader, pq])
        self.counted()
        for args in (("n1", "10.8.1.3", "age1" + "q" * 58), ("n1", "10.8.1.3", self.mine, ["../x"]),
                     ("n1", "10.8.1.3", self.mine, [self.leader] * (analyze.SUMMARY_KEYS + 1)),
                     ("../n1", "10.8.1.3", self.mine), ("n1", "10.8.2.3", self.mine), ("n1", "../10.8.1.3", self.mine)):
            with self.assertRaises(SystemExit):
                analyze.start(*args)
        # a start that is refused clears nothing
        self.assertTrue(analyze.state_path("n1", "10.8.1.3").exists())
        self.assertEqual(analyze.registered("n1", "10.8.1.3")["report"], pq)

    def test_purge_deletes_the_keys_once_they_are_old_and_nothing_is_counted_for_them(self):
        old = time.time() - 9 * 86400
        for address in ("10.8.1.3", "10.8.1.4", "10.8.1.5"):
            analyze.start("n1", address, self.mine)
        self.counted("10.8.1.4")
        for address in ("10.8.1.3", "10.8.1.4"):
            os.utime(analyze.keys_path("n1", address), (old, old))
        analyze.purge(8)
        self.assertEqual(sorted(p.name for p in (analyze.HOME / "state" / "n1").iterdir()),
                         ["10.8.1.4.json", "10.8.1.4.keys", "10.8.1.5.keys"])


class InspectRemote(unittest.TestCase):
    """The forced command: which public keys it passes on to analyze.py."""

    def run_remote(self, command):
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / "env"
            env.write_text("")
            script = Path(tmp) / "inspect-remote"
            text = (Path(__file__).resolve().parents[1] / "inspect-remote").read_text()
            script.write_text(text.replace("/etc/vessel-inspect.env", str(env))
                              .replace("A=(/usr/bin/python3 -I /opt/vessel-inspect-app/analyze.py)", "A=(echo ran)"))
            return subprocess.run(["bash", str(script)], env={"SSH_ORIGINAL_COMMAND": command, "PATH": os.environ["PATH"]},
                                  capture_output=True, text=True, check=False)

    def test_keys(self):
        x25519 = base64.b64encode(bytes(range(32))).decode()
        pq = "age1pq1" + ("qpzry9x8gf2tvdw0s3jn54khce6mua7l" * 61)[:1952]
        for key, allowed in ((x25519, True), (pq, True), (pq[:-1], False), (pq + "q", False), (pq[:-1] + "b", False),
                             (pq[:-1] + "1", False), (pq[:-1] + "Q", False), ("age1" + "q" * 58, False),
                             (pq[:-1] + ";", False), (x25519[:-1], False)):
            for cmd in ("report", "summary"):
                done = self.run_remote(f"{cmd} sg 10.8.1.3 {key}")
                self.assertEqual(done.returncode == 0, allowed, (cmd, key[:12], len(key), done.stderr))
                if allowed:
                    self.assertEqual(done.stdout.split(), ["ran", cmd, "--node", "sg", "--address", "10.8.1.3", "--seal", key])

    def test_start(self):
        x25519 = base64.b64encode(bytes(range(32))).decode()
        pq = "age1pq1" + ("qpzry9x8gf2tvdw0s3jn54khce6mua7l" * 61)[:1952]
        head = ["ran", "start", "--node", "sg", "--address", "10.8.1.3", "--report-key"]
        for keys, args in (([x25519], [x25519]), ([pq], [pq]),
                           ([pq, x25519, pq], [pq, "--summary-key", x25519, "--summary-key", pq]),
                           ([pq] + [x25519] * 16, [pq] + ["--summary-key", x25519] * 16)):
            done = self.run_remote("start sg 10.8.1.3 " + " ".join(keys))
            self.assertEqual((done.returncode, done.stdout.split()), (0, head + args), done.stderr)
        for command in ("start sg 10.8.1.3", f"start sg 10.8.2.3 {pq}", f"start ;ls 10.8.1.3 {pq}",
                        f"start sg 10.8.1.3 {pq[:-1]}", f"start sg 10.8.1.3 {pq} {x25519[:-1]}",
                        f"start sg 10.8.1.3 {pq} --report-key", "start sg 10.8.1.3 " + " ".join([x25519] * 18)):
            done = self.run_remote(command)
            self.assertEqual((done.returncode, done.stdout), (2, ""), command[:40])

    def test_research(self):
        rid = "0123456789abcdef"
        for command, args in ((f"research-start sg 10.8.1.3 2027-01-11",
                               ["research", "start", "--node", "sg", "--address", "10.8.1.3", "--until", "2027-01-11"]),
                              (f"research-stop {rid}", ["research", "stop", "--id", rid]),
                              (f"research-delete {rid}", ["research", "delete", "--id", rid])):
            done = self.run_remote(command)
            self.assertEqual((done.returncode, done.stdout.split()), (0, ["ran", *args]), done.stderr)
        for command in ("research-start sg 10.8.1.3 tomorrow", "research-start sg 10.8.2.3 2027-01-11",
                        "research-start sg 10.8.1.3 2027-01-11 x", "research-start ;ls 10.8.1.3 2027-01-11",
                        f"research-stop {rid.upper()}", f"research-stop {rid}0", "research-delete ../x",
                        "research-delete", "research list"):
            self.assertNotEqual(self.run_remote(command).returncode, 0, command)

    @needs_age
    def test_a_real_key(self):
        _, public = age_keypair()
        self.assertEqual(len(public), 1959)
        self.assertEqual(self.run_remote(f"report sg 10.8.1.3 {public}").returncode, 0)


def wire(name):
    return b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0"


def dns_answer(name, flags, src="10.8.1.253", dst="10.8.1.3", sport=53, cname=None):
    question = wire(name) + b"\0\1\0\1"
    # a CNAME record pointing back at the question's name (offset 12), as unbound writes it
    answer = b"\xc0\x0c\0\5\0\1" + struct.pack(">IH", 3600, len(wire(cname))) + wire(cname) if cname else b""
    body = struct.pack(">HHHHHH", 1, flags, 1, 1 if cname else 0, 0, 0) + question + answer
    udp = struct.pack(">HHHH", sport, 40000, 8 + len(body), 0) + body
    addr = lambda a: bytes(map(int, a.split(".")))  # noqa: E731
    return bytes([0x45, 0]) + struct.pack(">HHHBBH", 20 + len(udp), 0, 0, 64, 17, 0) + addr(src) + addr(dst) + udp


class BlockedAnswers(Base):
    def found(self, *packets):
        path = analyze.HOME / "c.pcap"
        path.write_bytes(pcap(101, [(T0, p) for p in packets]))
        return analyze.blocked_answers(path)

    def test_nxdomain_with_ra_cleared_is_the_nodes_own(self):
        self.assertEqual(self.found(dns_answer("Bad.Example", 0x8003)), {("10.8.1.3", "bad.example")})

    def test_a_name_that_does_not_exist_has_ra_set(self):
        self.assertEqual(self.found(dns_answer("gone.example", 0x8183)), set())

    def test_an_ordinary_answer_is_not_blocked(self):
        self.assertEqual(self.found(dns_answer("a.example", 0x8180)), set())

    def test_the_ad_lists_cname_to_a_name_that_does_not_exist_is_the_nodes_own(self):
        self.assertEqual(self.found(dns_answer("ad.example", 0x8583, src="10.8.1.254", cname="blocked.vessel")),
                         {("10.8.1.3", "ad.example")})

    def test_a_cname_elsewhere_that_does_not_exist_is_not_blocked(self):
        self.assertEqual(self.found(dns_answer("cdn.example", 0x8183, cname="gone.example")), set())

    def test_only_the_nodes_resolvers_count(self):
        self.assertEqual(self.found(dns_answer("bad.example", 0x8003, src="8.8.8.8")), set())

    def test_a_packet_cut_before_the_name_ends_is_skipped(self):
        self.assertEqual(self.found(dns_answer("a.example", 0x8003)[:45]), set())

    def test_the_flag_is_read_from_a_packet_as_the_node_sends_it(self):
        path = analyze.HOME / "c.pcap"
        path.write_bytes(pcap(239, [(T0, nflog(dns_answer("bad.example", 0x8003)))]))
        self.assertEqual(analyze.blocked_answers(path), {("10.8.1.3", "bad.example")})


class Status(Base):
    def test_status_says_when_the_analysis_last_ran(self):
        (analyze.HOME / "spool").mkdir()
        self.assertIsNone(analyze.status()["last_batch"])
        analyze.batch()
        self.assertIsNotNone(analyze.status()["last_batch"])


class ListAge(Base):
    def age(self, name, seconds):
        at = T0 - seconds
        os.utime(analyze.HOME / "lists" / name, (at, at))

    def test_the_lists_are_as_old_as_the_oldest_of_them(self):
        for name in analyze.list_files():
            self.age(name, 3600)
        self.age("cti.txt", 3 * 86400)
        self.assertEqual(analyze.lists_at(), T0 - 3 * 86400)
        self.assertEqual(analyze.status()["lists_at"], T0 - 3 * 86400)

    def test_a_missing_list_has_no_age(self):
        (analyze.HOME / "lists" / "malware.txt").unlink()
        self.assertIsNone(analyze.lists_at())

    def test_a_report_says_how_old_its_lists_were(self):
        for name in analyze.list_files():
            self.age(name, 7200)
        analyze.merge("n1", {}, logs(dns=[dns("ok.example")]), self.lists)
        self.assertEqual(analyze.report("n1", "10.8.1.3")["lists_at"], T0 - 7200)

    def test_a_failed_download_is_named_and_keeps_its_age(self):
        for name in analyze.list_files():
            self.age(name, 7200)

        def urlopen(url, timeout):
            if url == analyze.SOURCES["cti"]:
                raise OSError("offline")
            if url == analyze.SPYWARE_INDEX or url.endswith(".stix2"):
                return Spyware.urlopen(url, timeout)
            return io.BytesIO(b"0.0.0.0 tracker.example\n" * 60)

        with mock.patch.object(analyze.urllib.request, "urlopen", side_effect=urlopen), mock.patch.object(analyze.sys, "stderr"):
            self.assertEqual(analyze.update_lists(), ["cti.txt"])
        self.assertEqual(analyze.lists_at(), T0 - 7200)

    def test_the_command_fails_when_a_download_did(self):
        with mock.patch.object(analyze, "update_lists", return_value=["cti.txt"]), \
                mock.patch.object(analyze.sys, "argv", ["analyze.py", "update-lists"]), self.assertRaises(SystemExit) as stop:
            analyze.main()
        self.assertEqual(stop.exception.code, 1)


class Batch(Base):
    def test_a_capture_is_deleted_after_it_is_counted(self):
        spool = analyze.HOME / "spool" / "n1"
        spool.mkdir(parents=True)
        (spool / "a.pcap").write_bytes(pcap(101, [(T0, ip("10.8.1.3", "1.1.1.1", 100))]))
        analyze.zeek_logs = lambda path: logs()
        analyze.batch()
        self.assertEqual(list(spool.iterdir()), [])
        self.assertEqual(analyze.report("n1", "10.8.1.3")["hours"][0]["up"], 100)

    def test_a_capture_that_failed_stays_for_the_next_run(self):
        spool = analyze.HOME / "spool" / "n1"
        spool.mkdir(parents=True)
        (spool / "a.pcap").write_bytes(pcap(101, []))

        def fail(path):
            raise OSError("no zeek")

        analyze.zeek_logs = fail
        analyze.batch()
        self.assertEqual(len(list(spool.iterdir())), 1)


class Leftovers(Base):
    def test_what_a_killed_batch_left_goes_at_the_next_batch_and_at_purge(self):
        for run in (analyze.batch, lambda: analyze.purge(8)):
            left = analyze.HOME / "work" / "tmpkilled"
            left.mkdir(parents=True)
            (left / "dns.log").write_text('{"query": "secret.example"}')
            run()
            self.assertFalse(left.exists())

    def test_zeek_works_under_the_directory_that_is_cleared(self):
        seen, runs = [], []
        capture = analyze.HOME / "spool" / "n" / "a.pcap"
        capture.parent.mkdir(parents=True)
        capture.write_bytes(pcap(101, [(T0, ip("10.8.1.3", "1.1.1.1", 100))]))

        def fake(cmd, **kw):
            seen.append(next(a for a in cmd if a.endswith(":/logs")).split(":")[0])
            runs.append((cmd, kw))
            return analyze.subprocess.CompletedProcess(cmd, 0)

        with mock.patch.object(analyze.subprocess, "run", fake):
            ZEEK_LOGS(capture)
        self.assertEqual(Path(seen[0]).parent, analyze.HOME / "work")
        self.assertFalse(Path(seen[0]).exists())

        # Zeek reads what anyone can put into a packet: as nobody, without a network, capabilities or writable files,
        # and the capture on stdin rather than its directory mounted
        cmd, kw = runs[0]
        for flags in (["--network", "none"], ["--user", "65534:65534"], ["--cap-drop", "ALL"],
                      ["--security-opt", "no-new-privileges:true"], ["-r", "-"]):
            self.assertIn(flags, [cmd[i:i + len(flags)] for i in range(len(cmd))], flags)
        self.assertIn("--read-only", cmd)
        self.assertEqual([a for a in cmd if a.endswith(":ro") or a.startswith(str(capture.parent))], [])
        self.assertEqual(kw["stdin"].name, str(capture))

    def spooled(self, *names):
        spool = analyze.HOME / "spool" / "n"
        spool.mkdir(parents=True, exist_ok=True)
        for name in names:
            (spool / name).write_bytes(pcap(101, [(T0, ip("10.8.1.3", "1.1.1.1", 100))]))
        return spool

    def test_zeek_is_given_a_time_and_stopped_when_it_runs_out(self):
        capture = self.spooled("a.pcap") / "a.pcap"
        runs = []

        def fake(cmd, **kw):
            runs.append((cmd, kw))
            if "zeek" in cmd:
                raise analyze.subprocess.TimeoutExpired(cmd, kw["timeout"])
            return analyze.subprocess.CompletedProcess(cmd, 0)

        with mock.patch.object(analyze.subprocess, "run", fake):
            with self.assertRaises(analyze.ZeekTimeout):
                ZEEK_LOGS(capture)
            # Docker not answering: the capture is not what took the time
            self.stopped.return_value = False
            with self.assertRaises(analyze.subprocess.TimeoutExpired), redirect_stderr(io.StringIO()):
                ZEEK_LOGS(capture)
            self.stopped.reset_mock()
            self.stopped.return_value = True
            with self.assertRaises(analyze.ZeekTimeout):
                ZEEK_LOGS(capture)
        self.assertEqual(runs[0][1]["timeout"], analyze.ZEEK_SECONDS)
        self.stopped.assert_called_once()
        # its logs are deleted all the same, and that step has a time too
        self.assertIn("rm -rf /logs/* /logs/.[!.]*", runs[-1][0])
        self.assertTrue(runs[-1][1]["timeout"])
        self.assertEqual(list((analyze.HOME / "work").iterdir()), [])
        cmd = runs[0][0]
        for flags in (["--cpus", "1"], ["--label", analyze.ZEEK_LABEL]):
            self.assertIn(flags, [cmd[i:i + len(flags)] for i in range(len(cmd))], flags)

    def test_the_zeek_that_is_stopped_is_the_one_with_the_label(self):
        runs = []

        def fake(cmd, **kw):
            runs.append(cmd)
            return analyze.subprocess.CompletedProcess(cmd, 0, stdout="abc123\ndef456\n" if "ps" in cmd else "")

        with mock.patch.object(analyze.subprocess, "run", fake):
            self.assertTrue(self.stop_zeek())
        self.assertEqual(runs, [["docker", "ps", "-q", "--filter", f"label={analyze.ZEEK_LABEL}"],
                                ["docker", "kill", "abc123", "def456"]])
        runs.clear()
        with mock.patch.object(analyze.subprocess, "run", lambda cmd, **kw: (_ for _ in ()).throw(OSError("no docker"))):
            with redirect_stderr(io.StringIO()):
                self.assertFalse(self.stop_zeek())  # a batch goes on without it

    def test_logs_that_cannot_be_cleared_do_not_change_what_the_analysis_gave(self):
        capture = self.spooled("a.pcap") / "a.pcap"

        def fake(cmd, **kw):
            if "zeek" not in cmd:
                raise analyze.subprocess.TimeoutExpired(cmd, kw["timeout"])
            return analyze.subprocess.CompletedProcess(cmd, 0)

        with mock.patch.object(analyze.subprocess, "run", fake), redirect_stderr(io.StringIO()):
            self.assertEqual(set(ZEEK_LOGS(capture)), {"conn", "dns", "ssl", "quic", "http"})

    def test_a_log_of_zeeks_is_read_only_as_a_file_of_its_own_and_of_a_size(self):
        work = analyze.HOME / "w"
        work.mkdir()
        self.assertEqual(analyze.zeek_log(work / "conn.log"), [])
        (work / "conn.log").write_text('#fields\n{"uid": "C1"}\n{"uid": "C2"}\n')
        self.assertEqual(analyze.zeek_log(work / "conn.log"), [{"uid": "C1"}, {"uid": "C2"}])
        # a link to a file of the host's, in the place of a log
        secret = analyze.HOME / "secret"
        secret.write_text('{"uid": "from elsewhere"}\n')
        (work / "dns.log").symlink_to(secret)
        with self.assertRaises(OSError):
            analyze.zeek_log(work / "dns.log")
        (work / "ssl.log").mkdir()
        os.mkfifo(work / "quic.log")
        for name in ("ssl.log", "quic.log"):
            with self.assertRaises((OSError, ValueError)):
                analyze.zeek_log(work / name)
        (work / "http.log").write_text('{"uid": "C1"}\n[1, 2]\n')
        with mock.patch.object(analyze, "ZEEK_LOG_BYTES", 8), self.assertRaises(analyze.ZeekTooMuch):
            analyze.zeek_log(work / "conn.log")
        with self.assertRaises(analyze.ZeekTooMuch):
            analyze.zeek_log(work / "conn.log", 8)
        # a line that is not an object is not a row
        self.assertEqual(analyze.zeek_log(work / "http.log"), [{"uid": "C1"}])

    def test_the_logs_of_one_capture_have_one_size_between_them_and_more_counts_as_a_try(self):
        spool = self.spooled("a.pcap", "b.pcap")
        row = b'{"uid": "C1", "ts": 1}\n'

        def fake(cmd, **kw):
            if "zeek" in cmd:
                work = Path(next(a for a in cmd if a.endswith(":/logs")).split(":")[0])
                big = kw["stdin"].name.endswith("a.pcap")
                for name in ("conn", "dns", "ssl"):
                    (work / f"{name}.log").write_bytes(row * (40 if big else 1))
            return analyze.subprocess.CompletedProcess(cmd, 0)

        # each log fits on its own; together a.pcap's do not
        with mock.patch.object(analyze.subprocess, "run", fake), mock.patch.object(analyze, "ZEEK_LOG_BYTES", len(row) * 100), \
                mock.patch.object(analyze, "merge"), redirect_stderr(io.StringIO()):
            self.assertEqual(len(ZEEK_LOGS(spool / "b.pcap")["conn"]), 1)
            with self.assertRaises(analyze.ZeekTooMuch):
                ZEEK_LOGS(spool / "a.pcap")
            with mock.patch.object(analyze, "zeek_logs", ZEEK_LOGS):
                analyze.batch()
        self.assertEqual(sorted(p.name for p in spool.iterdir()), ["a.pcap", "a.tries"])
        self.assertEqual(analyze.tries(spool / "a.pcap"), 1)

    def test_a_batch_first_stops_the_zeek_an_earlier_one_left(self):
        analyze.batch()
        self.stopped.assert_called_once()

    def test_a_capture_zeek_does_not_finish_is_tried_a_few_times_then_deleted(self):
        spool = self.spooled("a.pcap", "b.pcap")
        calls = []

        def logs(path):
            calls.append(path.name)
            if path.name == "a.pcap":
                raise analyze.ZeekTimeout("Zeek did not finish")
            return {name: [] for name in ("conn", "dns", "ssl", "quic", "http")}

        with mock.patch.object(analyze, "zeek_logs", logs), redirect_stderr(io.StringIO()):
            for _ in range(analyze.CAPTURE_TRIES + 2):
                self.spooled("b.pcap")
                analyze.batch()
        self.assertEqual(calls.count("a.pcap"), analyze.CAPTURE_TRIES)
        self.assertEqual(calls.count("b.pcap"), analyze.CAPTURE_TRIES + 2)
        self.assertEqual(list(spool.iterdir()), [])
        self.assertEqual(analyze.status()["given_up"], 1)
        self.assertEqual(analyze.status()["waiting"], 0)
        # counted for a day
        (analyze.HOME / "given-up").write_text(f"{time.time() - 2 * 86400:.0f}\n")
        self.assertEqual(analyze.status()["given_up"], 0)

    def test_a_capture_that_was_given_up_leaves_its_hours_in_the_report_and_not_in_the_summary(self):
        spool = self.spooled("a.pcap")
        (spool / "a.pcap").write_bytes(pcap(239, [(T0, nflog(segment("10.8.1.3", 50000, "198.51.100.1", 443, 60)))]))
        (spool / "a.tries").write_text(str(analyze.CAPTURE_TRIES - 1))
        with mock.patch.object(analyze, "zeek_logs", side_effect=analyze.ZeekFailed("Zeek ended with 1")), \
                redirect_stderr(io.StringIO()):
            analyze.batch()
        self.assertEqual(list(spool.iterdir()), [])
        node = spool.name
        r = analyze.report(node, "10.8.1.3")
        self.assertEqual((r["empty"], r["missed"]), (True, [analyze.hour_of(T0)]))
        # nothing the device connected to is kept with them, and a leader is not told the hours
        self.assertNotIn("198.51.100.1", analyze.state_path(node, "10.8.1.3").read_text())
        self.assertNotIn("missed", analyze.summary(node, "10.8.1.3"))
        self.assertNotIn("missed", analyze.report(node, "10.8.1.4"))

    def test_a_run_killed_while_on_a_capture_counts_and_docker_failing_does_not(self):
        spool = self.spooled("a.pcap")
        with mock.patch.object(analyze, "zeek_logs", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            analyze.batch()
        self.assertEqual(analyze.tries(spool / "a.pcap"), 1)
        failed = analyze.subprocess.CalledProcessError
        for code, want in ((125, failed), (127, failed), (1, analyze.ZeekFailed), (137, analyze.ZeekFailed)):
            def fake(cmd, code=code, **kw):
                if "zeek" in cmd:
                    raise failed(code, cmd)
                return analyze.subprocess.CompletedProcess(cmd, 0)
            with mock.patch.object(analyze.subprocess, "run", fake), self.assertRaises(want):
                ZEEK_LOGS(spool / "a.pcap")

    def test_a_failure_that_is_not_time_running_out_is_tried_again_every_run(self):
        spool = self.spooled("a.pcap")

        def logs(path):
            raise analyze.subprocess.TimeoutExpired(["docker"], 600)  # Docker itself did not answer

        with mock.patch.object(analyze, "zeek_logs", logs), redirect_stderr(io.StringIO()):
            for _ in range(analyze.CAPTURE_TRIES + 2):
                analyze.batch()
        self.assertEqual(analyze.status()["given_up"], 0)
        with mock.patch.object(analyze, "zeek_logs", lambda path: {name: [] for name in ("conn", "dns", "ssl", "quic", "http")}):
            analyze.batch()
        self.assertEqual(list(spool.iterdir()), [])

    def test_the_count_goes_with_a_capture_that_is_analysed(self):
        spool = self.spooled("a.pcap")
        (spool / "a.tries").write_text("2")
        with mock.patch.object(analyze, "zeek_logs", lambda path: {name: [] for name in ("conn", "dns", "ssl", "quic", "http")}):
            analyze.batch()
        self.assertEqual(list(spool.iterdir()), [])

    def test_purge_leaves_work_alone_while_a_batch_runs_and_a_second_batch_does_not_start(self):
        spool = self.spooled("a.pcap")
        left = analyze.HOME / "work" / "tmprunning"
        left.mkdir(parents=True)
        held = analyze.batch_lock()
        self.addCleanup(held.close)
        analyze.purge(8)
        self.assertTrue(left.exists())
        with mock.patch.object(analyze, "zeek_logs", side_effect=AssertionError("a second batch ran")), \
                redirect_stderr(io.StringIO()):
            analyze.batch()
        self.assertTrue((spool / "a.pcap").exists())
        held.close()
        analyze.purge(8)
        self.assertFalse(left.exists())

    def test_the_units_bound_a_run_and_purge_has_its_own_timer(self):
        units = Path(analyze.__file__).parent / "systemd"
        batch = (units / "vessel-inspect-batch.service").read_text()
        self.assertIn("TimeoutStartSec=", batch)
        self.assertNotIn("purge", batch)
        self.assertIn("analyze.py purge --days 8", (units / "vessel-inspect-purge.service").read_text())
        self.assertIn("OnUnitActiveSec=1h", (units / "vessel-inspect-purge.timer").read_text())
        # both write under the inspection's directory and nowhere else on the host
        for name in ("vessel-inspect-batch.service", "vessel-inspect-purge.service"):
            unit = (units / name).read_text().splitlines()
            for line in ("ProtectSystem=strict", "ReadWritePaths=/var/lib/vessel-inspect", "PrivateTmp=yes", "NoNewPrivileges=yes"):
                self.assertIn(line, unit, name)
            self.assertTrue(any(line.startswith("MemoryMax=") for line in unit), name)

    def test_a_capture_that_breaks_the_analysis_does_not_hold_back_the_ones_after_it(self):
        spool = analyze.HOME / "spool" / "n"
        spool.mkdir(parents=True)
        for name in ("a.pcap", "b.pcap"):
            (spool / name).write_bytes(pcap(101, [(T0, ip("10.8.1.3", "1.1.1.1", 100))]))
        good = analyze.zeek_logs

        def logs(path):
            if path.name == "a.pcap":
                raise KeyError("ts")  # a row of Zeek's without a field the analysis reads
            return {name: [] for name in ("conn", "dns", "ssl", "quic", "http")}

        analyze.zeek_logs = logs
        try:
            analyze.batch()
        finally:
            analyze.zeek_logs = good
        self.assertEqual([f.name for f in spool.iterdir()], ["a.pcap"])


class Recv(Base):
    def setUp(self):
        super().setUp()
        recv.NODES.clear()
        recv.NODES.update({"100.64.0.1": "node-1", "100.64.0.2": "n"})

    def stream(self, data, peer="100.64.0.1"):
        async def go():
            reader = asyncio.StreamReader()
            reader.feed_data(data)
            reader.feed_eof()

            class W:
                def close(self):
                    pass

                def get_extra_info(self, name):
                    return (peer, 40000)

            await recv.handle(reader, W())

        asyncio.run(go())
        return sorted((analyze.HOME / "spool").glob("*/*"))

    def test_a_stream_becomes_a_complete_file(self):
        body = pcap(239, [(T0, nflog(ip("10.8.1.3", "1.1.1.1", 100)))])
        files = self.stream(b"vessel-inspect node-1\n" + body)
        self.assertEqual([f.parent.name for f in files], ["node-1"])
        self.assertEqual(files[0].suffix, ".pcap")
        self.assertEqual(files[0].read_bytes(), body)

    def test_a_stream_cut_mid_packet_keeps_the_whole_packets(self):
        one = pcap(101, [(T0, ip("10.8.1.3", "1.1.1.1", 100))])
        files = self.stream(b"vessel-inspect node-1\n" + one + struct.pack("<IIII", T0, 0, 100, 100) + b"xx")
        self.assertEqual(files[0].read_bytes(), one)

    def hold_open(self, check, peer="100.64.0.1"):
        """A stream that has sent one packet and stays connected."""
        body = pcap(239, [(T0, nflog(ip("10.8.1.3", "1.1.1.1", 100)))])

        def suffixes():
            return [f.suffix for f in (analyze.HOME / "spool").glob("*/*")]

        async def go():
            reader = asyncio.StreamReader()
            reader.feed_data(b"vessel-inspect node-1\n" + body)

            class W:
                def close(self):
                    pass

                def get_extra_info(self, name):
                    return (peer, 40000)

            task = asyncio.create_task(recv.handle(reader, W()))
            await asyncio.sleep(0.01)
            self.assertEqual(suffixes(), [".part"])
            self.assertEqual(analyze.status()["connected"], ["node-1"])
            check()
            self.assertEqual(suffixes(), [".pcap"])
            reader.feed_eof()
            await task
            self.assertEqual(recv.spools, set())
            self.assertEqual(analyze.status()["connected"], [])

        asyncio.run(go())

    def connection(self, data=b"", peer="100.64.0.1", name=b"node-1"):
        """A connection that stays open: its reader, and the task handling it."""
        reader = asyncio.StreamReader()
        reader.feed_data(b"vessel-inspect " + name + b"\n" + pcap(239, [(T0, nflog(ip("10.8.1.3", "1.1.1.1", 100)))]) + data)

        class W:
            closed = False

            def close(self):
                self.closed = True

            def get_extra_info(self, name):
                return (peer, 40000)

        writer = W()
        return reader, writer, asyncio.create_task(recv.handle(reader, writer))

    def test_a_node_has_one_connection_and_the_newer_one_stays(self):
        async def go():
            _, first_writer, first = self.connection()
            await asyncio.sleep(0.01)
            other_reader, _, other = self.connection(peer="100.64.0.2", name=b"n")
            await asyncio.sleep(0.01)
            self.assertEqual(len(recv.spools), 2)
            # the node connects again while its old connection never closed on this side
            second_reader, _, second = self.connection()
            await asyncio.sleep(0.01)
            self.assertTrue(first.done() and first_writer.closed)
            self.assertFalse(second.done() or other.done())
            self.assertEqual(sorted(s.dir.name for s in recv.spools), ["n", "node-1"])
            self.assertEqual(recv.live, {"node-1": second, "n": other})
            # what the old connection had received is a whole file, and the new one writes its own
            self.assertEqual(sorted(f.suffix for f in (analyze.HOME / "spool" / "node-1").iterdir()), [".part", ".pcap"])
            self.assertEqual(analyze.status()["connected"], ["n", "node-1"])
            for reader in (second_reader, other_reader):
                reader.feed_eof()
            await asyncio.gather(second, other)
            self.assertEqual((recv.live, recv.spools), ({}, set()))

        asyncio.run(go())

    def test_connections_that_come_at_once_leave_one(self):
        async def go():
            _, _, first = self.connection()
            await asyncio.sleep(0.01)
            # both find the first one there, and wait for it to end at the same time
            later = [self.connection() for _ in range(3)]
            await asyncio.sleep(0.05)
            going = [task for _, _, task in later if not task.done()]
            self.assertTrue(first.done())
            self.assertEqual(len(going), 1)
            self.assertEqual(recv.live, {"node-1": going[0]})
            self.assertEqual([s.dir.name for s in recv.spools], ["node-1"])
            self.assertEqual(sorted(f.suffix for f in (analyze.HOME / "spool" / "node-1").iterdir()).count(".part"), 1)
            for reader, _, _ in later:
                reader.feed_eof()
            await asyncio.gather(*going)
            self.assertEqual((recv.live, recv.spools), ({}, set()))
            self.assertEqual(list((analyze.HOME / "spool" / "node-1").glob("*.part")), [])

        asyncio.run(go())

    def test_a_connection_that_never_says_who_it_is_does_not_end_the_nodes_own(self):
        async def go():
            reader, _, mine = self.connection()
            await asyncio.sleep(0.01)
            silent = asyncio.StreamReader()
            silent.feed_data(b"vessel-inspect n\n")  # the node's address, another's name
            silent.feed_eof()

            class W:
                def close(self):
                    pass

                def get_extra_info(self, name):
                    return ("100.64.0.1", 40001)

            await recv.handle(silent, W())
            self.assertFalse(mine.done())
            self.assertEqual(recv.live, {"node-1": mine})
            reader.feed_eof()
            await mine

        asyncio.run(go())

    def test_a_node_with_its_share_waiting_is_hung_up_on_and_the_others_are_not(self):
        spool = analyze.HOME / "spool" / "node-1"
        spool.mkdir(parents=True)
        (spool / "old.pcap").write_bytes(b"x" * 100)
        with mock.patch.object(recv, "NODE_BYTES", 100):
            files = self.stream(b"vessel-inspect node-1\n" + pcap(239, [(T0, nflog(ip("10.8.1.3", "1.1.1.1", 100)))]))
            self.assertEqual([f.name for f in files], ["old.pcap"])
            files = self.stream(b"vessel-inspect n\n" + pcap(239, [(T0, nflog(ip("10.8.1.4", "1.1.1.1", 100)))]), peer="100.64.0.2")
            self.assertEqual(sorted(f.parent.name for f in files), ["n", "node-1"])
        # once the analysis has taken what was waiting, the node is listened to again
        (spool / "old.pcap").unlink()
        with mock.patch.object(recv, "NODE_BYTES", 100):
            self.stream(b"vessel-inspect node-1\n" + pcap(239, [(T0, nflog(ip("10.8.1.3", "1.1.1.1", 100)))]))
        self.assertEqual(len(list(spool.glob("*.pcap"))), 1)
        self.assertEqual((recv.live, recv.spools), ({}, set()))

    def test_a_quiet_stream_is_cut_by_the_clock_without_another_packet(self):
        def check():
            spool = next(iter(recv.spools))
            recv.cut_old()
            self.assertIsNotNone(spool.file)
            spool.started -= recv.ROTATE_SECONDS
            recv.cut_old()

        self.hold_open(check)

    def test_the_portal_can_have_everything_cut_now(self):
        self.hold_open(recv.cut_all)

    def test_a_partial_file_left_by_a_crash_goes_with_the_old_captures(self):
        spool = analyze.HOME / "spool" / "n"
        spool.mkdir(parents=True)
        (spool / "a.part").write_bytes(b"x")
        os.utime(spool / "a.part", (1, 1))
        analyze.purge(8)
        self.assertEqual(list(spool.iterdir()), [])

    def test_stopping_the_service_keeps_what_it_has_received(self):
        body = pcap(239, [(T0, nflog(ip("10.8.1.3", "1.1.1.1", 100)))])
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]

        async def go():
            task = asyncio.create_task(recv.main())
            await asyncio.sleep(0.05)
            _, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(b"vessel-inspect node-1\n" + body)
            await writer.drain()
            await asyncio.sleep(0.05)
            os.kill(os.getpid(), signal.SIGTERM)
            await asyncio.wait_for(task, 5)
            writer.close()

        with mock.patch.dict(os.environ, {"VESSEL_INSPECT_LISTEN": f"127.0.0.1:{port}",
                                          "VESSEL_INSPECT_NODES": "node-1=127.0.0.1"}):
            asyncio.run(go())
        files = sorted((analyze.HOME / "spool").glob("*/*"))
        self.assertEqual([f.suffix for f in files], [".pcap"])
        self.assertEqual(files[0].read_bytes(), body)

    def test_a_bad_name_is_refused(self):
        self.assertEqual(self.stream(b"vessel-inspect ../etc\n" + bytes(24)), [])

    def test_a_silly_packet_length_ends_the_stream(self):
        files = self.stream(b"vessel-inspect n\n" + bytes(24) + struct.pack("<IIII", T0, 0, 10**9, 10), peer="100.64.0.2")
        self.assertEqual(len(files), 0)

    def test_only_a_node_is_listened_to(self):
        body = pcap(239, [(T0, nflog(ip("10.8.1.3", "1.1.1.1", 100)))])
        for peer in ("100.64.0.9", "127.0.0.1", "::1", None):
            self.assertEqual(self.stream(b"vessel-inspect node-1\n" + body, peer=peer), [], peer)
        self.assertFalse((analyze.HOME / "spool" / "node-1").exists())

    def test_a_node_cannot_send_in_the_name_of_another(self):
        body = pcap(239, [(T0, nflog(ip("10.8.1.3", "1.1.1.1", 100)))])
        self.assertEqual(self.stream(b"vessel-inspect node-1\n" + body, peer="100.64.0.2"), [])
        self.assertEqual([f.parent.name for f in self.stream(b"vessel-inspect n\n" + body, peer="100.64.0.2")], ["n"])

    def test_a_node_reaching_us_over_a_mapped_address_is_still_that_node(self):
        body = pcap(239, [(T0, nflog(ip("10.8.1.3", "1.1.1.1", 100)))])
        self.assertEqual(len(self.stream(b"vessel-inspect node-1\n" + body, peer="::ffff:100.64.0.1")), 1)

    def test_the_list_of_nodes_is_read_strictly(self):
        self.assertEqual(recv.parse_nodes("sg=100.64.0.1  jp=100.64.0.2"), {"100.64.0.1": "sg", "100.64.0.2": "jp"})
        self.assertEqual(recv.parse_nodes(""), {})
        for bad in ("sg", "sg=", "sg=nowhere", "../x=100.64.0.1", "sg=100.64.0.1 sg=100.64.0.2", "sg=100.64.0.1 jp=100.64.0.1"):
            with self.assertRaises(SystemExit, msg=bad):
                recv.parse_nodes(bad)

    def test_without_a_list_of_nodes_the_service_does_not_start(self):
        with mock.patch.dict(os.environ, {"VESSEL_INSPECT_LISTEN": "127.0.0.1:1"}), self.assertRaises(SystemExit):
            os.environ.pop("VESSEL_INSPECT_NODES", None)
            asyncio.run(recv.main())


if __name__ == "__main__":
    unittest.main()
