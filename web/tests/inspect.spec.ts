import { type Page, expect, test } from "@playwright/test";
import {
  ADS_TRAFFIC_REPORT, ALL_BLOCKED_REPORT, CAUTION_QUIET_REPORT, CAUTION_REPORT, SPLIT_REPORT, TIMERS_QUIET_REPORT, TIMERS_REPORT, CONNS_QUIET_REPORT, CONNS_REPORT, DNS_QUIET_REPORT, DNS_REPORT, BLOCKED_REPORT, BYPASS_REPORT, CLEAN_PLAIN_REPORT, CLEAN_REPORT, CLEAN_TLS_REPORT, OLD_TLS_REPORT, PLAIN_REPORT, FULL_REPORT, KEY, MANY_REPORT, ONCE_ADS_REPORT, ONCE_LISTS_REPORT, ONCE_REPORT, ONCE_START, ONE_DAY_ADS_REPORT, SPYWARE_REPORT, SPYWARE_TWO_REPORT, THREAT_ADDRESS_REPORT, THREAT_ADS_REPORT, THREAT_APP_REPORT,
  THREAT_APPS_REPORT, THREAT_REPORT, WEEK_ADS_REPORT, WEEK_REPORT, WEEK_START, seal,
  AGE_CLI_REPORT, PQ_KEY, PQ_OTHER_KEY, PQ_PUBLIC, RESEARCH_CLI_REPORT, pqPublicOf, sealAge,
} from "./inspect-fixtures.ts";

// made with inspect/analyze.py's `seal`, so that the page and the analysis host are checked against each other
const SEALED = {"epk": "ignJt+ZZHZd1te0IIZaPaP1DfczxkdNt4JRP7PZoHzU=", "iv": "tWYNp+Nl//rdFBJU", "ct": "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"};
const EMPTY = {"epk": "zfutepUU1oqOAiOcmy3+S5Mmgo0YExpXJSmFI/Jf5Bc=", "iv": "neXX7R+dUI7MrKg8", "ct": "/Qd2Z+oagYZXNn47VLyCVi6XpD2/80NCbtvJdu6x6g=="};
const OTHER_KEY = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=";

const ID = "d-1";
const ME = { created_on: "2026-10-27", last_login_on: "2026-11-05", device_limit: 3, monthly_quota_bytes: 50e9, used_bytes: 0, group: null };
const DEVICE = { id: ID, name: "我的手機", region: "sg", dns_filter: "none", status: "active", created_on: "2026-10-27", expires_on: "2030-01-01",
  used_bytes: 0, blocked: 0, connected: true, moved_until: null, ipv6: true, relay: null, inspection: null };
const BASE = { consent_version: "2026-11-09", days: 7, report_days: 7 };
const URL_ = "https://confirm.vessel.anoni.net/c/ABCDEFGHJKLMNPQR";
const URL_NEW = "https://confirm.vessel.anoni.net/c/NEWCODEABCDEFGHJ";

type Sent = { method: string; body: unknown };

async function backend(page: Page, inspection: object, opts: {
  me?: object; postError?: string; postStatus?: number; after?: object; renewed?: object | "expired";
} = {}) {
  const sent: Sent[] = [];
  let current = inspection;
  await page.route("**/api/**", (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (path.endsWith("/inspection/code")) {
      sent.push({ method: "RENEW", body: null });
      if (opts.renewed === "expired") {
        current = { ...BASE, status: "none" };
        return json({ error: "inspection_expired" }, 409);
      }
      if (opts.renewed) current = opts.renewed;
      return json({ code: "NEWCODEABCDEFGHJ", url: URL_NEW, minutes: 30 });
    }
    if (path.endsWith("/inspection/earlier")) {
      sent.push({ method: "FORGET", body: null });
      current = { ...current, research_earlier_until: null };
      return json({ ok: true });
    }
    if (path.endsWith("/inspection")) {
      if (req.method() !== "GET") {
        sent.push({ method: req.method(), body: req.postData() ? req.postDataJSON() : null });
        if (opts.postError) return json({ error: opts.postError }, opts.postStatus ?? 503);
        if (opts.after) current = opts.after;
        return json(req.method() === "POST" ? { code: "ABCDEFGHJKLMNPQR", url: URL_, minutes: 30 } : { ok: true });
      }
      return json(current);
    }
    if (path === "/api/me") return json({ ...ME, ...opts.me });
    if (path === "/api/devices") return json([DEVICE]);
    return json({});
  });
  return sent;
}

/** Presses the download button and reads what it saves. */
async function downloaded(page: Page) {
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByTestId("inspect-download").click()]);
  const chunks: Buffer[] = [];
  for await (const c of await download.createReadStream()) chunks.push(c as Buffer);
  // a short line breaks between words, at a <wbr> (phrased() in inspect.tsx): the file is read as the words it says
  return { name: download.suggestedFilename(), html: Buffer.concat(chunks).toString().replaceAll("<wbr>", "") };
}

const goto = (page: Page) => page.goto(`/devices/inspect/?d=${ID}`);
const withKey = (page: Page, key = KEY) =>
  page.addInitScript(([id, k]) => localStorage.setItem(`vessel-inspection:${id}`, JSON.stringify({ key: k })), [ID, key]);

test("says what is collected and needs agreement before it starts", async ({ page }) => {
  const sent = await backend(page, { ...BASE, status: "none" }, { after: { ...BASE, status: "confirming" } });
  await goto(page);
  const form = page.getByTestId("inspect-consent");
  // what a report shows, before agreeing: the sample, in a tab of its own so the form stays
  await expect(form.getByTestId("inspect-sample")).toHaveAttribute("href", "/sample-report/");
  await expect(form).toContainText("匿名網路社群 anoni.net");
  await expect(form).toContainText("日本東京");
  await expect(form).toContainText("7 天");
  await expect(form).toContainText("不安全");
  await expect(form.getByRole("button", { name: "同意並開始" })).toBeDisabled();
  await page.getByTestId("inspect-agree").check();
  await form.getByRole("button", { name: "同意並開始" }).click();
  await expect(page.getByTestId("inspect-url")).toHaveAttribute("href", URL_);
  const body = sent[0].body as { consent_version: string; public_key: string };
  expect(body.consent_version).toBe("2026-11-09");
  // a post-quantum key (age, ML-KEM-768 with X25519): the portal gets the public half
  expect(body.public_key).toMatch(PQ_PUBLIC);
  // the private key stays here: on screen to save, and never in what was sent
  const key = await page.getByTestId("inspect-key").locator("code").textContent();
  expect(key).toMatch(/^AGE-SECRET-KEY-PQ-1[02-9AC-HJ-NP-Z]{58}$/);
  expect(body.public_key).toBe(await pqPublicOf(key!));
  expect(JSON.stringify(sent)).not.toContain(key!);
});

test("the page keeps its shape while it loads, and nothing jumps when the data arrives", async ({ page }) => {
  await page.addInitScript(() => {
    (window as unknown as { shifts: number[] }).shifts = [];
    new PerformanceObserver((list) => {
      for (const e of list.getEntries() as unknown as { value: number }[]) (window as unknown as { shifts: number[] }).shifts.push(e.value);
    }).observe({ type: "layout-shift", buffered: true });
  });
  await backend(page, { ...BASE, status: "none" });
  await page.route("**/api/devices/*/inspection", async (route) => {
    await new Promise((done) => setTimeout(done, 700));
    await route.fulfill({ contentType: "application/json", body: JSON.stringify({ ...BASE, status: "none" }) });
  });
  await goto(page);
  await expect(page.locator('main [aria-busy="true"]')).toBeVisible();
  await expect(page.getByTestId("inspect-consent")).toBeVisible();
  await expect(page.getByText("檢測的裝置：我的手機")).toBeVisible();
  await page.waitForTimeout(200);
  const shifts = await page.evaluate(() => (window as unknown as { shifts: number[] }).shifts);
  expect(Math.max(0, ...shifts)).toBeLessThan(0.05);
});

test("with the key here, the page never asks for it while the report opens", async ({ page }) => {
  await page.addInitScript(() => {
    new MutationObserver(() => {
      if (document.querySelector('[data-testid="inspect-locked"]')) (window as unknown as { asked: boolean }).asked = true;
    }).observe(document, { childList: true, subtree: true });
  });
  await backend(page, ended);
  await withKey(page);
  await goto(page);
  await expect(page.getByTestId("inspect-report")).toBeVisible();
  expect(await page.evaluate(() => (window as unknown as { asked?: boolean }).asked ?? false)).toBe(false);
});

test("a group's person is told the leaders do not see it", async ({ page }) => {
  await backend(page, { ...BASE, status: "none" }, { me: { group: { role: "member", label: "A1", device_revoked_on: null } } });
  await goto(page);
  await expect(page.getByTestId("inspect-group")).toBeVisible();
});

test("says so when the service is not available", async ({ page }) => {
  await backend(page, { ...BASE, status: "none" }, { postError: "inspection_unavailable" });
  await goto(page);
  await page.getByTestId("inspect-agree").check();
  await page.getByRole("button", { name: "同意並開始" }).click();
  await expect(page.getByRole("alert")).toContainText("目前無法使用");
});

test("the link is gone in another browser, and it can be cancelled", async ({ page }) => {
  const sent = await backend(page, { ...BASE, status: "confirming" }, { after: { ...BASE, status: "none" } });
  await goto(page);
  await expect(page.getByTestId("inspect-lost")).toBeVisible();
  await page.getByRole("button", { name: "取消這次檢測" }).click();
  await expect(page.getByTestId("inspect-consent")).toBeVisible();
  expect(sent).toEqual([{ method: "DELETE", body: null }]);
});

const ended = { ...BASE, status: "ended", report: SEALED, report_until: "2026-11-18", started_at: "2026-11-09T00:00:00Z", ends_at: "2026-11-11T00:00:00Z" };

test("opens a report sealed by the analysis host, with a reminder to download it", async ({ page }) => {
  await backend(page, ended);
  await withKey(page);
  await goto(page);
  await expect(page.getByTestId("inspect-until")).toContainText("請記得下載");
  const report = page.getByTestId("inspect-report");
  await expect(report).toContainText("tracker.example");
  await expect(report).toContainText("跟蹤軟體");
  // a report from before the names that could not be found were left out: they stay out of the page
  await expect(report).not.toContainText("gone.example");
  await expect(page.getByTestId("inspect-tiles").locator(".tile--threat")).toHaveCount(2);
  await expect(page.getByTestId("inspect-tiles").locator(".tile--check")).toHaveCount(1);
  // a mark also has a sign, for whoever cannot tell the colours apart
  await expect(page.getByTestId("inspect-tiles").locator(".tile--check")).toHaveText("!");
  const { name, html } = await downloaded(page);
  // the full report keeps the name and the title it had before there was a download of the results so far
  expect(name).toMatch(/^vessel-inspection-\d{4}-\d{2}-\d{2}\.html$/);
  expect(html).toContain("tracker.example");
  expect(html).toContain("<style>");
  expect(html).toContain("<title>裝置流量檢測</title>");
  expect(html).not.toContain("gone.example");
  expect(html).not.toContain("進行中");
  expect(html).not.toContain("data-partial");
  expect(html).not.toContain(KEY);
  // the key is still there to copy, below the report, for as long as the report is kept
  await expect(page.getByTestId("inspect-key").locator("code")).toHaveText(KEY);
  const [report_, key] = await Promise.all([page.getByTestId("inspect-report").boundingBox(), page.getByTestId("inspect-key").boundingBox()]);
  expect(key!.y).toBeGreaterThan(report_!.y + report_!.height);
});

const big = (findings: object[], extra: object = {}) => ({
  ...ended,
  report: seal({
    first: 1762128000, last: 1762214400, hours: [{ hour: "2026-11-09T01", up: 1000, down: 2000, mark: "x" }], coverage: { active_hours: 1, total_hours: 1 },
    dns: { total: 100, nx_share: 0, ads_share: 0 }, checks: [{ id: "stalkerware", count: 7 }, { id: "cti", count: 5000 }], findings, ...extra,
  }),
});
const site = (kind: string, severity: string, i: number) => ({ severity, kind, name: `s${i}.example`, how: "DNS", count: 5000 - i, first: 1762128000 });
const threatsAndMany = (n: number) => [site("stalkerware", "threat", 0), site("stalkerware", "threat", 1), ...Array.from({ length: n }, (_, i) => site("cti", "check", i + 2))];

test("a report full of sites still says first what was found and what to do", async ({ page }) => {
  // stored before the analysis host listed only the top ones
  await backend(page, big(threatsAndMany(2000)));
  await withKey(page);
  await goto(page);
  const summary = page.getByTestId("inspect-summary");
  await expect(summary).toContainText("2 個網站，共 7 次");
  await expect(summary).toContainText("2,000 個網站，共 5,000 次");
  const [threats, others] = [page.getByTestId("inspect-group").nth(0), page.getByTestId("inspect-group").nth(1)];
  await expect(threats).toHaveJSProperty("open", true);
  await expect(others).toHaveJSProperty("open", false);
  await expect(others.getByTestId("inspect-finding")).toHaveCount(30);
  await expect(others.getByTestId("inspect-not-listed")).toContainText("另有 1,970 個網站");
  // what to do is on the first screens, ahead of the list and of the hours
  const next = page.getByRole("heading", { name: "接下來可以做" });
  const [at, list, tiles] = await Promise.all([next.boundingBox(), page.getByTestId("inspect-group").first().boundingBox(), page.getByTestId("inspect-tiles").boundingBox()]);
  expect(at!.y).toBeLessThan(page.viewportSize()!.height * 1.5);
  expect(at!.y).toBeLessThan(list!.y);
  expect(list!.y).toBeLessThan(tiles!.y);
  // the download has the closed groups open
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByTestId("inspect-download").click()]);
  const chunks: Buffer[] = [];
  for await (const c of await download.createReadStream()) chunks.push(c as Buffer);
  const html = Buffer.concat(chunks).toString();
  expect(html).toContain("s31.example");
  expect(html).not.toContain("s32.example");
  expect(html.match(/<details[^>]*inspect-group[^>]*>/g)!.every((tag) => /\bopen\b/.test(tag))).toBe(true);
});

test("the sites a report leaves out are counted", async ({ page }) => {
  await backend(page, big(threatsAndMany(30), { more: { cti: 12 } }));
  await withKey(page);
  await goto(page);
  await expect(page.getByTestId("inspect-summary")).toContainText("42 個網站");
  await expect(page.getByTestId("inspect-group").nth(1).getByTestId("inspect-not-listed")).toContainText("另有 12 個網站");
});

test("something found without a site has a line and no list", async ({ page }) => {
  await backend(page, big([{ severity: "check", kind: "bypass_dns", count: 9 }]));
  await withKey(page);
  await goto(page);
  await expect(page.getByTestId("inspect-summary")).toContainText("9 次");
  await expect(page.getByTestId("inspect-group")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "接下來可以做" })).toHaveCount(0);
});

test("without the key it asks for it, and rejects a wrong one", async ({ page }) => {
  await backend(page, ended);
  await goto(page);
  await expect(page.getByTestId("inspect-locked")).toBeVisible();
  await page.getByTestId("inspect-key-input").fill(OTHER_KEY);
  await page.getByRole("button", { name: "打開報告" }).click();
  await expect(page.getByRole("alert")).toContainText("鑰匙不符");
  // a key that does not open the report is not offered to copy
  await expect(page.getByTestId("inspect-key")).toHaveCount(0);
  await page.getByTestId("inspect-key-input").fill(KEY);
  await page.getByRole("button", { name: "打開報告" }).click();
  await expect(page.getByTestId("inspect-report")).toBeVisible();
});

