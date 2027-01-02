import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { ARKUSZ_JASNY } from "../lib/arkusz-jasny";
import { expect, naglowekKina, otworzWidok, scenariusz, test, WIDOKI } from "./pomoc";

// E12-6 (G12): tryb jasny i ciemny. Ciemny domyślny (bez atrybutu na <html>), jasny tylko
// z jawnego wyboru przełącznikiem w nagłówku sceny: formularz POST do `/motyw` zapisuje
// ciasteczko `motyw`, a serwer renderuje `<html data-motyw="jasny">` (bez skryptu i bez
// mignięcia ciemnego motywu). W trybie jasnym każda zakładka w każdym stanie danych przechodzi
// axe (WCAG 2.2 AA, w tym kontrast) bez naruszeń krytycznych i poważnych.

test.afterAll(async () => scenariusz("dane"));

async function wlaczJasny(page: Page, baseURL: string | undefined): Promise<void> {
  await page.context().addCookies([{ name: "motyw", value: "jasny", url: String(baseURL) }]);
}

async function ciasteczkoMotywu(page: Page): Promise<string | undefined> {
  return (await page.context().cookies()).find((c) => c.name === "motyw")?.value;
}

test("domyślnie ciemny: bez atrybutu, bez ciasteczka, przełącznik proponuje tryb jasny", async ({
  page,
}) => {
  await scenariusz("dane");
  await page.goto("/rynek");
  await expect(page.locator("html")).not.toHaveAttribute("data-motyw");
  expect(await ciasteczkoMotywu(page)).toBeUndefined();
  const przycisk = naglowekKina(page).getByTestId("przelacznik-motywu");
  await expect(przycisk).toHaveText("Tryb jasny");
  await expect(przycisk).toHaveAccessibleName("Przełącz na tryb jasny");
  // obok wyboru języka, w tej samej grupie ustawień sceny
  await expect(page.locator("#ustawienia-kina").getByTestId("przelacznik-motywu")).toBeVisible();
  await expect(page.locator("#ustawienia-kina").getByTestId("przelacznik-jezyka")).toBeVisible();
  await expect(page.locator('meta[name="theme-color"]')).toHaveAttribute("content", "#04060B");
});

test("przełącznik: jasny na tym samym adresie, po przeładowaniu i z powrotem ciemny", async ({
  page,
}) => {
  await scenariusz("dane");
  await page.goto("/metody");
  await naglowekKina(page).getByTestId("przelacznik-motywu").click();
  await expect(page.locator("html")).toHaveAttribute("data-motyw", "jasny");
  await expect(page).toHaveURL(/\/metody$/);
  expect(await ciasteczkoMotywu(page)).toBe("jasny");
  await expect(page.locator('meta[name="theme-color"]')).toHaveAttribute("content", "#F4F1EA");
  const przycisk = naglowekKina(page).getByTestId("przelacznik-motywu");
  await expect(przycisk).toHaveText("Tryb ciemny");
  // jasne tło strony i ciemny tekst (tokeny motyw-jasny), nie tylko atrybut
  const kolory = await page.evaluate(() => ({
    tlo: getComputedStyle(document.documentElement).backgroundColor,
    tekst: getComputedStyle(document.querySelector("h1") as Element).color,
  }));
  expect(kolory).toEqual({ tlo: "rgb(246, 244, 239)", tekst: expect.any(String) });
  const jasnosc = (rgb: string) =>
    (rgb.match(/\d+/g) ?? []).slice(0, 3).reduce((s, v) => s + Number(v), 0) / 3;
  expect(jasnosc(kolory.tekst)).toBeLessThan(80);

  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-motyw", "jasny");

  await przycisk.click();
  await expect(page.locator("html")).not.toHaveAttribute("data-motyw");
  await expect(page).toHaveURL(/\/metody$/);
  expect(await ciasteczkoMotywu(page)).toBe("ciemny");
  await expect(przycisk).toHaveText("Tryb jasny");
});

test("po angielsku: napisy przełącznika z messages/en.json", async ({ page, baseURL }) => {
  await scenariusz("dane");
  await page.context().addCookies([{ name: "jezyk", value: "en", url: String(baseURL) }]);
  await page.goto("/rynek");
  const przycisk = naglowekKina(page).getByTestId("przelacznik-motywu");
  await expect(przycisk).toHaveText("Light mode");
  await expect(przycisk).toHaveAccessibleName("Switch to light mode");
  await przycisk.click();
  await expect(page.locator("html")).toHaveAttribute("data-motyw", "jasny");
  await expect(przycisk).toHaveText("Dark mode");
});

test("bez mignięcia: HTML z serwera ma już tryb jasny i jasny pasek przeglądarki", async ({
  request,
}) => {
  await scenariusz("dane");
  const odp = await request.get("/rynek", { headers: { cookie: "motyw=jasny" } });
  const html = await odp.text();
  // atrybut w pierwszym znaczniku dokumentu: arkusz trybu jasnego działa od pierwszego
  // malowania, bez skryptu w <head>
  expect(html).toMatch(/^<!DOCTYPE html><html lang="pl" data-motyw="jasny">/);
  expect(html).toContain('<meta name="theme-color" content="#F4F1EA"/>');
  const ciemny = await (await request.get("/rynek")).text();
  expect(ciemny).toMatch(/^<!DOCTYPE html><html lang="pl">/);
  // nieznana wartość ciasteczka = ciemny
  const zla = await (await request.get("/rynek", { headers: { cookie: "motyw=rozowy" } })).text();
  expect(zla).toMatch(/^<!DOCTYPE html><html lang="pl">/);
});

