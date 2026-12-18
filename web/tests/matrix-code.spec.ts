import { type Page, type Route, expect, test } from "@playwright/test";

// The account page's Matrix registration code (pages/matrix-code.tsx, api/app/matrix_codes.py).

const ME = { created_on: "2026-10-01", last_login_on: "2026-11-04", device_limit: 3, monthly_quota_bytes: 50e9, used_bytes: 1e9 };

async function account(page: Page, reason: string | null, handlers: Record<string, (route: Route) => unknown> = {}) {
  await page.route("**/api/**", (route) => {
    const req = route.request();
    const key = `${req.method()} ${new URL(req.url()).pathname}`;
    if (handlers[key]) return handlers[key](route);
    if (key === "GET /api/me") return route.fulfill({ json: ME });
    if (key === "GET /api/matrix-code") return route.fulfill({ json: { reason } });
    if (key === "GET /api/invites") return route.fulfill({ json: { per_account: 0, used: 0, left: 0, reason: "off", eligible_on: "2026-10-15", days: 7, open: [] } });
    if (key === "GET /api/passkeys") return route.fulfill({ json: [] });
    if (key === "GET /api/usage/months") return route.fulfill({ json: { filter: "malware", months: [] } });
    return route.fulfill({ status: 404, json: { error: "not_found" } });
  });
}

test("off, or for a group's account: the account page says nothing about it", async ({ page }) => {
  await account(page, "off");
  await page.goto("/account/");
  await expect(page.getByRole("heading", { name: "passkey" })).toBeVisible();
  await expect(page.getByTestId("matrix-code")).toHaveCount(0);
});

test("a failed load leaves the rest of the page alone", async ({ page }) => {
  await account(page, null, { "GET /api/matrix-code": (route) => route.fulfill({ status: 500, json: { error: "unknown" } }) });
  await page.goto("/account/");
  await expect(page.getByRole("heading", { name: "passkey" })).toBeVisible();
  await expect(page.getByTestId("matrix-code")).toHaveCount(0);
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("why none can be taken", async ({ page }) => {
  for (const [reason, text] of [
    ["taken", "這個帳號已經拿過註冊碼了。"],
    ["not_connected", "有一台裝置連上 Vessel 之後，就可以拿註冊碼。"],
    ["none_left", "註冊碼暫時發完了，過幾天再來看看。"],
  ] as const) {
    await page.unrouteAll();
    await account(page, reason);
    await page.goto("/account/");
    const box = page.getByTestId("matrix-code");
    await expect(box.getByTestId("matrix-code-wait")).toHaveText(text);
    await expect(box.getByRole("button", { name: "取得註冊碼" })).toHaveCount(0);
  }
});

test("take one: the code, where to use it, and that it is shown once", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  const seen: (string | undefined)[] = [];
  await account(page, null, {
    "POST /api/matrix-code": (route) => {
      seen.push(route.request().headers()["x-vessel-request"]);
      return route.fulfill({ json: { code: "p1f41Z42V3iurzPB", expires_at: "2027-03-18T12:21:32+00:00" } });
    },
  });
  await page.goto("/account/");
  const box = page.getByTestId("matrix-code");
  await expect(box.getByRole("heading", { name: "加入社群聊天室" })).toBeVisible();
  await box.getByRole("button", { name: "取得註冊碼" }).click();
  await expect(box.getByTestId("matrix-code-value")).toHaveText("p1f41Z42V3iurzPB");
  expect(seen).toEqual(["1"]);
  await expect(box.getByTestId("matrix-code-made")).toBeFocused();
  // one code per account: the button is gone, and "already taken" waits for the next visit
  await expect(box.getByRole("button", { name: "取得註冊碼" })).toHaveCount(0);
  await expect(box.getByTestId("matrix-code-wait")).toHaveCount(0);
  await expect(box.getByText("2027/03/18 前有效")).toBeVisible();
  const link = box.getByRole("link", { name: "建立 Matrix 帳號" });
  await expect(link).toHaveAttribute("href", "https://matrix.anoni.net/#/register");
  await expect(link).toHaveAttribute("rel", "noopener noreferrer");
  await box.getByRole("button", { name: "複製註冊碼" }).click();
  await expect(box.getByRole("button", { name: "已複製" })).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe("p1f41Z42V3iurzPB");
  // the code never goes into the address
  expect(page.url()).not.toContain("p1f41Z42V3iurzPB");
});

test("the last code went a moment ago: it says so instead of the button", async ({ page }) => {
  await account(page, null, {
    "POST /api/matrix-code": (route) => route.fulfill({ status: 409, json: { error: "matrix_code_none_left" } }),
  });
  await page.goto("/account/");
  const box = page.getByTestId("matrix-code");
  await box.getByRole("button", { name: "取得註冊碼" }).click();
  await expect(box.getByTestId("matrix-code-wait")).toHaveText("註冊碼暫時發完了，過幾天再來看看。");
  await expect(box.getByRole("button", { name: "取得註冊碼" })).toHaveCount(0);
  await expect(box.getByRole("alert")).toHaveCount(0);
});

test("in English", async ({ page }) => {
  await account(page, null);
  await page.goto("/en/account/");
  const box = page.getByTestId("matrix-code");
  await expect(box.getByRole("heading", { name: "Join the community chat" })).toBeVisible();
  await expect(box.getByRole("button", { name: "Get a registration code" })).toBeVisible();
});