test("a running inspection shows the end date and the results so far, and can be ended", async ({ page }) => {
  const sent = await backend(page, { ...BASE, status: "active", report: SEALED, ends_at: "2026-11-16T00:00:00Z" }, { after: { ...BASE, status: "ending" } });
  await withKey(page);
  await goto(page);
  await expect(page.getByTestId("inspect-status")).toContainText("自動結束");
  await expect(page.getByTestId("inspect-report")).toBeVisible();
  // readable at any time, and it says how far behind it is, below the report
  await expect(page.getByTestId("inspect-delay")).toContainText("延遲 30 分鐘，最久約 1 小時");
  const [report, delay] = await Promise.all([page.getByTestId("inspect-report").boundingBox(), page.getByTestId("inspect-delay").boundingBox()]);
  expect(delay!.y).toBeGreaterThan(report!.y + report!.height - 1);
  page.on("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "提早結束" }).click();
  await expect(page.getByText("正在結束檢測")).toBeVisible();
  expect(sent).toEqual([{ method: "DELETE", body: null }]);
});

test("a running inspection says how far along it is in one small card, with ending it as a link", async ({ page }) => {
  const ends = new Date(Date.now() + 4.5 * 86_400_000).toISOString();
  await backend(page, { ...BASE, status: "active", report: SEALED, ends_at: ends });
  await withKey(page);
  await goto(page);
  const status = page.getByTestId("inspect-status");
  await expect(status).toContainText("第 3 天，共 7 天");
  await expect(status).toContainText("自動結束");
  await expect(status.getByRole("button", { name: "提早結束" })).toHaveClass("link-button");
  await expect(page.getByTestId("inspect-running").locator(".nb-button")).toHaveCount(1); // the key's copy button
  const [card, report] = await Promise.all([status.boundingBox(), page.getByTestId("inspect-report").boundingBox()]);
  expect(card!.y + card!.height).toBeLessThanOrEqual(report!.y);
  expect(card!.height).toBeLessThan(120);
});

test("a running inspection's results so far can be downloaded, from a link below the report", async ({ page }) => {
  const ends = new Date(Date.now() + 4.5 * 86_400_000).toISOString();
  await backend(page, { ...BASE, status: "active", report: SEALED, ends_at: ends });
  await withKey(page);
  await goto(page);
  const link = page.getByTestId("inspect-download");
  await expect(link).toHaveText("下載目前的結果");
  // no louder than ending it early: a link like that one, under the report and the words on how far behind it is
  await expect(link).toHaveClass("link-button");
  const [report, delay, box] = await Promise.all([page.getByTestId("inspect-report").boundingBox(), page.getByTestId("inspect-delay").boundingBox(), link.boundingBox()]);
  expect(box!.y).toBeGreaterThanOrEqual(delay!.y + delay!.height - 1);
  expect(box!.y).toBeGreaterThan(report!.y + report!.height - 1);

  const before = Date.now();
  const { name, html } = await downloaded(page);
  // marked as in progress in its name, its title and its first lines, with the time it was made and how far behind it is
  expect(name).toMatch(/^vessel-inspection-\d{4}-\d{2}-\d{2}-\d{4}-in-progress\.html$/);
  expect(name).toContain(new Date(before).toLocaleDateString("sv"));
  expect(html).toContain("<title>裝置流量檢測（進行中）</title>");
  expect(html).toContain("<h1>裝置流量檢測（進行中）</h1>");
  expect(html).toMatch(/檢測進行中，結果產生於 \d{4}\/\d{2}\/\d{2} \d{2}:\d{2} UTC[+-]\d+(:\d{2})?（第 3 天，共 7 天）/);
  expect(html).toContain("延遲 30 分鐘，最久約 1 小時");
  expect(html).toContain("檢測結束後可以下載完整報告");
  // what a report cannot tell: beside the key on the page, once, and at the report's end in the file
  await expect(page.getByText("報告只涵蓋檢測期間的連線")).toHaveCount(1);
  expect(html.match(/報告只涵蓋檢測期間的連線/g)).toHaveLength(1);
  expect(html).toContain("我的手機");
  expect(html).toContain("tracker.example");
  expect(html).not.toContain(KEY);
  // the words for the page and the link stay on the page
  expect(html).not.toContain("下載目前的結果");
});

test("in English, the results so far say they are in progress too", async ({ page }) => {
  await backend(page, { ...BASE, status: "active", report: SEALED, ends_at: "2026-11-16T00:00:00Z" });
  await withKey(page);
  await page.goto(`/en/devices/inspect/?d=${ID}`);
  await expect(page.getByTestId("inspect-download")).toHaveText("Download results so far");
  const { name, html } = await downloaded(page);
  expect(name).toMatch(/-in-progress\.html$/);
  expect(html).toContain("<title>Device traffic inspection (in progress)</title>");
  expect(html).toContain("Inspection in progress. Results as of ");
  expect(html).toContain("about 30 minutes behind");
});

test("a device with nothing recorded says so", async ({ page }) => {
  await backend(page, { ...ended, report: EMPTY });
  await withKey(page);
  await goto(page);
  await expect(page.getByTestId("inspect-empty")).toBeVisible();
});

const keptKey = (page: Page) => page.evaluate((id) => JSON.parse(localStorage.getItem(`vessel-inspection:${id}`) ?? "null")?.key, ID);

test("an ended inspection can be followed by a new one, after saying the report goes", async ({ page }) => {
  const sent = await backend(page, ended, { after: { ...BASE, status: "confirming", confirm_seconds: 1800 } });
  await withKey(page);
  await goto(page);
  await expect(page.getByTestId("inspect-report")).toBeVisible();
  await page.getByTestId("inspect-new").click();
  const replace = page.getByTestId("inspect-replace");
  await expect(replace).toContainText("目前的報告會立刻刪除");
  await expect(replace).toBeFocused();
  await expect(page.getByTestId("inspect-report")).toHaveCount(0);
  // going back shows the report again, nothing sent
  await page.getByTestId("inspect-again-back").click();
  await expect(page.getByTestId("inspect-report")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
  await page.getByTestId("inspect-new").click();
  await page.getByTestId("inspect-agree").check();
  await page.getByTestId("inspect-consent").getByRole("button", { name: "同意並開始" }).click();
  await expect(page.getByTestId("inspect-url")).toHaveAttribute("href", URL_);
  const body = sent.find((s) => s.method === "POST")!.body as { consent_version: string };
  expect(body.consent_version).toBe(BASE.consent_version);
  // the new inspection's key in place of the old one's
  expect(await keptKey(page)).not.toBe(KEY);
});

test("a new inspection that fails to start leaves the report as it was", async ({ page }) => {
  await backend(page, ended, { postError: "inspection_unavailable" });
  await withKey(page);
  await goto(page);
  await page.getByTestId("inspect-new").click();
  await page.getByTestId("inspect-agree").check();
  await page.getByRole("button", { name: "同意並開始" }).click();
  await expect(page.getByRole("alert")).toContainText("目前無法使用");
  await page.getByTestId("inspect-again-back").click();
  await expect(page.getByTestId("inspect-report")).toContainText("tracker.example");
  expect(await keptKey(page)).toBe(KEY);
});

test("a new inspection after one a leader asked for says the leaders are told", async ({ page }) => {
  await backend(page, { ...ended, group: true });
  await goto(page);
  await page.getByTestId("inspect-new").click();
  await expect(page.getByTestId("inspect-replace")).toContainText("負責人看到的結果也會一起刪除");
});

test("the key is forgotten once the report is gone", async ({ page }) => {
  await backend(page, { ...BASE, status: "none" });
  await page.goto("/");
  await page.evaluate(([id, k]) => localStorage.setItem(`vessel-inspection:${id}`, JSON.stringify({ key: k })), [ID, KEY]);
  await goto(page);
  await expect(page.getByTestId("inspect-consent")).toBeVisible();
  await expect.poll(() => page.evaluate((id) => localStorage.getItem(`vessel-inspection:${id}`), ID)).toBeNull();
});

// a backend from before the inspection's dates were in the device list sends its state alone: the card says the state
// without them, and the note waiting for the device takes the link's time as 30 minutes
for (const [status, words, note] of [
  [null, "檢測流量", null], ["confirming", "檢測待確認", "請在這台裝置上打開檢測的確認連結，連結產生後 30 分鐘內有效。"],
  ["active", "檢測中", null], ["ending", "檢測結束中", null], ["ended", "檢測報告", null],
] as const) {
  test(`the device card links to it: ${status}`, async ({ page }) => {
    await page.route("**/api/**", (route) => {
      const path = new URL(route.request().url()).pathname;
      const body = path === "/api/me" ? ME : path === "/api/devices" ? [{ ...DEVICE, inspection: status }] : {};
      return route.fulfill({ contentType: "application/json", body: JSON.stringify(body) });
    });
    await page.goto("/devices/");
    const link = page.getByTestId("device-inspect");
    await expect(link).toHaveText(words);
    await expect(link).toHaveAttribute("href", `/devices/inspect/?d=${ID}`);
    if (note) await expect(page.getByTestId("inspect-note").locator("span")).toHaveText(note);
    else await expect(page.getByTestId("inspect-note")).toHaveCount(0);
  });
}

// WCAG 2.4.3 and 4.1.3: a new status replaces most of the page, the button just pressed included. What happened is said
// through the site's live region, and focus goes to the page's heading instead of falling back to the body.

const said = (page: Page) => page.locator("#announce");
const focused = (page: Page) => page.evaluate(() => {
  const e = document.activeElement;
  return !e || e === document.body ? "body" : `${e.tagName.toLowerCase()} ${e.textContent?.trim().slice(0, 20)}`;
});
const H1 = "h1 裝置流量檢測";

test("starting says the link is ready, and focus goes to the top", async ({ page }) => {
  await backend(page, { ...BASE, status: "none" }, { after: { ...BASE, status: "confirming", confirm_seconds: 1800 } });
  await goto(page);
  await page.getByTestId("inspect-agree").focus();
  await page.keyboard.press("Space");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("inspect-url")).toBeVisible();
  await expect(said(page)).toHaveText("已產生確認連結，請在要檢測的裝置上打開並按下確認。");
  await expect.poll(() => focused(page)).toBe(H1);
});

for (const [name, inspection, kept, button, after, words] of [
  ["cancelling", { ...BASE, status: "confirming", confirm_seconds: 1800 }, false, "取消這次檢測", { ...BASE, status: "none" }, "已取消這次檢測。"],
  ["ending", { ...BASE, status: "active", report: SEALED, ends_at: "2026-11-16T00:00:00Z" }, true, "提早結束", { ...BASE, status: "ending" }, "正在結束檢測、整理報告，通常 5 分鐘內完成。"],
  ["deleting", { ...BASE, status: "ended", report: SEALED, report_until: "2026-11-18" }, true, "現在刪除報告", { ...BASE, status: "none" }, "報告已刪除。"],
] as const) {
  test(`${name} says so, and focus goes to the top`, async ({ page }) => {
    await backend(page, inspection, { after });
    if (kept) await withKey(page);
    await goto(page);
    page.on("dialog", (d) => d.accept());
    await page.getByRole("button", { name: button }).focus();
    await page.keyboard.press("Enter");
    await expect(said(page)).toHaveText(words);
    await expect.poll(() => focused(page)).toBe(H1);
    // a link ran out says something else: this was done here
    await expect(page.getByTestId("inspect-expired")).toHaveCount(0);
  });
}

test("opens a report sealed with age to a post-quantum key", async ({ page }) => {
  await backend(page, { ...ended, report: await sealAge(FULL_REPORT) });
  await withKey(page, PQ_KEY);
  await goto(page);
  const report = page.getByTestId("inspect-report");
  await expect(report).toContainText("s0.example");
  await expect(report).toContainText("跟蹤軟體");
  const { html } = await downloaded(page);
  expect(html).toContain("s0.example");
  expect(html).not.toContain(PQ_KEY);
});

test("opens a report the age command line sealed", async ({ page }) => {
  await backend(page, { ...ended, report: AGE_CLI_REPORT });
  await withKey(page, PQ_KEY);
  await goto(page);
  await expect(page.getByTestId("inspect-empty")).toBeVisible();
});

test("a summary sealed with age does not pass for a report", async ({ page }) => {
  // a summary sealed to the same key is not a report
  await backend(page, { ...ended, report: await sealAge({ verdict: "threat", kinds: [] }, "summary") });
  await withKey(page, PQ_KEY);
  await goto(page);
  await expect(page.getByTestId("inspect-locked")).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("鑰匙不符");
});

test("a report sealed with age asks for its key, and takes only that one", async ({ page }) => {
  await backend(page, { ...ended, report: await sealAge(FULL_REPORT) });
  await goto(page);
  const field = page.getByTestId("inspect-key-input");
  for (const wrong of [KEY, PQ_OTHER_KEY, PQ_KEY.slice(0, -1) + "Q"]) {
    await field.fill(wrong);
    await field.press("Enter");
    await expect(page.getByRole("alert")).toContainText("鑰匙不符");
  }
  // pasted in lower case, it is the same key
  await field.fill(` ${PQ_KEY.toLowerCase()} `);
  await field.press("Enter");
  await expect(page.getByTestId("inspect-report")).toContainText("s0.example");
  expect(await keptKey(page)).toBe(PQ_KEY);
});

test("a post-quantum key does not open a report sealed the older way", async ({ page }) => {
  await backend(page, ended);
  await withKey(page, PQ_KEY);
  await goto(page);
  await expect(page.getByTestId("inspect-locked")).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("鑰匙不符");
});

test("a key that opens the report says so; a wrong one keeps focus in the field and points to the error", async ({ page }) => {
  await backend(page, ended);
  await goto(page);
  const field = page.getByTestId("inspect-key-input");
  await field.fill(OTHER_KEY);
  await field.press("Enter");
  await expect(page.getByRole("alert")).toContainText("鑰匙不符");
  await expect(field).toBeFocused();
  await expect(field).toHaveAttribute("aria-invalid", "true");
  await expect(field).toHaveAccessibleDescription("鑰匙不符，請確認是這次檢測的鑰匙。");
  await field.fill(KEY);
  await field.press("Enter");
  await expect(page.getByTestId("inspect-report")).toBeVisible();
  await expect(said(page)).toHaveText("報告已打開。");
  await expect.poll(() => focused(page)).toBe(H1);
});

test("an error leaves the page as it was, to try again", async ({ page }) => {
  await backend(page, { ...BASE, status: "none" }, { postError: "inspection_unavailable" });
  await goto(page);
  await page.getByTestId("inspect-agree").check();
  await page.getByRole("button", { name: "同意並開始" }).click();
  await expect(page.getByRole("alert")).toContainText("目前無法使用");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByTestId("inspect-agree")).toBeChecked();
  await expect(page.getByRole("button", { name: "同意並開始" })).toBeEnabled();
  expect(await focused(page)).not.toBe("body");
});

