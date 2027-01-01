import type { Page } from "@playwright/test";
import {
  BTC,
  expect,
  gotowyWidok,
  naglowekKina,
  otworzWidok,
  PRZEJSCIE,
  scenariusz,
  test,
  WIDOKI,
  type Widok,
  zadaniaApi,
  zapiszTekst,
} from "./pomoc";

test.afterAll(async () => scenariusz("dane"));

test("braki części danych: przegląd", async ({ page }) => {
  await scenariusz("braki");
  await page.goto("/rynek");
  const wiersze = page.getByTestId("tabela-przegladu").locator("tbody tr");
  await expect(wiersze.filter({ hasText: "brak danych" })).toHaveCount(1);
  await expect(wiersze.filter({ hasText: "nieaktualne" })).toHaveClass(/wiersz--wyszarzony/);
  await expect(wiersze.filter({ hasText: "Nie ma oceny łącznej z ostatnich 2 h." })).toHaveCount(1);
  await expect(page.getByTestId("karta-jakosc")).toContainText("18/20");
  // E12d: grań sceny `gran-zmian` zamiast `gran-rynku`
  await expect(page.getByTestId("gran-zmian")).toContainText(
    "Pary bez danych o zmianie (poza wykresem): 1.",
  );
  await zapiszTekst(page, "stan-braki-przeglad");
});

test("braki części danych: strona aktywa", async ({ page }) => {
  await scenariusz("braki");
  await page.goto(`/aktywa/${BTC}`);
  await expect(page.getByTestId("agent-historical")).toContainText("Brak aktualnego dowodu");
  await expect(page.getByTestId("agent-historical")).toContainText(
    /Ostatni dowód: \d{2}\.\d{2}\.\d{4}, \d{2}:00 GMT-8, wygasł\./,
  );
  await expect(page.getByTestId("agent-historical")).not.toContainText("71%");
  await expect(page.getByTestId("adnotacja-brak-agenta")).toHaveText(
    "Ocena bez agenta: Historyczny (analogie) (brak dowodu)",
  );
  await expect(page.getByTestId("karta-oceny")).toContainText("4 z 5");
  await expect(page.getByTestId("komunikaty")).toContainText(
    "Ocena bez agenta: Historyczny (analogie) (brak dowodu).",
  );
  await expect(page.getByText("Brak możliwych cen dla tego aktywa")).toBeVisible();
  await expect(page.getByTestId("stozek")).toHaveCount(0);
  await expect(page.getByTestId("luki").getByRole("listitem")).toHaveText(
    /brak danych .+ GMT-8 – .+ GMT-8 \(szary pas na wykresie, brakujące świece: 3\)/,
  );
  await expect(page.getByTestId("lina-agentow")).not.toContainText("Historyczny");
  await zapiszTekst(page, "stan-braki-aktywo");
});

test("brak wszystkich danych", async ({ page }) => {
  await scenariusz("pusto");
  await page.goto("/rynek");
  // dwa stany „brak danych”: rynek i wiadomości (E12-4, osobne źródło danych)
  const braki = page.locator('[data-stan="brak-danych"]');
  await expect(braki).toHaveCount(2);
  await expect(braki.first()).toContainText("Brak danych rynkowych");
  await expect(page.getByTestId("wiadomosci").locator('[data-stan="brak-danych"]')).toContainText(
    "Brak wiadomości",
  );
  await expect(page.getByTestId("tabela-przegladu")).toHaveCount(0);
  await expect(page.getByTestId("czas-danych")).toHaveText("Dane: brak");
  await zapiszTekst(page, "stan-pusto-przeglad");

  await page.goto(`/aktywa/${BTC}`);
  await expect(page.getByTestId("karta-oceny")).toContainText("Brak aktualnej oceny");
  await expect(page.getByTestId("pasek-ryzyka")).toContainText("Brak oceny ryzyka");
  await expect(
    page.getByText("Dla tego aktywa nie ma jeszcze świec w wybranym interwale."),
  ).toBeVisible();
  await expect(page.getByTestId("agent-trend")).toContainText("Brak dowodu");
  await expect(page.getByText("Cena chwilowo niedostępna")).toBeVisible();
  await zapiszTekst(page, "stan-pusto-aktywo");

  await page.goto("/metody?zrodlo=zywo");
  await expect(page.locator('[data-stan="brak-danych"]')).toContainText(
    "Pierwsze prognozy zostaną rozliczone po 24 h od uruchomienia.",
  );
  await expect(page.getByTestId("tabela-metod")).toHaveCount(0);
  await zapiszTekst(page, "stan-pusto-metody");
});

