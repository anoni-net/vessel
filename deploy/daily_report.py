#!/usr/bin/env python3
"""Vessel 的每日連線報告。

維護者每天早上手動執行一串指令（容器狀態、admin report、probes、notices、pickups、健康檢查的紀錄與 worker 的
記錄檔），再整理成當天的連線狀況。這支腳本在部署主機上由 cron 每天執行一次，跟前一天比較之後推一則短報告到
ntfy，有下列情況時另外推一則高優先的異常：

- 有新的服務狀態紀錄（重啟、維護、中斷），或有容器在上次執行之後重新啟動、沒有在執行
- worker 不正常：上次執行之後健康檢查出現過不是 ok 的狀態、目前的狀態不是 ok，或 worker 的記錄檔有錯誤
- 剛結束的 UTC 日裡，有城市同時連不上的裝置（failing）不為 0
- 近 24 小時有節點收到握手長度的封包（handshake）
- 節點打不開的網站跟上次不同
- 有取件號碼的申請等待審核
- 讀不到後端的統計

報告的「昨天」是剛結束的 UTC 日，台北時間前一天 08:00 到當天 08:00，所以排在台北時間 08:10 執行。
門檻比 health_warn.py 的即時推播低：那邊是 failing 達 2 台、握手來源達 30 而且是平常的 3 倍、取件數量增加時
才推，這裡不為 0 就標成異常，同一件事可能先收到即時推播，早上的報告又列一次。

推播只有總數。取件申請只有筆數，內容在主機上用 admin pickups 看。worker 記錄檔裡的 IP 與裝置 ID 先遮掉。
上一次的結果記在 VESSEL_DAILY_STATE。第一次執行只記錄，比較型的項目（新的紀錄、容器重啟、網站變動）不標異常。
兩則都推播成功才更新狀態，失敗時下一次再比較同一段時間。

只用標準函式庫，在部署主機上用系統的 python3 執行，執行的帳號要能使用 docker（在 docker 群組）。

    VESSEL_NTFY=http://<ntfy 主機>/<topic> python3 deploy/daily_report.py

環境變數：
    VESSEL_NTFY              ntfy 的 topic 網址，--dry-run 以外必填
    VESSEL_DAILY_STATE       預設 ~/.cache/vessel-daily.json
    VESSEL_HEALTH_LOG        health_warn.py 的輸出，預設 ~/vessel-health.log
    VESSEL_HEALTH_STATE      health_warn.py 的狀態，預設 ~/.cache/vessel-health.state
    VESSEL_API_CONTAINER     預設 vessel-api-1
    VESSEL_WORKER_CONTAINER  預設 vessel-worker-1
    VESSEL_CONTAINER_PREFIX  要檢查的容器名稱開頭，預設 vessel
    --dry-run                印出兩則推播的內容，不推播也不更新狀態
    --test                   推播一次，標題加上「測試」，不更新狀態，用來確認通知收得到
"""

import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

NTFY = os.environ.get("VESSEL_NTFY", "")
STATE = Path(os.environ.get("VESSEL_DAILY_STATE", Path.home() / ".cache" / "vessel-daily.json"))
HEALTH_LOG = Path(os.environ.get("VESSEL_HEALTH_LOG", Path.home() / "vessel-health.log"))
HEALTH_STATE = Path(os.environ.get("VESSEL_HEALTH_STATE", Path.home() / ".cache" / "vessel-health.state"))
API = os.environ.get("VESSEL_API_CONTAINER", "vessel-api-1")
WORKER = os.environ.get("VESSEL_WORKER_CONTAINER", "vessel-worker-1")
PREFIX = os.environ.get("VESSEL_CONTAINER_PREFIX", "vessel")

# health_warn.py 每 10 分鐘寫一行，第一次執行沒有讀到哪裡的紀錄時，看最後這幾行（約 26 小時）
HEALTH_TAIL = 160
HEALTH_QUIET = "ok（沒有變化"
WORKER_SINCE = "24h"
WORKER_TROUBLE = re.compile(r"warn|error|fail|unreach|timeout|exception", re.IGNORECASE)
# 節點自測的結果（node/host/vessel-reach.py）
SITE_STATES = {"blocked": "打不開", "challenge": "要過驗證"}
# 第一次執行時，這段時間內啟動的容器算「最近重新啟動」，之後看上次執行的時間
RESTART_WINDOW = timedelta(hours=26)
# 依序取代：WireGuard 的公鑰（base64 的 44 字元）、裝置 ID、其他長的十六進位字串、IPv4 位址
MASKS = (
    (re.compile(r"\b[0-9A-Za-z+/]{43}="), "<key>"),
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE), "<id>"),
    (re.compile(r"\b[0-9a-f]{16,}\b", re.IGNORECASE), "<id>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "<ip>"),
)


