import { expect, scenariusz, test } from "./pomoc";

test("orbita reaguje na mysz bez skalowania kadru", async ({ page }) => {
  await scenariusz("dane");
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto("/?intro=0");
  const scena = page.locator(".gwiazdy");
  await expect(scena).toHaveCSS("animation-name", "none");
  const przesuniecie = () =>
    scena.evaluate((el) => Number.parseFloat(el.style.getPropertyValue("--ox")));
  const kadr = await scena.boundingBox();
  if (!kadr) throw new Error("Brak sceny");
  await page.mouse.move(kadr.x + 0.8 * kadr.width, kadr.y + 0.48 * kadr.height);
  await expect.poll(przesuniecie).toBeGreaterThan(3);
  await page.mouse.move(kadr.x + 0.3 * kadr.width, kadr.y + 0.48 * kadr.height);
  await expect.poll(przesuniecie).toBeLessThan(-1);
  expect(await scena.boundingBox()).toEqual(kadr);
  await page.mouse.move(1, 1);
  await expect.poll(przesuniecie, { timeout: 10000 }).toBe(0);
});

test("podsumowanie rynku mieści się w jednym rzędzie przy 1440 px", async ({ page }) => {
  await scenariusz("dane");
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/rynek");
  const karty = page.getByTestId("zdanie-odpowiedz").locator(".wynik-karta");
  await expect(karty).toHaveCount(3);
  const wiersze = await karty.evaluateAll((el) => el.map((e) => e.getBoundingClientRect().top));
  expect(new Set(wiersze).size).toBe(1);
});