test("the device confirming it, seen by the page on its own, is said too", async ({ page }) => {
  await page.clock.install();
  await backend(page, { ...BASE, status: "confirming", confirm_seconds: 1800 });
  await withKey(page);
  await goto(page);
  await page.getByRole("button", { name: "取消這次檢測" }).focus();
  await page.route("**/api/devices/*/inspection", (route) =>
    route.fulfill({ contentType: "application/json", body: JSON.stringify({ ...BASE, status: "active", report: SEALED, ends_at: "2026-11-16T00:00:00Z" }) }));
  await page.clock.runFor(11_000);
  await expect(page.getByTestId("inspect-running")).toBeVisible();
  await page.clock.runFor(1000);
  await expect(said(page)).toHaveText("裝置已確認，檢測已經開始。");
  await expect.poll(() => focused(page)).toBe(H1);
});

// WCAG 2.2.1: the confirmation link is good for 30 minutes. Before it runs out the page says so, and one press makes a new one.

const waiting = (seconds: number) => ({ ...BASE, status: "confirming", confirm_seconds: seconds });
const withLink = (page: Page) =>
  page.addInitScript(([id, k, url]) => localStorage.setItem(`vessel-inspection:${id}`, JSON.stringify({ key: k, url, minutes: 30 })), [ID, KEY, URL_]);

test("with time to spare, there is no reminder", async ({ page }) => {
  await backend(page, waiting(301));
  await withLink(page);
  await goto(page);
  await expect(page.getByTestId("inspect-url")).toBeVisible();
  await expect(page.getByTestId("inspect-soon")).toHaveCount(0);
});

test("before the link runs out it says so, and one press makes a new one that replaces it", async ({ page }) => {
  const sent = await backend(page, waiting(200), { renewed: waiting(1800) });
  await withLink(page);
  await goto(page);
  const soon = page.getByTestId("inspect-soon");
  await expect(soon).toContainText("確認連結再 4 分鐘到期");
  await expect(said(page)).toHaveText(/確認連結再 4 分鐘到期/);
  await soon.getByRole("button", { name: "產生新的確認連結" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("inspect-url")).toHaveAttribute("href", URL_NEW);
  await expect(soon).toHaveCount(0);
  await expect(said(page)).toHaveText("已產生新的確認連結，舊的連結已經失效。");
  await expect.poll(() => focused(page)).toBe("h2 在這台裝置上確認");
  // the browser keeps the same key, with the new link
  const stored = await page.evaluate((id) => JSON.parse(localStorage.getItem(`vessel-inspection:${id}`)!), ID);
  expect(stored).toEqual({ key: KEY, url: URL_NEW, minutes: 30 });
  expect(sent.map((x) => x.method)).toEqual(["RENEW"]);
});

test("where the link is not kept, there is nothing to renew", async ({ page }) => {
  await backend(page, waiting(200));
  await goto(page);
  await expect(page.getByTestId("inspect-lost")).toBeVisible();
  await expect(page.getByTestId("inspect-soon")).toHaveCount(0);
});

test("a link that ran out meanwhile takes the page back to the start, saying why", async ({ page }) => {
  await backend(page, waiting(30), { renewed: "expired" });
  await withLink(page);
  await goto(page);
  await page.getByRole("button", { name: "產生新的確認連結" }).click();
  await expect(page.getByTestId("inspect-expired")).toContainText("上次的確認連結已經過期，沒有開始蒐集");
  await expect(page.getByTestId("inspect-consent")).toBeVisible();
  await expect(said(page)).toHaveText(/上次的確認連結已經過期/);
});

test("a link that runs out while the page is open is said, and the page starts over", async ({ page }) => {
  await page.clock.install();
  await backend(page, waiting(5));
  await withLink(page);
  await goto(page);
  await expect(page.getByTestId("inspect-soon")).toBeVisible();
  await page.route("**/api/devices/*/inspection", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ ...BASE, status: "none" }) }));
  await page.clock.runFor(11_000);
  await expect(page.getByTestId("inspect-expired")).toBeVisible();
  await page.clock.runFor(1000);
  await expect(said(page)).toHaveText(/上次的確認連結已經過期/);
});

// WCAG 1.4.1: how serious a finding is shows in words, not only in the colour of its edge.
test("each kind of finding says how serious it is", async ({ page }) => {
  await backend(page, { ...ended, report: seal(FULL_REPORT) });
  await withKey(page);
  await goto(page);
  const summary = page.getByTestId("inspect-kind");
  await expect(summary.nth(0)).toContainText("已知威脅");
  await expect(summary.nth(1)).toContainText("需要檢查");
  // each list of sites sits in the block of its kind, under the words that say how serious it is
  await expect(summary.nth(0).getByTestId("inspect-group")).toHaveCount(1);
  await expect(summary.nth(1).getByTestId("inspect-group")).toHaveCount(1);
});

// What the report comes to, at the top, and when each site was seen. The reports below are in the format analyze.py
// writes since 2026-11-10 (each site with its hours, no names that could not be found); the days and hours are drawn on
// the reader's clock, so these run on Taipei's.