def run(*cmd: str, timeout: int = 120) -> str:
    """The command's output, stderr included. Raises when it cannot run or exits with an error."""
    done = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=timeout)
    if done.returncode != 0:
        raise RuntimeError((done.stderr or done.stdout).strip()[-300:] or f"exit {done.returncode}")
    return done.stdout + done.stderr


def mask(line: str) -> str:
    for pattern, repl in MASKS:
        line = pattern.sub(repl, line)
    return line


def summary() -> dict | str:
    """admin daily's JSON, or why there is none."""
    try:
        return json.loads(run("docker", "exec", API, "python", "-m", "app.admin", "daily"))
    except Exception as err:  # 容器沒有在執行、資料庫連不上、輸出不是 JSON 都算讀不到
        return f"{err}"[:300]


def containers() -> list[dict] | str:
    """Each container whose name starts with PREFIX: name, status, start time, health. One-off `compose run`
    containers are left out."""
    try:
        names = [n for n in run("docker", "ps", "-a", "--filter", f"name=^{PREFIX}", "--format", "{{.Names}}").split()
                 if "-run-" not in n]
        if not names:
            return []
        out = run("docker", "inspect", "--format",
                  "{{.Name}}|{{.State.Status}}|{{.State.StartedAt}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}",
                  *names)
    except Exception as err:
        return f"{err}"[:300]
    found = []
    for line in out.splitlines():
        if line.count("|") != 3:
            continue
        name, status, started, health = line.split("|")
        found.append({"name": name.lstrip("/"), "status": status, "started": started_at(started), "health": health})
    return found


