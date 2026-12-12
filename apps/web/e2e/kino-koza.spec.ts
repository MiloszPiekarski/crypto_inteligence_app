import type { Page } from "@playwright/test";
import { expect, scenariusz, test } from "./pomoc";

// Fala 3 (11.12.2026): koza z cząstek na szczycie grani (`lib/kino/koza3d.ts`) zamiast obrazu
// logo. Rysuje ją scena na płótnie `.kino-koza` tylko w kadrze Przeglądu rynku: na stronie
// głównej płótno jest puste. Ruch (obrót, oddech, szarża) idzie czasem sceny, więc przy
// „ogranicz ruch” koza stoi: dwie klatki w odstępie sekundy są takie same, a przy animacjach
// się różnią (kontrola rozróżnia).

test.beforeEach(async () => scenariusz("dane"));

/** Liczba jasnych pikseli płótna kozy i skrót jego zawartości. */
async function stanKozy(page: Page): Promise<{ jasne: number; skrot: number }> {
  return page.evaluate(() => {
    const c = document.querySelector<HTMLCanvasElement>("canvas.kino-koza");
    if (!c || c.width === 0 || c.height === 0) return { jasne: 0, skrot: 0 };
    const d = c.getContext("2d")?.getImageData(0, 0, c.width, c.height).data;
    if (!d) return { jasne: 0, skrot: 0 };
    let jasne = 0;
    let skrot = 0;
    for (let i = 0; i < d.length; i += 4) {
      const [r = 0, g = 0, b = 0, a = 0] = d.subarray(i, i + 4);
      if (a > 40) jasne++;
      skrot = (skrot * 31 + r + g * 7 + b * 13 + a) % 1_000_000_007;
    }
    return { jasne, skrot };
  });
}

async function kozaNarysowana(page: Page): Promise<void> {
  await expect
    .poll(async () => (await stanKozy(page)).jasne, { timeout: 15_000 })
    .toBeGreaterThan(200);
}

test("koza z cząstek stoi na szczycie Przeglądu rynku i się rusza", async ({ page }) => {
  await page.goto("/rynek");
  await kozaNarysowana(page);
  const a = await stanKozy(page);
  await page.waitForTimeout(1000);
  const b = await stanKozy(page);
  expect(b.skrot, "przy animacjach koza się rusza").not.toBe(a.skrot);
  // dekoracja: płótno w warstwie ukrytej przed czytnikiem ekranu
  expect(
    await page
      .locator("canvas.kino-koza")
      .evaluate((c) => c.closest("[aria-hidden='true']") !== null),
  ).toBe(true);
});

test("„ogranicz ruch”: koza narysowana i nieruchoma", async ({ browser }) => {
  const kontekst = await browser.newContext({ reducedMotion: "reduce" });
  const page = await kontekst.newPage();
  await page.goto("/rynek");
  await kozaNarysowana(page);
  const a = await stanKozy(page);
  await page.waitForTimeout(1000);
  const b = await stanKozy(page);
  expect(b.skrot, "koza stoi").toBe(a.skrot);
  await kontekst.close();
});

test("strona główna: bez kozy na szczycie", async ({ page }) => {
  await page.goto("/?intro=0");
  await page.waitForTimeout(3000);
  expect((await stanKozy(page)).jasne).toBe(0);
});