test("agent z za małą liczbą rozliczonych prognoz", async ({ page }) => {
  await scenariusz("braki");
  await page.goto("/metody?zrodlo=zywo");
  await expect(page.getByTestId("tabela-metod").getByRole("row", { name: /^Trend/ })).toContainText(
    "za mało sprawdzonych prognoz (12 z 30)",
  );
  // E12d: przyrząd stacji kalibracji zamiast wyścigu
  await expect(page.getByTestId("przyrzad-stacji")).toContainText("za mało prognoz (12 z 30)");
  await zapiszTekst(page, "stan-braki-metody");
});

// Prawdziwe API przy ocenie starszej niż 2 h odpowiada 404 (przegląd: `assessment: null`),
// a nie starą oceną z kodem 200 (drugi audyt E12b, U2); tak samo atrapa.
test("ocena starsza niż 2 h nie jest pokazana jako aktualna", async ({ page }) => {
  await scenariusz("ocena-stara");
  await page.goto(`/aktywa/${BTC}`);
  const ocena = page.getByTestId("karta-oceny");
  await expect(ocena).toContainText("Brak aktualnej oceny");
  await expect(ocena).toContainText(
    "Nie ma oceny łącznej z ostatnich 2 h. Starszej oceny nie pokazujemy jako aktualnej.",
  );
  await expect(ocena).not.toContainText("52%");
  await expect(page.locator('[data-stan="blad"]')).toHaveCount(0);
  await expect(page.getByTestId("pasek-ryzyka")).toContainText("Brak oceny ryzyka");
  await expect(page.getByTestId("komunikaty")).toHaveCount(0);
  await expect(page.getByTestId("stozek")).toHaveCount(0);
  await page.goto("/rynek");
  await expect(page.getByTestId("karta-ryzyko")).toContainText("brak aktualnych ocen");
  await expect(page.getByTestId("tabela-przegladu").getByText("52%")).toHaveCount(0);
  await zapiszTekst(page, "stan-ocena-stara");
});

test("błąd API: komunikat z RFC 9457 w miejscu sekcji i ponowienie", async ({ page }) => {
  await scenariusz("blad");
  for (const adres of ["/", `/aktywa/${BTC}`, "/laboratorium", "/metody"]) {
    await page.goto(adres);
    const blad = page.locator('[data-stan="blad"]').first();
    await expect(blad).toContainText("Usługa chwilowo niedostępna");
    await expect(blad).toContainText("Dane rynkowe są chwilowo niedostępne.");
  }
  await zapiszTekst(page, "stan-blad");
  await page.goto("/rynek");
  await scenariusz("dane");
  await page.getByRole("button", { name: "Spróbuj ponownie" }).click();
  await expect(page.getByTestId("tabela-przegladu")).toBeVisible();
});

/** Napis sceny „Wczytywanie zakładki…” widać (scena czeka na stronę przy wolnym API). */
async function widacCzekanie(page: Page): Promise<void> {
  await expect
    .poll(
      () =>
        page.evaluate(() => {
          const napis = document.querySelector<HTMLElement>(".kino-czekanie");
          return (
            !!napis &&
            getComputedStyle(napis).display !== "none" &&
            Number(getComputedStyle(napis).opacity) > 0.5
          );
        }),
      { timeout: 5_000 },
    )
    .toBe(true);
}

// E12-10 (G12): zakładki tej sceny nie mają `loading.tsx` (szkielet za granicą Suspense
// opóźniał LCP; decyzja w spojnosc.md, zasada 7). Przy wolnym API scena chowa starą treść,
// pokazuje „Wczytywanie zakładki…” i oznacza obszar zakładek `aria-busy` do przyjścia strony.
test("ładowanie: scena czeka z napisem i aria-busy, zanim przyjdą dane", async ({ page }) => {
  await scenariusz("dane");
  await page.goto("/metody");
  await scenariusz("wolno");
  await naglowekKina(page)
    .getByRole("link", { name: /Przegląd rynku$/ })
    .click();
  await expect(page.locator("#kino-tresc")).toHaveAttribute("aria-busy", "true");
  await widacCzekanie(page);
  await expect(page.getByTestId("baner-porady")).toBeVisible();
  // tekst stanu ładowania przeglądu do kontroli języka (U9, `scripts/web_text_check.py`)
  await zapiszTekst(page, "stan-ladowanie-przeglad");
  // atrapa w stanie „wolno” trzyma odpowiedzi do zmiany scenariusza (najdłużej 12 s każdą)
  await scenariusz("dane");
  await expect(page.getByTestId("tabela-przegladu")).toBeVisible({ timeout: 15_000 });
  await expect(page.locator("#kino-tresc")).not.toHaveAttribute("aria-busy", "true", PRZEJSCIE);
});

