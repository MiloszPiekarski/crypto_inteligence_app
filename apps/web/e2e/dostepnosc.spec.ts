import AxeBuilder from "@axe-core/playwright";
import type { Locator, Page } from "@playwright/test";
import {
  BTC,
  expect,
  gotowyWidok,
  naglowekKina,
  otworzLaboratorium,
  otworzWidok,
  scenariusz,
  test,
  WIDOKI,
  zadaniaApi,
} from "./pomoc";

test.afterAll(async () => scenariusz("dane"));

/** axe (WCAG 2.2 A i AA): zero naruszeń krytycznych i poważnych (NF-06, G12p). */
async function sprawdz(page: Page, opis: string, ladowanie = false): Promise<void> {
  // animacje wejścia zmieniają przezroczystość i pozycję: axe ma widzieć stan końcowy,
  // także dla sekcji dosłanych strumieniem po pierwszym nagłówku (w stanie ładowania nie
  // czekamy na koniec strumienia, bo szkielet by zniknął)
  if (!ladowanie) await page.waitForLoadState("networkidle");
  // Przypięty nagłówek sceny (od #501) zakrywa to, co akurat jest pod nim, a Playwright po
  // `fill`/`click` zostawia stronę w przypadkowej pozycji: axe zgłaszał wtedy pole formularza
  // jako zasłonięte (`target-size`, raz tak, raz nie). Sprawdzamy stan od góry strony, gdzie
  // nagłówek niczego nie zakrywa; fokus z klawiatury pod nagłówkiem sprawdza osobny test
  // (WCAG 2.4.11, „fokus niezasłonięty”).
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
  await expect
    .poll(() =>
      page.evaluate(
        () =>
          document
            .getAnimations()
            .filter(
              (a) =>
                a.effect?.getComputedTiming().iterations !== Infinity && a.playState !== "finished",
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
  expect(powazne, opis).toEqual([]);
  expect(wynik.passes.length, `${opis}: axe nic nie sprawdził`).toBeGreaterThan(15);
}

for (const [plik, widok] of Object.entries(WIDOKI)) {
  for (const stan of widok.scenariusze) {
    test(`axe: ${plik} w stanie „${stan}”`, async ({ page }) => {
      await otworzWidok(page, widok, stan);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await sprawdz(page, `${widok.adres} [${stan}]`, widok.ladowanieZ !== undefined);
      if (widok.ladowanieZ) {
        // kontrola dotyczyła szkieletu, nie gotowej strony
        await expect(page.locator('[data-stan="ladowanie"]').first()).toBeVisible();
      }
    });
  }
}

test("axe: strona aktywa z rozwiniętymi szczegółami i podpowiedzią", async ({ page }) => {
  await scenariusz("dane");
  await page.goto(`/aktywa/${BTC}?interwal=1d`);
  await page.getByTestId("agent-trend").getByText("Na czym opiera się ta ocena").click();
  await page.getByTestId("agent-trend").getByText("Szczegóły techniczne").click();
  await page.getByText("Pokaż dane (ostatnie 24 świece)").click();
  await page.getByRole("button", { name: "Wyjaśnienie" }).first().focus();
  await expect(page.getByRole("tooltip").first()).toBeVisible();
  await sprawdz(page, "aktywo rozwinięte");
});

test("axe: Laboratorium z wynikiem, z błędami formularza i z błędem API", async ({ page }) => {
  await scenariusz("dane");
  await otworzLaboratorium(page);
  await page.getByLabel("Przecięcie EMA").check();
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  await expect(page.getByTestId("wyniki-testu")).toBeVisible();
  await sprawdz(page, "laboratorium wynik");
  await page.getByLabel("EMA szybka").fill("abc");
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  await expect(page.getByText("Liczba całkowita od 2 do 500.")).toBeVisible();
  await sprawdz(page, "laboratorium błędy pól");
  await scenariusz("backtest-blad");
  await page.getByLabel("EMA szybka").fill("20");
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  await expect(page.locator('[data-stan="blad"]')).toBeVisible();
  await sprawdz(page, "laboratorium błąd API");
});

test("axe: Metody z danymi na żywo i rozwiniętymi tabelami", async ({ page }) => {
  await scenariusz("dane");
  await page.goto("/metody?zrodlo=zywo&agent=ml_forecaster");
  await page.getByText("Pokaż dane (tabela koszyków)").click();
  await page.getByText("Pokaż dane (Brier dziennie)").click();
  await sprawdz(page, "metody na żywo");
});

test("klawiatura: pominięcie nawigacji, fokus widoczny, wiersz tabeli dostępny", async ({
  page,
}) => {
  await scenariusz("dane");
  await page.goto("/rynek");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Przejdź do treści" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#tresc$/);
  const link = page.getByTestId("tabela-przegladu").getByRole("link", { name: /^BTC/ });
  await link.focus();
  const obwodka = await link.evaluate((el) => getComputedStyle(el).outlineStyle);
  expect(obwodka).not.toBe("none");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(new RegExp(`/aktywa/${BTC}$`));
});

/** Naciska Tab (albo Shift+Tab: `wstecz`), aż fokus trafi na element (tylko klawiatura, bez
 * `focus()` i myszy). Do nagłówka sceny wstecz: Firefox po końcu strony oddaje fokus
 * interfejsowi przeglądarki i nie wraca na początek (G12, E12-8). */
async function tabDo(page: Page, cel: Locator, maks = 250, wstecz = false): Promise<void> {
  // Przy każdym Tab kontrolujemy rzeczywisty fokus. Przeszukiwanie całego
  // drzewa dostępności powtarzamy tylko po wymianie celu przez React.
  let element = await cel.evaluateHandle((el) => el);
  try {
    for (let i = 0; i <= maks; i++) {
      const stan = await element.evaluate((el) =>
        el.isConnected ? el === document.activeElement : null,
      );
      if (stan) return;
      if (stan === null) {
        await element.dispose();
        element = await cel.evaluateHandle((el) => el);
        if (await element.evaluate((el) => el === document.activeElement)) return;
      }
      if (i < maks) await page.keyboard.press(wstecz ? "Shift+Tab" : "Tab");
    }
  } finally {
    await element.dispose();
  }
  const fokus = await page.evaluate(() => {
    const e = document.activeElement;
    return e ? `${e.tagName.toLowerCase()} „${(e.textContent ?? "").trim().slice(0, 40)}”` : "brak";
  });
  throw new Error(`element nieosiągalny klawiszem Tab w ${maks} krokach: ${cel} (fokus: ${fokus})`);
}

test("klawiatura: zadania Z1–Z4 i backtest bez myszy (U9)", async ({ page }) => {
  // drugi audyt E12b, U9: wcześniej klawiatura była sprawdzana tylko na przeglądzie
  // Limit 240 s (24.12.2026, było 120): ok. 200 naciśnięć Tab na cięższym od #501 panelu.
  // Bez obciążenia 24–29 s, przy procesorze przeglądarki wolniejszym 4 razy 67 s, a na wolnym
  // runnerze CI ponad 120 s. Kryterium U9 to liczba kroków (`maks` w tabDo), nie czas.
  test.setTimeout(240_000);
  await scenariusz("dane");
  await page.goto("/rynek");
  await page.waitForLoadState("networkidle");
  // Z1: przegląd → wiersz BTC
  const btc = page.getByTestId("tabela-przegladu").getByRole("link", { name: /^BTC/ });
  await tabDo(page, btc);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(new RegExp(`/aktywa/${BTC}$`));
  await page.waitForLoadState("networkidle");
  // E12d: w czasie lotu sceny (ok. 1,4 s) treść jest `inert`; Tab chodzi wtedy tylko po
  // nagłówku i stopce, więc limit kroków liczymy od chwili, gdy zakładka stoi
  await gotowyWidok(page);
  // Z3: interwał wykresu 4h, potem ryzyko i scenariusze na tej samej stronie
  const interwal = page.getByRole("link", { name: "4h", exact: true });
  await tabDo(page, interwal);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/interwal=4h$/);
  await expect(page.getByRole("link", { name: "4h", exact: true })).toHaveAttribute(
    "aria-current",
    "true",
  );
  await expect(page.getByTestId("pasek-ryzyka")).toBeVisible();
  // Z2: „Na czym opiera się ta ocena” agenta Trend rozwijane klawiszem Enter
  const trend = page.getByTestId("agent-trend");
  await tabDo(page, trend.locator("summary", { hasText: "Na czym opiera się ta ocena" }));
  await page.keyboard.press("Enter");
  await expect(trend.getByText("Siła trendu (ADX 14, skala 0–100)")).toBeVisible();
  // Z4: Laboratorium z nawigacji, strategia strzałką, test klawiszem Enter
  // zakładka w nawigacji sceny: „Laboratorium strategii” (poprawki interfejsu 10.12.2026)
  const menu = naglowekKina(page).getByRole("button", { name: "Menu", exact: true });
  if (await menu.isVisible()) {
    await tabDo(page, menu, 250, true);
    await page.keyboard.press("Enter");
  }
  await tabDo(
    page,
    naglowekKina(page).getByRole("link", { name: /Laboratorium strategii$/ }),
    250,
    !(await menu.isVisible()),
  );
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("formularz-strategii")).toHaveAttribute("data-gotowy", "tak");
  await gotowyWidok(page);
  await tabDo(page, page.getByLabel("Kup i trzymaj"));
  await page.keyboard.press("ArrowDown");
  await expect(page.getByLabel("Przecięcie EMA")).toBeChecked();
  await tabDo(page, page.getByRole("button", { name: "Uruchom test na historii" }));
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("wyniki-testu")).toBeVisible();
  const zadanie = (await zadaniaApi()).find((z) => z.metoda === "POST");
  expect(zadanie?.cialo).toMatchObject({ strategy: { type: "ema_cross" } });
  await sprawdz(page, "laboratorium po pracy samą klawiaturą");
});

