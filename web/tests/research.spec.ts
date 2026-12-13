import { type Page, expect, test } from "@playwright/test";

// The research inspection's pilot (/research/): who is invited and how to take part, for anyone, signed in or not,
// with nothing asked of the backend
const signedOut = async (page: Page) => {
  await page.route("**/api/me", (route) => route.fulfill({ status: 401, json: { error: "signed_out" } }));
  await page.route("**/api/pickup", (route) => route.fulfill({ json: { open: false } }));
};

test("the research pilot: the invitation, what the report holds, the steps and what is kept, linked from the footer", async ({ page }) => {
  await signedOut(page);
  const asked: string[] = [];
  page.on("request", (r) => { if (new URL(r.url()).pathname.startsWith("/api/") && !/\/api\/(me|pickup)$/.test(new URL(r.url()).pathname)) asked.push(r.url()); });
  await page.goto("/");
  await page.locator("footer").getByRole("link", { name: "研究檢測試行" }).click();
  await expect(page).toHaveURL(/\/research\/$/);
  await expect(page).toHaveTitle("研究檢測試行 · Vessel");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("研究檢測試行");
  // the invitation first, and what to do when places are taken: an ordinary inspection
  await expect(page.locator(".research-recruit > .lead")).toContainText("歡迎參加研究檢測的試行");
  await expect(page.getByTestId("research-slots")).toContainText("可以改用一般檢測");
  await expect(page.getByRole("link", { name: "前往我的裝置" }).first()).toHaveAttribute("href", "/devices/");
  await expect(page.getByRole("link", { name: "研究檢測的報告範例" })).toHaveAttribute("href", "/sample-report/research/");
  // the page is public: without an account, asking for an invite code, and when the account can join
  const fresh = page.getByTestId("research-no-account");
  await expect(fresh).toContainText("帳號建立滿 14 天之後");
  await expect(fresh.getByRole("link", { name: "申請邀請碼" })).toHaveAttribute("href", "/pickup/");
  await expect(fresh.getByRole("link", { name: "我有邀請碼" })).toHaveAttribute("href", "/redeem/");
  await expect(page.locator("main").getByRole("heading", { level: 2 })).toHaveText([
    "研究報告的內容", "試行的目的", "參加的步驟", "參加之前要知道的事",
  ]);
  // only your own devices, and the iPhone's App Privacy Report turned on before it starts
  const steps = page.getByTestId("research-steps").locator("li");
  await expect(steps).toHaveCount(5);
  await expect(steps.nth(0)).toContainText("只能檢測自己的裝置");
  await expect(steps.nth(1)).toContainText("App 隱私權報告");
  // what is kept, who reads it and ending early, in the inspection page's words, with the policy one link away
  const terms = page.getByTestId("research-terms");
  await expect(terms.locator("dt")).toHaveText(["保存的資料", "分析", "結束"]);
  await expect(terms.locator("dd").nth(0)).toContainText("檢測結束後保存 30 天");
  await expect(terms.locator("dd").nth(1)).toContainText("Anthropic 的 API");
  await expect(terms.locator("dd").nth(2)).toContainText("一般檢測的報告保存 7 天");
  await expect(page.getByRole("link", { name: "研究檢測會保存哪些資料、如何處理" })).toHaveAttribute("href", "/privacy/#research");
  await expect(page.getByRole("link", { name: "回報問題或給建議" })).toHaveAttribute("href", "/feedback/?from=research");
  expect(asked).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);

  await page.goto("/en/research/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Research inspection pilot");
  await expect(page.getByRole("link", { name: "Go to my devices" }).first()).toHaveAttribute("href", "/en/devices/");
  await expect(page.getByTestId("research-no-account").getByRole("link", { name: "Ask for an invite" })).toHaveAttribute("href", "/en/pickup/");
  await page.goto("/zh-cn/research/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("研究检测试行");
});