def started_at(text: str) -> str | None:
    """docker's StartedAt (nanoseconds, Z) as an ISO time in UTC, or None."""
    try:
        return datetime.strptime(text[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC).isoformat()
    except ValueError:
        return None


def worker_errors() -> dict[str, int] | str:
    """The worker's log lines of the last day that look like trouble, masked and counted."""
    try:
        out = run("docker", "logs", "--since", WORKER_SINCE, WORKER)
    except Exception as err:
        return f"{err}"[:300]
    found: dict[str, int] = {}
    for line in out.splitlines():
        if WORKER_TROUBLE.search(line):
            key = mask(line.strip())[:160]
            found[key] = found.get(key, 0) + 1
    return found


def health_lines(offset: int | None) -> tuple[list[str], int]:
    """health_warn.py's lines since `offset` (the last HEALTH_TAIL without one) that are not a quiet ok, and where
    the log ends now. A log that got shorter was rotated: read it from the start."""
    if not HEALTH_LOG.exists():
        return [], 0
    data = HEALTH_LOG.read_bytes()
    if offset is None:
        lines = data.decode(errors="replace").splitlines()[-HEALTH_TAIL:]
    else:
        lines = data[offset if offset <= len(data) else 0:].decode(errors="replace").splitlines()
    return [line for line in lines if line.startswith("vessel health:") and HEALTH_QUIET not in line], len(data)


def size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1000
    return f"{n:.1f} TB"


def reach_items(reach: dict) -> dict[str, str]:
    """`region:site` → state, for each site a node could not open."""
    return {f"{region}:{site}": state for region, sites in reach.items() for site, state in sites.items()}


def compose(facts: dict, before: dict | None, now: datetime) -> tuple[str, str, list[str], dict]:
    """(title, body of the daily report, anomalies, the state to keep). `before` is the last run's state, None on
    the first run."""
    first = before is None
    before = before or {}
    lines: list[str] = []
    anomalies: list[str] = []
    state: dict = {"at": now.isoformat()}

    data = facts["summary"]
    day = None
    if isinstance(data, str):
        anomalies.append(f"讀不到後端的統計：{data}")
        lines.append("後端的統計讀不到，見異常的那一則。")
        for key in ("notice_id", "reach", "accounts", "active_24h"):
            if key in before:
                state[key] = before[key]
    else:
        day = data["day"]
        for region, stats in data["regions"].items():
            d, b = stats.get("day"), stats.get("before")
            if d is None:
                lines.append(f"{region} 沒有 {day} 的紀錄")
                continue
            line = f"{region} {d['active']} 台 / {size(d['traffic'])}"
            line += f"（前一天 {b['active']} / {size(b['traffic'])}）" if b else "（前一天沒有紀錄）"
            extra = []
            if d["failing"]:
                extra.append(f"連不上 {d['failing']}")
            if d["expired"]:
                extra.append(f"到期 {d['expired']}")
            lines.append(line + ("，" + "、".join(extra) if extra else ""))
            if d["failing"]:
                anomalies.append(f"{region} 在 {day}（UTC）最多同時有 {d['failing']} 台裝置連不上")

        accounts = f"帳號 {data['accounts']}"
        if "accounts" in before and before["accounts"] != data["accounts"]:
            accounts += f"（上次 {before['accounts']}）"
        accounts += f"，本月有流量 {data['active_month']}，24 小時內連上 {data['active_24h']}"
        if "active_24h" in before and before["active_24h"] != data["active_24h"]:
            accounts += f"（上次 {before['active_24h']}）"
        if data["nodes_unread"]:
            accounts += f"，讀不到 {'、'.join(data['nodes_unread'])} 節點"
        if data["at_quota"]:
            accounts += f"，用完額度 {data['at_quota']}"
        lines.append(accounts)
        state["accounts"], state["active_24h"] = data["accounts"], data["active_24h"]

        probes, shakes, short = [], [], []
        for region, counts in sorted(data["probes"].items()):
            if region.endswith("-control"):
                continue
            d, b = counts.get("day") or {}, counts.get("before") or {}
            packets = d.get("probe_packets")
            text = f"{region} {'-' if packets is None else packets}"
            if b.get("probe_packets") is not None:
                text += f"（前 24 小時 {b['probe_packets']}）"
            probes.append(text)
            if d.get("hours", 0) < 24:
                short.append(f"{region} {d.get('hours', 0)}")
            if d.get("handshake_sources"):
                china = d.get("handshake_china") or 0
                shakes.append(f"{region} {d['handshake_sources']}（中國 {china}）")
        if probes:
            lines.append("探測近 24 小時：" + "、".join(probes) + "，握手 " + ("、".join(shakes) if shakes else "0")
                         + (f"（統計的時數 {'、'.join(short)}）" if short else ""))
        if shakes:
            anomalies.append("近 24 小時有節點收到握手長度的封包：" + "、".join(shakes))

        now_reach = reach_items(data["reach"])
        # 自測過期的節點沿用上次的清單，不當成全部恢復（過期由 health_warn.py 推播）
        kept = {k: v for k, v in before.get("reach", {}).items() if k.split(":", 1)[0] not in data["reach"]}
        state["reach"] = {**kept, **now_reach}
        counts = "、".join(f"{r} {len(s)}" for r, s in sorted(data["reach"].items())) or "-"
        if first:
            lines.append(f"打不開的網站：{counts}（第一次執行，只記錄）")
        else:
            old = before.get("reach", {})
            new = [f"{k.replace(':', ' ', 1)}（{SITE_STATES.get(v, v)}）" for k, v in sorted(now_reach.items()) if old.get(k) != v]
            back = [k.replace(":", " ", 1) for k in sorted(old) if k not in now_reach and k.split(":", 1)[0] in data["reach"]]
            if new or back:
                change = ("新增：" + "、".join(new) if new else "") + ("；" if new and back else "") + (
                    "恢復：" + "、".join(back) if back else "")
                lines.append(f"打不開的網站：{counts}，{change}")
                anomalies.append(f"節點打不開的網站有變動，{change}")
            else:
                lines.append(f"打不開的網站：{counts}，沒有變動")
        flapped = [f"{r} {'、'.join(s)}" for r, s in sorted(data["reach_changed"].items())]
        if flapped:
            lines.append("近 24 小時狀態有變化：" + "；".join(flapped))
        if any(r not in data["reach"] for r in data["regions"]):
            lines.append("沒有新的網站自測：" + "、".join(r for r in data["regions"] if r not in data["reach"]))

        notices = data["notices"]
        state["notice_id"] = max([n["id"] for n in notices] + [before.get("notice_id", 0)])
        fresh = [] if first else [n for n in notices if n["id"] > before.get("notice_id", 0)]
        if fresh:
            text = "、".join(f"{n['region'] or 'all'} {n['kind']} {n['starts_at'][:16]}" for n in reversed(fresh))
            lines.append(f"新的服務狀態紀錄：{text}")
            anomalies.append(f"有新的服務狀態紀錄：{text}")
        else:
            lines.append("沒有新的服務狀態紀錄")

        if data["pickups_waiting"]:
            lines.append(f"取件申請等待審核：{data['pickups_waiting']} 筆")
            anomalies.append(f"取件號碼的申請有 {data['pickups_waiting']} 筆等待審核，在 m6 上用 admin pickups 查看")

    found = facts["containers"]
    if isinstance(found, str):
        lines.append("讀不到容器的狀態")
        anomalies.append(f"讀不到容器的狀態：{found}")
    else:
        since = datetime.fromisoformat(before["at"]) if "at" in before else now - RESTART_WINDOW
        down = [f"{c['name']} {c['status']}" for c in found if c["status"] != "running"]
        down += [f"{c['name']} {c['health']}" for c in found if c["health"] == "unhealthy"]
        restarted = [c["name"] for c in found if c["started"] and datetime.fromisoformat(c["started"]) > since]
        newest = min((now - datetime.fromisoformat(c["started"]) for c in found if c["started"]), default=None)
        lines.append(f"容器 {len(found)} 個" + (f"，最近一次啟動在 {fmt_age(newest)}前" if newest is not None else ""))
        if down:
            anomalies.append("容器沒有正常執行：" + "、".join(down))
        if restarted and not first:
            anomalies.append("容器在上次報告之後重新啟動：" + "、".join(restarted))

    trouble = []
    health_state = facts["health_state"]
    if health_state != "ok":
        trouble.append(f"健康檢查目前是 {health_state}")
    if facts["health_lines"]:
        trouble.append(f"健康檢查有 {len(facts['health_lines'])} 次狀態變化，最後一次：{facts['health_lines'][-1]}")
    errors = facts["worker_errors"]
    if isinstance(errors, str):
        trouble.append(f"讀不到 worker 的記錄檔：{errors}")
    elif errors:
        top = sorted(errors.items(), key=lambda kv: -kv[1])[:3]
        trouble.append(f"worker 記錄檔有 {sum(errors.values())} 行錯誤或警告，例如 "
                       + "；".join(f"{n}× {line}" for line, n in top))
    state["health_offset"] = facts["health_offset"]
    lines.append("worker 與健康檢查：" + ("ok" if not trouble else "見異常的那一則"))
    anomalies += trouble

    head = "正常" if not anomalies else f"有 {len(anomalies)} 項異常，另一則列出"
    title = f"Vessel 日報 {day[5:] if day else now.strftime('%m-%d')}（UTC）"
    return title, f"{head}\n" + "\n".join(lines), anomalies, state


def fmt_age(age: timedelta) -> str:
    hours = int(age.total_seconds() // 3600)
    return f"{hours // 24} 天" if hours >= 48 else f"{hours} 小時" if hours >= 1 else f"{int(age.total_seconds() // 60)} 分鐘"


def notify(title: str, body: str, priority: str, tags: str) -> None:
    # 標題有中文，HTTP 標頭只能放 latin-1，改用 ntfy 的查詢參數
    query = urllib.parse.urlencode({"title": title, "priority": priority, "tags": tags})
    req = urllib.request.Request(f"{NTFY}?{query}", data=body.encode(), method="POST")
    urllib.request.urlopen(req, timeout=15).read()


def load_state() -> dict | None:
    try:
        return json.loads(STATE.read_text())
    except (FileNotFoundError, ValueError):
        return None


def main(argv: list[str]) -> int:
    dry, test = "--dry-run" in argv, "--test" in argv
    if not NTFY and not dry:
        print("VESSEL_NTFY 沒有設定", file=sys.stderr)
        return 2
    before = load_state()
    lines, offset = health_lines(before.get("health_offset") if before else None)
    facts = {
        "summary": summary(),
        "containers": containers(),
        "worker_errors": worker_errors(),
        "health_lines": lines,
        "health_offset": offset,
        "health_state": HEALTH_STATE.read_text().strip() if HEALTH_STATE.exists() else "ok",
    }
    title, body, anomalies, state = compose(facts, before, datetime.now(UTC))
    if test:
        title = "（測試）" + title
    alert = ("（測試）" if test else "") + f"Vessel 日報：{len(anomalies)} 項異常"
    alert_body = "\n".join(f"- {a}" for a in anomalies)
    if dry:
        print(f"{title}\n{body}")
        if anomalies:
            print(f"\n{alert}\n{alert_body}")
        return 0
    try:
        notify(title, body, "default", "bar_chart")
        if anomalies:
            notify(alert, alert_body, "high", "warning")
    except Exception as err:
        # 推播失敗就不更新狀態，下一次再比較同一段時間
        print(f"vessel daily: 推播失敗：{err}", file=sys.stderr)
        return 1
    if not test:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, ensure_ascii=False) + "\n")
    print(f"vessel daily: {datetime.now(UTC):%Y-%m-%dT%H:%MZ} 已推播，異常 {len(anomalies)} 項")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
