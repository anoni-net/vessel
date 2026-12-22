import importlib.util
from pathlib import Path

from conftest import needs_db

from app import admin, worker

pytestmark = needs_db

spec = importlib.util.spec_from_file_location("health_warn", Path(__file__).parents[2] / "deploy" / "health_warn.py")
health_warn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health_warn)


def health(client) -> dict:
    return client.get("/internal/health").json()


def test_worker_and_usage_leave_heartbeats(signed_in, node, db):
    before = health(signed_in)
    assert before["worker_age"] is None and before["usage_age"] == {"jp": None, "sg": None}
    worker.tick(db)
    after = health(signed_in)
    assert after["worker_age"] == 0 and after["usage_age"] == {"jp": 0, "sg": 0} and after["stuck_jobs"] == 0


def test_a_node_that_cannot_be_read_leaves_no_usage_heartbeat(signed_in, node, db):
    node.down = True
    worker.tick(db)
    data = health(signed_in)
    assert data["worker_age"] == 0 and data["usage_age"] == {"jp": None, "sg": None}
    assert health_warn.evaluate(data)[0] == "usage:jp,usage:sg"


def test_stuck_jobs_are_reported(signed_in, db):
    db.execute("INSERT INTO jobs (region_id, device_id, action, created_at) VALUES ('sg', 'd-x', 'remove', now() - interval '1 hour')")
    assert health(signed_in)["stuck_jobs"] == 1


def test_evaluate():
    ok = {"worker_age": 12, "usage_age": {"sg": 200}, "stuck_jobs": 0}
    assert health_warn.evaluate(ok) == ("ok", [])
    state, lines = health_warn.evaluate({"worker_age": 3600, "usage_age": {"sg": 4000, "jp": 30}, "stuck_jobs": 2})
    assert state == "worker,usage:sg,jobs"
    assert lines[0] == "- worker：60 分鐘沒有完成一輪"


def test_internal_health_is_not_under_api(client):
    # nginx forwards /api/ only; keeping the route outside it keeps it off the public site
    assert client.get("/internal/health").status_code == 200
    assert client.get("/api/internal/health").status_code == 404


def test_health_reports_the_sites_a_node_cannot_open(signed_in, db):
    db.execute("UPDATE regions SET is_open = true WHERE id = 'jp'")
    db.execute("INSERT INTO reach (region_id, site, state, checked_at) VALUES "
               "('jp', 'mvdis', 'blocked', now() - interval '10 minutes'), ('jp', 'ptt', 'blocked', now() - interval '10 minutes'), "
               "('jp', 'bot', 'challenge', now() - interval '10 minutes'), "
               "('sg', 'mvdis', 'ok', now() - interval '4 hours'), ('sg', 'ptt', 'blocked', now() - interval '4 hours')")
    data = health(signed_in)
    assert set(data["reach_age"]) == {"jp", "sg"} and data["reach_age"]["sg"] > 3 * 3600
    # sg's check is stale, so nothing is known to open mvdis: no region lists it
    assert data["reach_blocked"] == {"jp": []}
    db.execute("UPDATE reach SET checked_at = now() - interval '5 minutes' WHERE region_id = 'sg'")
    data = health(signed_in)
    # ptt fails on every node, so it is not the node's fault
    assert data["reach_blocked"] == {"jp": ["mvdis"], "sg": []}
    # a closed region is left out
    db.execute("UPDATE regions SET is_open = false WHERE id = 'sg'")
    assert set(health(signed_in)["reach_age"]) == {"jp"}


def test_evaluate_a_stopped_site_check():
    state, lines = health_warn.evaluate({"worker_age": 12, "usage_age": {"jp": 60}, "stuck_jobs": 0,
                                         "reach_age": {"jp": 4 * 3600, "sg": 1800}})
    assert state == "reach:jp" and lines == ["- jp 節點：網站自測 4 小時沒有更新"]
    assert "vessel-reach" in health_warn.check({"worker_age": 12, "usage_age": {}, "stuck_jobs": 0, "reach_age": {"jp": 4 * 3600}})[1]