test.describe("the report says what it comes to, and when each site was seen", () => {
  test.use({ timezoneId: "Asia/Taipei" });

  const plus = (iso: string, days: number) => new Date(Date.parse(iso) + days * 86_400_000).toISOString();
  const endedWith = (report: object) =>
    ({ ...BASE, status: "ended", started_at: WEEK_START, ends_at: plus(WEEK_START, 7), report_until: "2026-11-15", report: seal(report) });
  const open = async (page: Page, inspection: object, now = "2026-11-08T03:00:00Z") => {
    await page.clock.setFixedTime(new Date(now));
    await backend(page, inspection);
    await withKey(page);
    await goto(page);
    await expect(page.getByTestId("inspect-report")).toBeVisible();
  };
  const verdict = (page: Page) => page.getByTestId("inspect-verdict");

  test("sites seen once, in the small hours of the first day: what to check, and that it looks like browsing", async ({ page }) => {
    // day 1 of 7, at 3 pm: the sites at 2 am, twelve hours of use since
    await open(page, { ...BASE, status: "active", started_at: ONCE_START, ends_at: plus(ONCE_START, 7), report: seal(ONCE_REPORT) }, "2026-11-10T07:10:00Z");
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
    await expect(verdict(page).getByRole("heading", { level: 2 })).toHaveText("需要檢查");
    await expect(page.getByTestId("inspect-reason")).toHaveText("名單上的網站集中出現在 11/10 凌晨，之後沒有再出現，比較像瀏覽網頁時遇到的廣告或轉址。");
    await expect(page.getByRole("heading", { name: "接下來可以做" })).toHaveCount(0);
    // the week so far: today, and the days still to come drawn apart
    const cover = page.getByTestId("inspect-cover");
    await expect(cover).toContainText("檢測第 1 天，共 7 天（11/10 到 11/17），目前累積 13 小時有連線。");
    await expect(cover.locator(".cover__day--today")).toHaveCount(1);
    await expect(cover.locator(".cover__day--future")).toHaveCount(7);
    // a row a site, the first few drawn, each saying it was seen once
    const words = page.getByTestId("inspect-hit-words");
    await expect(words.first()).toHaveText("只出現在 1 個時段 · 最後一次在 11/10 02:03");
    await expect(page.getByTestId("inspect-hits").first().locator(":scope > ul > li")).toHaveCount(3);
    await expect(page.getByTestId("inspect-hits-more").first()).toContainText("其餘 1 個網站");
    // the kinds are named for the lists, with what can put a site on them
    await expect(page.getByTestId("inspect-kind").first()).toContainText("惡意網站名單");
    await expect(page.getByTestId("inspect-why").first()).toContainText("瀏覽網頁時的廣告或轉址也可能連到");
    // the hours: the night's five columns on each day's row, and the hour that sent more than it received
    const tiles = page.getByTestId("inspect-tiles");
    // the days still to come have a bar at the top, and no row of hours yet
    await expect(tiles.locator(".tiles__row:not(.tiles__axis)")).toHaveCount(1);
    await expect(tiles.locator(".tile--night")).toHaveCount(5);
    await expect(tiles.locator(".tile--up")).toHaveText("↑");
    await expect(page.getByTestId("inspect-tiles-legend")).toContainText("上傳偏多（至少 20 MB，且多於下載）");
    // less than a day: no share of the night yet
    await expect(page.getByTestId("inspect-idle")).toHaveText("累積滿一天後顯示");
    // what was checked, in words, the numbers folded
    const checks = page.getByTestId("inspect-check");
    await expect(checks.nth(0)).toHaveText("沒有發現跟蹤軟體");
    await expect(checks.nth(0)).toHaveAttribute("data-state", "ok");
    await expect(checks.nth(1)).toHaveText("有連往惡意網站名單上的網站");
    await expect(checks.nth(1)).toHaveAttribute("data-state", "check");
    await expect(page.getByTestId("inspect-figures")).toHaveJSProperty("open", false);
  });

  test("sites seen at the very end of what there is so far are not said to have stopped", async ({ page }) => {
    const report = { ...ONCE_REPORT, hours: ONCE_REPORT.hours.slice(0, 4), coverage: { active_hours: 4, total_hours: 4 } };
    await open(page, { ...BASE, status: "active", started_at: ONCE_START, ends_at: plus(ONCE_START, 7), report: seal(report) }, "2026-11-09T22:30:00Z");
    await expect(page.getByTestId("inspect-reason")).toHaveText("名單上的網站集中出現在 11/10 凌晨，比較像瀏覽網頁時遇到的廣告或轉址。之後幾天也出現的話，就可能是某個 App 在固定連線。");
  });

  test("hours part of which could not be analysed are said, few by name and many by count, and not when there are none", async ({ page }) => {
    await open(page, endedWith(WEEK_REPORT));
    await expect(verdict(page)).toBeVisible();
    await expect(page.getByTestId("inspect-missed")).toHaveCount(0);
    await open(page, endedWith({ ...WEEK_REPORT, missed: ["2026-11-03T02", "2026-11-03T03"] }));
    await expect(page.getByTestId("inspect-missed")).toHaveText(/^有 2 個小時的部分流量無法分析，已經刪除，沒有算進這份報告：.*11.*、.*11.*。$/);
    const many = Array.from({ length: 9 }, (_, i) => `2026-11-03T0${i}`);
    await open(page, endedWith({ ...WEEK_REPORT, missed: many }));
    await expect(page.getByTestId("inspect-missed")).toContainText("有 9 個小時");
    await expect(page.getByTestId("inspect-missed")).toContainText("最近的是");
    // nothing else came in yet: said there too
    await backend(page, endedWith({ empty: true, missed: ["2026-11-03T02"] }));
    await goto(page);
    await expect(page.getByTestId("inspect-empty")).toBeVisible();
    await expect(page.getByTestId("inspect-missed")).toBeVisible();
  });

  test("a site seen day after day: on how many days, and a suggestion to look at the apps", async ({ page }) => {
    await open(page, endedWith(WEEK_REPORT));
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
    await expect(page.getByTestId("inspect-reason")).toContainText("名單上的網站在 6 天出現，共 11 個時段");
    await expect(page.getByTestId("inspect-reason")).toContainText("建議檢查最近裝了哪些不認識的 App");
    // seen day after day: the same steps as for a known threat, in the card at the top
    await expect(verdict(page).getByRole("heading", { name: "接下來可以做" })).toBeVisible();
    await expect(verdict(page).locator("ol > li")).toHaveCount(3);
    await expect(page.getByTestId("inspect-cover")).toContainText("檢測期間（11/01 到 11/08）共 96 小時有連線。");
    // the device was off on 11/04 and the last morning: six days it could have been seen on, and it was on all six
    const beacon = page.getByTestId("inspect-hit").filter({ hasText: "beacon.example" });
    await expect(beacon.getByTestId("inspect-hit-words")).toContainText("有連線的 6 天中 6 天出現，共 9 個時段");
    await expect(beacon.locator(".hit")).toHaveCount(8);
    await expect(beacon.locator(".hit--off")).toHaveCount(2);
    const rare = page.getByTestId("inspect-hit").filter({ hasText: "rare.example" });
    await expect(rare.getByTestId("inspect-hit-words")).toContainText("只出現在 1 個時段");
    // the same in a table
    const table = page.getByTestId("inspect-hits-table");
    const beaconRow = table.locator("tr").filter({ hasText: "beacon.example" });
    // a day to a line, and the last time with its day, so a report read later or saved to a file still says which day
    await expect(beaconRow.locator(".inspect-table__when").first().locator("span"))
      .toHaveText(["11/01 (1)", "11/02 (2)", "11/03 (1)", "11/05 (2)", "11/06 (1)", "11/07 (2)"]);
    await expect(beaconRow.locator(".inspect-table__when").last()).toHaveText("11/07 17:13");
    // on a phone the site's name is what wraps: no day or time is broken over two lines, and the headings stay readable
    await table.evaluate((el) => el.closest("details")!.setAttribute("open", ""));
    for (const cell of await table.locator(".inspect-table__when span").all()) {
      const box = await cell.evaluate((el) => {
        const r = el.getBoundingClientRect();
        return { h: r.height, line: parseFloat(getComputedStyle(el).lineHeight) };
      });
      expect(box.h).toBeLessThan(box.line * 1.5);
    }
    expect(await table.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
    // the week was used from 8 am to 11 pm Taipei time: none of it in the night
    await expect(page.getByTestId("inspect-idle")).toHaveText("0%");
    // the hours on the same days as the bars at the top: 11/04 and 11/08, without a connection, keep a row of their own
    const rows = page.getByTestId("inspect-tiles").locator(".tiles__row:not(.tiles__axis)");
    await expect(rows).toHaveCount(await page.getByTestId("inspect-cover").locator(".cover__day").count());
    await expect(rows).toHaveCount(8);
    await expect(rows.nth(3)).toHaveClass(/tiles__row--off/);
    await expect(rows.nth(3)).toContainText("11/04沒有連線");
    await expect(page.getByTestId("inspect-hours-table").locator("tr").filter({ hasText: "沒有連線" })).toHaveText(["11/04沒有連線", "11/08沒有連線"]);
  });

  test("stalkerware: a known threat, with when it was seen and what to do", async ({ page }) => {
    await open(page, endedWith(THREAT_REPORT));
    await expect(verdict(page)).toHaveAttribute("data-state", "threat");
    await expect(verdict(page).getByRole("heading", { level: 2 })).toHaveText("已知威脅");
    await expect(page.getByTestId("inspect-reason")).toHaveText("跟蹤軟體名單上的網站出現在 3 天、4 個時段，最後一次在 11/06 11:13。一般瀏覽網頁很少連到這類網站，請照下面的步驟檢查。");
    // what to do sits in the card at the top, ahead of the sites and the hours
    const next = verdict(page).getByRole("heading", { name: "接下來可以做" });
    await expect(next).toBeVisible();
    const [at, kinds] = await Promise.all([next.boundingBox(), page.getByTestId("inspect-summary").boundingBox()]);
    expect(at!.y).toBeLessThan(kinds!.y);
    await expect(page.getByTestId("inspect-check").first()).toHaveAttribute("data-state", "threat");
    await expect(page.getByTestId("inspect-check").last()).toHaveText("有些查詢沒有經過 Vessel");
  });

  test("lookups around Vessel are drawn by day like a site, with no name, and the key and the table say them too", async ({ page }) => {
    await open(page, endedWith(BYPASS_REPORT));
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
    await expect(page.getByTestId("inspect-reason")).toHaveText("有 12 次查詢沒有經過 Vessel，可能是裝置、瀏覽器或 App 指定了其他 DNS 伺服器。");
    const row = page.getByTestId("inspect-bypass-row");
    await expect(row.locator(".hit-row__name")).toHaveText("不記錄網站名稱");
    // a square a day of the week, the two days with them filled
    await expect(row.locator(".hit")).toHaveCount(8);
    await expect(row.locator(".hit--1, .hit--2")).toHaveCount(2);
    await expect(row.getByTestId("inspect-hit-words")).toHaveText("有連線的 6 天中 2 天出現，共 3 個時段 · 最後一次在 11/06 17:21");
    await expect(page.getByTestId("inspect-hits-legend")).toBeVisible();
    const table = page.getByTestId("inspect-hits-table");
    await expect(table.locator("th[scope=colgroup]")).toHaveText(["沒有經過 Vessel 查詢網站"]);
    await expect(table.locator("tbody tr").nth(1).locator("td").first()).toHaveText("不記錄網站名稱");
    // a report from before the hours were kept: the count alone, as it was
    await open(page, endedWith(THREAT_REPORT));
    await expect(page.getByTestId("inspect-bypass-row")).toHaveCount(0);
  });

  test("nothing found: said first, and every check passed", async ({ page }) => {
    await open(page, endedWith(CLEAN_REPORT));
    await expect(verdict(page)).toHaveAttribute("data-state", "clean");
    await expect(verdict(page).getByRole("heading", { level: 2 })).toHaveText("沒有發現");
    await expect(page.getByTestId("inspect-reason")).toHaveText("檢測期間沒有發現連往名單上的可疑網站。");
    await expect(page.getByTestId("inspect-summary")).toHaveCount(0);
    for (const c of await page.getByTestId("inspect-check").all()) await expect(c).toHaveAttribute("data-state", "ok");
  });

  test("says when the lists it was compared with were updated, and when they were old", async ({ page }) => {
    // the week's last data is 2026-11-07; lists downloaded an hour before it
    const last = WEEK_REPORT.last;
    await open(page, endedWith({ ...CLEAN_REPORT, lists_at: last - 3600 }));
    await expect(page.getByTestId("inspect-lists-at")).toHaveText(/^比對用的名單更新於 11\/\d+ \d\d:\d\d。$/);
    // two days old when the report was made: said, in the same line
    await open(page, endedWith({ ...CLEAN_REPORT, lists_at: last - 2 * 86_400 }));
    await expect(page.getByTestId("inspect-lists-at")).toContainText("名單超過一天沒有更新，這段期間新增的可疑網站沒有比對到。");
    // a report from before it said so, or made while a list was missing, has no line
    await open(page, endedWith(CLEAN_REPORT));
    await expect(page.getByTestId("inspect-lists-at")).toHaveCount(0);
    await open(page, endedWith({ ...CLEAN_REPORT, lists_at: null }));
    await expect(page.getByTestId("inspect-lists-at")).toHaveCount(0);
  });

  test("a report from before the hours were added says what and how much, and draws no times", async ({ page }) => {
    await open(page, endedWith(FULL_REPORT));
    await expect(verdict(page)).toHaveAttribute("data-state", "threat");
    await expect(page.getByTestId("inspect-reason")).toHaveText("裝置連往跟蹤軟體名單上的網站，共 2 個網站、7 次，請照下面的步驟檢查。");
    await expect(page.getByTestId("inspect-hits")).toHaveCount(0);
    await expect(page.getByTestId("inspect-group")).toHaveCount(2);
    await expect(page.getByTestId("inspect-report")).not.toContainText("gone.example");
    await expect(page.getByTestId("inspect-idle")).toHaveText("31%");
  });

  test.describe("read in London", () => {
    test.use({ timezoneId: "Europe/London" });
    test("the share of the night is counted on the reader's clock, not taken from the report", async ({ page }) => {
      // the same hours as in Taipei, where 31% of them fall between 1 and 6 am; a report made before 2026-11-12 also has
      // its own share, counted on Taiwan's clock, which is not used
      await open(page, endedWith({ ...FULL_REPORT, idle_share: 0.9 }));
      await expect(page.getByTestId("inspect-idle")).toHaveText("18%");
    });
  });

  test("the rows past the first few fold away", async ({ page }) => {
    await open(page, endedWith(MANY_REPORT));
    const hits = page.getByTestId("inspect-hits");
    await expect(hits.locator(":scope > ul > li")).toHaveCount(3);
    const more = page.getByTestId("inspect-hits-more");
    await expect(more).toHaveJSProperty("open", false);
    await expect(more.locator("summary")).toHaveText("其餘 5 個網站");
    await expect(more.getByTestId("inspect-hit")).toHaveCount(5);
  });

  test("the downloaded report keeps the verdict and the drawings, ended or in progress", async ({ page }) => {
    await open(page, endedWith(WEEK_REPORT));
    let { html } = await downloaded(page);
    expect(html).toContain('data-state="check"');
    expect(html).toContain("名單上的網站在 6 天出現");
    expect(html).toContain("有連線的 6 天中 6 天出現");
    expect(html).toMatch(/class="hit hit--1"/);
    // the days' bars by class, and the rules with them: the file opens with no script and no style attribute to rely on
    expect(html).toMatch(/class="cover__fill cover__fill--h\d+"/);
    expect(html).toContain(".cover__fill--h16");
    expect(html).toContain("tile--night");
    expect(html).toContain(".hit--3");
    expect(html.match(/報告只涵蓋檢測期間的連線/g)).toHaveLength(1);
    // the folded rows are open in the file
    expect(html.match(/<details[^>]*>/g)!.every((tag) => /\bopen\b/.test(tag))).toBe(true);

    await page.unrouteAll();
    await open(page, { ...BASE, status: "active", started_at: ONCE_START, ends_at: plus(ONCE_START, 7), report: seal(ONCE_REPORT) }, "2026-11-10T07:10:00Z");
    ({ html } = await downloaded(page));
    expect(html).toContain("檢測第 1 天，共 7 天");
    expect(html).toContain("cover__day--today");
    expect(html).toContain("只出現在 1 個時段");
    expect(html).toContain("tile--up");
  });

  test("the device is a label: its name, the node it goes out through and its filter, in the file too without the flag", async ({ page }) => {
    await open(page, endedWith(WEEK_REPORT));
    const label = page.getByTestId("inspect-device");
    await expect(label.locator(".inspect-device__name")).toHaveText("檢測的裝置：我的手機");
    await expect(label.locator(".inspect-device__facts")).toContainText("新加坡");
    await expect(label.locator(".inspect-device__facts")).toContainText("不過濾");
    await expect(label.locator("img.flag")).toHaveCount(1);
    // the frame's DEVICE is drawn, not read out
    expect(await label.evaluate((el) => getComputedStyle(el, "::before").content)).toMatch(/^"DEVICE"/);
    const { html } = await downloaded(page);
    expect(html).toContain('data-testid="inspect-device"');
    expect(html).toContain("新加坡");
    expect(html.match(/<img[^>]*class="flag/g)).toBeNull();
  });

  test("one ended early ends where copying stopped, and the days after it are not drawn", async ({ page }) => {
    // planned for 11/01 to 11/08, stopped on 11/05 in the evening
    const report = { ...WEEK_REPORT, hours: WEEK_REPORT.hours.filter((h) => h.hour < "2026-11-05T12"), findings: [], checks: WEEK_REPORT.checks.map((c) => ({ ...c, count: 0 })) };
    await open(page, { ...endedWith(report), stopped_at: "2026-11-05T12:30:00Z" });
    const cover = page.getByTestId("inspect-cover");
    await expect(cover).toContainText("檢測期間（11/01 到 11/05）");
    await expect(cover.locator(".cover__day")).toHaveCount(5);
    await expect(page.getByTestId("inspect-tiles").locator(".tiles__row:not(.tiles__axis)")).toHaveCount(5);
    // without it (a portal from before), the planned end, as before
    await page.unrouteAll();
    await open(page, endedWith(report));
    await expect(page.getByTestId("inspect-cover").locator(".cover__day")).toHaveCount(8);
  });

  // What the lists say about each site (toomore/anoni-net-ws#480): written under the site, and in the reason only as one
  // more sentence. It never lowers the state: a site an ad list also has still needs a check, stalkerware stays a threat.
  const ONCE_REASON = "名單上的網站集中出現在 11/10 凌晨，之後沒有再出現，比較像瀏覽網頁時遇到的廣告或轉址。";
  const ADS_NOTE = "命中的網站也都列在廣告與追蹤名單上。";
  const running = (report: object) => ({ ...BASE, status: "active", started_at: ONCE_START, ends_at: plus(ONCE_START, 7), report: seal(report) });
  const lists = (page: Page, name: string) => page.getByTestId("inspect-hit").filter({ hasText: name }).getByTestId("inspect-hit-lists");

  test("each site says which other lists it is on, and a site on its own list says nothing more", async ({ page }) => {
    await open(page, running(ONCE_LISTS_REPORT), "2026-11-10T07:10:00Z");
    await expect(lists(page, "ads-redirect.example")).toHaveText("也列在廣告與追蹤名單上");
    await expect(lists(page, "popunder.example")).toHaveText("同時列在 3 份名單上：惡意網站名單、資安威脅情報名單、廣告與追蹤名單");
    await expect(lists(page, "promo.example")).toHaveCount(0);
    // the words on when it was seen are as they were, the lists on a line of their own
    await expect(page.getByTestId("inspect-hit").filter({ hasText: "ads-redirect.example" }).getByTestId("inspect-hit-words")).toHaveText("只出現在 1 個時段 · 最後一次在 11/10 02:03");
    // one of them only on its own list: the reason says nothing about the ad list
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
    await expect(page.getByTestId("inspect-reason")).toHaveText(ONCE_REASON);
  });

  test("every site of a one-off also on the ad list: one more sentence, and it still needs a check", async ({ page }) => {
    await open(page, running(ONCE_ADS_REPORT), "2026-11-10T07:10:00Z");
    await expect(page.getByTestId("inspect-reason")).toHaveText(ONCE_REASON + ADS_NOTE);
    // the state as it was without the lists: needs a check, in the card, on each kind and in the checks
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
    await expect(verdict(page).getByRole("heading", { level: 2 })).toHaveText("需要檢查");
    await expect(verdict(page).locator(".inspect-verdict__state .icon")).toHaveCount(1);
    for (const kind of await page.getByTestId("inspect-kind").all()) await expect(kind.getByTestId("inspect-severity")).toContainText("需要檢查");
    const checks = page.getByTestId("inspect-check");
    await expect(checks.nth(1)).toHaveAttribute("data-state", "check");
    await expect(checks.nth(2)).toHaveAttribute("data-state", "check");
    await expect(page.getByTestId("inspect-tiles").locator(".tile--check")).toHaveCount(1);
    await expect(page.getByTestId("inspect-hit-lists")).toHaveCount(8);
  });

  test("a single site on the ad list too says so in the singular", async ({ page }) => {
    const report = { ...ONCE_ADS_REPORT, findings: ONCE_ADS_REPORT.findings.slice(0, 1), checks: ONCE_REPORT.checks.map((c) => ({ ...c, count: c.id === "malware" ? 2 : 0 })) };
    await open(page, running(report), "2026-11-10T07:10:00Z");
    await expect(page.getByTestId("inspect-reason")).toHaveText(ONCE_REASON + "命中的網站也列在廣告與追蹤名單上。");
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
  });

  test("on the ad list but seen day after day, or left out of the report: no sentence, and the steps stay", async ({ page }) => {
    await open(page, endedWith(WEEK_ADS_REPORT));
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
    await expect(page.getByTestId("inspect-reason")).toContainText("名單上的網站在 6 天出現，共 11 個時段");
    await expect(page.getByTestId("inspect-reason")).not.toContainText("廣告與追蹤名單");
    await expect(verdict(page).getByRole("heading", { name: "接下來可以做" })).toBeVisible();
    await expect(lists(page, "beacon.example")).toHaveText("也列在廣告與追蹤名單上");
    // sites the report does not list may not be on the ad list
    await page.unrouteAll();
    await open(page, running({ ...ONCE_ADS_REPORT, more: { cti: 2 } }), "2026-11-10T07:10:00Z");
    await expect(page.getByTestId("inspect-reason")).toHaveText(ONCE_REASON);
  });

  test("stalkerware an ad list also has is still a known threat, with the same reason and steps", async ({ page }) => {
    await open(page, endedWith(THREAT_ADS_REPORT));
    await expect(verdict(page)).toHaveAttribute("data-state", "threat");
    await expect(verdict(page).getByRole("heading", { level: 2 })).toHaveText("已知威脅");
    await expect(page.getByTestId("inspect-reason")).toHaveText("跟蹤軟體名單上的網站出現在 3 天、4 個時段，最後一次在 11/06 11:13。一般瀏覽網頁很少連到這類網站，請照下面的步驟檢查。");
    await expect(verdict(page).getByRole("heading", { name: "接下來可以做" })).toBeVisible();
    await expect(page.getByTestId("inspect-check").first()).toHaveAttribute("data-state", "threat");
    await expect(lists(page, "collect.example")).toHaveText("也列在廣告與追蹤名單上");
  });

  // Whether Vessel blocked each site (2026-11-14): a line under the site, and what blocked means once, where a visit went through
  const blockedLine = (page: Page, name: string) => page.getByTestId("inspect-hit").filter({ hasText: name }).getByTestId("inspect-hit-blocked");

  test("each site says how many of its visits Vessel blocked, and what that means once", async ({ page }) => {
    await open(page, endedWith(BLOCKED_REPORT));
    await expect(blockedLine(page, "beacon.example")).toHaveText("Vessel 擋下其中 12 次，18 次沒有擋下");
    await expect(blockedLine(page, "rare.example")).toHaveText("被 Vessel 擋下");
    await expect(blockedLine(page, "ads-redirect.example")).toHaveText("Vessel 沒有擋下");
    await expect(page.getByTestId("inspect-blocked-why")).toHaveCount(1);
    await expect(page.getByTestId("inspect-blocked-why")).toContainText("沒有開啟網域過濾");
    // the state is the lists' alone: a blocked site still needs a check
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
  });

  test("every visit blocked: said under each site, with nothing to explain", async ({ page }) => {
    await open(page, endedWith(ALL_BLOCKED_REPORT));
    await expect(blockedLine(page, "beacon.example")).toHaveText("每次都被 Vessel 擋下");
    await expect(blockedLine(page, "ads-redirect.example")).toHaveText("被 Vessel 擋下");
    await expect(page.getByTestId("inspect-blocked-why")).toHaveCount(0);
  });

  test("a report from before the visits Vessel blocked were counted says nothing about them", async ({ page }) => {
    await open(page, endedWith(WEEK_REPORT));
    await expect(page.getByTestId("inspect-hit")).toHaveCount(3);
    await expect(page.getByTestId("inspect-hit-blocked")).toHaveCount(0);
    await expect(page.getByTestId("inspect-blocked-why")).toHaveCount(0);
  });

  // Connections without encryption (2026-11-14): beside the checks, about privacy, and the state stays the lists'
  test("connections without encryption are counted beside the checks, with what that means, and the state is unchanged", async ({ page }) => {
    await open(page, endedWith(PLAIN_REPORT));
    await expect(page.getByTestId("inspect-plain")).toHaveAttribute("data-state", "check");
    await expect(page.getByTestId("inspect-plain")).toContainText("有 7 次網頁連線沒有加密");
    // folded: the line alone, and what it means once opened
    await expect(page.getByTestId("inspect-plain-why")).toBeHidden();
    await page.getByTestId("inspect-plain").locator("summary").click();
    await expect(page.getByTestId("inspect-plain-why")).toBeVisible();
    await expect(page.getByTestId("inspect-plain-why")).toContainText("請避免在這些地方輸入密碼或私密資料");
    await expect(page.getByTestId("inspect-check")).toHaveCount(4);
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
    await page.getByTestId("inspect-figures").locator(":scope > summary").click();
    await expect(page.getByTestId("inspect-plain-figure")).toHaveText("7");
  });

  test("no connection without encryption says so, and a clean report stays clean", async ({ page }) => {
    await open(page, endedWith(CLEAN_PLAIN_REPORT));
    await expect(page.getByTestId("inspect-plain")).toHaveAttribute("data-state", "ok");
    await expect(page.getByTestId("inspect-plain")).toHaveText("網頁連線都有加密");
    await expect(page.getByTestId("inspect-plain-why")).toHaveCount(0);
    await expect(verdict(page)).toHaveAttribute("data-state", "clean");
  });

  test("connections on an old TLS are counted under the ones without encryption, with what to do, and the state is unchanged", async ({ page }) => {
    await open(page, endedWith(OLD_TLS_REPORT));
    await expect(page.getByTestId("inspect-old-tls")).toHaveAttribute("data-state", "check");
    await expect(page.getByTestId("inspect-old-tls")).toContainText("有 3 次連線使用舊版的加密");
    await expect(page.getByTestId("inspect-old-tls").locator("summary")).toHaveText("有 3 次連線使用舊版的加密");
    await expect(page.getByTestId("inspect-old-tls-why")).toBeHidden();
    await page.getByTestId("inspect-old-tls").getByText("有 3 次連線使用舊版的加密").click();
    await expect(page.getByTestId("inspect-old-tls-why")).toContainText("可以先更新系統與 App");
    await expect(page.getByTestId("inspect-old-tls-why")).toContainText("TLS 1.0、1.1 與更舊的 SSL");
    await expect(page.getByTestId("inspect-plain-why")).toBeHidden();
    // in the order they are listed: without encryption first
    await expect(page.locator("[data-testid=inspect-plain] + [data-testid=inspect-old-tls]")).toHaveCount(1);
    await expect(page.getByTestId("inspect-check")).toHaveCount(4);
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
    await page.getByTestId("inspect-figures").locator(":scope > summary").click();
    await expect(page.getByTestId("inspect-old-tls-figure")).toHaveText("3");
  });

  test("no connection on an old TLS says so, and a clean report stays clean", async ({ page }) => {
    await open(page, endedWith(CLEAN_TLS_REPORT));
    await expect(page.getByTestId("inspect-old-tls")).toHaveText("加密的連線都使用 TLS 1.2 以上的版本");
    await expect(page.getByTestId("inspect-old-tls-why")).toHaveCount(0);
    await expect(verdict(page)).toHaveAttribute("data-state", "clean");
    // a report with only the connections without encryption says nothing about TLS
    await page.unrouteAll();
    await open(page, endedWith(PLAIN_REPORT));
    await expect(page.getByTestId("inspect-plain")).toHaveCount(1);
    await expect(page.getByTestId("inspect-old-tls")).toHaveCount(0);
  });

  test("the share of traffic to ad and tracking services is among the numbers, with what it leaves out", async ({ page }) => {
    await open(page, endedWith(ADS_TRAFFIC_REPORT));
    await page.getByTestId("inspect-figures").locator(":scope > summary").click();
    await expect(page.getByTestId("inspect-ads-traffic")).toHaveText("12%");
    // what it leaves out is behind the question mark beside its name
    const help = page.getByTestId("inspect-figure-help").filter({ hasText: "廣告與追蹤服務的流量比例" });
    await expect(help.locator("p")).toBeHidden();
    await help.locator("summary").click();
    await expect(help.locator("p")).toContainText("比例接近 0 是正常的");
    // a number, not a check: the state is the lists' alone
    await expect(page.getByTestId("inspect-check")).toHaveCount(4);
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
    // a report from before it was counted says nothing about it
    await page.unrouteAll();
    await open(page, endedWith(OLD_TLS_REPORT));
    await page.getByTestId("inspect-figures").locator(":scope > summary").click();
    await expect(page.getByTestId("inspect-ads-traffic")).toHaveCount(0);
    await expect(page.getByTestId("inspect-figure-help").filter({ hasText: "廣告與追蹤服務的流量比例" })).toHaveCount(0);
  });

  test("where the traffic went: the kinds, the small ones and the rest last, and the companies sent the most", async ({ page }) => {
    await open(page, endedWith(SPLIT_REPORT));
    const split = page.getByTestId("inspect-split");
    await expect(split.getByRole("heading", { level: 2 })).toHaveText("流量的分布");
    await expect(split.getByTestId("inspect-split-kinds").locator("li")).toHaveText(["社群50%", "影音20%", "手機與電腦系統9%", "其他21%"]);
    await expect(split.getByTestId("inspect-split-companies").locator("dt")).toHaveText(["Sift", "Google", "其他公司"]);
    await expect(split.getByTestId("inspect-split-companies").locator("dd")).toHaveText(["1.8 MB", "350 KB", "59 KB"]);
    await expect(split).toContainText("不代表裝置有問題");
    // for information: the state is the lists' alone, and the older share of the ad list is not beside it
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
    await page.getByTestId("inspect-figures").locator(":scope > summary").click();
    await expect(page.getByTestId("inspect-ads-traffic")).toHaveCount(0);
  });

  test("the services and sites reached, the first ten open and the rest folded, what a device sent as a name as text", async ({ page }) => {
    await open(page, endedWith(SPLIT_REPORT));
    const card = page.getByTestId("inspect-reached");
    const services = card.getByTestId("inspect-services").locator("li");
    await expect(services).toHaveCount(10);
    await expect(services.first()).toContainText("Instagram");
    await expect(services.first()).toContainText("社群");
    await expect(services.first()).toContainText("cdninstagram.com");
    await expect(services.first()).toContainText("1,234 次連線，出現在 41 個小時");
    await expect(services.first()).toContainText("900 MB");
    await expect(services.nth(1)).toContainText("玉山銀行");
    await card.getByTestId("inspect-services-more").locator("summary").click();
    await expect(card.getByTestId("inspect-services-more").locator("li")).toHaveCount(2);
    const sites = card.getByTestId("inspect-sites");
    await expect(sites.locator("summary")).toHaveText("9 個還沒查出屬於哪個服務的網站");
    await sites.locator("summary").click();
    await expect(sites.locator("li").last().locator("code")).toHaveText("<b>odd</b>.example");
    await expect(sites.getByTestId("inspect-sites-rest")).toContainText("另外 7 個網站沒有列出");
    await expect(card.getByTestId("inspect-unnamed")).toContainText("有 677 次連線看不到名稱");
    await expect(card).toContainText("對方也看得到");
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  });

  test("nothing reached says so, and a report from before the sites were kept has none of it", async ({ page }) => {
    await open(page, endedWith({ ...SPLIT_REPORT, traffic: { kinds: {}, companies: [], others: 0, services: [], sites: [] } }));
    await expect(page.getByTestId("inspect-split-none")).toContainText("沒有上傳資料到已知的");
    await expect(page.getByTestId("inspect-reached")).toContainText("檢測期間沒有看到連往的服務或網站");
    await page.unrouteAll();
    await open(page, endedWith(TIMERS_QUIET_REPORT));
    await expect(page.getByTestId("inspect-checks")).toBeVisible();
    await expect(page.getByTestId("inspect-split")).toHaveCount(0);
    await expect(page.getByTestId("inspect-reached")).toHaveCount(0);
  });

  test("each of the numbers has what it means behind a question mark, closed until asked", async ({ page }) => {
    await open(page, endedWith(ADS_TRAFFIC_REPORT));
    await page.getByTestId("inspect-figures").locator(":scope > summary").click();
    const helps = page.getByTestId("inspect-figure-help");
    // the four checks, the three about lookups, the traffic to ads, the two counts and the night: every row
    await expect(helps).toHaveCount(11);
    await expect(page.locator(".figure-help[open]")).toHaveCount(0);
    for (const help of await helps.all()) await expect(help.locator("p")).toBeHidden();
    // the name stays short, and the hours it counts are in its help
    const night = helps.filter({ hasText: "半夜的流量比例" });
    await expect(night.locator("summary")).toHaveText("半夜的流量比例");
    await night.locator("summary").click();
    await expect(night.locator("p")).toContainText("凌晨 1 點到 6 點");
    await expect(page.locator(".figure-help[open]")).toHaveCount(1);
    // stalkerware goes by its short name here, what it is opening its help
    const stalkerware = helps.filter({ hasText: "跟蹤軟體" });
    await expect(stalkerware.locator("summary")).toHaveText("跟蹤軟體");
    await stalkerware.locator("summary").click();
    await expect(stalkerware.locator("p")).toHaveText(/^跟蹤軟體是偷偷監看裝置的 App。收錄已知跟蹤軟體/);
    // a list's row says what the list is, as the finding does
    await helps.filter({ hasText: "惡意網站名單" }).locator("summary").click();
    await expect(helps.filter({ hasText: "惡意網站名單" }).locator("p")).toContainText("收錄散布惡意程式");
  });

  // How the connections went (2026-11-14): said only when found, folded, and one line when none of them was
  test("how the connections went is listed only where something was found, each folded onto what it means", async ({ page }) => {
    await open(page, endedWith(CONNS_REPORT));
    await expect(page.getByTestId("inspect-odd-ports").locator("summary")).toHaveText("有 14 次連線使用不常見的連接埠");
    await expect(page.getByTestId("inspect-local").locator("summary")).toHaveText("有 6 次連線嘗試連往區域網路");
    await expect(page.getByTestId("inspect-failed").locator("summary")).toHaveText("有 33% 的連線沒有建立成功");
    await expect(page.getByTestId("inspect-odd-ports-why")).toBeHidden();
    await page.getByTestId("inspect-local").locator("summary").click();
    await expect(page.getByTestId("inspect-local-why")).toContainText("投影、印表機與智慧家電");
    await expect(page.getByTestId("inspect-others")).toHaveCount(0);
    // the state is the lists' alone
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
    await page.getByTestId("inspect-figures").locator(":scope > summary").click();
    await expect(page.getByTestId("inspect-odd-ports-figure")).toHaveText("14");
    await expect(page.getByTestId("inspect-failed-figure")).toHaveText("33%");
  });

  test("none of them found: one line says so, and the numbers still have them", async ({ page }) => {
    await open(page, endedWith(CONNS_QUIET_REPORT));
    for (const id of ["inspect-odd-ports", "inspect-local", "inspect-failed"]) await expect(page.getByTestId(id)).toHaveCount(0);
    // 10% not made is below the share it takes to be listed
    await expect(page.getByTestId("inspect-others")).toHaveText("其他觀察沒有發現需要留意的地方");
    // the two about encryption say how they came out as before
    await expect(page.getByTestId("inspect-plain")).toHaveCount(1);
    await page.getByTestId("inspect-figures").locator(":scope > summary").click();
    await expect(page.getByTestId("inspect-failed-figure")).toHaveText("10%");
    await expect(page.getByTestId("inspect-local-figure")).toHaveText("0");
    // a report from before they were counted has neither the line nor the numbers
    await page.unrouteAll();
    await open(page, endedWith(ADS_TRAFFIC_REPORT));
    await expect(page.getByTestId("inspect-others")).toHaveCount(0);
    await page.getByTestId("inspect-figures").locator(":scope > summary").click();
    await expect(page.getByTestId("inspect-failed-figure")).toHaveCount(0);
  });

  test("made-up names and lookups that may carry data are listed from their thresholds on, alone among the others", async ({ page }) => {
    await open(page, endedWith(DNS_REPORT));
    await expect(page.getByTestId("inspect-random-nx").locator("summary")).toHaveText("有 42 次查詢像是程式隨機產生的網址");
    await expect(page.getByTestId("inspect-carry").locator("summary")).toHaveText("有 120 次查詢可能夾帶了資料");
    await page.getByTestId("inspect-random-nx").locator("summary").click();
    await expect(page.getByTestId("inspect-random-nx-why")).toContainText("報告不記錄是哪些網址");
    await expect(page.getByTestId("inspect-others")).toHaveCount(0);
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
    // below the thresholds: neither is listed, and the one line says nothing else was found
    await page.unrouteAll();
    await open(page, endedWith(DNS_QUIET_REPORT));
    await expect(page.getByTestId("inspect-random-nx")).toHaveCount(0);
    await expect(page.getByTestId("inspect-carry")).toHaveCount(0);
    await expect(page.getByTestId("inspect-others")).toHaveCount(1);
    await page.getByTestId("inspect-figures").locator(":scope > summary").click();
    await expect(page.getByTestId("inspect-random-nx-figure")).toHaveText("9");
    await expect(page.getByTestId("inspect-carry-figure")).toHaveText("19");
  });

  test("visits to dynamic DNS and abused hosting are listed from the first, with their ordinary uses first", async ({ page }) => {
    await open(page, endedWith(CAUTION_REPORT));
    await expect(page.getByTestId("inspect-dyndns").locator("summary")).toHaveText("有 5 次連往動態 DNS 的網址");
    await expect(page.getByTestId("inspect-hoster").locator("summary")).toHaveText("有 2 次連往常被濫用的網站代管服務");
    await page.getByTestId("inspect-dyndns").locator("summary").click();
    await expect(page.getByTestId("inspect-dyndns-why")).toContainText("家裡的 NAS、路由器與監視器");
    await expect(page.getByTestId("inspect-others")).toHaveCount(0);
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
    await page.unrouteAll();
    await open(page, endedWith(CAUTION_QUIET_REPORT));
    await expect(page.getByTestId("inspect-dyndns")).toHaveCount(0);
    await expect(page.getByTestId("inspect-others")).toHaveCount(1);
    await page.getByTestId("inspect-figures").locator(":scope > summary").click();
    await expect(page.getByTestId("inspect-hoster-figure")).toHaveText("0");
  });

  test("destinations at a steady interval say how many and how often, with the ordinary apps first", async ({ page }) => {
    await open(page, endedWith(TIMERS_REPORT));
    await expect(page.getByTestId("inspect-timers").locator("summary")).toHaveText("有 3 個目的地定時連線（約每 15 分鐘）");
    await page.getByTestId("inspect-timers").locator("summary").click();
    await expect(page.getByTestId("inspect-timers-why")).toContainText("郵件、天氣、聊天這類 App");
    await expect(page.getByTestId("inspect-others")).toHaveCount(0);
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
    await page.unrouteAll();
    await open(page, endedWith(TIMERS_QUIET_REPORT));
    await expect(page.getByTestId("inspect-timers")).toHaveCount(0);
    await expect(page.getByTestId("inspect-others")).toHaveCount(1);
    await page.getByTestId("inspect-figures").locator(":scope > summary").click();
    await expect(page.getByTestId("inspect-timers-figure")).toHaveText("0");
  });

  test("a report from before connections without encryption were counted says nothing about them", async ({ page }) => {
    await open(page, endedWith(WEEK_REPORT));
    await expect(page.getByTestId("inspect-plain")).toHaveCount(0);
    await page.getByTestId("inspect-figures").locator(":scope > summary").click();
    await expect(page.getByTestId("inspect-figures")).not.toContainText("沒有加密");
  });

  test("a report from before the lists were compared says nothing about them", async ({ page }) => {
    await open(page, running(ONCE_REPORT), "2026-11-10T07:10:00Z");
    await expect(page.getByTestId("inspect-hit")).toHaveCount(8);
    await expect(page.getByTestId("inspect-hit-lists")).toHaveCount(0);
    await expect(page.getByTestId("inspect-reason")).toHaveText(ONCE_REASON);
    await page.unrouteAll();
    await open(page, endedWith(FULL_REPORT));
    await expect(page.getByTestId("inspect-hit-lists")).toHaveCount(0);
  });

  test("sites seen in more hours of the one day, all on the ad list too: the sentence is added there as well", async ({ page }) => {
    await open(page, running(ONE_DAY_ADS_REPORT), "2026-11-10T07:10:00Z");
    await expect(page.getByTestId("inspect-reason")).toHaveText("名單上的網站只在 11/10 出現，共 4 個時段。之後幾天也出現的話，建議檢查最近安裝的 App。" + ADS_NOTE);
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
    await expect(verdict(page).getByRole("heading", { level: 2 })).toHaveText("需要檢查");
  });

  // The stalkerware a site belongs to, from Echap's stalkerware-indicators (CC BY 4.0): a name from outside, put on the
  // page as text, with where it comes from.
  const app = (page: Page, name: string) => page.getByTestId("inspect-hit").filter({ hasText: name }).getByTestId("inspect-hit-app");

  test("a stalkerware site says which app it belongs to, the reason names it, and the source is credited", async ({ page }) => {
    await open(page, endedWith(THREAT_APP_REPORT));
    await expect(app(page, "collect.example")).toHaveText("屬於跟蹤軟體 FakeSpy");
    await expect(page.getByTestId("inspect-reason")).toHaveText("跟蹤軟體 FakeSpy 使用的網站出現在 3 天、4 個時段，最後一次在 11/06 11:13。一般瀏覽網頁很少連到這類網站，請照下面的步驟檢查。");
    await expect(verdict(page)).toHaveAttribute("data-state", "threat");
    const source = page.getByTestId("inspect-app-source");
    await expect(source).toHaveText("跟蹤軟體的名稱取自 Echap 的 stalkerware-indicators，資料授權是 CC BY 4.0。");
    // under the stalkerware, the one kind it is about
    await expect(page.getByTestId("inspect-kind").filter({ hasText: "跟蹤軟體" }).getByTestId("inspect-app-source")).toHaveCount(1);
    const repo = source.getByRole("link", { name: "Echap 的 stalkerware-indicators" });
    await expect(repo).toHaveAttribute("href", "https://github.com/AssoEchap/stalkerware-indicators");
    await expect(repo).toHaveAttribute("target", "_blank");
    await expect(repo).toHaveAttribute("rel", "noopener");
    await expect(source.getByRole("link", { name: "CC BY 4.0" })).toHaveAttribute("href", "https://creativecommons.org/licenses/by/4.0/");
  });

  test("a server known by its address is a row like a site, with its app", async ({ page }) => {
    await open(page, endedWith(THREAT_ADDRESS_REPORT));
    await expect(verdict(page)).toHaveAttribute("data-state", "threat");
    await expect(page.getByTestId("inspect-reason")).toHaveText(/^跟蹤軟體 FakeSpy 使用的網站出現在 5 天、6 個時段/);
    const row = page.getByTestId("inspect-hit").filter({ hasText: "203.0.113.7" });
    await expect(row.getByTestId("inspect-hit-words")).toContainText("共 2 個時段");
    await expect(app(page, "203.0.113.7")).toHaveText("屬於跟蹤軟體 FakeSpy");
    await expect(page.getByTestId("inspect-why").first()).toContainText("網站與伺服器位址");
    // nothing wider than a phone's screen
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  });

  test("spyware: a known threat named after its investigation, with where to get help and where the indicators come from", async ({ page }) => {
    await open(page, endedWith(SPYWARE_REPORT));
    await expect(verdict(page)).toHaveAttribute("data-state", "threat");
    // the sentence is the spyware's own, over its two sites: what it cannot tell, and to get help
    await expect(page.getByTestId("inspect-reason")).toHaveText(
      /^「FakeGroup <i>Spy<\/i>」調查公開的網站出現在 2 天、3 個時段，最後一次在 11\/05 12:13。這些指標是調查當時的紀錄，網域後來可能換人使用，這份報告無法確認裝置是否被監控，請照下面的步驟尋求協助。$/);
    await expect(page.getByTestId("inspect-report").locator("i")).toHaveCount(0);
    const steps = page.getByTestId("inspect-next-help");
    await expect(steps.locator("li")).toHaveCount(3);
    await expect(steps).toContainText("先不要重設裝置");
    const help = steps.getByRole("link", { name: "Access Now 數位安全求助專線" });
    await expect(help).toHaveAttribute("href", "https://www.accessnow.org/help/");
    await expect(help).toHaveAttribute("rel", "noopener");
    await expect(page.getByText("檢查最近裝了哪些不認識的 App")).toHaveCount(0);
    // listed first, before the stalkerware, each site with its investigation
    const kinds = page.getByTestId("inspect-kind");
    await expect(kinds.nth(0).getByRole("heading")).toHaveText("間諜軟體（針對特定對象的監控工具）");
    await expect(kinds.nth(1).getByRole("heading")).toHaveText("跟蹤軟體（偷偷監看裝置的 App）");
    await expect(app(page, "cdn-update.example")).toHaveText("出自調查：FakeGroup <i>Spy</i>");
    await expect(app(page, "203.0.113.99")).toHaveText("出自調查：FakeGroup <i>Spy</i>");
    await expect(app(page, "collect.example")).toHaveText("屬於跟蹤軟體 FakeSpy");
    await expect(kinds.nth(0).getByTestId("inspect-why")).toContainText("沒有出現不代表沒有被監控");
    // each kind credits its own source
    const source = kinds.nth(0).getByTestId("inspect-spyware-source");
    await expect(source).toHaveText("間諜軟體的指標取自 Mobile Verification Toolkit 的 mvt-indicators，每項調查的來源列在該專案。");
    await expect(source.getByRole("link")).toHaveAttribute("href", "https://github.com/mvt-project/mvt-indicators");
    await expect(kinds.nth(0).getByTestId("inspect-app-source")).toHaveCount(0);
    await expect(kinds.nth(1).getByTestId("inspect-app-source")).toHaveCount(1);
    // what was checked: both are threats
    const checks = page.getByTestId("inspect-check");
    await expect(checks.nth(0)).toHaveText("連往間諜軟體調查公開的網站");
    await expect(checks.nth(0)).toHaveAttribute("data-state", "threat");
    await expect(checks.nth(1)).toHaveAttribute("data-state", "threat");
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  });

  test("spyware from two investigations is counted, and a site also on the ad list says so without lowering the verdict", async ({ page }) => {
    await open(page, endedWith(SPYWARE_TWO_REPORT));
    await expect(verdict(page)).toHaveAttribute("data-state", "threat");
    await expect(page.getByTestId("inspect-reason")).toHaveText(/^2 項間諜軟體調查公開的網站出現在 3 天、3 個時段/);
    await expect(page.getByTestId("inspect-hit").filter({ hasText: "old-ads.example" }).getByTestId("inspect-hit-lists")).toHaveText("也列在廣告與追蹤名單上");
  });

  test("a clean report made since spyware is compared says so among the checks", async ({ page }) => {
    await open(page, endedWith({ ...CLEAN_REPORT, checks: [{ id: "spyware", count: 0 }, ...CLEAN_REPORT.checks] }));
    await expect(page.getByTestId("inspect-check").nth(0)).toHaveText("沒有連往間諜軟體調查公開的網站");
    await expect(page.getByTestId("inspect-check").nth(0)).toHaveAttribute("data-state", "ok");
  });

  test("in English, spyware has its own words", async ({ page }) => {
    await page.clock.setFixedTime(new Date("2026-11-08T03:00:00Z"));
    await backend(page, endedWith(SPYWARE_REPORT));
    await withKey(page);
    await page.goto(`/en/devices/inspect/?d=${ID}`);
    await expect(page.getByTestId("inspect-reason")).toContainText("Sites published by the investigation “FakeGroup <i>Spy</i>” were seen on 2 days, in 3 hours");
    await expect(page.getByTestId("inspect-next-help").getByRole("link", { name: "Access Now Digital Security Helpline" })).toBeVisible();
    await expect(page.getByTestId("inspect-spyware-source")).toHaveText("Spyware indicators come from mvt-indicators by the Mobile Verification Toolkit, which lists the source of each investigation.");
  });

  test("an app's name is shown as it is, markup and all, and two apps are counted", async ({ page }) => {
    await open(page, endedWith(THREAT_APPS_REPORT));
    await expect(app(page, "upload.example")).toHaveText("屬於跟蹤軟體 <b>Spy</b> & Co");
    await expect(page.getByTestId("inspect-report").locator("b")).toHaveCount(0);
    await expect(page.getByTestId("inspect-reason")).toHaveText(/^2 個跟蹤軟體使用的網站出現在 4 天、5 個時段/);
    // one of the two without a name: the reason does not guess
    await page.unrouteAll();
    const report = { ...THREAT_APPS_REPORT, findings: THREAT_APPS_REPORT.findings.map((f, i) => (i === 1 ? { ...f, app: undefined } : f)) };
    await open(page, endedWith(report));
    await expect(page.getByTestId("inspect-reason")).toHaveText(/^跟蹤軟體名單上的網站出現在/);
    await expect(page.getByTestId("inspect-hit-app")).toHaveCount(1);
    await expect(page.getByTestId("inspect-app-source")).toHaveCount(1);
  });

  test("without an app's name, nothing about apps is said", async ({ page }) => {
    await open(page, endedWith(THREAT_REPORT));
    await expect(page.getByTestId("inspect-hit-app")).toHaveCount(0);
    await expect(page.getByTestId("inspect-app-source")).toHaveCount(0);
    await expect(page.getByTestId("inspect-reason")).toHaveText(/^跟蹤軟體名單上的網站出現在/);
  });

  test("the downloaded report has the app's name and where it comes from", async ({ page }) => {
    await open(page, endedWith(THREAT_APPS_REPORT));
    const { html } = await downloaded(page);
    expect(html).toContain("屬於跟蹤軟體 FakeSpy");
    expect(html).toContain("屬於跟蹤軟體 &lt;b&gt;Spy&lt;/b&gt; &amp; Co");
    expect(html).not.toContain("<b>Spy</b>");
    expect(html).toContain('href="https://github.com/AssoEchap/stalkerware-indicators"');
    expect(html).toContain('href="https://creativecommons.org/licenses/by/4.0/"');
  });

  test("in English, the lists are named and the sentence added", async ({ page }) => {
    await page.clock.setFixedTime(new Date("2026-11-10T07:10:00Z"));
    await backend(page, running(ONCE_LISTS_REPORT));
    await withKey(page);
    await page.goto(`/en/devices/inspect/?d=${ID}`);
    await expect(lists(page, "ads-redirect.example")).toHaveText("Also on the ad and tracking list");
    await expect(lists(page, "popunder.example")).toHaveText("On 3 lists: malicious site list, threat intelligence list, ad and tracking list");
    await page.unrouteAll();
    await backend(page, running(ONCE_ADS_REPORT));
    await page.goto(`/en/devices/inspect/?d=${ID}`);
    await expect(page.getByTestId("inspect-reason")).toContainText("browsing. Every one of these sites is also on the ad and tracking list.");
    await expect(verdict(page)).toHaveAttribute("data-state", "check");
    await page.unrouteAll();
    await backend(page, { ...BASE, status: "ended", started_at: WEEK_START, ends_at: plus(WEEK_START, 7), report_until: "2026-11-15", report: seal(THREAT_APP_REPORT) });
    await page.goto(`/en/devices/inspect/?d=${ID}`);
    await expect(page.getByTestId("inspect-hit-app")).toHaveText("Belongs to the stalkerware FakeSpy");
    await expect(page.getByTestId("inspect-reason")).toContainText("Sites used by the stalkerware FakeSpy were seen on 3 days");
    await expect(page.getByTestId("inspect-app-source")).toHaveText("Stalkerware names come from stalkerware-indicators by Echap, under CC BY 4.0.");
  });

  test("the downloaded report has the lists and the sentence", async ({ page }) => {
    await open(page, running(ONCE_ADS_REPORT), "2026-11-10T07:10:00Z");
    let { html } = await downloaded(page);
    expect(html).toContain(ADS_NOTE);
    expect(html).toContain("也列在廣告與追蹤名單上");
    expect(html).toContain('data-state="check"');
    await page.unrouteAll();
    await open(page, endedWith(ONCE_LISTS_REPORT));
    ({ html } = await downloaded(page));
    expect(html).toContain("同時列在 3 份名單上：惡意網站名單、資安威脅情報名單、廣告與追蹤名單");
    // the folded rows are open in the file, with their lists
    expect(html.match(/data-testid="inspect-hit-lists"/g)).toHaveLength(7);
  });
});

// A wide screen: the page takes the width in every state, the report in rows in the order of the page, and a phone
// keeps the one column.
test.describe("on a wide screen", () => {
  test.use({ timezoneId: "Asia/Taipei", viewport: { width: 1280, height: 800 } });
  const box = async (page: Page, testid: string) => (await page.getByTestId(testid).first().boundingBox())!;
  const order = (page: Page, ids: string[]) => page.evaluate((ids) => {
    const nodes = ids.map((id) => document.querySelector(`[data-testid="${id}"]`)!);
    return nodes.every((n, i) => i === 0 || !!(nodes[i - 1]!.compareDocumentPosition(n) & Node.DOCUMENT_POSITION_FOLLOWING));
  }, ids);
  const sideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

  test("the report reads in rows: what it comes to with the days beside it, the sites, then the hours beside the checks", async ({ page }) => {
    await page.clock.setFixedTime(new Date("2026-11-08T03:00:00Z"));
    await backend(page, { ...BASE, status: "ended", started_at: WEEK_START, ends_at: "2026-11-08T02:00:00Z", report_until: "2026-11-15", report: seal(THREAT_REPORT) });
    await withKey(page);
    await goto(page);
    await expect(page.getByTestId("inspect-report")).toBeVisible();
    const [verdict, cover, findings, hours, checks] = await Promise.all(
      ["inspect-verdict", "inspect-cover", "inspect-summary", "inspect-tiles", "inspect-checks"].map((id) => box(page, id)));
    const report = await box(page, "inspect-report");
    // wider than the narrow column, and the days beside what it comes to
    expect(report.width).toBeGreaterThan(900);
    expect(cover.x).toBeGreaterThan(verdict.x + verdict.width / 3);
    // two halves: the line between them, the days' left edge, is in the middle of the card
    expect(Math.abs(cover.x - (verdict.x + verdict.width / 2))).toBeLessThan(4);
    expect(cover.y).toBeLessThan(verdict.y + 80);
    expect(findings.y).toBeGreaterThan(verdict.y + verdict.height);
    // the hours and the checks side by side, below the sites
    expect(hours.y).toBeGreaterThan(findings.y + findings.height);
    expect(checks.x).toBeGreaterThan(hours.x + hours.width);
    expect(Math.abs(checks.y - hours.y)).toBeLessThan(120);
    // each list a section of its own, set apart by a rule and not an edge: its name, how serious and how many on one line
    const kind = page.getByTestId("inspect-kind").first();
    const [kindName, badge] = await Promise.all([kind.getByRole("heading", { level: 3 }).boundingBox(), kind.getByTestId("inspect-severity").boundingBox()]);
    expect(Math.abs(kindName!.y + kindName!.height / 2 - (badge!.y + badge!.height / 2))).toBeLessThan(4);
    expect(badge!.x).toBeGreaterThan(kindName!.x + kindName!.width);
    expect(await kind.evaluate((el) => [getComputedStyle(el).borderInlineStartWidth, getComputedStyle(el).borderTopWidth])).toEqual(["0px", "1px"]);
    // a site's name, its week and the words on one line
    const row = page.getByTestId("inspect-hit").first();
    const [name, cells, words] = await Promise.all([row.locator("code").boundingBox(), row.locator(".hits__grid").boundingBox(), row.getByTestId("inspect-hit-words").boundingBox()]);
    expect(Math.abs(name!.y - cells!.y)).toBeLessThan(20);
    expect(words!.x).toBeGreaterThan(cells!.x + cells!.width);
    // what to do sits in the first card; the page, the keyboard and a screen reader meet them in the order they are seen
    expect(await order(page, ["inspect-verdict", "inspect-summary", "inspect-tiles", "inspect-checks"])).toBe(true);
    const next = await page.getByRole("heading", { name: "接下來可以做" }).boundingBox();
    expect(next!.y).toBeLessThan(findings.y);
    expect(await sideways(page)).toBe(0);
  });

  const ended = { ...BASE, status: "ended", started_at: WEEK_START, ends_at: "2026-11-08T02:00:00Z", report_until: "2026-11-15", report: seal(WEEK_REPORT) };
  /** The labels under the bars at the top and over the squares of the sites: what each shows, and that none runs into the next. */
  const labels = (page: Page, selector: string) => page.locator(selector).evaluateAll((all) => all.map((e) => {
    const shown = [...e.children].find((c) => getComputedStyle(c).display !== "none")!;
    const r = shown.getBoundingClientRect();
    return { text: shown.textContent, left: r.left, right: r.right, cell: e.getBoundingClientRect().width };
  }));
  const apart = (tags: { left: number; right: number; cell: number }[]) =>
    tags.every((tag, i) => tag.right - tag.left <= tag.cell + 0.5 && (i === 0 || tags[i - 1]!.right <= tag.left));

  for (const width of [1280, 960]) {
    test(`at ${width}px the days are labelled with their full dates, eight across without running into each other`, async ({ page }) => {
      await page.setViewportSize({ width, height: 800 });
      await page.clock.setFixedTime(new Date("2026-11-08T03:00:00Z"));
      await backend(page, ended);
      await withKey(page);
      await goto(page);
      await expect(page.getByTestId("inspect-report")).toBeVisible();
      for (const selector of ['[data-testid="inspect-cover"] .cover__label', '[data-testid="inspect-hits"] >> nth=0 >> .hits__day']) {
        const tags = await labels(page, selector);
        expect(tags.map((x) => x.text), selector).toEqual(["11/01", "11/02", "11/03", "11/04", "11/05", "11/06", "11/07", "11/08"]);
        expect(apart(tags), selector).toBe(true);
      }
    });
  }

  test("deleting the report is a link at the start of the line, under the way back to the devices", async ({ page }) => {
    for (const width of [1280, 375]) {
      await page.setViewportSize({ width, height: 800 });
      await page.unrouteAll();
      await backend(page, ended);
      await withKey(page);
      await goto(page);
      const [del, back] = await Promise.all([page.getByRole("button", { name: "現在刪除報告" }).boundingBox(), page.getByRole("link", { name: "回到裝置清單" }).boundingBox()]);
      expect(Math.abs(del!.x - back!.x), `${width}`).toBeLessThan(1);
      expect(del!.width, `${width}`).toBeLessThan(200);
    }
  });

  test("the downloaded report has the wide layout too", async ({ page }) => {
    await page.clock.setFixedTime(new Date("2026-11-08T03:00:00Z"));
    await backend(page, { ...BASE, status: "ended", started_at: WEEK_START, ends_at: "2026-11-08T02:00:00Z", report_until: "2026-11-15", report: seal(WEEK_REPORT) });
    await withKey(page);
    await goto(page);
    const { html } = await downloaded(page);
    await page.unrouteAll();
    await page.goto("about:blank");
    await page.setContent(html);
    const [hours, checks] = await Promise.all([box(page, "inspect-tiles"), box(page, "inspect-checks")]);
    expect(checks.x).toBeGreaterThan(hours.x + hours.width);
    expect((await box(page, "inspect-report")).width).toBeGreaterThan(900);
    expect(await sideways(page)).toBe(0);
  });

  const running = { ...BASE, status: "active", report: SEALED, ends_at: new Date(Date.now() + 4.5 * 86_400_000).toISOString() };

  test("a running inspection's status is a label like the device's, beside it, and below it on a phone", async ({ page }) => {
    for (const width of [1280, 375]) {
      await page.setViewportSize({ width, height: 800 });
      await page.unrouteAll();
      await backend(page, running);
      await withKey(page);
      await goto(page);
      const status = page.getByTestId("inspect-status");
      await expect(status).toContainText("檢測中，第 3 天，共 7 天");
      const [device, card] = await Promise.all([box(page, "inspect-device"), box(page, "inspect-status")]);
      const facts = await Promise.all(["inspect-device", "inspect-status"].map(async (id) => (await page.getByTestId(id).locator(".inspect-device__facts").boundingBox())!));
      expect(await status.evaluate((e) => getComputedStyle(e, "::before").content), `${width}`).toContain("STATUS");
      if (width > 960) {
        expect(Math.abs(card.y - device.y)).toBeLessThan(1);
        expect(card.x).toBeGreaterThan(device.x + device.width);
        expect(Math.abs(card.height - device.height)).toBeLessThan(1);
        // the lines under the hairline at the same height, the link to end it early not making its row taller
        expect(Math.abs(facts[0]!.y - facts[1]!.y)).toBeLessThan(1);
        expect(facts[1]!.height).toBeLessThan(facts[0]!.height + 4);
      } else {
        expect(card.y).toBeGreaterThan(device.y + device.height + 8);
        expect(Math.abs(card.x - device.x)).toBeLessThan(1);
      }
      expect(await sideways(page), `${width}`).toBe(0);
    }
  });

  test("under the results so far, the key on the left and what they cannot tell on the right; one above the other on a phone", async ({ page }) => {
    for (const width of [1280, 375]) {
      await page.setViewportSize({ width, height: 800 });
      await page.unrouteAll();
      await backend(page, running);
      await withKey(page);
      await goto(page);
      await expect(page.getByTestId("inspect-report")).toBeVisible();
      const [report, key, notes] = await Promise.all([box(page, "inspect-report"), box(page, "inspect-key"), box(page, "inspect-notes")]);
      expect(key.y, `${width}`).toBeGreaterThan(report.y + report.height);
      if (width > 960) {
        expect(notes.x).toBeGreaterThan(key.x + key.width);
        expect(Math.abs(notes.y - key.y)).toBeLessThan(2);
        // two cards of a height, the words tinted beside the white card of the key
        expect(Math.abs(notes.height - key.height)).toBeLessThan(2);
        await expect(page.getByTestId("inspect-notes")).toHaveClass(/card--tint/);
      } else {
        expect(notes.y).toBeGreaterThan(key.y + key.height);
      }
      // the key first, as it is seen
      expect(await order(page, ["inspect-key", "inspect-notes"]), `${width}`).toBe(true);
      expect(await sideways(page), `${width}`).toBe(0);
    }
  });

  test("the consent page puts its two cards side by side, and keeps its text and button at the narrow width", async ({ page }) => {
    await backend(page, { ...BASE, status: "none" });
    await goto(page);
    const cards = page.getByTestId("inspect-consent").locator(".inspect-pair > .card");
    const [a, b] = await Promise.all([cards.nth(0).boundingBox(), cards.nth(1).boundingBox()]);
    expect(Math.abs(a!.y - b!.y)).toBeLessThan(2);
    expect(b!.x).toBeGreaterThan(a!.x + a!.width);
    expect((await page.getByRole("button", { name: "同意並開始" }).boundingBox())!.width).toBeLessThanOrEqual(520);
    // the heading stays where it is in every state
    expect((await page.locator("main h1").boundingBox())!.x).toBeLessThan(a!.x + 1);
    expect(await sideways(page)).toBe(0);
  });

  test("on a phone the consent page's cards stay one above the other, apart", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await backend(page, { ...BASE, status: "none" });
    await goto(page);
    const cards = page.getByTestId("inspect-consent").locator(".inspect-pair > .card");
    const [a, b] = await Promise.all([cards.nth(0).boundingBox(), cards.nth(1).boundingBox()]);
    expect(b!.y - (a!.y + a!.height)).toBeGreaterThanOrEqual(16);
    expect(Math.abs(a!.x - b!.x)).toBeLessThan(1);
  });

  test("a phone keeps the one column", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await page.clock.setFixedTime(new Date("2026-11-08T03:00:00Z"));
    await backend(page, { ...BASE, status: "ended", started_at: WEEK_START, ends_at: "2026-11-08T02:00:00Z", report_until: "2026-11-15", report: seal(WEEK_REPORT) });
    await withKey(page);
    await goto(page);
    await expect(page.getByTestId("inspect-report")).toBeVisible();
    const [verdict, cover, hours, checks] = await Promise.all(["inspect-verdict", "inspect-cover", "inspect-tiles", "inspect-checks"].map((id) => box(page, id)));
    expect(cover.y).toBeGreaterThan(verdict.y + 100);
    expect(checks.y).toBeGreaterThan(hours.y + hours.height);
    expect(Math.abs(checks.x - hours.x)).toBeLessThan(40);
    // the days under the bars and over the squares: their numbers alone, side by side
    for (const selector of ['[data-testid="inspect-cover"] .cover__label', '[data-testid="inspect-hits"] >> nth=0 >> .hits__day']) {
      const tags = await labels(page, selector);
      expect(tags.map((x) => x.text), selector).toEqual(["1", "2", "3", "4", "5", "6", "7", "8"]);
      expect(apart(tags), selector).toBe(true);
    }
    expect(await sideways(page)).toBe(0);
  });
});

// research inspections (toomore/anoni-net-ws#559)
const RESEARCH = { ...BASE, research_open: true, research_consent_version: "2026-12-19r", research_report_days: 30, research_account_days: 14 };

test("research is not offered while it is closed", async ({ page }) => {
  await backend(page, { ...BASE, status: "none", research_open: false });
  await goto(page);
  await expect(page.getByTestId("inspect-consent")).toBeVisible();
  await expect(page.getByTestId("inspect-kind")).toHaveCount(0);
});

test("research is a choice of its own, with what is kept and who reads it, and its own consent", async ({ page }) => {
  const sent = await backend(page, { ...RESEARCH, status: "none" }, { after: { ...RESEARCH, status: "confirming", research: true } });
  await goto(page);
  // the ordinary one is chosen to begin with, and says nothing of research
  await expect(page.getByTestId("inspect-kind-normal")).toBeChecked();
  await expect(page.getByTestId("inspect-research")).toHaveCount(0);
  await page.getByTestId("inspect-agree").check();
  await page.getByTestId("inspect-kind-research").check();
  // a new choice is a new consent
  await expect(page.getByTestId("inspect-agree")).not.toBeChecked();
  const terms = page.getByTestId("inspect-research");
  await expect(terms).toContainText("Claude");
  await expect(terms.getByTestId("inspect-research-sample")).toHaveAttribute("href", "/sample-report/research/");
  await expect(terms).toContainText("Anthropic");
  await expect(terms).toContainText("30 天");
  await expect(terms).toContainText("會被保存，我們會讀到");
  await expect(terms).toContainText("14 天以上");
  // what the ordinary consent says of deleting at once is not said for research
  await expect(page.getByTestId("inspect-consent")).not.toContainText("分析完立刻刪除。留下的只有");
  await page.getByTestId("inspect-agree").check();
  await page.getByRole("button", { name: "同意並開始" }).click();
  await expect(page.getByTestId("inspect-url")).toHaveAttribute("href", URL_);
  const body = sent[0].body as { consent_version: string; research?: boolean };
  expect(body.consent_version).toBe("2026-12-19r");
  expect(body.research).toBe(true);
  await expect(page.getByTestId("inspect-research-note")).toBeVisible();
});

test("the ordinary choice sends the ordinary consent", async ({ page }) => {
  const sent = await backend(page, { ...RESEARCH, status: "none" }, { after: { ...RESEARCH, status: "confirming" } });
  await goto(page);
  await page.getByTestId("inspect-agree").check();
  await page.getByRole("button", { name: "同意並開始" }).click();
  await expect(page.getByTestId("inspect-url")).toBeVisible();
  const body = sent[0].body as { consent_version: string; research?: boolean };
  expect(body.consent_version).toBe("2026-11-09");
  expect(body.research).toBeUndefined();
});

test("a research inspection that cannot start says why", async ({ page }) => {
  await backend(page, { ...RESEARCH, status: "none" }, { postError: "research_full", postStatus: 409 });
  await goto(page);
  await page.getByTestId("inspect-kind-research").check();
  await page.getByTestId("inspect-agree").check();
  await page.getByRole("button", { name: "同意並開始" }).click();
  await expect(page.locator("#inspect-error")).toHaveText("研究檢測的名額已滿，可以改用一般檢測。");
  // the choice and the consent are still there, to pick the ordinary one
  await expect(page.getByTestId("inspect-kind-research")).toBeChecked();
});

test("ending a research inspection early says what was kept is deleted", async ({ page }) => {
  const ends = new Date(Date.now() + 3 * 86400_000).toISOString();
  const started = new Date(Date.now() - 4 * 86400_000).toISOString();
  const sent = await backend(page, { ...RESEARCH, status: "active", research: true, started_at: started, ends_at: ends },
    { after: { ...RESEARCH, status: "ending", research: true, research_early: true } });
  await goto(page);
  await expect(page.getByTestId("inspect-research-note")).toContainText("立刻刪除");
  let asked = "";
  page.once("dialog", (d) => { asked = d.message(); void d.accept(); });
  await page.getByRole("button", { name: "提早結束" }).click();
  await expect.poll(() => sent.some((x) => x.method === "DELETE")).toBe(true);
  expect(asked).toContain("保存的封包與紀錄會立刻刪除");
  expect(asked).toContain("7 天");
});

test("an ended research inspection says where the research report will be, and deleting says what goes with it", async ({ page }) => {
  const until = new Date(Date.now() + 30 * 86400_000).toISOString().slice(0, 10);
  await withKey(page);
  const sent = await backend(page, { ...RESEARCH, status: "ended", research: true, research_early: false, report: SEALED, report_until: until,
    started_at: WEEK_START, ends_at: WEEK_START, stopped_at: WEEK_START }, { after: { ...RESEARCH, status: "none" } });
  await goto(page);
  await expect(page.getByTestId("inspect-research-note")).toContainText("研究報告完成後會放在這一頁");
  await page.getByTestId("inspect-new").click();
  await expect(page.getByTestId("inspect-replace")).toContainText("研究檢測保存的資料與研究報告會立刻刪除");
  await page.getByTestId("inspect-again-back").click();
  let asked = "";
  page.once("dialog", (d) => { asked = d.message(); void d.accept(); });
  await page.getByRole("button", { name: "現在刪除報告" }).click();
  await expect.poll(() => sent.some((x) => x.method === "DELETE")).toBe(true);
  expect(asked).toContain("研究檢測保存的資料與研究報告也會一起刪除");
});

test("asking for another inspection is a choice of its own, under the research consent", async ({ page }) => {
  const sent = await backend(page, { ...RESEARCH, status: "none", research_baseline_days: 90 },
    { after: { ...RESEARCH, status: "confirming", research: true, research_again: true, research_baseline_days: 90 } });
  await goto(page);
  // only a research inspection asks it
  await expect(page.getByTestId("inspect-research-again")).toHaveCount(0);
  await page.getByTestId("inspect-kind-research").check();
  const again = page.getByTestId("inspect-research-again");
  await expect(again).not.toBeChecked();
  // what is kept, and for how long, beside the box itself
  const label = page.locator("label").filter({ has: again });
  await expect(label).toContainText("90 天");
  await expect(label).toContainText("不含封包");
  await again.check();
  await page.getByTestId("inspect-agree").check();
  await page.getByRole("button", { name: "同意並開始" }).click();
  await expect(page.getByTestId("inspect-url")).toBeVisible();
  const body = sent[0].body as { research?: boolean; research_again?: boolean };
  expect(body.research).toBe(true);
  expect(body.research_again).toBe(true);
  await expect(page.getByTestId("inspect-research-note")).toContainText("另存比較用的摘要，保存 90 天");
});

test("reading by the maintainers alone is a choice of its own, under the research consent", async ({ page }) => {
  const sent = await backend(page, { ...RESEARCH, status: "none" },
    { after: { ...RESEARCH, status: "confirming", research: true, research_no_claude: true } });
  await goto(page);
  // only a research inspection asks it
  await expect(page.getByTestId("inspect-research-no-claude")).toHaveCount(0);
  await page.getByTestId("inspect-kind-research").check();
  const alone = page.getByTestId("inspect-research-no-claude");
  await expect(alone).not.toBeChecked();
  // what it means, beside the box itself
  await expect(page.locator("label").filter({ has: alone })).toContainText("不會送到 Anthropic 的 API");
  await expect(page.getByTestId("inspect-research")).toContainText("勾選「不要經 Claude 判讀」的話");
  await alone.check();
  await page.getByTestId("inspect-agree").check();
  await page.getByRole("button", { name: "同意並開始" }).click();
  await expect(page.getByTestId("inspect-url")).toBeVisible();
  const body = sent[0].body as { research?: boolean; research_no_claude?: boolean; research_again?: boolean };
  expect(body.research).toBe(true);
  expect(body.research_no_claude).toBe(true);
  expect(body.research_again).toBeUndefined();
  await expect(page.getByTestId("inspect-research-note")).toContainText("你選了不要經 Claude 判讀");
});

test("not asking for another inspection sends nothing of it", async ({ page }) => {
  const sent = await backend(page, { ...RESEARCH, status: "none" }, { after: { ...RESEARCH, status: "confirming", research: true } });
  await goto(page);
  await page.getByTestId("inspect-kind-research").check();
  await page.getByTestId("inspect-agree").check();
  await page.getByRole("button", { name: "同意並開始" }).click();
  await expect(page.getByTestId("inspect-url")).toBeVisible();
  expect((sent[0].body as { research_again?: boolean }).research_again).toBeUndefined();
  expect((sent[0].body as { research_no_claude?: boolean }).research_no_claude).toBeUndefined();
  await expect(page.getByTestId("inspect-research-note")).not.toContainText("比較用的摘要");
  await expect(page.getByTestId("inspect-research-note")).not.toContainText("Claude");
});

test("a summary kept from the last research inspection says until when, and is deleted on its own", async ({ page }) => {
  const kept = new Date(Date.now() + 60 * 86400_000).toISOString().slice(0, 10);
  const sent = await backend(page, { ...RESEARCH, status: "none", research_earlier_until: kept });
  await goto(page);
  const note = page.getByTestId("inspect-earlier");
  await expect(note).toContainText("比較摘要保存到");
  let asked = "";
  page.once("dialog", (d) => { asked = d.message(); void d.accept(); });
  await note.getByTestId("inspect-earlier-delete").click();
  await expect.poll(() => sent.some((x) => x.method === "FORGET")).toBe(true);
  expect(asked).toContain("無法復原");
  await expect(page.getByTestId("inspect-earlier")).toHaveCount(0);
  // the inspection itself is untouched
  expect(sent.some((x) => x.method === "DELETE")).toBe(false);
});

test("a summary not deleted when asked stays", async ({ page }) => {
  const kept = new Date(Date.now() + 60 * 86400_000).toISOString().slice(0, 10);
  const sent = await backend(page, { ...RESEARCH, status: "none", research_earlier_until: kept });
  await goto(page);
  page.once("dialog", (d) => void d.dismiss());
  await page.getByTestId("inspect-earlier-delete").click();
  await expect(page.getByTestId("inspect-earlier")).toBeVisible();
  expect(sent).toHaveLength(0);
});

test("deleting a research report says the kept summary goes with it", async ({ page }) => {
  const until = new Date(Date.now() + 30 * 86400_000).toISOString().slice(0, 10);
  const kept = new Date(Date.now() + 90 * 86400_000).toISOString().slice(0, 10);
  await withKey(page);
  const sent = await backend(page, { ...RESEARCH, status: "ended", research: true, research_early: false, research_again: true,
    report: SEALED, report_until: until, research_earlier_until: kept, started_at: WEEK_START, ends_at: WEEK_START, stopped_at: WEEK_START },
    { after: { ...RESEARCH, status: "none" } });
  await goto(page);
  await expect(page.getByTestId("inspect-earlier")).toBeVisible();
  let asked = "";
  page.once("dialog", (d) => { asked = d.message(); void d.accept(); });
  await page.getByRole("button", { name: "現在刪除報告" }).click();
  await expect.poll(() => sent.some((x) => x.method === "DELETE")).toBe(true);
  expect(asked).toContain("比較摘要也會一起刪除");
});

const SMALL_RESEARCH = {
  device: "小美的手機", period: "2027/01/04 到 01/11", read_on: "2027/01/14", verdict: { kind: "check", label: "有需要確認的地方" },
  blocks: [
    { h: "結論", id: "conclusion" },
    { p: "有一項需要確認，`collect.example` 是**位置資料**公司的網域。" },
    { h: "流量最多的地方", id: "top" },
    { table: { head: ["對象", "下載"], rows: [["`video.example`", "5.1 GB"], ["</td><img src=x onerror=alert(1)><script>alert(2)</script>", "1 KB"]] } },
    { item: { title: "定時連線的 App", happened: "每 30 分鐘一次", means: "在背景回報位置", before: "移除之後對方可能會發現", todo: ["找出 App", "關閉定位"], tech: "`2027-01-04 21:14` 起 301 次" } },
  ],
};

test("a research report the maintainers put here opens with the report's key, above the report", async ({ page }) => {
  const until = new Date(Date.now() + 30 * 86400_000).toISOString().slice(0, 10);
  await withKey(page);
  await backend(page, { ...RESEARCH, status: "ended", research: true, research_early: false, report: SEALED, report_until: until,
    started_at: WEEK_START, ends_at: WEEK_START, stopped_at: WEEK_START, research_report: seal(SMALL_RESEARCH, "vessel-research-report") });
  await goto(page);
  await expect(page.getByTestId("inspect-research-note")).toContainText("研究報告已經放在這一頁");
  const delivered = page.getByTestId("research-delivered");
  await expect(delivered.getByRole("heading", { level: 2, name: "研究報告" })).toBeVisible();
  await expect(delivered.getByTestId("research-verdict")).toHaveAttribute("data-state", "check");
  await expect(delivered.locator(".spec")).toContainText("小美的手機");
  // what the report says is text: `code` and **bold** only
  await expect(delivered.locator(".research-section").first().locator("code")).toHaveText("collect.example");
  await expect(delivered.locator(".research-section").first().locator("strong")).toHaveText("位置資料");
  // what to know before acting goes before what can be done
  await expect(delivered.getByTestId("research-item").locator("dt")).toHaveText(["發生了什麼", "這代表什麼", "處理之前", "你可以做什麼", "技術細節"]);
  await expect(delivered.getByTestId("research-before")).toHaveText("移除之後對方可能會發現");
  // not a sample: no marks, and its sections have ids of their own beside the page's
  await expect(delivered.getByTestId("sample-mark")).toHaveCount(0);
  await expect(delivered.locator("#research-conclusion")).toHaveText("結論");
  await delivered.getByRole("link", { name: "流量最多的地方" }).click();
  await expect(page).toHaveURL(/#research-top$/);
  // above the inspection's own report, which still opens as it did
  const order = await page.evaluate(() => {
    const r = document.querySelector('[data-testid="research-delivered"]')!;
    const d = document.querySelector('[data-testid="inspect-download"]')!;
    return r.compareDocumentPosition(d) & Node.DOCUMENT_POSITION_FOLLOWING;
  });
  expect(order).toBeTruthy();
  // downloaded, it is the report alone, with the device's name and the page's styles, and nothing from the site
  const [download] = await Promise.all([page.waitForEvent("download"), delivered.getByTestId("research-download").click()]);
  expect(download.suggestedFilename()).toMatch(/^vessel-research-\d{4}-\d{2}-\d{2}\.html$/);
  const chunks: Buffer[] = [];
  for await (const c of await download.createReadStream()) chunks.push(c as Buffer);
  const html = Buffer.concat(chunks).toString();
  expect(html).toContain("<title>研究報告</title>");
  expect(html).toContain("小美的手機");
  expect(html).toContain("定時連線的 App");
  // what the report says stays text in the file too
  expect(html).not.toContain("<script");
  expect(html).not.toContain("<img");
  expect(html).toContain("&lt;img src=x onerror=alert(1)&gt;");
  expect(html).not.toContain("research-download");
});

test("a research report sealed by research.py opens with a post-quantum key", async ({ page }) => {
  const until = new Date(Date.now() + 30 * 86400_000).toISOString().slice(0, 10);
  await withKey(page, PQ_KEY);
  await backend(page, { ...RESEARCH, status: "ended", research: true, research_early: false, report: await sealAge(WEEK_REPORT),
    report_until: until, started_at: WEEK_START, ends_at: WEEK_START, stopped_at: WEEK_START, research_report: RESEARCH_CLI_REPORT });
  await goto(page);
  const delivered = page.getByTestId("research-delivered");
  await expect(delivered.locator(".spec")).toContainText("測試的手機");
  await expect(delivered.getByTestId("research-verdict")).toHaveAttribute("data-state", "clean");
  await expect(delivered.getByTestId("research-item")).toHaveCount(1);
  await expect(delivered.getByTestId("research-item").locator("li")).toHaveText(["第一件", "第二件"]);
  // from the inbox's note, the page goes to it once it is open
  await page.goto(`/devices/inspect/?d=${ID}#research-report`);
  await expect(page.getByTestId("research-delivered")).toBeInViewport();
});

test("a research report that does not open, or is not one, says so and draws nothing of it", async ({ page }) => {
  const until = new Date(Date.now() + 30 * 86400_000).toISOString().slice(0, 10);
  await withKey(page, PQ_KEY);
  const ended = { ...RESEARCH, status: "ended", research: true, research_early: false, report: await sealAge(WEEK_REPORT),
    report_until: until, started_at: WEEK_START, ends_at: WEEK_START, stopped_at: WEEK_START };
  // an inspection's report does not pass for a research report
  await backend(page, { ...ended, research_report: await sealAge(WEEK_REPORT, "report") });
  await goto(page);
  await expect(page.getByTestId("research-broken")).toContainText("研究報告無法打開");
  await expect(page.getByTestId("research-report")).toHaveCount(0);
  // nor does a research one without its shape
  await page.unrouteAll();
  await backend(page, { ...ended, research_report: await sealAge({ device: "x", blocks: [{ script: "<b>" }] }, "research") });
  await page.reload();
  await expect(page.getByTestId("research-broken")).toBeVisible();
  await expect(page.getByTestId("research-report")).toHaveCount(0);
  // the inspection's own report is still there
  await expect(page.getByTestId("inspect-download")).toBeVisible();
});

test("without the key in this browser, the research report waits for it as the report does", async ({ page }) => {
  const until = new Date(Date.now() + 30 * 86400_000).toISOString().slice(0, 10);
  await backend(page, { ...RESEARCH, status: "ended", research: true, research_early: false, report: SEALED, report_until: until,
    started_at: WEEK_START, ends_at: WEEK_START, stopped_at: WEEK_START, research_report: seal(SMALL_RESEARCH, "vessel-research-report") });
  await goto(page);
  await expect(page.getByTestId("inspect-locked")).toBeVisible();
  await expect(page.getByTestId("research-delivered")).toHaveCount(0);
  await page.getByTestId("inspect-key-input").fill(KEY);
  await page.getByRole("button", { name: "打開報告" }).click();
  await expect(page.getByTestId("research-delivered").locator(".spec")).toContainText("小美的手機");
});

test("a research inspection ended early says the data is gone, and deleting it says nothing of research", async ({ page }) => {
  const until = new Date(Date.now() + 7 * 86400_000).toISOString().slice(0, 10);
  await withKey(page);
  await backend(page, { ...RESEARCH, status: "ended", research: true, research_early: true, report: SEALED, report_until: until,
    started_at: WEEK_START, ends_at: WEEK_START, stopped_at: WEEK_START });
  await goto(page);
  await expect(page.getByTestId("inspect-research-note")).toContainText("已經刪除");
  let asked = "";
  page.once("dialog", (d) => { asked = d.message(); void d.dismiss(); });
  await page.getByRole("button", { name: "現在刪除報告" }).click();
  await expect.poll(() => asked).not.toBe("");
  expect(asked).not.toContain("研究");
});

test("the two kinds are compared under the choice, folded until asked for", async ({ page }) => {
  await backend(page, { ...RESEARCH, status: "none" });
  await goto(page);
  const compare = page.getByTestId("inspect-compare");
  await expect(compare.locator("table")).toBeHidden();
  await compare.locator("summary").click();
  const table = compare.getByRole("table");
  await expect(table.getByRole("columnheader")).toHaveText(["項目", "一般檢測", "研究檢測（試行募集中）"]);
  await expect(table.getByRole("row")).toHaveCount(7);
  await expect(table).toContainText("分析完立刻刪除");
  await expect(table).toContainText("保存 30 天");
  await expect(table).toContainText("14 天以上");
});

test("either consent links to how inspection works, in a new tab so that what is ticked stays", async ({ page }) => {
  await backend(page, { ...RESEARCH, status: "none" });
  await goto(page);
  const link = page.getByTestId("inspect-consent").getByRole("link", { name: "檢測的做法與資料去向" });
  for (const kind of ["normal", "research"]) {
    await page.getByTestId(`inspect-kind-${kind}`).check();
    await expect(link).toHaveCount(1);
    await expect(link).toHaveAttribute("href", "/inspection/");
    await expect(link).toHaveAttribute("target", "_blank");
  }
});

test("closed to research, there is nothing to compare", async ({ page }) => {
  await backend(page, { ...BASE, status: "none" });
  await goto(page);
  await expect(page.getByTestId("inspect-consent")).toBeVisible();
  await expect(page.getByTestId("inspect-compare")).toHaveCount(0);
});