test("ładowanie aktywa przy wolnym API: czekanie sceny po kliknięciu widocznego odnośnika", async ({
  page,
}) => {
  // E12d, PR #238: przy wolnym API przejście do aktywa nie mogło wisieć bez znaku, że coś się
  // dzieje; od E12-10 mówi to scena (napis i `aria-busy`), bez szkieletu `loading.tsx`
  await scenariusz("dane");
  await page.goto("/rynek");
  await scenariusz("wolno");
  const btc = page.getByTestId("tabela-przegladu").getByRole("link", { name: /^BTC/ });
  await btc.scrollIntoViewIfNeeded();
  await btc.click();
  await expect(page.locator("#kino-tresc")).toHaveAttribute("aria-busy", "true");
  await widacCzekanie(page);
  await zapiszTekst(page, "stan-ladowanie-aktywo");
  await scenariusz("dane");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("BTC", { timeout: 15_000 });
});

test("zmiana interwału przy wolnym API: od razu widać, że widok się wczytuje", async ({ page }) => {
  // Uwaga właściciela 11.12.2026: po kliknięciu interwału (i źródła w Trafności modeli) nic
  // nie pokazywało, że coś się dzieje, bo przejście w tej samej zakładce zostawia stary widok
  // do odpowiedzi serwera. Teraz scena pokazuje pasek z napisem „Wczytywanie…”, a kliknięty
  // odnośnik ma `aria-busy`; po odpowiedzi oba znikają.
  await scenariusz("dane");
  await page.goto(`/aktywa/${BTC}`);
  await expect(page.getByTestId("cena-aktywa")).toBeVisible();
  const status = page.getByTestId("ladowanie-widoku");
  await expect(status).toHaveAttribute("data-aktywne", "0");
  await scenariusz("wolno");
  const interwal = page.getByRole("link", { name: "4h", exact: true });
  await interwal.click();
  await expect(status).toHaveAttribute("data-aktywne", "1", { timeout: 1_000 });
  await expect(status).toContainText("Wczytywanie…");
  await expect(interwal).toHaveAttribute("aria-busy", "true");
  await scenariusz("dane");
  await expect(page).toHaveURL(/interwal=4h$/, { timeout: 15_000 });
  await expect(status).toHaveAttribute("data-aktywne", "0", { timeout: 15_000 });
  await expect(interwal).not.toHaveAttribute("aria-busy", "true");
  await expect(interwal).toHaveAttribute("aria-current", "true");

  // to samo w Trafności modeli: zmiana źródła wyników
  await page.goto("/metody");
  const zrodla = page.locator('a[href*="zrodlo="]');
  await expect(zrodla.first()).toBeVisible();
  const inne = page.locator('a[href*="zrodlo="]:not([aria-current="true"])').first();
  await scenariusz("wolno");
  await inne.click();
  await expect(status).toHaveAttribute("data-aktywne", "1", { timeout: 1_000 });
  await scenariusz("dane");
  await expect(status).toHaveAttribute("data-aktywne", "0", { timeout: 15_000 });
});

test("nieistniejące aktywo i zły adres: strona 404 z banerem", async ({ page }) => {
  await scenariusz("dane");
  for (const adres of [
    "/aktywa/00000000-0000-0000-0000-000000000000",
    "/aktywa/abc",
    "/aktywa/abc/",
    "/nic",
  ]) {
    const odp = await page.goto(adres);
    // UUID, którego nie ma w API: strona aktywa wysyła szkielet ładowania, zanim API odpowie,
    // więc kod 200 jest już w drodze; Next dodaje wtedy <meta name="robots" content="noindex">
    // (D12). Adres bez UUID: 404 z proxy.ts przed strumieniowaniem (drugi audyt E12b, U14).
    if (adres.includes("0000-0000")) {
      // od decyzji S46 cała strona ma też „noindex, nofollow” z metadanych układu
      await expect(page.locator('meta[name="robots"][content^="noindex"]').first()).toBeAttached();
    } else {
      expect(odp?.status(), adres).toBe(404);
    }
    expect(odp?.headers()["content-security-policy"], adres).toContain("nonce-");
    await expect(page).toHaveTitle("Nie ma takiej strony · GoatCash");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Nie ma takiej strony");
    await expect(page.getByTestId("baner-porady")).toBeVisible();
  }
  await zapiszTekst(page, "stan-404");
});

