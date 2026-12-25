import { mkdirSync } from "node:fs";
import path from "node:path";
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import {
  BEZ_LOGOWANIA,
  BTC,
  ETH,
  expect,
  PORADA,
  scenariusz,
  test,
  zadaniaApi,
  zaloguj,
  zapiszTekst,
} from "./pomoc";

// G12p2 (E12c, F-43): widoki AI i konta w stanach niezalogowany, zalogowany, limit
// wyczerpany, model językowy niedostępny (+ logowanie wyłączone i brak danych). W każdym
// stanie: baner porady (F-37), tekst widoku do kontroli języka E9 (scripts/web_text_check.py
// --ai) i, z `AI_AXE=1`, axe (0 naruszeń critical i serious, NF-06). Z `AI_ZRZUTY=1` zrzut
// całej strony trafia do docs/praca/gui/ai/ jako makieta wysokiej wierności stanu.

const ZRZUTY = path.join(__dirname, "..", "..", "..", "docs", "praca", "gui", "ai");

/** `zrzut`: false = bez makiety; lista testId = makieta tylko obszaru nowych sekcji (długie
 * strony, limit 500 kB na plik w pre-commit), od góry pierwszej do dołu ostatniej. */
async function stan(page: Page, nazwa: string, zrzut: boolean | string[] = true): Promise<void> {
  await page.waitForLoadState("networkidle");
  await expect(page.getByTestId("baner-porady")).toContainText(PORADA);
  await zapiszTekst(page, `ai-${nazwa}`);
  if (process.env.AI_AXE) {
    // axe ma widzieć stan końcowy, jak w dostepnosc.spec.ts: animacja wejścia liny agentów
    // (`lina-wejscie`, przezroczystość od 0, opóźnienie i · 60 ms) na wolnym runnerze macOS
    // trwała jeszcze w chwili sprawdzenia i dawała `color-contrast` dla `.lina__podpis`
    // (PR #251 i #272; audyt końcowy rozszerzenia, 10.12.2026)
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
      .map((v) => `${v.id} (${v.impact}): ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
    // lista naruszeń w pierwszej linii błędu: raport bramki pokazuje tylko ją (G12p2 na macOS
    // w PR #251 zgłosiła samo „aktywo-zalogowany”, a artefakt nie jest dostępny wszędzie)
    expect(powazne, `${nazwa}: ${powazne.join(" ; ")}`).toEqual([]);
    expect(wynik.passes.length).toBeGreaterThan(15);
  }
  if (process.env.AI_ZRZUTY && zrzut) {
    mkdirSync(ZRZUTY, { recursive: true });
    let clip: { x: number; y: number; width: number; height: number } | undefined;
    if (Array.isArray(zrzut)) {
      // współrzędne względem strony, nie okna (strona mogła być przewinięta odnośnikiem)
      await page.evaluate(() => window.scrollTo(0, 0));
      const gora = await page.getByTestId(zrzut[0] as string).boundingBox();
      const dol = await page.getByTestId(zrzut.at(-1) as string).boundingBox();
      if (!gora || !dol) throw new Error(`brak obszaru makiety ${zrzut.join(", ")}`);
      const y = Math.max(0, gora.y - 24);
      clip = { x: 0, y, width: 1440, height: Math.max(700, dol.y + dol.height + 24 - y) };
    }
    await page.screenshot({
      path: path.join(ZRZUTY, `${nazwa}.png`),
      fullPage: true,
      animations: "disabled",
      ...(clip ? { clip } : {}),
    });
  }
}

/** Wpisany tekst ma kolor i krój etykiety pola (sceny), a nie domyślne przeglądarki: pole
 * `textarea` bez `color: inherit` miało czarny tekst na ciemnym szkle i wyglądało, jakby nie
 * dało się w nim pisać (zgłoszenie właściciela 08.12.2026). */
async function tekstPolaWidoczny(page: Page, etykieta: string) {
  const styl = await page.getByLabel(etykieta).evaluate((pole) => {
    const label = document.querySelector(`label[for="${pole.id}"]`);
    if (!label) throw new Error(`brak etykiety pola ${pole.id}`);
    const a = getComputedStyle(pole);
    const b = getComputedStyle(label);
    return { pole: [a.color, a.fontFamily], etykieta: [b.color, b.fontFamily] };
  });
  expect(styl.pole, etykieta).toEqual(styl.etykieta);
}

async function zapytaj(page: Page, pytanie: string) {
  await expect(page.getByTestId("formularz-czatu")).toHaveAttribute("data-gotowy", "tak");
  await tekstPolaWidoczny(page, "Pytanie o rynek");
  await page.getByLabel("Pytanie o rynek").fill(pytanie);
  await page.getByRole("button", { name: "Zapytaj" }).click();
}

async function opisz(page: Page, zdanie: string) {
  await expect(page.getByTestId("formularz-generatora")).toHaveAttribute("data-gotowy", "tak");
  await tekstPolaWidoczny(page, "Opis strategii jednym zdaniem");
  await page.getByLabel("Opis strategii jednym zdaniem").fill(zdanie);
  await page.getByRole("button", { name: "Pokaż konfigurację" }).click();
}

test.beforeEach(async () => scenariusz("dane"));
test.afterAll(async () => scenariusz("dane"));

test.describe("„Dlaczego?” i ocena słowami (strona aktywa)", () => {
  test("niezalogowany: wykres SHAP, Narrator i Adwokat z odnośnikami do dowodów", async ({
    page,
  }) => {
    await page.goto(`/aktywa/${BTC}`);
    const shap = page.getByTestId("wyjasnienie-shap");
    await expect(shap.getByTestId("shap-logit").locator("tbody tr")).toHaveCount(6);
    await expect(shap.getByTestId("shap-log_return").locator("tbody tr")).toHaveCount(6);
    await expect(shap.getByTestId("shap-wiersz-ret_log_24h").first()).toContainText("▲");
    await expect(shap.getByTestId("shap-wiersz-vol_realized_24h")).toContainText("▼");
    const narrator = page.getByTestId("karta-narratora");
    await expect(narrator.getByRole("heading", { level: 3 })).toBeVisible();
    await expect(page.getByTestId("zrodlo-narratora")).toContainText("model językowy");
    // odnośnik zdania prowadzi do karty agenta, od którego jest dowód
    await narrator.getByRole("link", { name: "Trend", exact: true }).first().click();
    await expect(page).toHaveURL(/#agent-trend$/);
    await expect(page.getByTestId("karta-adwokata").getByRole("link")).toHaveCount(1);
    await stan(page, "aktywo-niezalogowany", ["sekcja-narracji", "sekcja-dlaczego"]);
  });

  test("zalogowany: te same treści (dane publiczne)", async ({ page }) => {
    await zaloguj(page);
    await page.goto(`/aktywa/${BTC}`);
    await expect(page.getByTestId("wyjasnienie-shap")).toBeVisible();
    await expect(page.getByTestId("karta-narratora")).toBeVisible();
    // widok jak dla niezalogowanego (dane publiczne): bez osobnej makiety
    await stan(page, "aktywo-zalogowany", false);
  });

  test("model językowy niedostępny: szablon platformy, napisany wprost", async ({ page }) => {
    await scenariusz("ai-niedostepne");
    await page.goto(`/aktywa/${BTC}`);
    await expect(page.getByTestId("zrodlo-narratora")).toContainText("szablon platformy");
    await expect(page.getByTestId("zrodlo-adwokata")).toContainText("szablon platformy");
    await stan(page, "aktywo-llm-niedostepny", ["sekcja-narracji", "sekcja-dlaczego"]);
  });

  test("brak wyjaśnienia i opisu: stany brak danych", async ({ page }) => {
    await page.goto(`/aktywa/${ETH}`);
    await expect(page.getByTestId("sekcja-dlaczego")).toContainText("Brak wyjaśnienia");
    await expect(page.getByTestId("sekcja-narracji")).toContainText("Brak opisu słowami");
    await stan(page, "aktywo-brak", ["sekcja-narracji", "sekcja-dlaczego"]);
  });

  test("API niedostępne: błąd w miejscu sekcji", async ({ page }) => {
    await scenariusz("blad");
    await page.goto(`/aktywa/${BTC}`);
    // przy awarii API strona aktywa pokazuje błąd danych aktywa (sekcje AI nie powstają)
    await expect(page.locator('[data-stan="blad"]').first()).toBeVisible();
  });
});

test.describe("czat (pytania o rynek)", () => {
  test("niezalogowany: zaproszenie do logowania, bez formularza", async ({ page }) => {
    await page.goto("/zapytaj");
    await expect(page.locator('[data-stan="niezalogowany"]')).toBeVisible();
    await expect(page.getByTestId("formularz-czatu")).toHaveCount(0);
    await stan(page, "czat-niezalogowany");
  });

  test("logowanie wyłączone na serwerze", async ({ page }) => {
    await page.goto(`${BEZ_LOGOWANIA}/zapytaj`);
    await expect(page.locator('[data-stan="logowanie-wylaczone"]')).toBeVisible();
    await stan(page, "czat-logowanie-wylaczone");
  });

  test("zalogowany: odpowiedź z krokami agenta i dowodami; wiedza ogólna; odmowa poza zakresem", async ({
    page,
  }) => {
    await zaloguj(page);
    await page.goto("/zapytaj");
    await zapytaj(page, "Jak wygląda ocena BTC?");
    const w = page.getByTestId("wymiana").first();
    await expect(w).toHaveAttribute("data-status", "answered");
    await w.getByText(/Kroki agenta/).click();
    await expect(w.getByTestId("kroki-agenta").locator("li")).toHaveCount(2);
    await expect(w.getByTestId("kroki-agenta")).toContainText("Ocena aktywa (BTC)");
    await expect(w.getByRole("link", { name: /BTC/ }).first()).toHaveAttribute(
      "href",
      `/aktywa/${BTC}#agenci-tytul`,
    );
    await stan(page, "czat-zalogowany");
    // pojęcie ze świata kryptowalut: odpowiedź z wiedzy ogólnej z własną etykietą
    await zapytaj(page, "Co to jest stablecoin?");
    const ogolna = page.getByTestId("wymiana").first();
    await expect(ogolna).toHaveAttribute("data-zrodlo", "general");
    await expect(ogolna).toContainText("Wiedza ogólna");
    await expect(ogolna.getByTestId("kroki-agenta")).toHaveCount(0);
    await expect(page.getByTestId("wymiana")).toHaveCount(2);
    await zapytaj(page, "Czy kupić teraz BTC?");
    const odmowa = page.getByTestId("wymiana").first();
    await expect(odmowa).toHaveAttribute("data-status", "declined");
    await expect(odmowa).toContainText("Czat odpowiada na pytania o rynek i ceny");
    await expect(odmowa).toContainText("„Co to jest stablecoin?”");
    await expect(page.getByTestId("wymiana")).toHaveCount(3);
    await stan(page, "czat-odmowa");
  });

  test("pamięć rozmowy: token z odpowiedzi wraca z następnym pytaniem, „Nowa rozmowa” go zeruje", async ({
    page,
  }) => {
    await scenariusz("czat-pamiec");
    await zaloguj(page);
    await page.goto("/zapytaj");
    await expect(page.getByRole("button", { name: "Nowa rozmowa" })).toHaveCount(0);
    await zapytaj(page, "Jak wygląda ocena BTC?");
    await expect(page.getByTestId("wymiana").first()).toContainText("[pamięć: brak]");
    const nowa = page.getByRole("button", { name: "Nowa rozmowa" });
    await expect(nowa).toHaveAttribute("data-pamiec", "jest");
    await zapytaj(page, "A Ethereum?");
    await expect(page.getByTestId("wymiana").first()).toContainText("[pamięć: tura1.");
    await expect(page.getByTestId("wymiana")).toHaveCount(2);
    // bez localStorage i sessionStorage: token żyje tylko w stanie formularza
    const magazyn = await page.evaluate(() =>
      JSON.stringify({ ...localStorage, ...sessionStorage }),
    );
    expect(magazyn).not.toContain("tura");
    await nowa.click();
    await expect(page.getByTestId("wymiana")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Nowa rozmowa" })).toHaveCount(0);
    await zapytaj(page, "Jak wygląda ocena ETH?");
    await expect(page.getByTestId("wymiana").first()).toContainText("[pamięć: brak]");
  });

  test("limit wyczerpany: 429 z Retry-After jako czas do kolejnego pytania", async ({ page }) => {
    await zaloguj(page);
    await scenariusz("ai-limit");
    await page.goto("/zapytaj");
    await zapytaj(page, "Jak wygląda ocena BTC?");
    await expect(page.locator('[data-stan="limit"]')).toContainText(
      "Limit pytań jest wyczerpany. Kolejne pytanie za 2 min.",
    );
    await expect(page.getByTestId("wymiana")).toHaveCount(0);
    await stan(page, "czat-limit");
  });

  test("model językowy niedostępny: komunikat zamiast odpowiedzi", async ({ page }) => {
    await zaloguj(page);
    await scenariusz("ai-niedostepne");
    await page.goto("/zapytaj");
    await zapytaj(page, "Jak wygląda ocena BTC?");
    const w = page.getByTestId("wymiana").first();
    await expect(w).toHaveAttribute("data-status", "unavailable");
    await expect(w).toContainText("Funkcja AI niedostępna");
    await stan(page, "czat-llm-niedostepny");
  });
});

