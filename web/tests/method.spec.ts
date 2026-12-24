import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.route("**/api/me", (route) => route.fulfill({ status: 401, json: { error: "signed_out" } }));
});

test("how inspection works: where the data goes, who can read it, what is checked and what is not seen", async ({ page }) => {
  await page.goto("/");
  await page.locator("footer").getByRole("link", { name: "檢測的做法" }).click();
  await expect(page).toHaveURL(/\/inspection\/$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("檢測的做法");
  await expect(page.locator("main").getByRole("heading", { level: 2 })).toHaveText([
    "一次檢測的過程", "一般檢測與研究檢測", "檢查的項目與限制", "合作",
  ]);
  // read in the order the data travels, whatever the screen shows beside what
  const path = page.getByTestId("method-path");
  await expect(path.locator(".flowmap__title")).toHaveText([
    "要檢測的裝置", "Vessel 節點", "分析主機（東京）", "研究判讀", "入口網站", "使用者的瀏覽器",
  ]);
  // who reads a research inspection is said outright, whatever the step is called
  await expect(path).toContainText("以私鑰解開封包後人工判讀");
  await expect(path).toContainText("經 Anthropic 的 API");
  await expect(path).toContainText("打開報告的鑰匙只在使用者手上");
  await expect(page.locator("#steps ol li")).toHaveCount(4);
  await expect(page.locator("#checks").getByRole("heading", { level: 3 })).toHaveText(["公開的威脅名單", "連線的行為", "檢測的限制"]);
  await expect(page.locator("#together").getByRole("link", { name: "跟社群合作的方式" })).toHaveAttribute("href", "https://anoni.net/about/partners/");
  await expect(page.locator("#together").getByRole("link", { name: "社群的聯絡方式" })).toHaveAttribute("href", "https://anoni.net/contact/");
});

test("how inspection works: the two kinds are the consent's own table, with the policy's numbers", async ({ page }) => {
  await page.goto("/inspection/");
  const row = (name: string) => page.locator("#kinds").getByRole("row").filter({ hasText: name });
  await expect(page.locator("#kinds tbody tr")).toHaveCount(6);
  await expect(row("保存期間")).toContainText("報告在檢測結束後保存 7 天");
  await expect(row("保存期間")).toContainText("保存 30 天");
  await expect(row("誰可以開啟")).toContainText("帳號建立 14 天以上");
  await expect(page.locator("main")).not.toContainText(/\{\w+\}/);
});

test("how inspection works: the reports come back up beside the way down, one column on a phone", async ({ page }) => {
  const at = async (name: string) => (await page.locator(`.flowmap__${name} .flowmap__box`).boundingBox())!;
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/inspection/");
  let [device, host, maintainer, portal, browser] = await Promise.all(["device", "host", "maintainer", "portal", "browser"].map(at));
  expect(portal.x).toBeGreaterThan(host.x + host.width);
  expect(Math.abs(browser.y - device.y)).toBeLessThan(2);
  // the portal takes both reports: it reaches from the analysis host down to the maintainer
  expect(Math.abs(portal.y - host.y)).toBeLessThan(2);
  expect(Math.abs(portal.y + portal.height - maintainer.y - maintainer.height)).toBeLessThan(2);
  await page.setViewportSize({ width: 360, height: 800 });
  [device, host, maintainer, portal, browser] = await Promise.all(["device", "host", "maintainer", "portal", "browser"].map(at));
  expect([device.x, host.x, maintainer.x, portal.x, browser.x]).toEqual(Array(5).fill(device.x));
  expect(browser.y).toBeGreaterThan(portal.y);
  expect(portal.y).toBeGreaterThan(maintainer.y);
  for (const path of ["/inspection/", "/en/inspection/", "/zh-cn/inspection/"]) {
    await page.goto(path);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), path).toBe(true);
  }
});

test("how inspection works: the dashed lines are drawn, not a one-sided dashed border, which an iPhone leaves out", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/inspection/");
  for (const line of [".flowmap__by--research", ".flowmap__report"]) {
    const drawn = await page.locator(line).evaluate((e) => {
      const s = getComputedStyle(e, "::before");
      return [s.backgroundImage.startsWith("repeating-linear-gradient"), parseFloat(s.width) > 0, parseFloat(s.height) > 0];
    });
    expect(drawn, line).toEqual([true, true, true]);
  }
});

test("how inspection works is linked from where someone would ask", async ({ page }) => {
  for (const path of ["/", "/for-groups/", "/sample-report/", "/sample-report/research/", "/research/"]) {
    await page.goto(path);
    await expect(page.locator("main").getByRole("link", { name: "檢測的做法與資料去向" }), path).toHaveAttribute("href", "/inspection/");
  }
  await page.goto("/en/inspection/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("How device inspection works");
  await expect(page.getByRole("link", { name: "Working with the community" })).toHaveAttribute("href", "https://anoni.net/en/about/partners/");
  await page.goto("/zh-cn/inspection/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("检测的做法");
});
