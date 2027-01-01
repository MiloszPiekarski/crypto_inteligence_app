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
      if (nr !== 0) {
        await expect(page.locator("[data-sala]")).toHaveCount(1);
        await expect
          .poll(() =>
            okno.evaluate((el) => {
              const r = el.getBoundingClientRect();
              return (
                Math.abs(r.left) < 1 && Math.abs(r.right - document.documentElement.clientWidth) < 1
              );
            }),
          )
          .toBe(true);
      }
      await expect(page.locator("h1").first()).toBeFocused();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
        width,
      );
    }
  });
}
test("Biuro otwiera zakładkę nad treścią bez pełnoekranowego przelotu", async ({ page }) => {
  await page.goto("/sygnaly");
  await gotowyWidok(page);
  await expect(page.locator('[data-sala="2"]')).toBeVisible();
  const gpu = await page.evaluate(() => !!document.createElement("canvas").getContext("webgl2"));
  if (gpu) await expect(page.locator("[data-sala] canvas")).toBeVisible();
  await page.locator('.kino-nawigacja a[href="/mozg"]').click();
  await expect(page.locator('[data-sala="6"]')).toBeVisible();
  await expect(page.locator(".przelot")).toHaveCount(0);
  const sala = page.locator(".sala");
  const tytul = page.locator("h1").first();
  await expect
    .poll(
      async () =>
        await sala.evaluate(
          (el) =>
            el.getBoundingClientRect().bottom <=
            document.querySelector("h1")!.getBoundingClientRect().top,
        ),
    )
    .toBe(true);
  await page.getByRole("button", { name: "Do treści" }).click();
  await expect(tytul).toBeFocused();
  if (gpu) await expect(page.locator('[data-sala="6"] canvas')).toBeVisible();
});

test("Sygnały na telefonie: liczniki, poziomy, ryzyko i rozwinięcie planu", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/sygnaly");
  await gotowyWidok(page);
  const liczniki = page.getByRole("navigation", { name: "Sygnały według rodzaju" });
  await expect(liczniki.locator("strong")).toHaveText(["1", "1", "1"]);
  await liczniki.getByRole("link", { name: /Kierunek/ }).click();
  await expect(page).toHaveURL(/#teraz-tytul$/);
  const karta = page.getByTestId("karta-sygnalu");
  await expect(karta.locator("dt")).toHaveText(["w strefie", "stop", "cel", "zamknij najpóźniej"]);
  await expect(karta.getByRole("meter")).toHaveAttribute("value", "0.66");
  await expect(karta.getByTestId("sygnal-testowy")).toBeVisible();
  const kontrakt = page.getByTestId("karta-kwartalna");
  await expect(kontrakt.getByTestId("kwartalny-ryzyko")).toBeVisible();
  await expect(kontrakt.locator("ol")).toBeHidden();
  await kontrakt.getByText("Plan krok po kroku", { exact: true }).click();
  await expect(kontrakt.locator("ol")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("Przeciąganie obraca pokój bez otwierania planu, kliknięcie otwiera plan", async ({
  page,
}) => {
  await page.goto("/rynek");
  await gotowyWidok(page);
  const kadr = page.locator('[data-sala="1"] canvas');
  await expect(kadr).toBeVisible();
  const r = await kadr.boundingBox();
  if (!r) throw new Error("Brak kadru pokoju");
  const y = r.y + r.height / 2;
  await page.mouse.move(r.x + r.width * 0.24, y);
  const przed = await kadr.screenshot();
  await page.mouse.down();
  await page.mouse.move(r.x + r.width * 0.72, y, { steps: 8 });
  await page.mouse.up();
  const plan = page.locator("#plan-biura");
  await expect(plan).toBeHidden();
  await expect.poll(async () => przed.equals(await kadr.screenshot())).toBe(false);
  await page.locator(".sala-okno").click();
  await expect(plan).toBeVisible();
});
