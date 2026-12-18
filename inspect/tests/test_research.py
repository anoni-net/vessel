"""Research inspections (toomore/anoni-net-ws#535): what the analysis host keeps sealed, and the maintainer's tool."""

import base64
import csv
import datetime as dt
import gzip
import io
import subprocess
import json
import os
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
        """Every file under HOME that holds a name of the device's in the clear."""
        return [p for p in analyze.HOME.rglob("*") if p.is_file() and SECRET.encode() in p.read_bytes()]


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
        _, public = keypair()
        # a worktree's .git is a file, and a path is inside from any depth
        (self.outside / "worktree").mkdir()
        (self.outside / "worktree" / ".git").write_text("gitdir: elsewhere\n")
        for inside in (self.repo, self.repo / "sub", self.outside / "worktree"):
            for argv in (("keygen", "--out", str(inside / "key")),
                         ("open", "--key", "-", "--in", str(self.outside), "--out", str(inside / "opened")),
                         ("seal", "--to", public, "--in", str(report), "--out", str(inside / "sealed.json"))):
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
