import { type Page, expect, test } from "@playwright/test";

// The sample research report (/sample-report/research/): a made-up phone's research report, for anyone, signed in or
// not, with nothing asked of the backend
const signedOut = async (page: Page) => {
  await page.route("**/api/me", (route) => route.fulfill({ status: 401, json: { error: "signed_out" } }));
  await page.route("**/api/pickup", (route) => route.fulfill({ json: { open: false } }));
};

test("from the sample report to a research report, every part of it marked as a sample", async ({ page }) => {
  await signedOut(page);
  const asked: string[] = [];
  page.on("request", (r) => { if (new URL(r.url()).pathname.startsWith("/api/") && !/\/api\/(me|pickup)$/.test(new URL(r.url()).pathname)) asked.push(r.url()); });
  await page.goto("/sample-report/");
  await page.getByTestId("sample-research-link").click();
  await expect(page).toHaveURL(/\/sample-report\/research\/$/);
  await expect(page).toHaveTitle("研究檢測報告範例 · Vessel");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("研究檢測報告範例");
  // that Claude is used, and that a human reads it first during the pilot
  await expect(page.locator(".research-page > .lead")).toContainText("Claude");
  await expect(page.locator(".research-page > .lead")).toContainText("經人工讀過");
  await expect(page.getByTestId("sample-fake")).toContainText("虛構的範例");
  const report = page.getByTestId("research-report");
  await expect(report.locator(".spec")).toContainText("小明的 iPhone");
  await expect(page.getByTestId("research-verdict")).toHaveAttribute("data-state", "check");
  await expect(page.getByTestId("research-verdict")).toContainText("有需要確認的地方");
  // the head and every section say it is a sample
  const sections = report.locator(".research-section");
  await expect(sections).toHaveCount(7);
  await expect(page.getByTestId("sample-mark")).toHaveCount(8);
  for (const s of await sections.all()) await expect(s.getByTestId("sample-mark")).toHaveText("範例資料");
  // the contents lead to each section
  await report.getByRole("navigation", { name: "報告的內容" }).getByRole("link", { name: "需要你處理的" }).click();
  await expect(page).toHaveURL(/#act$/);
  // each finding in four parts: what happened, what it means, what to do, and the technical details
  const first = page.getByTestId("research-item").first();
  await expect(first.getByRole("heading", { level: 3 })).toHaveText("有 App 每 30 分鐘把資料傳給位置資料公司");
  await expect(first.locator("dt")).toHaveText(["發生了什麼", "這代表什麼", "你可以做什麼", "技術細節"]);
  await expect(first.locator("code").first()).toBeVisible();
  await expect(page.getByTestId("research-item")).toHaveCount(7);
  // the services the phone reached, said to be services and not apps, and the domains not traced to one yet
  const services = sections.last();
  await expect(services.getByRole("heading", { level: 2 })).toContainText("連往的服務");
  await expect(services).toContainText("不代表裝了它的 App");
  await expect(services.getByRole("table")).toHaveCount(2);
  await expect(services.getByRole("table").first().getByRole("row")).toHaveCount(6);
  // research is offered while it is open, not promised
  const start = page.getByTestId("sample-start");
  await expect(start).toContainText("試行期間開放，名額有限");
  await expect(start.getByRole("link", { name: "前往我的裝置" })).toHaveAttribute("href", "/devices/");
  await expect(start.getByRole("link", { name: "一般檢測的報告範例" })).toHaveAttribute("href", "/sample-report/");
  await expect(start.getByRole("link", { name: "研究檢測試行的說明與參加步驟" })).toHaveAttribute("href", "/research/");
  await expect(start.getByRole("link", { name: "研究檢測會保存哪些資料、如何處理" })).toHaveAttribute("href", "/privacy/#research");
  expect(asked).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test("in English and in simplified Chinese, opened directly", async ({ page }) => {
  await signedOut(page);
  await page.goto("/en/sample-report/research/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Sample research report");
  await expect(page.getByTestId("research-verdict")).toContainText("Something to check");
  await expect(page.getByTestId("sample-mark").first()).toHaveText("Sample data");
  await expect(page.getByTestId("research-item").first().locator("dt")).toHaveText(["What happened", "What it means", "What you can do", "Technical details"]);
  await page.goto("/zh-cn/sample-report/research/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("研究检测报告示例");
  await expect(page.getByTestId("research-item")).toHaveCount(7);
});

test("a table's rows read as cards on a phone, each cell with its heading", async ({ page }) => {
  await signedOut(page);
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto("/sample-report/research/");
  const cell = page.locator(".research-table td").first();
  await expect(cell).toBeVisible();
  const label = await cell.evaluate((e) => getComputedStyle(e, "::before").content);
  expect(label).not.toBe("none");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});
