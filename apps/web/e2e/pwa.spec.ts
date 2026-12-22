import { expect, scenariusz, test } from "./pomoc";

// E12-7 (PWA, bramka G12, cel `web-pwa-test`): manifest z ikonami, service worker pod
// kontrolą strony, strona „Brak połączenia” bez sieci, a z siecią zawsze świeża strona
// (worker nie podaje starych danych rynku). Tylko tu service worker jest włączony
// (`serviceWorkers: "block"` w playwright.config.ts dla reszty testów).
test.use({ serviceWorkers: "allow" });
test.beforeEach(async () => scenariusz("dane"));

test("manifest: nazwa, tryb, barwy z tokenów i ikony 192 i 512 (także maskable)", async ({
  page,
  request,
}) => {
  await page.goto("/rynek");
  const href = await page.locator('link[rel="manifest"]').getAttribute("href");
  expect(href).toBe("/manifest.webmanifest");
  const odp = await request.get(href as string);
  expect(odp.ok()).toBe(true);
  const m = await odp.json();
  expect(m).toMatchObject({
    name: "GoatCash",
    start_url: "/",
    scope: "/",
    display: "standalone",
    lang: "pl",
    background_color: "#04060B",
    theme_color: "#04060B",
  });
  const rozmiary = m.icons.map(
    (i: { sizes: string; purpose: string }) => `${i.sizes} ${i.purpose}`,
  );
  expect(rozmiary).toEqual(["192x192 any", "512x512 any", "512x512 maskable"]);
  for (const ikona of m.icons as { src: string }[]) {
    const plik = await request.get(ikona.src);
    expect(plik.ok(), ikona.src).toBe(true);
    expect(plik.headers()["content-type"]).toBe("image/png");
  }
  await expect(page.locator('meta[name="theme-color"]')).toHaveAttribute("content", "#04060B");
  // worker i strona offline bez pamięci pośredników (poprawka i wersja awaryjna od razu)
  for (const plik of ["/sw.js", "/offline.html"]) {
    const odp = await request.get(plik);
    expect(odp.ok(), plik).toBe(true);
    expect(odp.headers()["cache-control"], plik).toBe("no-cache, no-store, must-revalidate");
  }
});

test("service worker przejmuje stronę; bez sieci „Brak połączenia”, z siecią świeża strona", async ({
  page,
  context,
  browserName,
}) => {
  // Firefox w Playwright: `setOffline` nie obejmuje żądań service workera (w CI 21.12.2026
  // strona „bez sieci” przyszła z serwera: „Trafność modeli · GoatCash @ /metody”), więc
  // tego scenariusza nie da się tam sprawdzić; manifest sprawdza test wyżej (raport G12)
  test.skip(
    browserName === "firefox",
    "Playwright Firefox: setOffline bez wpływu na service worker",
  );
  await page.goto("/rynek");
  const zakres = await page.evaluate(async () => {
    const rej = await navigator.serviceWorker.ready;
    return rej.scope;
  });
  expect(new URL(zakres).pathname).toBe("/");
  // worker przejmuje kontrolę po `clients.claim()`; kolejne wczytanie idzie już przez niego
  await page.reload();
  await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true);
  await expect(page.getByRole("heading", { level: 1, name: "Przegląd rynku" })).toBeVisible();

  await context.setOffline(true);
  await page.goto("/metody", { waitUntil: "commit" }).catch(() => undefined);
  // co pokazała przeglądarka bez sieci (diagnostyka Firefox w G12: wiersz w raporcie bramki)
  const pokazane = await page
    .evaluate(() => `${document.title} @ ${location.href}`)
    .catch((e: Error) => `brak strony: ${e.message.split("\n")[0]}`);
  await expect(
    page.getByRole("heading", { level: 1, name: "Brak połączenia z internetem" }),
    `strona bez sieci: ${pokazane}`,
  ).toBeVisible();
  await expect(page.getByText("To nie jest porada inwestycyjna.")).toBeVisible();

  // z siecią strona znów z serwera (nie z pamięci workera)
  await context.setOffline(false);
  await page.goto("/metody");
  await expect(page.getByRole("heading", { level: 1, name: "Trafność modeli" })).toBeVisible();
});
