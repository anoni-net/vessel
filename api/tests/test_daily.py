"""admin daily and deploy/daily_report.py, the morning report pushed to ntfy."""

import datetime as dt
import importlib.util
import json
from pathlib import Path

import pytest
from conftest import make_invite, needs_db

from app import admin

spec = importlib.util.spec_from_file_location("daily_report", Path(__file__).parents[2] / "deploy" / "daily_report.py")
daily_report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(daily_report)

NOW = dt.datetime(2026, 12, 18, 0, 10, tzinfo=dt.UTC)


@needs_db
def test_daily_gives_the_last_two_whole_days_the_probes_and_what_is_waiting(db, node, capsys):
    db.execute("INSERT INTO regions (id, node_host, is_open) VALUES ('jp', 'n', true), ('tw', 'n', true), "
               "('sg', 'n', false)")
    db.execute("INSERT INTO daily_stats (day, region_id, active_devices, rx_bytes, tx_bytes, expired_devices, "
               "failing_devices) VALUES (current_date - 1, 'jp', 4, 300, 100, 1, 2), (current_date - 2, 'jp', 3, 50, 50, 0, 0), "
               "(current_date, 'jp', 1, 1, 1, 0, 5), (current_date - 1, 'sg', 9, 9, 9, 0, 0)")
    hour = db.execute("SELECT date_trunc('hour', now())").fetchone()[0]
    for ago, shakes in ((1, 2), (5, 0), (30, 0)):
        db.execute("INSERT INTO probe_hours (region_id, hour, packets, sources, probe_packets, handshake_sources, "
                   "handshake_china) VALUES ('jp', %s, 0, 0, 10, %s, 1)", (hour - dt.timedelta(hours=ago), shakes))
    db.execute("INSERT INTO probe_hours (region_id, control, hour, packets, sources, probe_packets) "
               "VALUES ('jp', true, %s, 0, 0, 7)", (hour - dt.timedelta(hours=1),))
    db.execute("INSERT INTO reach (region_id, site, state, checked_at) VALUES ('jp', 'ptt', 'blocked', now()), "
               "('jp', 'govtw', 'ok', now()), ('tw', 'govtw', 'ok', now()), ('tw', 'old', 'blocked', now() - interval '5 hours')")
    db.execute("INSERT INTO reach_history (region_id, site, state, checked_at) VALUES "
               "('jp', 'ptt', 'ok', now() - interval '3 hours'), ('jp', 'ptt', 'blocked', now()), "
               "('tw', 'govtw', 'ok', now() - interval '2 hours'), ('tw', 'govtw', 'ok', now())")
    admin.main(["notices", "add", "jp", "restart", "--minutes", "5"])
    make_invite(db)
    db.execute("UPDATE invites SET pickup_state = 'waiting'")
    capsys.readouterr()

    admin.main(["daily"])
    out = json.loads(capsys.readouterr().out)

    today = db.execute("SELECT current_date").fetchone()[0]
    assert out["day"] == (today - dt.timedelta(days=1)).isoformat()
    # open regions only, today's partial row left out
    assert out["regions"] == {
        "jp": {"day": {"active": 4, "traffic": 400, "expired": 1, "failing": 2},
               "before": {"active": 3, "traffic": 100, "expired": 0, "failing": 0}},
        "tw": {},
    }
    assert out["probes"]["jp"]["day"] == {"hours": 2, "probe_packets": 20, "handshake_sources": 2,
                                          "handshake_china": 2, "china": None, "dropped": None, "tcp_sources": None}
    assert out["probes"]["jp"]["before"]["hours"] == 1
    assert out["probes"]["jp-control"]["day"]["probe_packets"] == 7
    # a node whose sites are all fine is there with none; a stale check is not
    assert out["reach"] == {"jp": {"ptt": "blocked"}, "tw": {}}
    assert out["reach_changed"] == {"jp": ["ptt"]}
    assert [(n["region"], n["kind"]) for n in out["notices"]] == [("jp", "restart")]
    assert out["pickups_waiting"] == 1
    assert out["accounts"] == 0 and out["active_24h"] == 0 and out["nodes_unread"] == []