test("arkusz jasny tylko w trybie jasnym: w <head> po arkuszach sceny, plik niezmienny", async ({
  request,
  page,
}) => {
  await scenariusz("dane");
  const jasny = await (await request.get("/rynek", { headers: { cookie: "motyw=jasny" } })).text();
  const glowa = jasny.slice(0, jasny.indexOf("</head>"));
  const link = `<link rel="stylesheet" href="${ARKUSZ_JASNY}"`;
  // w <head> z HTML serwera (blokuje malowanie jak arkusze sceny: bez mignięcia ciemnego),
  // po ostatnim arkuszu sceny (ta sama kaskada co przy imporcie w układzie)
  expect(glowa).toContain(link);
  expect(glowa.indexOf(link)).toBeGreaterThan(
    glowa.lastIndexOf('<link rel="stylesheet" href="/_next/'),
  );
  // tryb ciemny (także nieznana wartość ciasteczka) nie pobiera arkusza jasnego
  for (const cookie of [undefined, "motyw=ciemny", "motyw=rozowy"]) {
    const html = await (await request.get("/rynek", { headers: cookie ? { cookie } : {} })).text();
    expect(html, String(cookie)).not.toContain("/style/jasny-");
  }
  // ten sam plik w przeglądarce ciemnej: żadne żądanie po arkusz jasny
  const zadania: string[] = [];
  page.on("request", (r) => zadania.push(r.url()));
  await page.goto("/rynek");
  await expect(naglowekKina(page)).toBeVisible();
  expect(zadania.filter((u) => u.includes("/style/"))).toEqual([]);
  // skrót treści w nazwie: plik niezmienny, CSS z tego samego źródła (CSP `style-src 'self'`)
  const arkusz = await request.get(ARKUSZ_JASNY);
  expect(arkusz.status()).toBe(200);
  expect(arkusz.headers()["content-type"]).toContain("text/css");
  expect(arkusz.headers()["cache-control"]).toBe("public, max-age=31536000, immutable");
});

test("działa bez JavaScriptu (zwykły formularz)", async ({ browser, baseURL }) => {
  await scenariusz("dane");
  const kontekst = await browser.newContext({ baseURL, javaScriptEnabled: false });
  const page = await kontekst.newPage();
  await page.goto("/laboratorium");
  await page.getByTestId("przelacznik-motywu").first().click();
  await expect(page).toHaveURL(/\/laboratorium$/);
  await expect(page.locator("html")).toHaveAttribute("data-motyw", "jasny");
  await kontekst.close();
});

test("formularz z obcej strony nie zmienia trybu; powrót tylko na ten sam host", async ({
  request,
}) => {
  const obcy = await request.post("/motyw", {
    form: { motyw: "jasny" },
    headers: { origin: "https://obca.example", "sec-fetch-site": "cross-site" },
    maxRedirects: 0,
  });
  expect(obcy.status()).toBe(403);
  expect(obcy.headers()["set-cookie"]).toBeUndefined();
  const zObcymPowrotem = await request.post("/motyw", {
    form: { motyw: "jasny" },
    headers: { referer: "https://obca.example/phishing" },
    maxRedirects: 0,
  });
  expect(zObcymPowrotem.status()).toBe(303);
  expect(zObcymPowrotem.headers().location).toBe("/");
  expect(zObcymPowrotem.headers()["set-cookie"]).toContain("motyw=jasny");
});

for (const [plik, widok] of Object.entries(WIDOKI)) {
  for (const stan of widok.scenariusze) {
    test(`axe w trybie jasnym: ${plik} w stanie „${stan}”`, async ({ page, baseURL }) => {
      await wlaczJasny(page, baseURL);
      await otworzWidok(page, widok, stan);
      await expect(page.locator("html")).toHaveAttribute("data-motyw", "jasny");
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      const ladowanie = widok.ladowanieZ !== undefined;
      if (!ladowanie) await page.waitForLoadState("networkidle");
      // ten sam sposób co e2e/dostepnosc.spec.ts: stan od góry strony, po animacjach wejścia
      await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
      await expect
        .poll(() =>
          page.evaluate(
            () =>
              document
                .getAnimations()
                .filter(
                  (a) =>
                    a.effect?.getComputedTiming().iterations !== Infinity &&
                    a.playState !== "finished",
                ).length,
          ),
        )
        .toBe(0);
      const wynik = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"])
        .analyze();
      const powazne = wynik.violations
        .filter((v) => v.impact === "critical" || v.impact === "serious")
        .map(
          (v) =>
            `${v.id} (${v.impact}): ${v.nodes
              .map((n) => n.target.join(" "))
              .slice(0, 3)
              .join(" | ")}`,
        );
      expect(powazne, `${widok.adres} [${stan}], tryb jasny`).toEqual([]);
      expect(wynik.passes.length).toBeGreaterThan(15);
    });
  }
}