test("animacje: przełącznik wyłącza ruch i pamięta wybór", async ({ page }) => {
  await scenariusz("dane");
  await page.goto(`/aktywa/${BTC}`);
  const przycisk = page.getByRole("button", { name: /^Animacje:/ });
  await expect(przycisk).toHaveText("Animacje: włączone");
  const krazek = page.locator(".moneta__krazek");
  expect(await krazek.evaluate((el) => getComputedStyle(el).animationName)).toBe("rzut");
  await przycisk.click();
  await expect(przycisk).toHaveText("Animacje: wyłączone");
  expect(await krazek.evaluate((el) => getComputedStyle(el).animationName)).toBe("none");
  await page.reload();
  await expect(page.getByRole("button", { name: /^Animacje:/ })).toHaveText("Animacje: wyłączone");
});

test("ustawienie systemu „ogranicz ruch” wyłącza animacje domyślnie", async ({ browser }) => {
  const kontekst = await browser.newContext({ reducedMotion: "reduce" });
  const page = await kontekst.newPage();
  await page.goto(`/aktywa/${BTC}`);
  // E12d: strona z nowego kontekstu nie przechodzi przez `test` z pomoc.ts
  await gotowyWidok(page);
  await expect(page.getByRole("button", { name: /^Animacje:/ })).toHaveText("Animacje: wyłączone");
  expect(
    await page.locator(".moneta__krazek").evaluate((el) => getComputedStyle(el).animationName),
  ).toBe("none");
  await kontekst.close();
});

test("kontrola procesu: /zdrowie-panelu odpowiada 200 bez pytania API (healthcheck kontenera)", async ({
  request,
}) => {
  await scenariusz("blad");
  const przed = (await zadaniaApi()).length;
  const odp = await request.get("/zdrowie-panelu");
  expect(odp.status()).toBe(200);
  expect(await odp.text()).toBe("ok\n");
  expect(odp.headers()["cache-control"]).toBe("no-store");
  expect((await zadaniaApi()).length).toBe(przed);
});

test("tytuły stron: nazwa widoku i marka (WCAG 2.4.2)", async ({ page }) => {
  // drugi audyt E12b, U14: Przegląd miał tytuł bez marki, 404 aktywa „Aktywo · GoatCash”
  await scenariusz("dane");
  for (const [adres, tytul] of [
    ["/rynek", "Przegląd rynku · GoatCash"],
    ["/?intro=0", "GoatCash"],
    [`/aktywa/${BTC}`, "BTC · Bitcoin · GoatCash"],
    ["/metody", "Trafność modeli · GoatCash"],
    ["/laboratorium", "Laboratorium strategii · GoatCash"],
  ] as const) {
    await page.goto(adres);
    await expect(page, adres).toHaveTitle(tytul);
  }
});

test("błąd aplikacji i ładowanie: tekst widoku do kontroli języka (U9)", async ({ page }) => {
  // drugi audyt E12b, U9: error.tsx i loading.tsx nie były w kontroli tekstów
  await otworzWidok(page, WIDOKI["error.tsx"] as Widok, "awaria-widoku");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Nie udało się pokazać tego widoku",
  );
  await expect(page.getByRole("button", { name: "Spróbuj ponownie" })).toBeVisible();
  await expect(page.getByTestId("baner-porady")).toBeVisible();
  await zapiszTekst(page, "stan-awaria-widoku");
  // szkielety zostały w zakładkach Sygnały i Mózg AI (zakładki tej sceny czekają w scenie)
  for (const [plik, nazwa] of [
    ["sygnaly/loading.tsx", "stan-ladowanie-sygnaly"],
    ["mozg/loading.tsx", "stan-ladowanie-mozg"],
  ] as const) {
    await otworzWidok(page, WIDOKI[plik] as Widok, "wolno");
    await expect(page.locator('[aria-busy="true"]').first()).toBeAttached();
    await zapiszTekst(page, nazwa);
  }
  await scenariusz("dane");
});