def summary(**over):
    data = {
        "day": "2026-12-17", "before": "2026-12-16", "accounts": 36, "accounts_new_7d": 1, "active_month": 23,
        "active_24h": 7, "nodes_unread": [], "at_quota": 0,
        "regions": {"jp": {"day": {"active": 3, "traffic": 425_000_000, "expired": 0, "failing": 0},
                           "before": {"active": 4, "traffic": 886_000_000, "expired": 0, "failing": 0}}},
        "probes": {"jp": {"day": {"hours": 24, "probe_packets": 9, "handshake_sources": 0, "handshake_china": 0},
                          "before": {"hours": 24, "probe_packets": 33}},
                   "jp-control": {"day": {"hours": 24, "probe_packets": 12, "handshake_sources": 5}}},
        "notices": [{"id": 7, "region": "jp", "kind": "restart", "starts_at": "2026-12-10T05:00:00+00:00", "ends_at": None}],
        "reach": {"jp": {"ptt": "blocked"}},
        "reach_changed": {},
        "pickups_waiting": 0,
    }
    data.update(over)
    return data


def facts(**over):
    found = {
        "summary": summary(),
        "containers": [{"name": "vessel-api-1", "status": "running", "started": "2026-12-01T00:00:00+00:00", "health": ""},
                       {"name": "vessel-db-1", "status": "running", "started": "2026-12-01T00:00:00+00:00",
                        "health": "healthy"}],
        "worker_errors": {},
        "health_lines": [],
        "health_offset": 100,
        "health_state": "ok",
    }
    found.update(over)
    return found


def test_a_quiet_day_is_one_report_and_the_first_run_only_records():
    title, body, anomalies, state = daily_report.compose(facts(), None, NOW)
    assert anomalies == []
    # the control's handshakes are not the node's
    assert title == "Vessel 日報 12-17（UTC）"
    assert body.splitlines()[0] == "正常"
    assert "jp 3 台 / 425.0 MB（前一天 4 / 886.0 MB）" in body
    assert "探測近 24 小時：jp 9（前 24 小時 33），握手 0" in body
    assert "第一次執行，只記錄" in body
    assert state == {"at": NOW.isoformat(), "accounts": 36, "active_24h": 7, "reach": {"jp:ptt": "blocked"},
                     "notice_id": 7, "health_offset": 100}
    # a day later nothing changed: still quiet
    _, body, anomalies, _ = daily_report.compose(facts(), state, NOW + dt.timedelta(days=1))
    assert anomalies == [] and "沒有變動" in body and "沒有新的服務狀態紀錄" in body


def test_each_condition_is_an_anomaly():
    before = daily_report.compose(facts(), None, NOW)[3]
    data = summary(
        regions={"jp": {"day": {"active": 3, "traffic": 1, "expired": 0, "failing": 1}}},
        probes={"jp": {"day": {"hours": 23, "probe_packets": 40, "handshake_sources": 2, "handshake_china": 1}}},
        notices=[{"id": 8, "region": None, "kind": "maintenance", "starts_at": "2026-12-18T00:00:00+00:00", "ends_at": None},
                 *summary()["notices"]],
        reach={"jp": {"line": "challenge"}},
        pickups_waiting=2,
    )
    later = NOW + dt.timedelta(days=1)
    restarted = {"name": "vessel-worker-1", "status": "running", "started": (later - dt.timedelta(hours=2)).isoformat(),
                 "health": ""}
    _, body, anomalies, state = daily_report.compose(facts(
        summary=data,
        containers=[restarted, {"name": "vessel-rpz-nsd", "status": "exited", "started": None, "health": ""}],
        worker_errors={"node jp: timeout": 3},
        health_lines=["vessel health: ok → worker，已推播"],
        health_state="worker",
    ), before, later)
    text = "\n".join(anomalies)
    assert "jp 在 2026-12-17（UTC）最多同時有 1 台裝置連不上" in text
    assert "握手長度的封包：jp 2（中國 1）" in text
    assert "all maintenance 2026-12-18T00:00" in text
    assert "新增：jp line（要過驗證）；恢復：jp ptt" in text
    assert "2 筆等待審核" in text
    assert "重新啟動：vessel-worker-1" in text
    assert "沒有正常執行：vessel-rpz-nsd exited" in text
    assert "健康檢查目前是 worker" in text and "1 次狀態變化" in text and "3× node jp: timeout" in text
    assert len(anomalies) == 10 and body.splitlines()[0] == "有 10 項異常，另一則列出"
    assert "統計的時數 jp 23" in body
    assert state["notice_id"] == 8


