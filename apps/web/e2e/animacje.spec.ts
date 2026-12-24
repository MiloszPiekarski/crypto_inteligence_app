import type { Page } from "@playwright/test";
import { BTC, expect, przewinDoWykresow, scenariusz, test } from "./pomoc";

// D6: animacje wejścia jednorazowe, razem z opóźnieniem najwyżej 1,5 s; w pętli tylko koza
// w karcie reżimu (nogi, drżenie) i szkielet ładowania; przełącznik „Animacje” wyłącza
// wszystko, także ECharts (drugi audyt E12b, U5: moneta kręciła się 3,2 s i nic tego nie
// sprawdzało).
const LIMIT_MS = 1500;
const W_PETLI = /\b(koza__nogi|koza__cialo|szkielet)\b/;
const STRONY = ["/rynek", `/aktywa/${BTC}`, "/metody"];

type Animacja = { nazwa: string; klasa: string; koniec: number | null };

async function animacje(page: Page): Promise<Animacja[]> {
  return page.evaluate(() =>
    document.getAnimations().map((a) => {
      const efekt = a.effect as KeyframeEffect | null;
      const cel = efekt?.target as Element | null | undefined;
      const koniec = Number(efekt?.getComputedTiming().endTime ?? 0);
      return {
        nazwa: "animationName" in a ? String(a.animationName) : a.constructor.name,
        klasa: cel?.getAttribute("class") ?? "",
        koniec: Number.isFinite(koniec) ? koniec : null,
      };
    }),
  );
}

test.afterAll(async () => scenariusz("dane"));

test("animacje wejścia najwyżej 1,5 s, w pętli tylko koza reżimu i szkielet (D6)", async ({
  page,
}) => {
  await scenariusz("dane");
  const widziane = new Set<string>();
  let kropkiLiny = 0;
  for (const adres of STRONY) {
    await page.goto(adres);
    kropkiLiny += await page.locator(".lina__kropka").count();
    // od razu po wejściu (jednorazowe animacje wejścia jeszcze trwają) i po `networkidle`:
    // ECharts i tła innych zakładek wczytują się po pierwszym malowaniu (E12-10), więc
    // `networkidle` przychodzi, gdy animacje wejścia już się skończyły
    const zaraz = await animacje(page);
    await page.waitForLoadState("networkidle");
    for (const a of [...zaraz, ...(await animacje(page))]) {
      widziane.add(a.nazwa);
      if (a.koniec === null) {
        expect(a.klasa, `animacja w pętli ${a.nazwa} na ${adres}`).toMatch(W_PETLI);
      } else {
        expect(a.koniec, `${a.nazwa} (${a.klasa}) na ${adres}`).toBeLessThanOrEqual(LIMIT_MS);
      }
    }
  }
  // kontrola ma sens tylko, gdy animacje naprawdę były na stronach (E12d: grań 3D ze słupkami
  // „wzrost-slupka” i wyścig kóz „bieg” zastąpiła scena; ich ruch rysują cząstki WebGL, nie CSS)
  // Od S26 (recenzja S26, B1) lina rysuje kropki tylko modeli z potwierdzoną przewagą; w danych
  // atrapy żaden jej nie ma, więc wejście kropek (`lina-wejscie`) sprawdzamy, gdy kropki są.
  expect(widziane, "rzut").toContain("rzut");
  if (kropkiLiny > 0) expect(widziane, "lina-wejscie").toContain("lina-wejscie");
  const wykresy = page.locator("[data-animacja]");
  await page.goto(`/aktywa/${BTC}`);
  await przewinDoWykresow(page);
  await expect(wykresy.first()).toHaveAttribute("data-animacja", "true");
});

test("przełącznik „Animacje” wyłącza animacje CSS i ECharts na każdej stronie", async ({
  page,
}) => {
  await scenariusz("dane");
  await page.goto(`/aktywa/${BTC}`);
  await page.getByRole("button", { name: /^Animacje:/ }).click();
  await expect(page.getByRole("button", { name: /^Animacje:/ })).toHaveText("Animacje: wyłączone");
  for (const adres of STRONY) {
    await page.goto(adres);
    await page.waitForLoadState("networkidle");
    expect(await animacje(page), adres).toEqual([]);
  }
  await page.goto(`/aktywa/${BTC}`);
  await przewinDoWykresow(page);
  const wykresy = page.locator("[data-animacja]");
  // wykresy ECharts rysują się po przewinięciu do nich (components/useBlisko.ts); zapas stożka
  // w scenie z WebGL jest ukryty i nienarysowany, więc liczą się wykresy widoczne
  await expect(wykresy.first()).toBeAttached();
  for (const el of await wykresy.all()) await expect(el).toHaveAttribute("data-animacja", "false");
});
