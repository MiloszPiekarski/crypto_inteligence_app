import { BTC, expect, gotowyWidok, scenariusz, test } from "./pomoc";

const adresy = [
  "/",
  "/rynek",
  "/sygnaly",
  "/aktywa/" + BTC,
  "/laboratorium",
  "/metody",
  "/mozg",
  "/zapytaj",
  "/skaner",
  "/alerty",
  "/konto",
  "/prywatnosc",
];
test.beforeEach(async () => scenariusz("dane"));
for (const width of [390, 768, 1440]) {
  test("Plan biura prowadzi do wszystkich pomieszczeń przy " + width + " px", async ({ page }) => {
    test.setTimeout(120_000);
    await page.setViewportSize({ width, height: width === 390 ? 844 : 900 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/?intro=0");
    const okno = page.locator(".sala-okno");
    const plan = page.getByRole("dialog", { name: "Plan biura" });
    await gotowyWidok(page);
    await okno.click();
    await expect(plan).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(okno).toBeFocused();
    for (let i = 1; i <= adresy.length; i++) {
      const nr = i % adresy.length;
      await okno.click();
      await expect(plan.locator(".plan-siatka button")).toHaveCount(12);
      await expect(plan.locator('[aria-current="location"]')).toHaveCount(1);
      await plan.locator(".plan-siatka button").nth(nr).click();
      await expect(plan).not.toBeVisible();
      await expect.poll(() => new URL(page.url()).pathname).toBe(adresy[nr]);
      await expect(page.locator("[data-sala]")).toHaveAttribute("data-sala", String(nr));
      await expect(page.locator(".kino")).toHaveAttribute("data-kino-etap", "spoczynek");
      await expect(page.locator(".przelot")).toBeHidden();
      await expect(page.locator("h1").first()).toBeFocused();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
        width,
      );
    }
  });
}
test("Kamera zmienia pokoje także między zakładkami ze wspólnym dawnym tłem", async ({ page }) => {
  await page.goto("/sygnaly");
  await gotowyWidok(page);
  await expect(page.locator('[data-sala="2"]')).toBeVisible();
  const gpu = await page.evaluate(() => !!document.createElement("canvas").getContext("webgl2"));
  if (gpu) await expect(page.locator("[data-sala] canvas")).toBeVisible();
  await page.locator('.kino-nawigacja a[href="/mozg"]').click();
  if (gpu) {
    await expect(page.locator(".przelot")).toBeVisible();
    await expect(page.locator(".trasa")).toContainText("Mózg AI");
  }
  await expect(page.locator('[data-sala="6"]')).toBeVisible();
  await expect(page.locator(".przelot")).toBeHidden();
  if (gpu) await expect(page.locator('[data-sala="6"] canvas')).toBeVisible();
});
