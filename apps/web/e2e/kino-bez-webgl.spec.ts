import type { Page } from "@playwright/test";
import { BTC, expect, naglowekKina, naMiejscu, scenariusz, test } from "./pomoc";

// G12p3, `web-kino-bez-webgl`: przeglądarka bez WebGL (stare urządzenie, wyłączona akceleracja)
// wykonuje te same zadania w scenie: zakładki przenikają się zamiast lotu cząstek, słupy grani
// i przyrządy rysuje CSS, stożek scenariuszy ECharts. Bez błędów w konsoli.

test.beforeEach(async ({ page }) => {
  await scenariusz("dane");
  await page.addInitScript(() => {
    const proto = HTMLCanvasElement.prototype;
    const oryginal = proto.getContext;
    // kontekst WebGL niedostępny (jak w przeglądarce bez akceleracji); 2D i reszta bez zmian
    Object.defineProperty(proto, "getContext", {
      value: function (this: HTMLCanvasElement, typ: string, ...reszta: unknown[]) {
        if (typ.startsWith("webgl") || typ === "experimental-webgl") return null;
        return Reflect.apply(oryginal, this, [typ, ...reszta]);
      },
    });
  });
});
test.afterAll(async () => scenariusz("dane"));

function bledyKonsoli(page: Page): string[] {
  const bledy: string[] = [];
  page.on("console", (m) => {
    if (m.type() === "error") bledy.push(m.text());
  });
  page.on("pageerror", (e) => bledy.push(e.message));
  return bledy;
}

test("bez WebGL: Panorama, aktywo ze stożkiem ECharts, Laboratorium i Metody", async ({ page }) => {
  const bledy = bledyKonsoli(page);
  await page.goto("/rynek");
  await expect(page.locator(".kino")).toHaveAttribute("data-webgl", "0");
  // grań: słupy rysuje CSS (z WebGL rysują je cząstki, a słup CSS jest ukryty)
  const slup = page.locator("[data-kino-gran] .kgran__slup").first();
  await expect(slup).toBeVisible();
  expect(await slup.evaluate((e) => e.getBoundingClientRect().height)).toBeGreaterThan(0);
  await expect(page.getByTestId("tabela-przegladu")).toBeVisible();

  // aktywo: przejście przenikaniem, fokus na h1, stożek z ECharts zamiast cząstek
  await page.locator(`[data-kino-gran] a[href="/aktywa/${BTC}"]`).click();
  await naMiejscu(page, new RegExp(`/aktywa/${BTC}$`), "BTC");
  await expect(page.locator("[data-kino-zapas]")).toBeVisible();
  await expect(page.locator("[data-kino-zapas]").getByTestId("stozek")).toBeVisible();
  await expect(page.locator("[data-kino-stozek]")).toBeHidden();

  // Laboratorium: test na historii z wynikiem
  await naglowekKina(page)
    .getByRole("link", { name: /Laboratorium/ })
    .click();
  await naMiejscu(page, /\/laboratorium$/, "Laboratorium");
  await expect(page.getByTestId("formularz-strategii")).toHaveAttribute("data-gotowy", "tak");
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  await expect(page.getByTestId("wyniki-testu").getByTestId("kafel-metryki")).toHaveCount(8);

  // Metody: stacja kalibracji z przyrządem CSS
  await naglowekKina(page)
    .getByRole("link", { name: /Trafność modeli/ })
    .click();
  await naMiejscu(page, /\/metody$/, "Trafność modeli");
  await expect(page.locator(".stacja__pas").first()).toBeVisible();

  // kontrola ma sens tylko, gdy scena naprawdę nie dostała WebGL
  await expect(page.locator(".kino")).toHaveAttribute("data-webgl", "0");
  expect(bledy).toEqual([]);
});

test("bez WebGL: ręczne włączenie wprawia dysk w ruch, wyłączenie zatrzymuje go", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/?intro=0");
  const przycisk = page.getByRole("button", { name: /^Animacje:/ });
  const iskry = page.locator(".gwiazdy .iskry");
  await expect(przycisk).toHaveAttribute("aria-pressed", "false");
  await expect(iskry).toBeVisible();
  const klatka = () => iskry.evaluate((el: HTMLCanvasElement) => el.toDataURL());
  const pusto = await klatka();
  await przycisk.click();
  await expect.poll(async () => (await klatka()) !== pusto).toBe(true);
  const ruch = await klatka();
  await expect.poll(async () => (await klatka()) !== ruch).toBe(true);
  await przycisk.click();
  await expect.poll(async () => (await klatka()) === pusto).toBe(true);
});