test.describe("generator strategii (laboratorium)", () => {
  test("niezalogowany: formularz testu działa, opis słowami po zalogowaniu", async ({ page }) => {
    await page.goto("/laboratorium");
    await expect(
      page.getByTestId("sekcja-generatora").locator('[data-stan="niezalogowany"]'),
    ).toBeVisible();
    await expect(page.getByTestId("formularz-strategii")).toBeVisible();
    await stan(page, "generator-niezalogowany");
  });

  test("zalogowany: podgląd, test dopiero po potwierdzeniu", async ({ page }) => {
    await zaloguj(page);
    await page.goto("/laboratorium");
    await opisz(page, "EMA 20 i 50 na ETH przez ostatni rok, stop loss 5%");
    const podglad = page.getByTestId("podglad-szkicu");
    await expect(podglad).toContainText("ETH");
    await expect(podglad).toContainText("20 / 50 świec 1 h");
    await expect(podglad).toContainText("5,00%");
    await expect(page.getByTestId("wartosci-domyslne")).toContainText("kapitał początkowy");
    // podgląd nie uruchomił testu
    expect((await zadaniaApi()).filter((z) => z.sciezka === "/v1/backtests")).toHaveLength(0);
    await stan(page, "generator-podglad");
    await podglad.getByRole("button", { name: "Uruchom test z tą konfiguracją" }).click();
    await expect(podglad.getByTestId("wyniki-testu")).toBeVisible();
    const testy = (await zadaniaApi()).filter((z) => z.sciezka === "/v1/backtests");
    expect(testy).toHaveLength(1);
    expect(testy[0]?.cialo).toMatchObject({
      asset_id: ETH,
      strategy: { type: "ema_cross", fast: 20, slow: 50, stop_loss: 0.05 },
    });
    await stan(page, "generator-wynik", ["sekcja-generatora"]);
    // pomysł opisany zdaniem trafia na konto papierowe z konfiguracją wyniku (Mózg AI, BA7);
    // wynik atrapy jest stały, zgodność z prawdziwym API sprawdza `test_api_paper.py`
    const papier = podglad.getByTestId("konto-papierowe-generator");
    await papier.getByRole("button", { name: "Włącz na koncie papierowym" }).click();
    await expect(papier.locator('[data-stan="ok"]')).toContainText("wirtualne");
    const konta = (await zadaniaApi()).filter((z) => z.sciezka === "/v1/me/paper-accounts");
    expect(konta).toHaveLength(1);
    expect(konta[0]?.cialo).toMatchObject({
      request: { strategy: { type: "ema_cross", fast: 20, slow: 50 } },
    });
  });

  test("okres spoza listy: podgląd mówi, że test liczy okres domyślny", async ({ page }) => {
    await zaloguj(page);
    await page.goto("/laboratorium");
    await opisz(page, "EMA 20 i 50 na ETH przez 45 dni, stop loss 5%");
    const podglad = page.getByTestId("podglad-szkicu");
    await expect(podglad).toBeVisible();
    await expect(page.getByTestId("okres-pominiety")).toContainText("„45 dni”");
    await expect(page.getByTestId("okres-pominiety")).toContainText("okres domyślny");
    await expect(page.getByTestId("wartosci-domyslne")).toContainText(/okres/i);
  });

  test("zalogowany: parametry poza zakresem i odmowa bez podglądu", async ({ page }) => {
    await zaloguj(page);
    await page.goto("/laboratorium");
    await opisz(page, "EMA 20 i 5000 na BTC");
    await expect(page.getByTestId("szkic-bez-podgladu")).toHaveAttribute("data-status", "invalid");
    await expect(page.getByTestId("szkic-bez-podgladu")).toContainText("wolna EMA");
    await stan(page, "generator-poza-zakresem");
    await opisz(page, "Czy kupić BTC?");
    await expect(page.getByTestId("szkic-bez-podgladu")).toHaveAttribute("data-status", "declined");
    await expect(page.getByTestId("podglad-szkicu")).toHaveCount(0);
  });

  test("limit wyczerpany", async ({ page }) => {
    await zaloguj(page);
    await scenariusz("ai-limit");
    await page.goto("/laboratorium");
    await opisz(page, "EMA 20 i 50 na ETH");
    await expect(page.locator('[data-stan="limit"]')).toContainText(
      "Limit opisów strategii jest wyczerpany. Kolejny opis za 2 min.",
    );
    await stan(page, "generator-limit");
  });

  test("model językowy niedostępny", async ({ page }) => {
    await zaloguj(page);
    await scenariusz("ai-niedostepne");
    await page.goto("/laboratorium");
    await opisz(page, "EMA 20 i 50 na ETH");
    await expect(page.getByTestId("szkic-bez-podgladu")).toHaveAttribute(
      "data-status",
      "unavailable",
    );
    await stan(page, "generator-llm-niedostepny");
  });
});

test.describe("konto", () => {
  test("niezalogowany", async ({ page }) => {
    await page.goto("/konto");
    await expect(page.locator('[data-stan="gosc"]')).toBeVisible();
    await stan(page, "konto-niezalogowany");
  });

  test("zalogowany", async ({ page }) => {
    await zaloguj(page);
    await stan(page, "konto-zalogowany");
  });

  test("logowanie wyłączone", async ({ page }) => {
    await page.goto(`${BEZ_LOGOWANIA}/konto`);
    await expect(page.getByRole("button", { name: "Zaloguj przez Google" })).toBeDisabled();
    await stan(page, "konto-logowanie-wylaczone");
  });
});
