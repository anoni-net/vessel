"""Research inspections (toomore/anoni-net-ws#535): what the analysis host keeps sealed, and the maintainer's tool."""

import base64
import csv
import datetime as dt
import gzip
import io
import subprocess
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "research"))
import analyze
import research
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from test_inspect import T0, Base, age_keypair, dns, ip, logs, needs_age, nflog, old_age, pcap, segment

UNTIL = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 7 * 86400))
SECRET = "secret-site.example"


def keypair():
    private = X25519PrivateKey.generate()
    return private, base64.b64encode(research.raw_public(private)).decode()


class ResearchCase(Base):
    """A device marked for research on node n1, and a capture with it and another device in."""

    def setUp(self):
        super().setUp()
        self.private, self.x25519 = keypair()
        self.good = analyze.zeek_logs
        self.addCleanup(setattr, analyze, "zeek_logs", self.good)
        analyze.zeek_logs = lambda path: logs(
            conn=[{"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "id.orig_p": 50000, "id.resp_h": "1.1.1.1", "id.resp_p": 443,
                   "proto": "tcp", "orig_ip_bytes": 100, "resp_ip_bytes": 900},
                  {"ts": T0, "uid": "C2", "id.orig_h": "10.8.1.4", "id.orig_p": 50001, "id.resp_h": "2.2.2.2", "id.resp_p": 443,
                   "proto": "tcp"}],
            ssl=[{"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "server_name": SECRET},
                 {"ts": T0, "uid": "C2", "id.orig_h": "10.8.1.4", "server_name": "other-device.example"}])

    def capture(self, name="a.pcap"):
        spool = analyze.HOME / "spool" / "n1"
        spool.mkdir(parents=True, exist_ok=True)
        (spool / name).write_bytes(pcap(101, [(T0, segment("10.8.1.3", 50000, "1.1.1.1", 443, 100)),
                                              (T0, segment("1.1.1.1", 443, "10.8.1.3", 50000, 900)),
                                              (T0, segment("10.8.1.4", 50001, "2.2.2.2", 443, 300))]))

    def start(self, address="10.8.1.3"):
        with redirect_stderr(io.StringIO()):
            return analyze.research_start("n1", address, UNTIL)

    def opened(self, rid):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out = Path(tmp.name) / "out"
        with redirect_stderr(io.StringIO()):
            research.open_dir(self.private, analyze.research_dir(rid), out)
        return out

    def plain_files(self):
        """Every file under HOME that holds a name of the device's in the clear, but the inspection's own state: it lists
        the sites for the ordinary report, and goes when the inspection ends."""
        return [p for p in analyze.HOME.rglob("*") if p.is_file() and SECRET.encode() in p.read_bytes() and p.parent.parent.name != "state"]


class Research(ResearchCase):
    """X25519 keys, as before: .sealed files with a box for each key."""

    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {"VESSEL_INSPECT_RESEARCH_KEYS": self.x25519})
        env.start()
        self.addCleanup(env.stop)

    def test_status_says_whether_a_research_inspection_can_start(self):
        self.assertTrue(analyze.status()["research"])
        for keys in ("", "not-a-key", f"{self.x25519} age1pq1" + "q" * 1952):
            with mock.patch.dict(os.environ, {"VESSEL_INSPECT_RESEARCH_KEYS": keys}), redirect_stderr(io.StringIO()):
                self.assertFalse(analyze.status()["research"], keys[:12])

    def test_the_marked_device_is_kept_sealed_and_opens_with_the_key(self):
        rid = self.start()
        self.capture()
        analyze.batch()
        files = sorted(f.name for f in analyze.research_dir(rid).glob("*.sealed"))
        self.assertEqual(files, ["a.logs.sealed", "a.pcap.sealed"])
        self.assertEqual(self.plain_files(), [])
        out = self.opened(rid)
        rows = list(csv.DictReader((out / "destinations.csv").open()))
        self.assertEqual([(r["destination"], r["up_bytes"], r["down_bytes"]) for r in rows], [(SECRET, "100", "900")])
        # the capture holds the device's packets both ways, and the other device's not at all
        packets = list(analyze.ipv4_packets(out / "a.pcap"))
        self.assertEqual([(src, dst) for _, _, src, dst in packets], [("10.8.1.3", "1.1.1.1"), ("1.1.1.1", "10.8.1.3")])
        self.assertNotIn(b"other-device", (out / "a.logs.json").read_bytes())

    def test_the_bytes_come_from_the_packets_the_node_cut_not_zeeks_counts(self):
        analyze.zeek_logs = lambda path: logs(
            conn=[{"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "id.orig_p": 50000, "id.resp_h": "1.1.1.1", "id.resp_p": 443,
                   "proto": "tcp", "orig_ip_bytes": 52, "resp_ip_bytes": 52}],
            ssl=[{"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "server_name": SECRET}])
        rid = self.start()
        spool = analyze.HOME / "spool" / "n1"
        spool.mkdir(parents=True, exist_ok=True)
        (spool / "a.pcap").write_bytes(pcap(239, [(T0, nflog(segment("10.8.1.3", 50000, "1.1.1.1", 443, 52))),
                                                  (T0, nflog(segment("1.1.1.1", 443, "10.8.1.3", 50000, 52))),
                                                  (T0, nflog(segment("1.1.1.1", 443, "10.8.1.3", 50000, 4912)))]))
        analyze.batch()
        rows = list(csv.DictReader((self.opened(rid) / "destinations.csv").open()))
        self.assertEqual([(r["destination"], r["up_bytes"], r["down_bytes"]) for r in rows], [(SECRET, "52", "4964")])

    def test_the_table_holds_everything_opened_into_the_folder(self):
        rid = self.start()
        self.capture()
        analyze.batch()
        out = self.opened(rid)
        # what the other key opened into the same folder, as from before the keys were changed
        (out / "b.logs.json").write_text(json.dumps(logs(
            conn=[{"ts": T0 + 900, "uid": "C1", "id.orig_h": "10.8.1.3", "id.resp_h": "3.3.3.3", "id.resp_p": 443,
                   "proto": "tcp", "orig_ip_bytes": 1, "resp_ip_bytes": 2}],
            ssl=[{"ts": T0 + 900, "uid": "C1", "id.orig_h": "10.8.1.3", "server_name": "earlier.example"}])))
        (out / "b.pcap").write_bytes(pcap(101, []))
        with redirect_stderr(io.StringIO()):
            research.open_dir(self.private, analyze.research_dir(rid), out)
        rows = list(csv.DictReader((out / "destinations.csv").open()))
        self.assertEqual(sorted(r["destination"] for r in rows), ["earlier.example", SECRET])
        (out / "destinations.csv").unlink()
        with mock.patch.object(sys, "argv", ["research.py", "table", "--dir", str(out)]), redirect_stderr(io.StringIO()):
            research.main()
        self.assertEqual(len(list(csv.DictReader((out / "destinations.csv").open()))), 2)

    def test_a_device_that_is_not_marked_leaves_nothing(self):
        self.start("10.8.1.9")
        self.capture()
        analyze.batch()
        self.assertEqual(list((analyze.HOME / "research").rglob("*.sealed")), [])

    def test_once_the_portal_cleared_the_address_a_new_inspection_there_is_not_research(self):
        rid = self.start()
        analyze.state_path("n1", "10.8.1.3").unlink()  # what `clear` does as an inspection ends or starts
        self.capture()
        analyze.batch()
        self.assertEqual(list(analyze.research_dir(rid).glob("*.sealed")), [])

    def test_without_a_key_nothing_is_kept_and_it_cannot_start(self):
        rid = self.start()
        for keys in ("", "not-a-key", base64.b64encode(b"short").decode()):
            with mock.patch.dict(os.environ, {"VESSEL_INSPECT_RESEARCH_KEYS": keys}), redirect_stderr(io.StringIO()):
                self.capture()
                analyze.batch()
                self.assertEqual(list(analyze.research_dir(rid).glob("*")), [analyze.research_dir(rid) / "meta.json"])
                with self.assertRaises(SystemExit):
                    analyze.research_start("n1", "10.8.1.5", UNTIL)

    def test_a_capture_done_again_replaces_its_files(self):
        rid = self.start()
        for _ in range(2):
            self.capture()
            analyze.batch()
        self.assertEqual(len(list(analyze.research_dir(rid).glob("*.sealed"))), 2)

    def test_research_that_fails_does_not_keep_the_capture_or_the_report_back(self):
        self.start()
        self.capture()
        with mock.patch.object(analyze, "seal", side_effect=OSError("disk")), redirect_stderr(io.StringIO()):
            analyze.batch()
        self.assertEqual(list((analyze.HOME / "spool" / "n1").iterdir()), [])
        self.assertEqual(analyze.report("n1", "10.8.1.3")["hours"][0]["up"], 100)
        self.assertEqual(self.plain_files(), [])

    def test_a_mark_is_not_taken_past_the_days_an_inspection_runs(self):
        day = lambda n: (dt.datetime.now(dt.UTC) + dt.timedelta(days=n)).date().isoformat()  # noqa: E731
        for n, address in ((0, "10.8.1.3"), (7, "10.8.1.5"), (analyze.RESEARCH_UNTIL_DAYS, "10.8.1.6")):
            self.assertTrue(analyze.research_start("n1", address, day(n)))
        for n in (analyze.RESEARCH_UNTIL_DAYS + 1, 30, 4000):
            with self.assertRaises(SystemExit) as stopped:
                analyze.research_start("n1", "10.8.1.7", day(n))
            self.assertIn("days away", str(stopped.exception.code))
        self.assertNotIn("research", analyze.load_state("n1", "10.8.1.7"))
        self.assertEqual(len(list((analyze.HOME / "research").iterdir())), 3)

    def test_delete_fails_while_anything_of_it_is_left(self):
        rid = self.start()
        with mock.patch.object(analyze.shutil, "rmtree"), self.assertRaises(SystemExit) as stopped:
            analyze.research_stop(rid, delete=True)
        self.assertIn("could not be deleted", str(stopped.exception.code))
        analyze.research_stop(rid, delete=True)
        self.assertFalse(analyze.research_dir(rid).exists())

    def test_stop_ends_keeping_and_delete_removes_it(self):
        rid = self.start()
        analyze.research_stop(rid)
        self.capture()
        analyze.batch()
        self.assertEqual(list(analyze.research_dir(rid).glob("*.sealed")), [])
        self.assertNotIn("research", analyze.load_state("n1", "10.8.1.3"))
        analyze.research_stop(rid, delete=True)
        self.assertFalse(analyze.research_dir(rid).exists())

    def test_the_portal_retrying_a_start_deletes_the_old_mark_and_keeps_the_new(self):
        # app/inspections.py: clear, mark, and the node fails to start copying; the next try clears and marks again,
        # then deletes the first one, which must leave the second marked
        clear = lambda: analyze.state_path("n1", "10.8.1.3").unlink(missing_ok=True)  # noqa: E731
        clear()
        first = self.start()
        clear()
        second = self.start()
        analyze.research_stop(first, delete=True)
        self.assertFalse(analyze.research_dir(first).exists())
        self.assertEqual(analyze.load_state("n1", "10.8.1.3")["research"], second)
        self.capture()
        analyze.batch()
        self.assertEqual(len(list(analyze.research_dir(second).glob("*.sealed"))), 2)

    def test_stop_then_clear_and_deleting_what_is_gone(self):
        # the end of a research inspection: stop, then the portal clears the address
        rid = self.start()
        analyze.research_stop(rid)
        analyze.state_path("n1", "10.8.1.3").unlink()
        self.assertTrue(analyze.research_meta(rid))
        # the report's deletion after the analysis host's own purge: nothing left, and no error
        analyze.research_stop(rid, delete=True)
        analyze.research_stop(rid, delete=True)
        analyze.research_stop(rid)
        self.assertFalse(analyze.research_dir(rid).exists())

    def test_purge_deletes_it_at_its_time(self):
        rid = self.start()
        meta = analyze.research_meta(rid)
        self.assertEqual(meta["delete_at"] - meta["until"], analyze.RESEARCH_DAYS * 86400)
        analyze.purge(8)
        self.assertTrue(analyze.research_dir(rid).exists())
        meta["delete_at"] = int(time.time()) - 1
        (analyze.research_dir(rid) / "meta.json").write_text(json.dumps(meta))
        analyze.purge(8)
        self.assertFalse(analyze.research_dir(rid).exists())

    def test_a_broken_meta_does_not_stop_purge_or_the_others(self):
        rid = self.start()
        broken = analyze.HOME / "research" / "0123456789abcdef"
        broken.mkdir()
        (broken / "meta.json").write_text('{"node": "n1"}')
        old = analyze.state_path("n1", "10.8.1.7")
        old.write_text("{}")
        os.utime(old, (0, 0))
        self.capture()
        analyze.batch()
        self.assertEqual(len(list(analyze.research_dir(rid).glob("*.sealed"))), 2)
        analyze.purge(8)
        self.assertFalse(old.exists())
        self.assertTrue(broken.exists())  # a day old first, in case it is being written
        os.utime(broken, (0, 0))
        analyze.purge(8)
        self.assertFalse(broken.exists())

    def test_the_nodes_nflog_captures_are_cut_to_the_device(self):
        path = analyze.HOME / "n.pcap"
        path.write_bytes(pcap(239, [(T0, nflog(ip("10.8.1.3", "1.1.1.1", 100))), (T0, nflog(ip("10.8.1.4", "1.1.1.1", 100))),
                                    (T0, nflog(ip("10.8.1.253", "10.8.1.3", 80)))]))
        cut = analyze.HOME / "cut.pcap"
        cut.write_bytes(analyze.device_packets(path, "10.8.1.3"))
        self.assertEqual([(src, dst) for _, _, src, dst in analyze.ipv4_packets(cut)],
                         [("10.8.1.3", "1.1.1.1"), ("10.8.1.253", "10.8.1.3")])

    def test_list_says_when_the_mark_is_gone(self):
        rid = self.start()
        self.assertTrue(analyze.research_list()[0]["marked"])
        analyze.state_path("n1", "10.8.1.3").unlink()
        self.assertEqual([(r["id"], r["marked"]) for r in analyze.research_list()], [(rid, False)])

    def test_stopping_early_brings_the_deletion_forward(self):
        rid = self.start()
        analyze.research_stop(rid)
        meta = analyze.research_meta(rid)
        self.assertLessEqual(meta["delete_at"], time.time() + analyze.RESEARCH_DAYS * 86400)

    def test_a_lookup_in_an_earlier_capture_names_a_later_connection(self):
        first = logs(dns=[{"ts": T0, "id.orig_h": "10.8.1.3", "query": "cached.example", "answers": ["3.3.3.3"]}])
        later = logs(conn=[{"ts": T0 + 900, "uid": "C9", "id.orig_h": "10.8.1.3", "id.resp_h": "3.3.3.3", "id.resp_p": 443,
                            "proto": "tcp"},
                           {"ts": T0 + 900, "uid": "C8", "id.orig_h": "10.8.1.3", "id.resp_h": "10.8.1.253", "id.resp_p": 53,
                            "proto": "udp"}])
        self.assertEqual(list(research.destinations([first, later])), ["cached.example"])

    def test_an_id_is_never_a_path(self):
        with self.assertRaises(SystemExit):
            analyze.research_stop("../state", delete=True)

    def test_every_key_gets_a_box_and_a_key_opens_only_its_own(self):
        other, public = keypair()
        both = f"{os.environ['VESSEL_INSPECT_RESEARCH_KEYS']} {public}"
        with mock.patch.dict(os.environ, {"VESSEL_INSPECT_RESEARCH_KEYS": both}):
            rid = self.start()
            self.capture()
            analyze.batch()
        sealed = json.loads((analyze.research_dir(rid) / "a.logs.sealed").read_text())
        mine = research.fingerprint(research.raw_public(self.private))
        self.assertEqual(len(sealed["boxes"]), 2)
        theirs = next(b for b in sealed["boxes"] if b["key"] != mine)
        with self.assertRaises(InvalidTag):
            research.unseal(self.private, theirs)
        self.assertIn(SECRET.encode(), gzip.decompress(research.unseal(other, theirs)))

    def test_research_data_does_not_open_as_a_report(self):
        box = analyze.seal(b"x", os.environ["VESSEL_INSPECT_RESEARCH_KEYS"])  # the report's info
        with self.assertRaises(InvalidTag):
            research.unseal(self.private, box)


@needs_age
class ResearchPQ(ResearchCase):
    """The same with post-quantum keys: one .age file for every maintainer, opened with age."""

    def setUp(self):
        super().setUp()
        analyze._age_checked.clear()
        self.identity, self.public = age_keypair()
        self.other, other_public = age_keypair()
        env = mock.patch.dict(os.environ, {"VESSEL_INSPECT_RESEARCH_KEYS": f"{self.public} {other_public}"})
        env.start()
        self.addCleanup(env.stop)

    def opened_with(self, key, rid):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out = Path(tmp.name) / "out"
        err = io.StringIO()
        with redirect_stderr(err):
            research.open_dir(key, analyze.research_dir(rid), out)
        return out, err.getvalue()

    def test_every_key_opens_the_one_file(self):
        rid = self.start()
        self.capture()
        analyze.batch()
        files = sorted(f.name for f in analyze.research_dir(rid).iterdir())
        self.assertEqual(files, ["a.logs.age", "a.pcap.age", "meta.json"])
        self.assertTrue((analyze.research_dir(rid) / "a.logs.age").read_bytes().startswith(b"age-encryption.org/v1\n"))
        self.assertEqual(self.plain_files(), [])
        self.assertEqual(analyze.research_list()[0]["files"], 2)
        for identity in (self.identity, self.other):
            out, err = self.opened_with(identity, rid)
            self.assertIn("opened 2, not sealed to this key 0", err)
            rows = list(csv.DictReader((out / "destinations.csv").open()))
            self.assertEqual([(r["destination"], r["up_bytes"], r["down_bytes"]) for r in rows], [(SECRET, "100", "900")])
            packets = list(analyze.ipv4_packets(out / "a.pcap"))
            self.assertEqual([(src, dst) for _, _, src, dst in packets], [("10.8.1.3", "1.1.1.1"), ("1.1.1.1", "10.8.1.3")])
            self.assertNotIn(b"other-device", (out / "a.logs.json").read_bytes())

    def test_the_key_comes_from_stdin_as_gpg_gives_it(self):
        rid = self.start()
        self.capture()
        analyze.batch()
        with mock.patch.object(sys, "stdin", io.StringIO(self.identity)):
            key = research.read_key("-")
        out, _ = self.opened_with(key, rid)
        self.assertTrue((out / "a.pcap").exists())

    def test_a_key_that_is_not_one_of_them_opens_nothing(self):
        rid = self.start()
        self.capture()
        analyze.batch()
        stranger, _ = age_keypair()
        out, err = self.opened_with(stranger, rid)
        self.assertIn("opened 0, not sealed to this key 2", err)
        self.assertFalse((out / "a.pcap").exists())

    def test_a_folder_from_before_and_after_the_change_opens_each_with_its_own_key(self):
        rid = self.start()
        with mock.patch.dict(os.environ, {"VESSEL_INSPECT_RESEARCH_KEYS": self.x25519}):
            self.capture("a.pcap")
            analyze.batch()
        self.capture("b.pcap")
        analyze.batch()
        self.assertEqual(sorted(f.name for f in analyze.research_dir(rid).glob("*.*.*")),
                         ["a.logs.sealed", "a.pcap.sealed", "b.logs.age", "b.pcap.age"])
        out, err = self.opened_with(self.private, rid)
        self.assertIn("opened 2, not sealed to this key 2", err)
        self.assertTrue((out / "a.pcap").exists())
        out, err = self.opened_with(self.identity, rid)
        self.assertIn("opened 2, not sealed to this key 2", err)
        self.assertTrue((out / "b.pcap").exists())

    def test_a_capture_done_again_replaces_its_files(self):
        rid = self.start()
        for _ in range(2):
            self.capture()
            analyze.batch()
        self.assertEqual(len(list(analyze.research_dir(rid).glob("*.age"))), 2)

    def test_mixed_kinds_keep_nothing_and_cannot_start(self):
        rid = self.start()
        mixed = f"{self.public} {self.x25519}"
        with mock.patch.dict(os.environ, {"VESSEL_INSPECT_RESEARCH_KEYS": mixed}):
            err = io.StringIO()
            with redirect_stderr(err):
                self.assertEqual(analyze.research_keys(), [])
            self.assertIn("mixed", err.getvalue())
            with redirect_stderr(io.StringIO()):
                self.capture()
                analyze.batch()
                with self.assertRaises(SystemExit):
                    analyze.research_start("n1", "10.8.1.5", UNTIL)
        self.assertEqual(list(analyze.research_dir(rid).iterdir()), [analyze.research_dir(rid) / "meta.json"])
        self.assertEqual(analyze.report("n1", "10.8.1.3")["hours"][0]["up"], 100)

    def test_without_a_usable_age_nothing_is_kept_and_it_cannot_start(self):
        rid = self.start()
        with tempfile.TemporaryDirectory() as tmp:
            for age in (str(Path(tmp) / "missing"), old_age(tmp)):
                analyze._age_checked.clear()
                with mock.patch.dict(os.environ, {"VESSEL_INSPECT_AGE": age}), redirect_stderr(io.StringIO()) as err:
                    with self.assertRaises(SystemExit) as stop:
                        analyze.research_start("n1", "10.8.1.5", UNTIL)
                    self.assertIn("age", str(stop.exception))
                    self.capture()
                    analyze.batch()
                self.assertIn("research: age", err.getvalue())
                analyze._age_checked.clear()
                with mock.patch.dict(os.environ, {"VESSEL_INSPECT_AGE": age}):
                    self.assertFalse(analyze.status()["research"])
                # the capture is gone all the same, and nothing of it is kept, sealed or not
                self.assertEqual(list((analyze.HOME / "spool" / "n1").iterdir()), [])
                self.assertEqual(list(analyze.research_dir(rid).iterdir()), [analyze.research_dir(rid) / "meta.json"])
                self.assertEqual(self.plain_files(), [])


@needs_age
class Keygen(unittest.TestCase):
    def test_a_key_is_never_written_over(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "key"
            with redirect_stderr(io.StringIO()) as err:
                research.keygen(str(path))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            public = err.getvalue().split("VESSEL_INSPECT_RESEARCH_KEYS=")[1].split()[0]
            self.assertTrue(analyze.PQ_KEY.fullmatch(public))
            self.assertIn("AGE-SECRET-KEY-PQ-1", path.read_text())
            derived = subprocess.run([research.command("age-keygen"), "-y", str(path)], capture_output=True, text=True,
                                     check=True).stdout.strip()
            self.assertEqual(derived, public)
            before = path.read_bytes()
            with self.assertRaises(FileExistsError), redirect_stderr(io.StringIO()):
                research.keygen(str(path))
            self.assertEqual(path.read_bytes(), before)

    def test_to_stdout_for_gpg(self):
        out = io.StringIO()
        with redirect_stderr(io.StringIO()) as err, mock.patch.object(sys, "stdout", out):
            research.keygen("-")
        self.assertIn("AGE-SECRET-KEY-PQ-1", out.getvalue())
        self.assertNotIn("AGE-SECRET-KEY", err.getvalue())
        self.assertIn("VESSEL_INSPECT_RESEARCH_KEYS=age1pq1", err.getvalue())

    def test_without_age_keygen_no_file_is_left(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"PATH": tmp}):
            path = Path(tmp) / "key"
            with self.assertRaises(SystemExit):
                research.keygen(str(path))
            self.assertFalse(path.exists())


REPORT = {"device": "a phone", "period": "a week", "read_on": "a day", "verdict": {"kind": "check", "label": "to check"},
          "blocks": [{"h": "Conclusion", "id": "conclusion"}, {"p": "`a.example` is **fine**"},
                     {"table": {"head": ["what", "how much"], "rows": [["video", "5 GB"]]}},
                     {"item": {"title": "t", "happened": "h", "means": "m", "todo": ["one", "two"], "tech": "x"}},
                     {"item": {"title": "t", "happened": "h", "means": "m", "before": "b", "todo": "one", "tech": "x"}}]}


def run(*argv):
    out = io.StringIO()
    with mock.patch.object(sys, "argv", ["research.py", *argv]), redirect_stderr(io.StringIO()) as err, \
            mock.patch.object(sys, "stdout", out):
        research.main()
    return out.getvalue(), err.getvalue()


class WhereItWrites(unittest.TestCase):
    """A key, an opened folder and a sealed report stay out of a git repository, and are the maintainer's alone."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.addCleanup(os.umask, os.umask(0o022))
        self.outside = Path(d.name) / "outside"
        self.repo = Path(d.name) / "repo"
        (self.repo / ".git").mkdir(parents=True)
        (self.repo / "sub").mkdir()
        self.outside.mkdir()

    def run_main(self, *argv):
        with mock.patch.object(sys, "argv", ["research.py", *argv]), redirect_stderr(io.StringIO()):
            research.main()

    def test_nothing_is_written_inside_a_repository(self):
        report = self.outside / "report.json"
        report.write_text(json.dumps(REPORT))
        table = self.outside / "destinations.csv"
        table.write_text(HEAD)
        _, public = keypair()
        # a worktree's .git is a file, and a path is inside from any depth
        (self.outside / "worktree").mkdir()
        (self.outside / "worktree" / ".git").write_text("gitdir: elsewhere\n")
        for inside in (self.repo, self.repo / "sub", self.outside / "worktree"):
            for argv in (("keygen", "--out", str(inside / "key")),
                         ("open", "--key", "-", "--in", str(self.outside), "--out", str(inside / "opened")),
                         ("seal", "--to", public, "--in", str(report), "--out", str(inside / "sealed.json")),
                         ("diff", "--before", str(table), "--after", str(table), "--out", str(inside / "diff.csv")),
                         ("baseline", "make", "--dir", str(self.outside), "--to", "x", "--out", str(inside / "summary.json")),
                         ("baseline", "open", "--key", "-", "--in", str(table), "--out", str(inside / "before.json"))):
                with self.subTest(argv=argv), self.assertRaises(SystemExit) as stopped:
                    self.run_main(*argv)
                self.assertIn("inside the git repository", str(stopped.exception))
            self.assertEqual([p.name for p in inside.iterdir() if p.name not in (".git", "sub")], [])

    def test_outside_one_the_files_are_the_owners_alone(self):
        report = self.outside / "report.json"
        report.write_text(json.dumps(REPORT))
        _, public = keypair()
        self.run_main("seal", "--to", public, "--in", str(report), "--out", str(self.outside / "sealed.json"))
        self.assertEqual((self.outside / "sealed.json").stat().st_mode & 0o777, 0o600)

    def test_open_writes_into_a_new_folder_or_one_it_opened_before(self):
        private, _ = keypair()
        source = self.outside / "sealed"
        source.mkdir()
        mine = self.outside / "notes"
        mine.mkdir()
        (mine / "notes.txt").write_text("mine\n")
        with self.assertRaises(SystemExit) as stopped, redirect_stderr(io.StringIO()):
            research.open_dir(private, source, mine)
        self.assertIn("not a folder research.py open wrote", str(stopped.exception))
        self.assertEqual([p.name for p in mine.iterdir()], ["notes.txt"])
        out = self.outside / "opened"
        for _ in range(2):  # a second key into the same folder
            with redirect_stderr(io.StringIO()):
                research.open_dir(private, source, out)
        self.assertTrue((out / research.OPENED_MARK).is_file())


class Findings(Base):
    """`findings` makes an ordinary inspection's checks again over what `open` wrote, with analyze.py's own code."""

    def setUp(self):
        super().setUp()
        self.lists_dir = analyze.HOME / "lists"
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.addCleanup(os.umask, os.umask(0o022))
        self.opened = Path(d.name) / "opened"
        self.opened.mkdir()
        (self.opened / research.OPENED_MARK).write_text("opened\n")
        # two captures, as `open` writes them: the device looks a listed name up, then connects to it
        (self.opened / "a.logs.json").write_text(json.dumps(logs(dns=[dns("x.evil.example")])))
        (self.opened / "a.pcap").write_bytes(pcap(101, [(T0, segment("10.8.1.3", 50000, "1.1.1.1", 443, 100))]))
        (self.opened / "b.logs.json").write_text(json.dumps(logs(
            dns=[dns("x.evil.example", ts=T0 + 3600)],
            conn=[{"ts": T0 + 3600, "uid": "C1", "id.orig_h": "10.8.1.3", "id.orig_p": 50001, "id.resp_h": "1.1.1.1",
                   "id.resp_p": 443, "proto": "tcp", "history": "ShADadfF"}])))
        # the lists are the analysis host's, there already: nothing is downloaded
        self.update = mock.patch.object(analyze, "update_lists", side_effect=AssertionError("downloaded"))
        self.update.start()
        self.addCleanup(self.update.stop)

    def run_main(self, *argv):
        with mock.patch.object(sys, "argv", ["research.py", *argv]), redirect_stderr(io.StringIO()) as err:
            research.main()
        return err.getvalue()

    def test_the_checks_are_an_ordinary_inspections(self):
        home = analyze.HOME
        (report,) = research.findings(self.opened, self.lists_dir)
        self.assertEqual(report["address"], "10.8.1.3")
        self.assertEqual({c["id"]: c["count"] for c in report["checks"]}["cti"], 2)
        (hit,) = [f for f in report["findings"] if f["kind"] == "cti"]
        self.assertEqual((hit["name"], hit["count"]), ("evil.example", 2))
        # the lists' date goes with the checks, and analyze.py is left as it was
        self.assertIsNotNone(report["lists_at"])
        self.assertEqual(analyze.HOME, home)
        self.assertEqual(sorted(p.name for p in self.lists_dir.iterdir()), sorted(analyze.list_files()))

    def test_lists_a_day_old_are_downloaded_again(self):
        old = time.time() - 2 * 86400
        for path in self.lists_dir.iterdir():
            os.utime(path, (old, old))
        self.update.stop()
        with mock.patch.object(analyze, "update_lists", return_value=[]) as update:
            research.findings(self.opened, self.lists_dir)
        update.assert_called_once()
        self.update.start()

    def test_written_next_to_the_opened_data_for_done_to_delete(self):
        out = self.run_main("findings", "--dir", str(self.opened), "--lists", str(self.lists_dir))
        self.assertIn("10.8.1.3: spyware 0, stalkerware 0, malware 0, cti 2", out)
        written = self.opened / research.FINDINGS
        self.assertEqual(json.loads(written.read_text())[0]["address"], "10.8.1.3")
        self.assertEqual(written.stat().st_mode & 0o777, 0o600)
        self.run_main("done", "--dir", str(self.opened))
        self.assertFalse(self.opened.exists())

    def test_a_folder_open_did_not_write_is_never_marked(self):
        (self.opened / research.OPENED_MARK).unlink()
        with self.assertRaises(SystemExit) as stopped:
            self.run_main("findings", "--dir", str(self.opened), "--lists", str(self.lists_dir))
        self.assertIn("--out", str(stopped.exception))
        out = self.opened.parent / "findings.json"
        self.run_main("findings", "--dir", str(self.opened), "--lists", str(self.lists_dir), "--out", str(out))
        self.assertTrue(out.is_file())
        self.assertFalse((self.opened / research.OPENED_MARK).exists())
        self.assertFalse((self.opened / research.FINDINGS).exists())
        # nor written inside a repository
        repo = self.opened.parent / "repo"
        (repo / ".git").mkdir(parents=True)
        with self.assertRaises(SystemExit) as stopped:
            self.run_main("findings", "--dir", str(self.opened), "--lists", str(self.lists_dir), "--out", str(repo / "f.json"))
        self.assertIn("inside the git repository", str(stopped.exception))


class ResearchReportTool(unittest.TestCase):
    """A research report as the maintainers write it: checked to have the page's shape, sealed to the person's key, and
    what `open` wrote deleted after."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.report = self.dir / "report.json"
        self.report.write_text(json.dumps(REPORT, ensure_ascii=False))

    def test_check_takes_the_shape_the_page_draws(self):
        self.assertIn("1 sections, 2 findings", run("check", "--in", str(self.report))[1])
        for bad, said in [
            ({**REPORT, "extra": 1}, "keys"),
            ({**REPORT, "verdict": {"kind": "fine", "label": "x"}}, "verdict.kind"),
            ({**REPORT, "blocks": [{"p": "no heading first"}]}, "blocks[0]"),
            ({**REPORT, "blocks": [{"h": "x", "id": "Not An Id"}]}, "blocks[0].id"),
            ({**REPORT, "blocks": [{"h": "x"}, {"table": {"head": ["a", "b"], "rows": [["1"]]}}]}, "as many cells"),
            ({**REPORT, "blocks": [{"h": "x"}, {"html": "<b>"}]}, "one of h, p, ul, table, item"),
            ({**REPORT, "blocks": [{"h": "x"}, {"p": "x" * 9000}]}, "text of up to"),
            ({**REPORT, "blocks": [{"h": "x"}, {"item": {**REPORT["blocks"][-1]["item"], "before": 1}}]}, "item.before"),
        ]:
            self.report.write_text(json.dumps(bad))
            with self.assertRaises(SystemExit) as caught:
                run("check", "--in", str(self.report))
            self.assertIn(said, str(caught.exception))

    def test_sealed_to_an_x25519_key_it_opens_as_a_research_report_only(self):
        private, public = keypair()
        sealed = json.loads(run("seal", "--to", public, "--in", str(self.report))[0])
        self.assertEqual(set(sealed), {"epk", "iv", "ct"})
        self.assertEqual(json.loads(open_x25519(private, sealed, b"vessel-research-report")), REPORT)
        # with the info of an inspection's report it does not open: one cannot pass for the other
        with self.assertRaises(InvalidTag):
            open_x25519(private, sealed, b"vessel-inspection-report")

    @needs_age
    def test_sealed_to_a_post_quantum_key_it_is_an_age_file_of_kind_research(self):
        identity, public = age_keypair()
        out = self.dir / "sealed.json"
        run("seal", "--to", public, "--in", str(self.report), "--out", str(out))
        sealed = json.loads(out.read_text())
        self.assertEqual(sealed["v"], 2)
        from test_inspect import age_open
        self.assertEqual(json.loads(age_open(identity, base64.b64decode(sealed["age"]))), {"kind": "research", "data": REPORT})

    def test_a_report_that_is_not_one_is_not_sealed(self):
        _, public = keypair()
        self.report.write_text(json.dumps({**REPORT, "blocks": []}))
        with self.assertRaises(SystemExit):
            run("seal", "--to", public, "--in", str(self.report))
        self.report.write_text(json.dumps(REPORT))
        with self.assertRaises(SystemExit) as caught:
            run("seal", "--to", "not a key", "--in", str(self.report))
        self.assertIn("not a key", str(caught.exception))

    def test_done_deletes_only_a_folder_open_wrote(self):
        opened = self.dir / "opened"
        opened.mkdir()
        (opened / "a.pcap").write_bytes(b"x")
        with self.assertRaises(SystemExit):
            run("done", "--dir", str(opened), "--also", str(self.report))
        self.assertTrue((opened / "a.pcap").exists() and self.report.exists())
        (opened / research.OPENED_MARK).write_text("x")
        with self.assertRaises(SystemExit):
            run("done", "--dir", str(opened), "--also", str(self.dir / "missing.json"))
        self.assertTrue(opened.exists())
        run("done", "--dir", str(opened), "--also", str(self.report))
        self.assertFalse(opened.exists() or self.report.exists())

    def test_open_marks_its_folder(self):
        private, _ = keypair()
        out = self.dir / "out"
        with redirect_stderr(io.StringIO()):
            research.open_dir(private, self.dir, out)
        self.assertTrue((out / research.OPENED_MARK).is_file())


HEAD = "destination,connections,up_bytes,down_bytes,first_utc,last_utc,hours,ports\n"


class Diff(unittest.TestCase):
    """Two inspections of one device compared, for the report's 「跟上次比較」 (tools/research/REPORT.md)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def table(self, name, rows):
        path = self.dir / name
        path.write_text(HEAD + "".join(",".join(map(str, r)) + "\n" for r in rows))
        return path

    def diff(self, *extra):
        before = self.table("before.csv", [
            # 10 hours of data: 2026-12-01 00:00 to 10:00
            ("a.tracker.example", 40, 1000, 2000, "2026-12-01 00:00:00", "2026-12-01 10:00:00", 10, "tcp/443"),
            ("b.tracker.example", 20, 500, 500, "2026-12-01 01:00:00", "2026-12-01 09:00:00", 8, "tcp/443"),
            ("stalker.example.com.tw", 30, 9000, 100, "2026-12-01 00:10:00", "2026-12-01 09:50:00", 10, "tcp/443"),
            ("mail.example.org", 10, 100, 100, "2026-12-01 02:00:00", "2026-12-01 03:00:00", 2, "tcp/993"),
            ("cdn.photos.example", 5, 100, 5000, "2026-12-01 04:00:00", "2026-12-01 05:00:00", 2, "tcp/443"),
            ("203.0.113.7", 2, 10, 10, "2026-12-01 05:00:00", "2026-12-01 05:00:00", 1, "udp/3478"),
        ])
        after = self.table("after.csv", [
            # 20 hours of data: twice as long, so the same number of connections is half as many an hour
            ("x.tracker.example", 120, 3000, 6000, "2026-12-20 00:00:00", "2026-12-20 20:00:00", 20, "tcp/443"),
            ("mail.example.org", 10, 100, 100, "2026-12-20 02:00:00", "2026-12-20 03:00:00", 2, "tcp/993"),
            ("cdn.photos.example", 20, 100, 5000, "2026-12-20 04:00:00", "2026-12-20 05:00:00", 2, "tcp/443"),
            ("new.example.net", 3, 10, 10, "2026-12-20 06:00:00", "2026-12-20 06:00:00", 1, "tcp/443"),
        ])
        out = self.dir / "diff.csv"
        run("diff", "--before", str(before), "--after", str(after), "--out", str(out), *extra)
        return {row["site"]: row for row in csv.DictReader(out.open())}, out

    def test_names_go_under_their_domain_and_each_side_is_counted_per_hour_of_data(self):
        rows, _ = self.diff()
        self.assertEqual(rows["tracker.example"]["names"], "a.tracker.example b.tracker.example x.tracker.example")
        self.assertEqual((rows["tracker.example"]["before_connections"], rows["tracker.example"]["after_connections"]), ("60", "120"))
        self.assertEqual((rows["tracker.example"]["before_per_hour"], rows["tracker.example"]["after_per_hour"]), ("6.00", "6.00"))
        self.assertEqual(rows["tracker.example"]["change"], "remains")
        self.assertEqual(rows["example.com.tw"]["change"], "gone")
        self.assertEqual(rows["example.com.tw"]["after_connections"], "0")
        # the same 10 connections in twice the hours
        self.assertEqual(rows["example.org"]["change"], "reduced")
        self.assertEqual(rows["photos.example"]["change"], "more")
        self.assertEqual(rows["example.net"]["change"], "new")
        self.assertEqual(rows["203.0.113.7"]["change"], "gone")
        self.assertEqual(rows["tracker.example"]["before_bytes"], "4000")

    def test_what_changed_comes_first(self):
        rows, _ = self.diff()
        self.assertEqual([r["change"] for r in rows.values()],
                         ["gone", "gone", "reduced", "more", "new", "remains"])
        # of two gone, the one with more bytes first
        self.assertEqual(list(rows)[:2], ["example.com.tw", "203.0.113.7"])

    def test_the_hours_of_data_given_take_the_place_of_the_span(self):
        # 20 hours before as well: mail.example.org is as often as it was
        rows, _ = self.diff("--before-hours", "20", "--after-hours", "20")
        self.assertEqual(rows["example.org"]["change"], "remains")
        self.assertEqual(rows["tracker.example"]["change"], "more")
        with self.assertRaises(SystemExit):
            self.diff("--before-hours", "0")

    def test_the_comparison_is_the_maintainers_alone(self):
        self.addCleanup(os.umask, os.umask(0o022))
        _, out = self.diff()
        self.assertEqual(out.stat().st_mode & 0o777, 0o600)

    def test_a_file_that_is_not_a_destinations_table_is_refused(self):
        other = self.dir / "other.csv"
        other.write_text("site,change\nexample.com,gone\n")
        with self.assertRaises(SystemExit) as caught:
            run("diff", "--before", str(other), "--after", str(other))
        self.assertIn("not a destinations.csv", str(caught.exception))

    def test_the_table_open_writes_is_one_diff_reads(self):
        (self.dir / "a.logs.json").write_text(json.dumps(logs(
            conn=[{"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "id.resp_h": "1.1.1.1", "id.resp_p": 443, "proto": "tcp",
                   "orig_ip_bytes": 10, "resp_ip_bytes": 20},
                  {"ts": T0 + 5400, "uid": "C2", "id.orig_h": "10.8.1.3", "id.resp_h": "198.51.100.4", "id.resp_p": 443,
                   "proto": "tcp", "orig_ip_bytes": 1, "resp_ip_bytes": 2}],
            ssl=[{"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "server_name": "api.example.com"}])))
        research.write_table(self.dir)
        sites, hours = research.read_destinations(self.dir / "destinations.csv")
        self.assertEqual(hours, 2)  # an hour and a half, from the first connection to the last
        self.assertEqual({k: (v["connections"], v["bytes"]) for k, v in sites.items()},
                         {"example.com": (1, 30), "198.51.100.4": (1, 3)})

    def test_site_of(self):
        for name, site in [("a.b.example.com", "example.com"), ("www.example.com.tw", "example.com.tw"),
                           ("example.co.jp", "example.co.jp"), ("a.example.io", "example.io"), ("localhost", "localhost"),
                           ("2001:db8::1", "2001:db8::1"), ("192.0.2.1", "192.0.2.1"), ("Example.COM.", "example.com")]:
            self.assertEqual(research.site_of(name), site)


class Screening(Base):
    """`ioc`: the spyware screening of an opened inspection, from lists downloaded beforehand and indicators.csv."""

    def setUp(self):
        super().setUp()
        lists = analyze.HOME / "lists"
        lists.mkdir(exist_ok=True)
        (lists / "stalkerware.txt").write_text("spy.example\n")
        (lists / "malware.txt").write_text("; RPZ\nbad.example CNAME .\n")
        (lists / "cti.txt").write_text("# CTI\nphish.example\n")
        (lists / "stalkerware-apps.csv").write_text("type,indicator,app\ndomain,spy.example,SpyApp\n")
        (lists / "spyware.csv").write_text("type,indicator,app\ndomain,c2.mercenary.example,Campaign A\n"
                                           "ipv4,203.0.113.66,Campaign A\n")
        self.opened = analyze.HOME / "opened"
        self.opened.mkdir()

    def screen(self, ended=None, **kw):
        (self.opened / "a.logs.json").write_text(json.dumps(logs(**kw)))
        with redirect_stderr(io.StringIO()):
            rows = research.write_ioc(self.opened, analyze.HOME, ended, io.StringIO())
        return {(r["category"], r["kind"], r["indicator"]): r for r in rows}

    def test_every_indicator_says_where_it_was_published(self):
        names, addresses = research.read_indicators()
        self.assertGreater(len(names) + len(addresses), 100)
        for sources in [*names.values(), *addresses.values()]:
            for source in sources:
                self.assertRegex(source["published"], r"^\d{4}-\d\d-\d\d$")
                self.assertTrue(source["family"] and source["source"])
                self.assertRegex(source["url"], r"^https://")
        # a public resolver or a shared host is not an indicator, whatever a report lists
        self.assertNotIn("223.5.5.5", addresses)
        self.assertFalse(any(analyze.is_local(ip) for ip in addresses))

    def test_a_name_from_indicators_csv_names_its_report(self):
        rows = self.screen(ended="2026-12-01", dns=[{"ts": T0, "id.orig_h": "10.8.1.3", "query": "www.weetogether.top",
                                                     "answers": ["198.51.100.9"]}],
                           conn=[{"ts": T0 + 1, "uid": "C1", "id.orig_h": "10.8.1.3", "id.resp_h": "198.51.100.9",
                                  "id.resp_p": 443, "proto": "tcp", "conn_state": "SF"}])
        hit = rows[("hit", "spyware", "www.weetogether.top")]
        self.assertEqual((hit["name"], hit["published"], hit["after_end"]), ("MOONSHINE", "2025-04-09", "no"))
        self.assertIn("NCSC UK", hit["source"])
        self.assertEqual((hit["lookups"], hit["connections"]), (1, 1))
        self.assertIn("198.51.100.9", hit["seen"])

    def test_a_report_published_after_the_inspection_is_marked(self):
        rows = self.screen(ended="2025-01-01", dns=[dns("vsa.ahamar.com")])
        self.assertEqual(rows[("hit", "spyware", "vsa.ahamar.com")]["after_end"], "yes")
        self.assertEqual(self.screen(dns=[dns("vsa.ahamar.com")])[("hit", "spyware", "vsa.ahamar.com")]["after_end"], "")

    def test_an_address_alone_is_a_hit_of_its_investigation(self):
        rows = self.screen(conn=[{"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "id.resp_h": "203.0.113.66",
                                  "id.resp_p": 443, "proto": "tcp", "conn_state": "SF"}])
        hit = rows[("hit", "spyware", "203.0.113.66")]
        self.assertEqual((hit["how"], hit["name"], hit["source"]), ("address", "Campaign A", "MVT mvt-indicators: Campaign A"))

    def test_each_list_its_own_row(self):
        rows = self.screen(dns=[dns("api.spy.example"), dns("x.bad.example"), dns("phish.example"),
                                dns("c2.mercenary.example"), dns("example.org")])
        self.assertEqual(rows[("hit", "stalkerware", "spy.example")]["name"], "SpyApp")
        self.assertEqual(rows[("hit", "spyware", "c2.mercenary.example")]["name"], "Campaign A")
        self.assertIn(("hit", "malware", "bad.example"), rows)
        self.assertIn(("hit", "cti", "phish.example"), rows)
        self.assertFalse(any(k[2] == "example.org" for k in rows))

    def test_exclude_txt_is_left_out_as_on_the_host(self):
        analyze.EXCLUDE.write_text("www.weetogether.top\n")
        self.assertNotIn(("hit", "spyware", "www.weetogether.top"), self.screen(dns=[dns("www.weetogether.top")]))

    def test_what_is_worth_an_experts_look(self):
        conn = [{"ts": T0, "uid": "S1", "id.orig_h": "10.8.1.3", "id.resp_h": "198.51.100.1", "id.resp_p": 443,
                 "proto": "tcp", "conn_state": "SF"},
                {"ts": T0, "uid": "S2", "id.orig_h": "10.8.1.3", "id.resp_h": "198.51.100.2", "id.resp_p": 443,
                 "proto": "tcp", "conn_state": "SF"}]
        conn += [{"ts": T0 + 600 * i, "uid": f"T{i}", "id.orig_h": "10.8.1.3", "id.resp_h": "198.51.100.3",
                  "id.resp_p": 5555, "proto": "tcp", "conn_state": "SF"} for i in range(10)]
        rows = self.screen(conn=conn, ssl=[{"ts": T0, "uid": "S1", "validation_status": "self signed certificate"},
                                           {"ts": T0, "uid": "S2", "server_name": "cdn.example", "sni_matches_cert": False}])
        self.assertIn(("signal", "self_signed", "198.51.100.1"), rows)
        self.assertIn(("signal", "tls_to_address", "198.51.100.1"), rows)
        self.assertIn(("signal", "cert_mismatch", "cdn.example"), rows)
        self.assertNotIn(("signal", "tls_to_address", "198.51.100.2"), rows)
        self.assertEqual(rows[("signal", "address_unusual_port", "198.51.100.3")]["seen"], "tcp/5555")
        self.assertEqual(rows[("signal", "steady", "198.51.100.3")]["seen"], "every 600 s")
        self.assertFalse(any(k[0] == "hit" for k in rows))

    def test_the_resolver_and_the_local_network_are_not_destinations(self):
        rows = self.screen(conn=[{"ts": T0, "uid": "C1", "id.orig_h": "10.8.1.3", "id.resp_h": "10.8.1.1", "id.resp_p": 9999,
                                  "proto": "tcp", "conn_state": "SF"}])
        self.assertEqual(rows, {})

    def test_a_missing_list_is_refused_not_read_as_no_hits(self):
        (analyze.HOME / "lists" / "cti.txt").unlink()
        with self.assertRaises(SystemExit) as caught:
            self.screen(dns=[dns("vsa.ahamar.com")])
        self.assertIn("cti.txt", str(caught.exception))

    def test_the_lists_home_is_given_back(self):
        before, other = analyze.HOME, analyze.HOME / "elsewhere"
        shutil.copytree(analyze.HOME / "lists", other / "lists")
        (self.opened / "a.logs.json").write_text(json.dumps(logs(dns=[dns("api.spy.example")])))
        with redirect_stderr(io.StringIO()):
            rows = research.write_ioc(self.opened, other, None, io.StringIO())
        self.assertEqual(analyze.HOME, before)
        self.assertEqual([r["indicator"] for r in rows], ["spy.example"])

    def test_a_folder_not_opened_is_refused(self):
        with self.assertRaises(SystemExit):
            research.write_ioc(analyze.HOME / "lists", analyze.HOME, None, io.StringIO())

    def test_the_screening_stays_out_of_the_repository(self):
        (self.opened / "a.logs.json").write_text(json.dumps(logs(dns=[dns("vsa.ahamar.com")])))
        inside = Path(__file__).resolve().parents[2] / "ioc.csv"
        with self.assertRaises(SystemExit) as caught:
            run("ioc", "--dir", str(self.opened), "--lists", str(analyze.HOME), "--out", str(inside))
        self.assertIn("outside any repository", str(caught.exception))
        self.assertFalse(inside.exists())

def used(app, domain, first, last=None, hits=1, **kw):
    """A network line of an App Privacy Report, its times in seconds, written as an iPhone in Taipei writes them."""
    return {"type": "networkActivity", "bundleID": app, "domain": domain, "firstTimeStamp": phone_time(first),
            "timeStamp": phone_time(last if last is not None else first), "hits": hits, "context": "", "domainOwner": "",
            "domainType": 2, "initiatedType": "AppInitiated", **kw}


def phone_time(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone(dt.timedelta(hours=8))).isoformat(timespec="milliseconds")


def access(app, kind, step, ts, which="A1"):
    return {"type": "access", "accessor": {"identifier": app, "identifierType": "bundleID"}, "category": kind,
            "identifier": which, "kind": step, "timeStamp": phone_time(ts)}


class Opened(Base):
    """An opened inspection with connections of its own, and an App Privacy Report next to it."""

    def setUp(self):
        super().setUp()
        self.addCleanup(os.umask, os.umask(0o022))
        self.opened = analyze.HOME / "opened"
        self.opened.mkdir()
        (self.opened / research.OPENED_MARK).write_text("")
        self.report = analyze.HOME / "App_Privacy_Report.ndjson"

    def conn(self, uid, ts, host, ip="198.51.100.1", port=50000, up=100, **kw):
        """A connection and its hello, as one capture's rows."""
        return ({"ts": ts, "uid": uid, "id.orig_h": "10.8.1.3", "id.orig_p": port, "id.resp_h": ip, "id.resp_p": 443,
                 "proto": "tcp", "history": "ShADad", "orig_ip_bytes": up, "resp_ip_bytes": 10, **kw},
                {"ts": ts, "uid": uid, "id.orig_h": "10.8.1.3", "server_name": host})

    def capture(self, name, *pairs, **kw):
        (self.opened / f"{name}.logs.json").write_text(json.dumps(logs(
            conn=[c for c, _ in pairs], ssl=[s for _, s in pairs if s], **kw)))


class Apps(Opened):
    """`apps`: which app reached what, from an App Privacy Report next to an opened inspection."""

    def apps(self, *lines):
        """The three tables, apps.csv by destination, and what was printed."""
        self.report.write_text("".join(json.dumps(line) + "\n" for line in lines))
        said = io.StringIO()
        with redirect_stderr(said), mock.patch.object(sys, "argv", ["research.py", "apps", "--dir", str(self.opened),
                                                                    "--report", str(self.report)]):
            research.main()
        tables = {}
        for name in ("apps", "app-domains", "app-access"):
            with (self.opened / f"{name}.csv").open(newline="") as f:
                tables[name] = list(csv.DictReader(f))
        return {r["destination"]: r for r in tables["apps"]}, tables["app-domains"], tables["app-access"], said.getvalue()

    def test_a_destination_has_the_apps_that_reached_it(self):
        self.capture("a", self.conn("C1", T0, "api.one.example"), self.conn("C2", T0, "shared.example"),
                     self.conn("C3", T0, "unknown.example"))
        rows, *_, said = self.apps(used("com.one.app", "api.one.example", T0), used("com.one.app", "shared.example", T0),
                                   used("com.two.app", "Shared.example.", T0))
        self.assertEqual((rows["api.one.example"]["match"], rows["api.one.example"]["apps"]), ("one", "com.one.app"))
        self.assertEqual((rows["shared.example"]["match"], rows["shared.example"]["apps"]), ("several", "com.one.app com.two.app"))
        self.assertEqual((rows["unknown.example"]["match"], rows["unknown.example"]["apps"]), ("none", ""))
        self.assertIn("connections 3: one app 1, several 1, out of time 0, not in the report 1", said)

    def test_time_tells_apps_of_the_same_destination_apart(self):
        self.capture("a", self.conn("C1", T0, "shared.example"), self.conn("C2", T0 + 7200, "shared.example"),
                     self.conn("C3", T0 + 90000, "shared.example"))
        rows, *_ = self.apps(used("com.one.app", "shared.example", T0, T0 + 10), used("com.two.app", "shared.example", T0 - 5, T0 + 7200, 2))
        row = rows["shared.example"]
        # both could have made the first, only one the second, and neither the third: nobody is given that one
        self.assertEqual((row["several_apps"], row["one_app"], row["out_of_time"]), ("1", "1", "1"))
        self.assertEqual(row["apps"], "com.two.app com.one.app")

    def test_a_connection_open_across_captures_keeps_the_time_it_began(self):
        self.capture("a", self.conn("C1", T0, "push.example"))
        on, _ = self.conn("C9", T0 + 300, "push.example", history="Dd")
        self.capture("b", (on, None), dns=[{"ts": T0 + 299, "id.orig_h": "10.8.1.3", "query": "push.example", "answers": ["198.51.100.1"]}])
        rows, *_ = self.apps(used("com.one.app", "push.example", T0))
        self.assertEqual((rows["push.example"]["one_app"], rows["push.example"]["out_of_time"]), ("2", "0"))
        # the same row as a connection of its own is past the app's last time
        self.capture("b", self.conn("C9", T0 + 300, "push.example"))
        rows, *_ = self.apps(used("com.one.app", "push.example", T0))
        self.assertEqual((rows["push.example"]["one_app"], rows["push.example"]["out_of_time"]), ("1", "1"))

    def test_a_name_only_a_lookup_gives_is_counted_as_such(self):
        bare, _ = self.conn("C1", T0, "")
        self.capture("a", (bare, None), dns=[{"ts": T0 - 1, "id.orig_h": "10.8.1.3", "query": "cdn.example", "answers": ["198.51.100.1"]}])
        rows, *_ = self.apps(used("com.one.app", "cdn.example", T0))
        self.assertEqual((rows["cdn.example"]["match"], rows["cdn.example"]["named_by_lookup"]), ("one", "1"))

    def test_what_vessel_did_not_see_says_when_it_was(self):
        self.capture("a", self.conn("C1", T0, "api.one.example"), self.conn("C2", T0 + 5 * 3600, "api.one.example"),
                     dns=[{"ts": T0, "id.orig_h": "10.8.1.3", "query": "ads.example"}])
        _, domains, _, said = self.apps(used("com.one.app", "api.one.example", T0, T0 + 5 * 3600, 2),
                                        used("com.one.app", "away.example", T0 + 2 * 3600),
                                        used("com.one.app", "old.example", T0 - 86400), used("com.one.app", "later.example", T0 + 86400),
                                        used("com.one.app", "ads.example", T0, domainType=1))
        rows = {r["domain"]: r for r in domains}
        self.assertEqual({d: r["first_was"] for d, r in rows.items()}, {
            "api.one.example": "data", "away.example": "gap", "old.example": "before", "later.example": "after", "ads.example": "data"})
        self.assertEqual((rows["api.one.example"]["vessel_connections"], rows["away.example"]["vessel_connections"]), ("2", "0"))
        # looked up and never reached: the node's filter blocked it
        self.assertEqual((rows["ads.example"]["vessel_lookups"], rows["ads.example"]["vessel_connections"], rows["ads.example"]["tracker"]), ("1", "0", "yes"))
        self.assertIn("4 Vessel saw no connection of, 1 at a time it had no data", said)

    def test_an_access_has_what_was_sent_near_it(self):
        self.capture("a", self.conn("C1", T0 + 30, "up.one.example", up=5000), self.conn("C2", T0 + 40, "other.example", up=700),
                     self.conn("C3", T0 + 3600, "up.one.example", up=9))
        _, _, rows, _ = self.apps(access("com.one.app", "microphone", "intervalBegin", T0), access("com.one.app", "microphone", "intervalEnd", T0 + 20),
                                  used("com.one.app", "up.one.example", T0, T0 + 3600, 2), used("com.two.app", "other.example", T0 + 40),
                                  access("com.two.app", "photos", "event", T0 + 7200, "A2"))
        self.assertEqual((rows[0]["app"], rows[0]["kind"], rows[0]["seconds"], rows[0]["was"]), ("com.one.app", "microphone", "20", "data"))
        self.assertEqual((rows[0]["app_up_bytes"], rows[0]["app_destinations"], rows[0]["all_up_bytes"]), ("5000", "up.one.example", "5700"))
        # a single event has no end, and nothing was sent after it
        self.assertEqual((rows[1]["kind"], rows[1]["end_utc"], rows[1]["seconds"], rows[1]["all_up_bytes"]), ("photos", "", "", "0"))

    def test_accesses_are_paired_by_their_identifier(self):
        self.report.write_text("\n".join(json.dumps(x) for x in (
            access("com.one.app", "location", "intervalEnd", T0, "A0"),  # begun before the phone's seven days
            access("com.one.app", "location", "intervalBegin", T0 + 10, "A1"), access("com.one.app", "location", "intervalBegin", T0 + 11, "A2"),
            access("com.one.app", "location", "intervalEnd", T0 + 12, "A2"))))
        _, accesses, left_out = research.read_app_report(self.report)
        self.assertEqual([(a["begin"], a["end"]) for a in accesses], [(None, T0), (T0 + 10, None), (T0 + 11, T0 + 12)])
        self.assertEqual(left_out, 0)

    def test_a_value_that_is_not_what_it_should_be_is_left_out(self):
        self.capture("a", self.conn("C1", T0, "api.one.example"))
        good = used("com.one.app", "api.one.example", T0)
        bad = [{**good, "bundleID": "=HYPERLINK(1)"}, {**good, "bundleID": ["x"]}, {**good, "domain": "a b.example"}, {**good, "hits": True},
               {**good, "firstTimeStamp": "0001-01-01T00:00:00+08:00"}, {**good, "timeStamp": "9999-12-31T23:59:59-08:00"},
               {**good, "timeStamp": "2026-12-23T10:00:00"}, {**good, "timeStamp": 5}, {**good, "firstTimeStamp": phone_time(T0 + 60)},
               {"type": "access", "accessor": "x", "category": "photos", "kind": "event", "timeStamp": phone_time(T0)},
               access("com.one.app", "=1+1", "event", T0), {"type": "something new"}]
        _, domains, accesses, said = self.apps({"_marker": "<metadata>", "version": 1}, {**good, "context": "=1+1"}, *bad)
        self.assertEqual((len(domains), len(accesses), domains[0]["website"]), (1, 0, ""))
        self.assertIn(f"{len(bad)} lines left out", said)
        self.assertNotIn("=", "".join(p.read_text() for p in self.opened.glob("app*.csv")))

    def test_a_line_ends_at_its_newline_alone(self):
        line = json.dumps({**used("com.one.app", "api.one.example", T0), "domainOwner": "One\u2028Two\u0085"}, ensure_ascii=False)
        self.report.write_text(line + "\r\n" + line, encoding="utf-8", newline="")
        network, _, left_out = research.read_app_report(self.report)
        self.assertEqual((len(network), left_out), (2, 0))

    def test_what_is_not_a_report_is_refused_and_not_shown(self):
        for text in ("", "secret words\n", "[1]\n", '{"type": "other"}\n', "\ufffe"):
            self.report.write_text(text, encoding="utf-16" if text == "\ufffe" else "utf-8")
            with self.subTest(text=text), self.assertRaises(SystemExit) as stopped:
                research.read_app_report(self.report)
            self.assertIn("is not an App Privacy Report", str(stopped.exception))
            self.assertNotIn("secret", str(stopped.exception))

    def test_a_report_of_other_days_says_so(self):
        self.capture("a", self.conn("C1", T0, "api.one.example"))
        *_, said = self.apps(used("com.one.app", "api.one.example", T0 - 30 * 86400))
        self.assertIn("not of the same days", said)
        *_, said = self.apps(used("com.one.app", "api.one.example", T0))
        self.assertNotIn("not of the same days", said)

    def test_it_prints_counts_alone_and_done_deletes_the_tables(self):
        self.capture("a", self.conn("C1", T0, "api.one.example"))
        *_, said = self.apps(used("com.one.app", "api.one.example", T0), access("com.one.app", "location", "event", T0))
        for name in ("com.one.app", "api.one.example", "location"):
            self.assertNotIn(name, said)
        self.assertEqual({p.stat().st_mode & 0o777 for p in self.opened.glob("app*.csv")}, {0o600})
        with redirect_stderr(io.StringIO()):
            research.done(self.opened, [self.report])
        self.assertFalse(self.opened.exists() or self.report.exists())

    def test_the_tables_stay_out_of_the_repository_and_of_folders_open_did_not_write(self):
        self.capture("a", self.conn("C1", T0, "api.one.example"))
        self.report.write_text(json.dumps(used("com.one.app", "api.one.example", T0)))
        inside = Path(__file__).resolve().parents[2] / "apps-out"
        with self.assertRaises(SystemExit) as caught:
            run("apps", "--dir", str(self.opened), "--report", str(self.report), "--out", str(inside))
        self.assertIn("outside any repository", str(caught.exception))
        self.assertFalse(inside.exists())
        (self.opened / research.OPENED_MARK).unlink()
        with self.assertRaises(SystemExit) as caught:
            run("apps", "--dir", str(self.opened), "--report", str(self.report))
        self.assertIn("--out", str(caught.exception))
        other = analyze.HOME / "tables"
        run("apps", "--dir", str(self.opened), "--report", str(self.report), "--out", str(other))
        self.assertEqual(sorted(p.name for p in other.iterdir()), ["app-access.csv", "app-domains.csv", "apps.csv"])


class Services(Opened):
    """`services`: what a device reached by service, for the report's 「連往的服務」."""

    def services(self, *argv):
        said = run("services", "--dir", str(self.opened), *argv)[1]
        with (self.opened / "services-used.csv").open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        return rows, json.loads((self.opened / "services-used.json").read_text(encoding="utf-8")), said

    def test_the_table_says_where_each_row_comes_from(self):
        with research.SERVICES.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(tuple(rows[0]), research.SERVICES_FIELDS)
        self.assertEqual(len({r["domain"] for r in rows}), len(rows))
        categories, names = {}, {}
        for r in rows:
            with self.subTest(domain=r["domain"]):
                self.assertEqual(research.host_name(r["domain"]), r["domain"])
                self.assertIn(".", r["domain"])
                self.assertTrue(r["service"] and r["service"] == r["service"].strip())
                # a report in English has a name without Chinese in it, and one in simplified Chinese its own
                if any("\u3000" <= c <= "\u9fff" or "\uff00" <= c for c in r["service"]):
                    self.assertTrue(r["service_en"].isascii() and r["service_en"])
                self.assertEqual(names.setdefault(r["service"], (r["service_en"], r["service_cn"])), (r["service_en"], r["service_cn"]))
                self.assertIn(r["category"], research.CATEGORIES)
                self.assertIn(r["shared"], ("", "yes"))
                self.assertIn(r["basis"], ("site", "page", "certificate", "registry", "third-party"))
                self.assertTrue(r["source"].startswith("https://"))
                dt.date.fromisoformat(r["checked"])
                # one name, one category: a service is one row of the report
                self.assertEqual(categories.setdefault(r["service"], r["category"]), r["category"])
                # what everyone's hosts are never passes for one service's own
                if r["category"] in ("hosting", "ads", "analytics"):
                    self.assertEqual(r["shared"], "yes")

    def test_a_name_belongs_to_the_longest_domain_it_is_under(self):
        table = research.load_services()
        for name, service in (("obs.line-scdn.net", "LINE"), ("LINE.me.", "LINE"), ("notline.me", None), ("line.me.example", None),
                              ("mail.google.com", "Gmail"), ("www.google.com", "Google"), ("tw", None), ("198.51.100.1", None)):
            with self.subTest(name=name):
                self.assertEqual((research.service_of(name, table) or {}).get("service"), service)
        for shared in ("bucket.s3.amazonaws.com", "d111.cloudfront.net", "x.akamaized.net"):
            self.assertEqual(research.service_of(shared, table)["category"], "hosting")

    def test_a_service_is_the_sum_of_its_destinations(self):
        self.capture("a", self.conn("C1", T0, "obs.line-scdn.net", up=5000), self.conn("C2", T0 + 3600, "gateway.line.me", port=50001, up=700),
                     self.conn("C3", T0, "one.unknown.example", port=50002), self.conn("C4", T0, "two.unknown.example", port=50003),
                     (self.conn("C5", T0, "", ip="198.51.100.9", port=50004)[0], None), (self.conn("C6", T0, "", ip="192.168.1.5", port=50005)[0], None))
        rows, blocks, _ = self.services()
        line = next(r for r in rows if r["service"] == "LINE")
        self.assertEqual((line["domains"], line["connections"], line["up_bytes"], line["hours"]), ("line-scdn.net line.me", "2", "5700", "2"))
        self.assertEqual({(r["category"], r["domains"], r["connections"]) for r in rows if not r["service"]},
                         {("unknown", "unknown.example", "2"), ("address", "198.51.100.9", "1"), ("local", "192.168.1.5", "1")})
        # nothing is lost or counted twice on the way from destinations.csv
        table = research.destinations(research.captures_in(self.opened))
        for used_as, here in (("up_bytes", "up"), ("down_bytes", "down"), ("connections", "connections")):
            self.assertEqual(sum(int(r[used_as]) for r in rows), sum(e[here] for e in table.values()))
        self.assertEqual(blocks[2]["table"]["rows"][0], ["LINE（通訊）", "20 B", "5.7 KB", "2 次，1 天裡的 2 個小時", "`line-scdn.net`、`line.me`"])

    def test_bytes_come_from_the_packets_once(self):
        row, hello = self.conn("C1", T0, "gateway.line.me")
        self.capture("a", (row, hello), ({**row, "uid": "C2"}, None))
        (self.opened / "a.pcap").write_bytes(pcap(101, [(T0, segment("10.8.1.3", 50000, "198.51.100.1", 443, 1200)),
                                                        (T0, segment("198.51.100.1", 443, "10.8.1.3", 50000, 900))]))
        rows, *_ = self.services()
        self.assertEqual((sum(int(r["up_bytes"]) for r in rows), sum(int(r["down_bytes"]) for r in rows)), (1200, 900))

    def test_what_is_shared_or_only_looked_up_says_so(self):
        self.capture("a", self.conn("C1", T0, "bucket.s3.amazonaws.com"), self.conn("C2", T0, "graph.facebook.com", port=50001),
                     (self.conn("C3", T0, "", ip="198.51.100.7", port=50002)[0], None),
                     dns=[{"ts": T0 - 1, "id.orig_h": "10.8.1.3", "query": "cdn.shopee.tw", "answers": ["198.51.100.7"]}])
        _, blocks, _ = self.services()
        basis = {r[0].split("（")[0]: r[4] for r in blocks[2]["table"]["rows"]}
        self.assertIn("`bucket.s3.amazonaws.com`。很多服務共用", basis["Amazon 的雲端主機"])
        self.assertIn("其他 App 與網站也會連到這裡", basis["Facebook"])
        self.assertIn("只從 DNS 查詢推得", basis["蝦皮購物"])

    def test_the_app_is_only_what_an_app_privacy_report_says(self):
        self.capture("a", self.conn("C1", T0, "gateway.line.me"), self.conn("C2", T0, "graph.facebook.com", port=50001))
        rows, blocks, _ = self.services()
        self.assertEqual({r["apps"] + r["apps_maybe"] for r in rows}, {""})
        self.assertNotIn("App 隱私權報告", json.dumps(blocks, ensure_ascii=False))
        self.report.write_text("".join(json.dumps(line) + "\n" for line in (
            used("com.line.app", "gateway.line.me", T0), used("com.one.app", "graph.facebook.com", T0), used("com.two.app", "graph.facebook.com", T0))))
        rows, blocks, _ = self.services("--report", str(self.report))
        by = {r["service"]: (r["apps"], r["apps_maybe"]) for r in rows}
        self.assertEqual(by, {"LINE": ("com.line.app", ""), "Facebook": ("", "com.one.app com.two.app")})
        self.assertIn("其中一個或幾個", next(r[4] for r in blocks[2]["table"]["rows"] if r[0].startswith("Facebook")))

    def test_days_are_the_readers(self):
        # 15:30 and 16:30 UTC: one day in UTC, two in Taipei
        at = dt.datetime(2026, 12, 6, 15, 30, tzinfo=dt.UTC).timestamp()
        self.capture("a", self.conn("C1", at, "line.me"), self.conn("C2", at + 3600, "line.me", port=50001))
        self.assertEqual(self.services()[0][0]["days"], "2")
        self.assertEqual(self.services("--tz", "UTC")[0][0]["days"], "1")
        with self.assertRaises(SystemExit):
            self.services("--tz", "../etc/passwd")

    def test_the_blocks_are_ones_the_page_draws(self):
        # more domains than are listed, and a name that would end its `code`
        self.capture("a", self.conn("C0", T0, "a`b**c.example"), self.conn("C1", T0, "line.me", port=49999),
                     *(self.conn(f"D{i}", T0, f"site{i}.example", port=50000 + i) for i in range(research.USED_UNKNOWN + 5)))
        _, blocks, said = self.services()
        report = {"device": "", "period": "", "read_on": "", "verdict": {"kind": "clean", "label": ""}, "blocks": blocks}
        self.assertEqual(research.report_problems(report), [])
        rows = blocks[-1]["table"]["rows"]
        self.assertEqual((len(rows), rows[-1][0], rows[-1][3]), (research.USED_UNKNOWN + 1, "其餘 6 個網域", "6 次"))
        self.assertNotIn("a`b", json.dumps(blocks))
        self.assertIn("domains not in services.csv 106", said)

    def test_it_prints_counts_alone_and_done_deletes_what_it_wrote(self):
        self.capture("a", self.conn("C1", T0, "gateway.line.me"), self.conn("C2", T0, "one.unknown.example", port=50001))
        _, _, said = self.services()
        for name in ("LINE", "line.me", "unknown.example"):
            self.assertNotIn(name, said)
        self.assertEqual({p.stat().st_mode & 0o777 for p in self.opened.glob("services-used.*")}, {0o600})
        with redirect_stderr(io.StringIO()):
            research.done(self.opened, [])
        self.assertFalse(self.opened.exists())

    def test_it_stays_out_of_the_repository_and_of_folders_open_did_not_write(self):
        self.capture("a", self.conn("C1", T0, "line.me"))
        inside = Path(__file__).resolve().parents[2] / "services-out"
        with self.assertRaises(SystemExit) as caught:
            self.services("--out", str(inside))
        self.assertIn("outside any repository", str(caught.exception))
        self.assertFalse(inside.exists())
        (self.opened / research.OPENED_MARK).unlink()
        with self.assertRaises(SystemExit) as caught:
            self.services()
        self.assertIn("--out", str(caught.exception))

    def test_a_folder_not_opened_is_refused(self):
        with self.assertRaises(SystemExit) as caught:
            self.services()
        self.assertIn("has no connections", str(caught.exception))


class Baseline(unittest.TestCase):
    """The comparison summary kept for a second inspection: by site, sealed to the maintainers' keys, opened for diff."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        (self.dir / "opened").mkdir()
        (self.dir / "opened" / "destinations.csv").write_text(HEAD + "".join(",".join(map(str, r)) + "\n" for r in [
            ("a.tracker.example", 40, 1000, 2000, "2026-12-01 00:00:00", "2026-12-01 10:00:00", 10, "tcp/443"),
            ("b.tracker.example", 20, 500, 500, "2026-12-01 01:00:00", "2026-12-01 09:00:00", 8, "tcp/443"),
            ("mail.example.org", 10, 100, 100, "2026-12-01 02:00:00", "2026-12-01 03:00:00", 2, "tcp/993"),
        ]))

    def test_the_summary_holds_sites_and_counts_only(self):
        summary = research.make_baseline(self.dir / "opened", None)
        self.assertEqual(summary, {"hours": 10, "sites": {"example.org": {"connections": 10, "bytes": 200},
                                                         "tracker.example": {"connections": 60, "bytes": 4000}}})
        # no names under a site, no times, no ports
        self.assertNotIn("a.tracker.example", json.dumps(summary))
        self.assertEqual(research.make_baseline(self.dir / "opened", 24)["hours"], 24)

    def test_a_folder_not_opened_has_no_summary(self):
        with self.assertRaises(SystemExit) as caught:
            research.make_baseline(self.dir, None)
        self.assertIn("no destinations.csv", str(caught.exception))

    def test_only_post_quantum_keys_are_taken(self):
        for to in ([], ["not-a-key"], [base64.b64encode(b"k" * 32).decode()]):
            with self.assertRaises(SystemExit):
                research.seal_baseline({"hours": 1, "sites": {}}, to)

    def test_a_summary_opened_is_a_before_diff_reads(self):
        opened = self.dir / "before.json"
        opened.write_text(json.dumps(research.make_baseline(self.dir / "opened", None)))
        after = self.dir / "after.csv"
        after.write_text(HEAD + "x.tracker.example,120,3000,6000,2026-12-20 00:00:00,2026-12-20 20:00:00,20,tcp/443\n")
        out = self.dir / "diff.csv"
        run("diff", "--before", str(opened), "--after", str(after), "--out", str(out))
        rows = {row["site"]: row for row in csv.DictReader(out.open())}
        self.assertEqual((rows["tracker.example"]["change"], rows["tracker.example"]["names"]), ("remains", "x.tracker.example"))
        self.assertEqual(rows["example.org"]["change"], "gone")
        # one that is not a summary is refused
        opened.write_text(json.dumps({"hours": 0, "sites": {}}))
        with self.assertRaises(SystemExit):
            run("diff", "--before", str(opened), "--after", str(after))

    @needs_age
    def test_sealed_to_every_maintainer_and_opened_by_any(self):
        (first, first_public), (second, second_public) = age_keypair(), age_keypair()
        stranger, _ = age_keypair()
        sealed = self.dir / "sealed.json"
        run("baseline", "make", "--dir", str(self.dir / "opened"), "--to", first_public, second_public, "--out", str(sealed))
        box = json.loads(sealed.read_text())
        self.assertEqual(set(box), {"v", "age"})
        self.assertTrue(base64.b64decode(box["age"]).startswith(b"age-encryption.org/v1\n"))
        self.assertNotIn("tracker", sealed.read_text())
        for i, identity in enumerate((first, second)):
            key = self.dir / f"key{i}"
            key.write_text(identity)
            out = self.dir / f"opened{i}.json"
            run("baseline", "open", "--key", str(key), "--in", str(sealed), "--out", str(out))
            self.assertEqual(json.loads(out.read_text())["sites"]["tracker.example"], {"connections": 60, "bytes": 4000})
            self.assertEqual(out.stat().st_mode & 0o777, 0o600)
        (self.dir / "stranger").write_text(stranger)
        with self.assertRaises(SystemExit) as caught:
            run("baseline", "open", "--key", str(self.dir / "stranger"), "--in", str(sealed), "--out", str(self.dir / "x.json"))
        self.assertIn("not sealed to this key", str(caught.exception))

    @needs_age
    def test_a_research_report_does_not_pass_for_a_summary(self):
        identity, public = age_keypair()
        sealed = self.dir / "report.json"
        sealed.write_text(json.dumps(analyze.sealed_output("research", {"hours": 1, "sites": {}}, public)))
        key = self.dir / "key"
        key.write_text(identity)
        with self.assertRaises(SystemExit) as caught:
            run("baseline", "open", "--key", str(key), "--in", str(sealed), "--out", str(self.dir / "x.json"))
        self.assertIn("not a comparison summary", str(caught.exception))


def open_x25519(private, sealed, info):
    """What the browser does with a report sealed to an X25519 key (web/src/inspection-key.ts)."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    shared = private.exchange(X25519PublicKey.from_public_bytes(base64.b64decode(sealed["epk"])))
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=info).derive(shared)
    return AESGCM(key).decrypt(base64.b64decode(sealed["iv"]), base64.b64decode(sealed["ct"]), None)


if __name__ == "__main__":
    unittest.main()