def test_a_change_in_blocked_sites_is_notified_once(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(health_warn, "REACH_STATE", tmp_path / "reach.state")
    monkeypatch.setattr(health_warn, "notify", lambda title, body, priority, tags: sent.append((title, body, priority)))
    data = {"reach_blocked": {"jp": ["momo", "mvdis"], "tw": []}}
    # the first run only remembers
    health_warn.watch_reach(data)
    health_warn.watch_reach(data)
    assert sent == []
    health_warn.watch_reach({"reach_blocked": {"jp": ["mvdis"], "tw": ["reddit"]}})
    assert len(sent) == 1 and sent[0][2] == "default"
    assert sent[0][1].startswith("- tw 節點打不開 reddit\n- jp 節點恢復 momo")
    health_warn.watch_reach({"reach_blocked": {"jp": ["mvdis"], "tw": ["reddit"]}})
    assert len(sent) == 1


def test_a_failed_notice_is_tried_again(tmp_path, monkeypatch):
    monkeypatch.setattr(health_warn, "REACH_STATE", tmp_path / "reach.state")
    (tmp_path / "reach.state").write_text("jp:mvdis\n")

    def fail(*_):
        raise OSError("ntfy down")

    monkeypatch.setattr(health_warn, "notify", fail)
    health_warn.watch_reach({"reach_blocked": {"jp": []}})
    assert (tmp_path / "reach.state").read_text() == "jp:mvdis\n"


def test_health_lists_the_exit_addresses(signed_in, db):
    db.execute("UPDATE regions SET is_open = true, exit_ip = '192.0.2.10' WHERE id = 'jp'")
    db.execute("UPDATE regions SET is_open = true, exit_ip = '192.0.2.20', previous_exit_ip = '198.51.100.7', "
               "previous_until = current_date + 3 WHERE id = 'sg'")
    assert health(signed_in)["exits"] == [
        {"region": "jp", "ip": "192.0.2.10", "previous": False},
        {"region": "sg", "ip": "192.0.2.20", "previous": False},
        {"region": "sg", "ip": "198.51.100.7", "previous": True},
    ]
    # the old host is gone, and a closed region is left out
    db.execute("UPDATE regions SET previous_until = current_date - 1 WHERE id = 'sg'")
    db.execute("UPDATE regions SET is_open = false WHERE id = 'jp'")
    assert health(signed_in)["exits"] == [{"region": "sg", "ip": "192.0.2.20", "previous": False}]


def fake_dns(answers):
    """getaddrinfo's stand-in: a name in answers resolves to its address; one mapped to an int raises that code."""
    def lookup(name):
        answer = answers.get(name, health_warn.socket.EAI_NONAME)
        if isinstance(answer, int):
            raise health_warn.socket.gaierror(answer, "lookup failed")
        return answer
    return lookup


def test_dnsbl_answers(monkeypatch):
    monkeypatch.setattr(health_warn.socket, "gethostbyname", fake_dns({
        "10.2.0.192.listed.example": "127.0.0.2",
        "10.2.0.192.refused.example": "127.255.255.254",
        "10.2.0.192.rewritten.example": "203.0.113.1",
        "10.2.0.192.flaky.example": health_warn.socket.EAI_AGAIN,
    }))
    answer = health_warn.dnsbl_answer
    assert answer("192.0.2.10", "listed.example") == "listed"
    assert answer("192.0.2.10", "clean.example") == "clear"
    assert answer("192.0.2.10", "refused.example") == "unknown"
    assert answer("192.0.2.10", "rewritten.example") == "unknown"
    assert answer("192.0.2.10", "flaky.example") == "unknown"


def test_dnsbl_results_label_the_old_host_and_skip_ipv6(monkeypatch):
    monkeypatch.setattr(health_warn, "DNSBL", ["bl.example"])
    monkeypatch.setattr(health_warn.socket, "gethostbyname", fake_dns({"7.100.51.198.bl.example": "127.0.0.2"}))
    data = {"exits": [{"region": "sg", "ip": "192.0.2.20", "previous": False},
                      {"region": "sg", "ip": "198.51.100.7", "previous": True},
                      {"region": "jp", "ip": "2001:db8::1", "previous": False}]}
    assert health_warn.dnsbl_results(data) == {"sg:bl.example": "clear", "sg(舊):bl.example": "listed"}


def test_a_listed_exit_is_notified_on_change_and_a_failed_lookup_keeps_it(tmp_path, monkeypatch):
    sent, answers = [], {}
    monkeypatch.setattr(health_warn, "DNSBL_STATE", tmp_path / "dnsbl.state")
    monkeypatch.setattr(health_warn, "DNSBL", ["bl.example"])
    monkeypatch.setattr(health_warn.socket, "gethostbyname", fake_dns(answers))
    monkeypatch.setattr(health_warn, "notify", lambda title, body, priority, tags: sent.append((title, body, priority)))
    data = {"exits": [{"region": "sg", "ip": "192.0.2.20", "previous": False}]}
    # the first run with nothing listed only remembers
    health_warn.watch_dnsbl(data)
    assert sent == [] and (tmp_path / "dnsbl.state").read_text() == ""
    answers["20.2.0.192.bl.example"] = "127.0.0.2"
    health_warn.watch_dnsbl(data)
    assert len(sent) == 1 and sent[0][2] == "high" and sent[0][1].startswith("- sg 節點的出口 IP 列入 bl.example")
    # the resolver fails: still listed, nothing sent
    answers["20.2.0.192.bl.example"] = health_warn.socket.EAI_AGAIN
    health_warn.watch_dnsbl(data)
    assert len(sent) == 1 and (tmp_path / "dnsbl.state").read_text() == "sg:bl.example\n"
    del answers["20.2.0.192.bl.example"]
    health_warn.watch_dnsbl(data)
    assert len(sent) == 2 and sent[1][2] == "default" and sent[1][1] == "- sg 節點的出口 IP 移出 bl.example"


def test_an_exit_already_listed_on_the_first_run_is_notified(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(health_warn, "DNSBL_STATE", tmp_path / "dnsbl.state")
    monkeypatch.setattr(health_warn, "DNSBL", ["bl.example"])
    monkeypatch.setattr(health_warn.socket, "gethostbyname", fake_dns({"20.2.0.192.bl.example": "127.0.0.2"}))
    monkeypatch.setattr(health_warn, "notify", lambda *args: sent.append(args))
    health_warn.watch_dnsbl({"exits": [{"region": "sg", "ip": "192.0.2.20", "previous": False}]})
    assert len(sent) == 1


GB = 10**9


def usage(db, rx: int, tx: int, group: str | None = None) -> None:
    account = db.execute("INSERT INTO accounts (number_hash, group_code, group_role, group_label) "
                         "VALUES (uuid_send(gen_random_uuid()), %s, %s, %s) RETURNING id",
                         (group, group and "member", group and "M")).fetchone()[0]
    db.execute("INSERT INTO account_usage (account_id, period, rx_bytes, tx_bytes) "
               "VALUES (%s, date_trunc('month', current_date), %s, %s)", (account, rx, tx))


def test_health_counts_unusual_accounts(client, db):
    # the personal quota is 50 GB in the tests
    usage(db, 2 * GB, 1 * GB)               # sends more than it receives
    usage(db, GB // 2, GB // 10)            # also, but too little to say anything
    usage(db, 1 * GB, 50 * GB - 1 * GB - 1)  # one byte short of the quota: the month's rate goes over it
    usage(db, 1 * GB, 10 * GB)              # a fifth of the quota: too early to tell
    db.execute("INSERT INTO groups (code, account_limit, device_limit, monthly_quota_bytes, ends_on) "
               "VALUES ('g1', 10, 5, 1000, current_date + 30)")
    usage(db, 100, 2000, group="g1")         # over its group's quota
    db.execute("INSERT INTO account_usage (account_id, period, rx_bytes, tx_bytes) "
               "SELECT id, date_trunc('month', current_date) - interval '1 month', %s, 1 FROM accounts LIMIT 1", (9 * GB,))
    assert health(client)["usage_flags"] == {"upload": 1, "pace": 1, "quota": 1}


def test_the_worker_keeps_the_node_totals(signed_in, node, db):
    worker.tick(db)
    # a node from before the totals: nothing kept
    assert health(signed_in)["node_totals"] == {}
    node.totals = {"bt-dht": 0, "new-connections": 40}
    worker.tick(db)
    assert health(signed_in)["node_totals"] == {"sg": {"since": node.started, "counts": {"bt-dht": 0, "new-connections": 40}}}
    # replaced as a whole: a counter the node no longer has goes
    node.totals = {"over-device-limit": 2}
    worker.tick(db)
    assert health(signed_in)["node_totals"]["sg"]["counts"] == {"over-device-limit": 2}


def test_a_rise_in_unusual_usage_is_notified(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(health_warn, "USAGE_STATE", tmp_path / "usage.state")
    monkeypatch.setattr(health_warn, "notify", lambda title, body, priority, tags: sent.append(body))

    def data(upload=0, pace=0, quota=0, dht=0, new=50):
        return {"usage_flags": {"upload": upload, "pace": pace, "quota": quota},
                "node_totals": {"sg": {"since": "2026-11-09T02:07:26.7Z",
                                       "counts": {"bt-dht": dht, "new-connections": new}}}}

    # nothing unusual on the first run: only remembered
    health_warn.watch_usage(data())
    assert sent == [] and (tmp_path / "usage.state").read_text() == "pace=0\nquota=0\nupload=0\n"
    health_warn.watch_usage(data(upload=1))
    assert sent == [("- 本月上傳超過下載（上傳至少 1 GB）的帳號：1 個（上次 0 個）\n\n只有總數。帳號的細節在 m6 上查 "
                    "account_usage，處理方式見 deploy/README.md 的「濫用的跡象」。")]
    # the same or fewer: nothing
    health_warn.watch_usage(data(upload=1, new=900))
    health_warn.watch_usage(data())
    assert len(sent) == 1
    # P2P on a node is told once while it keeps counting
    health_warn.watch_usage(data(dht=3))
    assert len(sent) == 2 and "- sg 節點的BitTorrent DHT 查詢的封包：3 次（節點 2026-11-09T02:07 UTC 啟動以來，新出現）" in sent[1]
    health_warn.watch_usage(data(dht=80))
    assert len(sent) == 2
    # a node restart puts it back to zero; the next P2P is told again
    health_warn.watch_usage(data())
    health_warn.watch_usage(data(dht=1))
    assert len(sent) == 3


def test_resolver_exits_are_notified_as_they_double(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(health_warn, "USAGE_STATE", tmp_path / "usage.state")
    monkeypatch.setattr(health_warn, "notify", lambda title, body, priority, tags: sent.append((priority, body)))

    def run(exits):
        counts = {"new-connections": 50} | ({"resolver-exits": exits} if exits else {})
        health_warn.watch_usage({"usage_flags": {"upload": 0, "pace": 0, "quota": 0},
                                 "node_totals": {"jp": {"since": "2026-12-22T13:56:22.5Z", "counts": counts}}})
        return len(sent)

    assert run(0) == 0
    assert run(1) == 1
    assert sent[0][0] == "high"
    assert "- jp 節點的DNS 解析器異常結束、自動重新啟動：1 次（節點 2026-12-22T13:56 UTC 啟動以來，新出現）" in sent[0][1]
    assert [run(n) for n in (1, 2, 3, 4, 7, 8)] == [1, 2, 2, 3, 3, 4]
    # a container restart starts the count over
    assert run(0) == 4 and run(1) == 5


def test_an_older_backend_sends_no_usage_notice(tmp_path, monkeypatch):
    monkeypatch.setattr(health_warn, "USAGE_STATE", tmp_path / "usage.state")
    monkeypatch.setattr(health_warn, "notify", lambda *args: (_ for _ in ()).throw(AssertionError("sent")))
    health_warn.watch_usage({"worker_age": 3})
    assert not (tmp_path / "usage.state").exists()


def test_health_reports_todays_failing_devices(signed_in, db):
    db.execute("UPDATE regions SET is_open = true WHERE id = 'jp'")
    db.execute("INSERT INTO daily_stats (day, region_id, failing_devices) VALUES "
               "(current_date, 'sg', 3), (current_date - 1, 'jp', 5), (current_date, 'jp', 0)")
    assert health(signed_in)["failing"] == {"jp": 0, "sg": 3}


def test_failing_devices_are_notified_from_two_at_once(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(health_warn, "USAGE_STATE", tmp_path / "usage.state")
    monkeypatch.setattr(health_warn, "notify", lambda title, body, priority, tags: sent.append(body))
    flags = {"upload": 0, "pace": 0, "quota": 0}
    health_warn.watch_usage({"usage_flags": flags, "failing": {"sg": 1}})
    assert sent == []
    health_warn.watch_usage({"usage_flags": flags, "failing": {"sg": 2}})
    assert len(sent) == 1 and sent[0].startswith("- sg 節點：今天同時有 2 台裝置一直嘗試連線卻連不上")
    health_warn.watch_usage({"usage_flags": flags, "failing": {"sg": 2}})
    health_warn.watch_usage({"usage_flags": flags, "failing": {"sg": 3}})
    assert len(sent) == 2
    # a new day starts from none
    health_warn.watch_usage({"usage_flags": flags, "failing": {"sg": 0}})
    health_warn.watch_usage({"usage_flags": flags, "failing": {"sg": 2}})
    assert len(sent) == 3


def test_more_pickup_requests_waiting_are_notified(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(health_warn, "PICKUP_STATE", tmp_path / "pickup.state")
    monkeypatch.setattr(health_warn, "notify", lambda title, body, priority, tags: sent.append((title, body)))
    # none waiting on the first run: only remembered
    health_warn.watch_pickups({"pickup_waiting": 0})
    assert sent == [] and (tmp_path / "pickup.state").read_text() == "0\n"
    health_warn.watch_pickups({"pickup_waiting": 2})
    assert sent[0][0] == "Vessel 有取件號碼等待審核" and sent[0][1].startswith("等待審核的申請：2 筆（上次 0 筆）")
    # the same, or fewer once decided: nothing
    health_warn.watch_pickups({"pickup_waiting": 2})
    health_warn.watch_pickups({"pickup_waiting": 1})
    assert len(sent) == 1
    health_warn.watch_pickups({"pickup_waiting": 2})
    assert len(sent) == 2 and "（上次 1 筆）" in sent[1][1]
    # an older backend: nothing, and the state stays
    health_warn.watch_pickups({"worker_age": 3})
    assert (tmp_path / "pickup.state").read_text() == "2\n"


def test_a_failed_pickup_notice_is_tried_again(tmp_path, monkeypatch):
    monkeypatch.setattr(health_warn, "PICKUP_STATE", tmp_path / "pickup.state")

    def fail(*args):
        raise OSError("ntfy down")
    monkeypatch.setattr(health_warn, "notify", fail)
    health_warn.watch_pickups({"pickup_waiting": 1})
    assert not (tmp_path / "pickup.state").exists()


def test_the_bittorrent_notice_says_how_much_moved(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(health_warn, "USAGE_STATE", tmp_path / "usage.state")
    monkeypatch.setattr(health_warn, "notify", lambda title, body, priority, tags: sent.append(body))
    flags = {"upload": 0, "pace": 0, "quota": 0}
    node = {"since": "2026-11-09T01:55:17.5Z", "counts": {"bt-dht": 526, "bt-up-bytes": 3_400_000, "bt-down-bytes": 1_250_000_000}}
    health_warn.watch_usage({"usage_flags": flags, "node_totals": {"tw": node}})
    assert "- tw 節點認出是 BitTorrent 的連線傳了：上傳 3.4 MB、下載 1.25 GB（同一段期間，加密的連線認不出來）" in sent[0]
    # a node from before the bytes: the count alone
    old = {"since": "2026-11-09T01:54:16.7Z", "counts": {"bt-dht": 32}}
    health_warn.watch_usage({"usage_flags": flags, "node_totals": {"tw": node, "jp": old}})
    assert "jp 節點的BitTorrent DHT 查詢的封包：32 次" in sent[1] and "jp 節點認出" not in sent[1]


def test_report_lists_bittorrent_on_each_open_node(signed_in, node, db, capsys):
    db.execute("UPDATE regions SET is_open = true WHERE id IN ('sg', 'jp')")
    db.execute("INSERT INTO node_totals (region_id, name, value, since) VALUES "
               "('sg', 'bt-dht', 526, '2026-11-09'), ('sg', 'bt-up-bytes', 3400000, '2026-11-09'), "
               "('sg', 'bt-down-bytes', 1250000000, '2026-11-09'), ('sg', 'new-connections', 900, '2026-11-09'), "
               "('jp', 'bt-dht', 32, '2026-11-09')")
    admin.report(db, 1)
    line = next(l for l in capsys.readouterr().out.splitlines() if l.startswith("BitTorrent"))
    assert line == ("BitTorrent since each node started: jp dht 32, handshake 0, tracker 0; "
                    "sg dht 526, handshake 0, tracker 0, up 3.4 MB, down 1.2 GB")
