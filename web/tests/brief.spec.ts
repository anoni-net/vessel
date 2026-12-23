import { expect, test } from "@playwright/test";

const PATH = "/inspection/brief/";
test.beforeEach(async ({ page }) => {
  await page.route("**/api/me", (route) => route.fulfill({ status: 401, json: { error: "signed_out" } }));
});

test("the brief: eight slides under one another, in every language, wider than no screen", async ({ page }) => {
  for (const [path, h1] of [[PATH, "裝置疑慮的第一步"], [`/zh-cn${PATH}`, "设备疑虑的第一步"], [`/en${PATH}`, "A first step when a device is in doubt"]] as const) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(h1);
    await expect(page.locator(".brief__slide")).toHaveCount(8);
    await expect(page.locator("main").getByRole("heading", { level: 2 })).toHaveCount(7);
    await expect(page.locator(".brief__nots dt")).toHaveCount(4);
    await expect(page.locator("main")).not.toContainText(/\{\w+\}|`/);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), path).toBe(true);
  }
});

test("the brief is for those it is sent to: out of search and the sitemap, with no link to it", async ({ page, request }) => {
  expect(await (await request.get(PATH)).text()).toContain('<meta name="robots" content="noindex">');
  expect(await (await request.get("/sitemap.xml")).text()).not.toContain(PATH);
  for (const path of ["/", "/inspection/", "/for-groups/"]) {
    await page.goto(path);
    await expect(page.locator(`a[href*="${PATH}"]`), path).toHaveCount(0);
  }
});

test("shown a slide at a time: the keys and the buttons move, nothing is cut, and Esc goes back", async ({ page, isMobile }) => {
  test.skip(isMobile, "a phone reads it from top to bottom");
  // a window in full screen cannot be resized; without it, as on an iPhone or iPad, the slide fills the window instead
  await page.addInitScript(() => { Element.prototype.requestFullscreen = undefined as never; });
  for (const lang of ["", "/en", "/zh-cn"]) {
    await page.setViewportSize({ width: 1440, height: 810 });
    await page.goto(lang + PATH);
    const present = page.locator(".brief__present");
    await present.click();
    const on = page.locator(".brief__slide--on");
    const status = page.locator(".brief__controls [role=status]");
    await expect(status).toContainText("1");
    // the site behind the slide cannot be reached
    expect(await page.locator(".site-header").evaluate((e) => (e as HTMLElement).inert)).toBe(true);
    for (let n = 1; n <= 8; n++) {
      await expect(on).toHaveAttribute("data-n", String(n));
      await expect(on).toHaveCount(1);
      for (const [width, height] of [[1440, 810], [1920, 1080], [1024, 768]] as const) {
        await page.setViewportSize({ width, height });
        // polled: the window's resize reaches the page a moment later
        await expect.poll(() => page.getByTestId("brief").evaluate((e) => [e.scrollHeight - e.clientHeight, e.scrollWidth - e.clientWidth]),
          { message: `${lang} slide ${n} at ${width}` }).toEqual([0, 0]);
      }
      await page.keyboard.press("ArrowRight");
    }
    // past the last one it stays there
    await expect(on).toHaveAttribute("data-n", "8");
    await page.keyboard.press("Home");
    await expect(on).toHaveAttribute("data-n", "1");
    await page.locator(".brief__controls button").nth(1).click();
    await expect(on).toHaveAttribute("data-n", "2");
    await page.keyboard.press("Escape");
    await expect(page.locator(".brief__controls")).toHaveCount(0);
    await expect(present).toBeFocused();
    expect(await page.locator(".site-header").evaluate((e) => (e as HTMLElement).inert)).toBe(false);
  }
});

test("shown on a computer whose fonts are wider, a slide is set smaller rather than cut", async ({ page, isMobile }) => {
  test.skip(isMobile, "a phone reads it from top to bottom");
  await page.addInitScript(() => { Element.prototype.requestFullscreen = undefined as never; });
  await page.setViewportSize({ width: 1440, height: 810 });
  await page.goto(`/en${PATH}`);
  const brief = page.getByTestId("brief");
  await brief.evaluate((e) => { e.style.letterSpacing = ".06em"; });
  await page.locator(".brief__present").click();
  for (let n = 1; n <= 8; n++) {
    await expect(page.locator(".brief__slide--on")).toHaveAttribute("data-n", String(n));
    expect(await brief.evaluate((e) => e.scrollHeight - e.clientHeight), `slide ${n}`).toBe(0);
    if (n < 8) await page.keyboard.press("ArrowRight");
  }
  // the table's slide needed it, and gets its own size back once it is read as a page
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("Escape");
  expect(await page.locator(".brief__slide").evaluateAll((all) => all.filter((s) => (s as HTMLElement).style.fontSize).length)).toBe(0);
});

test("printed: a slide to a page, in the wide layout, without the rest of the site", async ({ page, isMobile }) => {
  test.skip(isMobile, "paper is the same from any screen");
  // the width of A4 on its side, in px
  await page.setViewportSize({ width: 794, height: 1123 });
  for (const lang of ["", "/en", "/zh-cn"]) {
    await page.goto(lang + PATH);
    await page.emulateMedia({ media: "print" });
    await expect(page.locator(".site-header")).toBeHidden();
    await expect(page.locator(".brief__bar")).toBeHidden();
    await page.setViewportSize({ width: 1123, height: 794 });
    const tall = await page.locator(".brief__slide").evaluateAll((all) => all.filter((s) => s.firstElementChild!.scrollHeight > s.clientHeight).length);
    expect(tall, lang).toBe(0);
    const pdf = (await page.pdf({ preferCSSPageSize: true, printBackground: true })).toString("latin1");
    expect(pdf.match(/\/Type\s*\/Page\b/g), lang).toHaveLength(8);
    await page.emulateMedia({ media: null });
  }
});