test("fokus z klawiatury w treści nie chowa się pod przypiętym nagłówkiem (WCAG 2.4.11)", async ({
  page,
}) => {
  await scenariusz("dane");
  await otworzLaboratorium(page);
  await page.getByLabel("Przecięcie EMA").check();
  // w górę formularza (Shift+Tab): przeglądarka przewija wtedy fokus do górnej krawędzi,
  // tam, gdzie leży nagłówek; w dół fokus trafia do dolnej krawędzi
  await page.getByRole("button", { name: "Uruchom test na historii" }).focus();
  const zasloniete: string[] = [];
  for (let i = 0; i < 14; i++) {
    await page.keyboard.press("Shift+Tab");
    const wynik = await page.evaluate(() => {
      const a = document.activeElement as HTMLElement | null;
      // tylko treść zakładki (elementy samego nagłówka są w nim, nie pod nim)
      if (!a?.closest("#kino-tresc")) return null;
      const dol = document.querySelector(".kino-naglowek")?.getBoundingClientRect().bottom ?? 0;
      const gora = a.getBoundingClientRect().top;
      // choćby część elementu pod nagłówkiem = zasłonięty fokus
      return gora < dol
        ? `${a.tagName.toLowerCase()}#${a.id} „${(a.getAttribute("aria-label") ?? a.textContent ?? "").trim().slice(0, 30)}” (góra ${Math.round(gora)} px, nagłówek do ${Math.round(dol)} px)`
        : null;
    });
    if (wynik) zasloniete.push(wynik);
  }
  expect(zasloniete).toEqual([]);
});

test("odstęp przewijania = wysokość przypiętego nagłówka; na telefonie nagłówek nie jest przypięty", async ({
  page,
}) => {
  await scenariusz("dane");
  const odstep = () =>
    page.evaluate(() => ({
      odstep: getComputedStyle(document.documentElement).scrollPaddingTop,
      naglowek: document.querySelector<HTMLElement>(".kino-naglowek")?.offsetHeight ?? 0,
      pozycja: getComputedStyle(document.querySelector(".kino-naglowek") as Element).position,
    }));
  // najpierw komputer także w projektach telefonów (Pixel 7, iPhone 15 startują wąsko)
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/rynek");
  await expect.poll(async () => (await odstep()).odstep).not.toBe("12px");
  const komputer = await odstep();
  expect(komputer.pozycja).toBe("sticky");
  expect(komputer.odstep).toBe(`${komputer.naglowek + 12}px`);
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(async () => (await odstep()).odstep).toBe("12px");
  expect((await odstep()).pozycja).toBe("relative");
});
