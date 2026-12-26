import { readdirSync, statSync } from "node:fs";
import path from "node:path";
import { BTC, expect, naglowekKina, naMiejscu, scenariusz, test } from "./pomoc";

// G12p3, `web-kino-zasoby`: obrazy sceny w `public/kino` razem ≤ 1 MB; JavaScript pierwszego
// wczytania strony startowej w budżecie (pomiar w raporcie G12p3); wszystkie zasoby z tego
// samego źródła co panel (bez czcionek, skryptów i obrazów z obcych serwerów, CSP i RODO).

const OBRAZY_LIMIT = 1024 * 1024;
/** Budżet JS pierwszego wczytania (bajty po dekompresji): pomiar 07.12.2026 526 428 B
 * + zapas ok. 10% (raport G12p3). Podniesienie budżetu = jawna zmiana w raporcie.
 * Od 26.12.2026 liczą się wszystkie pliki `.js`. Wcześniej test brał tylko `script`, a jeden plik
 * startowy Next.js wczytuje przez `link` (preload); który to plik, zależy od podziału kodu.
 * 580 000 B + pominięte 17 855 B na `main` = ten sam zapas co przed zmianą pomiaru. */
const JS_BUDZET = 597_855;

test.beforeEach(async () => scenariusz("dane"));

test("obrazy sceny w public/kino razem ≤ 1 MB", () => {
  const katalog = path.join(__dirname, "..", "public", "kino");
  const pliki = readdirSync(katalog);
  expect(pliki.length).toBeGreaterThan(0);
  const suma = pliki.reduce((s, p) => s + statSync(path.join(katalog, p)).size, 0);
  console.log(`public/kino: ${pliki.length} plików, ${suma} B`);
  expect(suma).toBeLessThanOrEqual(OBRAZY_LIMIT);
});

test("JS pierwszego wczytania w budżecie; zasoby tylko z tego samego źródła", async ({
  page,
  baseURL,
}) => {
  const obce: string[] = [];
  page.on("request", (r) => {
    const u = new URL(r.url());
    if (u.protocol === "data:" || u.protocol === "blob:") return;
    if (u.origin !== new URL(baseURL as string).origin) obce.push(r.url());
  });
  await page.goto("/rynek");
  await page.waitForLoadState("networkidle");
  const js = await page.evaluate(() =>
    performance
      .getEntriesByType("resource")
      .filter((e) => new URL(e.name).pathname.endsWith(".js"))
      .reduce((s, e) => s + (e as PerformanceResourceTiming).decodedBodySize, 0),
  );
  console.log(`JS pierwszego wczytania: ${js} B`);
  expect(js).toBeGreaterThan(0);
  expect(js).toBeLessThanOrEqual(JS_BUDZET);

  // pozostałe zakładki sceny: też bez zasobów z obcych serwerów
  await page.locator(`[data-kino-gran] a[href="/aktywa/${BTC}"]`).click();
  await naMiejscu(page, new RegExp(`/aktywa/${BTC}$`), "BTC");
  for (const [nazwa, adres, h1] of [
    [/Laboratorium/, /\/laboratorium$/, "Laboratorium"],
    [/Trafność modeli/, /\/metody$/, "Trafność modeli"],
    [/Zapytaj rynek/, /\/zapytaj$/, "Pytania o rynek"],
    [/Moje konto/, /\/konto$/, "Moje konto"],
  ] as const) {
    await naglowekKina(page).getByRole("link", { name: nazwa }).click();
    await naMiejscu(page, adres, h1);
  }
  await page.waitForLoadState("networkidle");
  expect(obce).toEqual([]);
});
