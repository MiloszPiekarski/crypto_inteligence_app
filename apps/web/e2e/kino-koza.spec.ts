import type { Page } from "@playwright/test";
import { expect, scenariusz, test } from "./pomoc";

// Fala 4 (12.12.2026): znak kozy en face z cząstek (`lib/kino/kozaZnak.ts`) lekko nad szczytem
// grani, zamiast bryły 3D z fali 3. Rysuje go scena na płótnie `.kino-koza` tylko w kadrze
// Przeglądu rynku: na stronie głównej płótno jest puste. Ruch (unoszenie, oddech, migotanie)
// idzie czasem sceny, więc przy „ogranicz ruch” znak stoi: dwie klatki w odstępie sekundy są
// takie same, a przy animacjach się różnią (kontrola rozróżnia).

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

test("znak kozy z cząstek nad szczytem Przeglądu rynku, bez czerwieni, i się rusza", async ({
  page,
}) => {
  await page.goto("/rynek");
  await kozaNarysowana(page);
  // nad szczytem, nie na nim: najniższy jasny piksel płótna powyżej punktu szczytu; bez
  // czerwonych oczu: żaden jasny piksel nie ma czerwieni wyraźnie ponad zielenią
  const m = await page.evaluate(() => {
    const c = document.querySelector<HTMLCanvasElement>("canvas.kino-koza");
    const e = document.querySelector<HTMLElement>(".kino-etykiety");
    if (!c || !e) throw new Error("brak płótna kozy albo etykiet");
    const d = c.getContext("2d")?.getImageData(0, 0, c.width, c.height).data;
    if (!d) throw new Error("brak danych płótna");
    let dol = -1;
    let czerwone = 0;
    for (let i = 0; i < d.length; i += 4) {
      const [r = 0, g = 0, , a = 0] = d.subarray(i, i + 4);
      if (a <= 40) continue;
      dol = Math.max(dol, Math.floor(i / 4 / c.width));
      if (r > g * 1.6 + 10) czerwone++;
    }
    const rc = c.getBoundingClientRect();
    const re = e.getBoundingClientRect();
    return {
      dolZnaku: rc.top + ((dol + 1) / c.height) * rc.height,
      szczyt: re.top + Number.parseFloat(e.style.getPropertyValue("--stacja-y")),
      czerwone,
    };
  });
  expect(m.dolZnaku, `znak ${m.dolZnaku} nad szczytem ${m.szczyt}`).toBeLessThan(m.szczyt);
  expect(m.szczyt - m.dolZnaku, "znak blisko szczytu").toBeLessThan(60);
  expect(m.czerwone, "piksele z przewagą czerwieni").toBe(0);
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