def test_a_node_that_did_not_check_keeps_its_sites():
    before = daily_report.compose(facts(), None, NOW)[3]
    _, body, anomalies, state = daily_report.compose(facts(summary=summary(reach={})), before, NOW)
    assert anomalies == [] and state["reach"] == {"jp:ptt": "blocked"}
    assert "沒有新的網站自測：jp" in body


def test_without_the_backend_the_report_still_goes_and_says_so():
    before = daily_report.compose(facts(), None, NOW)[3]
    title, _, anomalies, state = daily_report.compose(facts(summary="No such container: vessel-api-1"), before, NOW)
    assert anomalies[0] == "讀不到後端的統計：No such container: vessel-api-1"
    assert title == "Vessel 日報 12-18（UTC）"
    # what is compared next time stays as it was
    assert state["reach"] == before["reach"] and state["notice_id"] == 7


def test_the_worker_log_is_masked():
    line = "jp 100.64.0.3 peer 3f2a1b4c-0d9e-4f00-8a1b-2c3d4e5f6a7b key AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
    assert daily_report.mask(line) == "jp <ip> peer <id> key <key>"


def test_the_health_log_is_read_from_where_it_stopped(tmp_path, monkeypatch):
    log = tmp_path / "health.log"
    monkeypatch.setattr(daily_report, "HEALTH_LOG", log)
    assert daily_report.health_lines(None) == ([], 0)
    log.write_text("vessel health: ok（沒有變化，不推播）\nvessel health: ok → worker，已推播\nvessel pickups: 0 → 1\n")
    lines, end = daily_report.health_lines(None)
    assert lines == ["vessel health: ok → worker，已推播"]
    with log.open("a") as f:
        f.write("vessel health: worker → ok，已推播\n")
    assert daily_report.health_lines(end)[0] == ["vessel health: worker → ok，已推播"]
    # rotated: shorter than where it stopped
    log.write_text("vessel health: ok（沒有變化，不推播）\n")
    assert daily_report.health_lines(end) == ([], len(log.read_bytes()))


@pytest.fixture
def host(tmp_path, monkeypatch):
    monkeypatch.setattr(daily_report, "NTFY", "http://ntfy.invalid/t")
    monkeypatch.setattr(daily_report, "STATE", tmp_path / "daily.json")
    monkeypatch.setattr(daily_report, "HEALTH_LOG", tmp_path / "none.log")
    monkeypatch.setattr(daily_report, "HEALTH_STATE", tmp_path / "none.state")
    monkeypatch.setattr(daily_report, "summary", lambda: summary(pickups_waiting=1))
    monkeypatch.setattr(daily_report, "containers", lambda: facts()["containers"])
    monkeypatch.setattr(daily_report, "worker_errors", dict)
    sent = []
    monkeypatch.setattr(daily_report, "notify", lambda *a: sent.append(a))
    return tmp_path, sent


def test_both_notices_go_and_then_the_state_is_kept(host):
    tmp_path, sent = host
    assert daily_report.main([]) == 0
    assert [(t, p) for t, _, p, _ in sent] == [("Vessel 日報 12-17（UTC）", "default"), ("Vessel 日報：1 項異常", "high")]
    assert json.loads((tmp_path / "daily.json").read_text())["notice_id"] == 7


def test_a_failed_notice_keeps_the_last_state(host, monkeypatch):
    tmp_path, _ = host

    def fail(*_):
        raise OSError("refused")

    monkeypatch.setattr(daily_report, "notify", fail)
    assert daily_report.main([]) == 1
    assert not (tmp_path / "daily.json").exists()


def test_dry_run_and_test_keep_no_state(host, capsys):
    tmp_path, sent = host
    assert daily_report.main(["--dry-run"]) == 0 and sent == []
    assert "Vessel 日報：1 項異常" in capsys.readouterr().out
    assert daily_report.main(["--test"]) == 0
    assert sent[0][0].startswith("（測試）") and sent[1][0].startswith("（測試）")
    assert not (tmp_path / "daily.json").exists()
