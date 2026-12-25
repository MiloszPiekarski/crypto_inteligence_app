import {
  BTC,
  ETH,
  expect,
  otworzLaboratorium,
  scenariusz,
  test,
  zadaniaApi,
  zapiszTekst,
} from "./pomoc";

test.beforeEach(async () => scenariusz("dane"));

test("Z1: jak wygląda dziś rynek", async ({ page }) => {
  await page.goto("/rynek");
  await expect(page.getByRole("heading", { level: 1, name: "Przegląd rynku" })).toBeVisible();
  // zdanie-odpowiedź zgadza się z tabelą
  const wiersze = page.getByTestId("tabela-przegladu").locator("tbody tr");
  await expect(wiersze).toHaveCount(20);
  // zmiana 24 h (bez kolumny werdyktu kierunku, która ma te same klasy kolorów)
  // podsumowanie zwykłym językiem (poprawki interfejsu 10.12.2026): liczby z tabeli
  const spadajace = await wiersze.locator(".kierunek-spadek:not([data-werdykt])").count();
  const wysokie = await wiersze.locator(".plakietka--ryzyko-wysokie").count();
  const podwyzszone = await wiersze.locator(".plakietka--ryzyko-podwyzszone").count();
  // fikstura: rynek spada, 5+ par z wysokim ryzykiem (forma „par”); gdyby wysokiego nie
  // było, zdanie mówi o podwyższonym (test jednostkowy lib/przeglad-zdania.test.ts)
  expect(spadajace).toBeGreaterThan(10);
  expect(wysokie).toBeGreaterThanOrEqual(5);
  expect(podwyzszone).toBeGreaterThan(0);
  const karty = page.getByTestId("zdanie-odpowiedz").locator(".wynik-karta");
  await expect(karty.locator("strong")).toHaveText(["Kierunek · 24 h", "Ryzyko", "Bitcoin"]);
  await expect(karty.locator(":scope > div")).toHaveText([
    `W ostatnich 24 h większość par spada: ${spadajace} z 20.`,
    `Wysokie ryzyko mają ${wysokie} par.`,
    "Stan rynku BTC: wysoka zmienność.",
  ]);
  await expect(page.getByTestId("karta-rezim")).toContainText("wysoka zmienność");
  // kolumna werdyktu (ADR-0010 „Zmiany” 09.12.2026): znak i słowo, szansa w nawiasie
  await expect(page.getByRole("columnheader", { name: /Kierunek 24 h/ })).toBeVisible();
  await expect(wiersze.filter({ hasText: "brak przewagi" })).toHaveCount(20);
  await expect(page.getByTestId("karta-jakosc")).toContainText("20/20");
  await expect(
    page.getByText(
      /^Dane na \d{2}\.\d{2}\.\d{4}, \d{2}:00 GMT-8 \(ostatnia pełna godzina, \d{2}:00 GMT-8–\d{2}:00 GMT-8\)$/,
    ),
  ).toBeVisible();
  await expect(page.getByTestId("czas-danych")).toHaveText(
    /^Dane do \d{2}\.\d{2}\.\d{4}, \d{2}:00 GMT-8$/,
  );
  // scena: 20 słupków, lider w szczegółach, najechanie pokazuje szczegóły pary (E12d: grań
  // sceny `gran-zmian` ze słupami `a.kgran__para` zamiast `gran-rynku` z `a.szczyt`)
  const gran = page.getByTestId("gran-zmian");
  await expect(gran.locator("a.kgran__para")).toHaveCount(20);
  await expect(page.getByTestId("gran-szczegoly")).toContainText("XLM");
  const btc = gran.getByRole("link", { name: /^BTC, Bitcoin/ });
  // na telefonie nie ma najechania, a dolny pasek zakładek zasłania słupki (hover czekał do
  // limitu czasu albo trafiał w inny słupek): szczegóły pokazuje też fokus, jak z klawiatury
  if (await page.evaluate(() => matchMedia("(hover: none)").matches)) await btc.focus();
  else await btc.hover();
  await expect(page.getByTestId("gran-szczegoly")).toContainText("44 119,60 USDT");
  // sortowanie i filtr
  const cena = page.getByRole("columnheader", { name: /Cena/ });
  await cena.getByRole("button").click();
  await expect(cena).toHaveAttribute("aria-sort", "descending");
  await expect(wiersze.first()).toContainText("BTC");
  await page.getByLabel("Filtr tabeli").fill("eth");
  await expect(wiersze).toHaveCount(2);
  await zapiszTekst(page, "z1-przeglad");
  // wiersz prowadzi do strony aktywa
  await wiersze.getByRole("link", { name: /^ETH Ethereum/ }).click();
  await expect(page).toHaveURL(new RegExp(`/aktywa/${ETH}$`));
  await expect(page.getByRole("heading", { level: 1 })).toContainText("ETH");
});

test("Z1: wyszukiwarka w nagłówku filtruje przegląd", async ({ page }) => {
  await page.goto("/metody");
  await page.getByLabel("Szukaj aktywa").fill("sol");
  await page.getByRole("button", { name: "Szukaj" }).click();
  await expect(page).toHaveURL(/\/rynek\?szukaj=sol$/);
  await expect(page.getByTestId("tabela-przegladu").locator("tbody tr")).toHaveCount(1);
});

test("Z2: co mówią agenci o tym aktywie i dlaczego", async ({ page }) => {
  await page.goto(`/aktywa/${BTC}`);
  await expect(page.getByTestId("cena-aktywa")).toHaveText("44 119,60 USDT");
  const ocena = page.getByTestId("karta-oceny");
  // werdykt kierunku z API (ADR-0010 „Zmiany” 09.12.2026): punkt odniesienia → brak przewagi;
  // zamiast szansy (ADR-0011: bez wyników ~50%) konkret: reżim, ryzyko, zakres zwrotu
  await expect(page.getByTestId("werdykt-kierunku")).toHaveAttribute("data-kierunek", "no_edge");
  await expect(ocena).toContainText("Kierunek na 24 h: ■ brak przewagi");
  await expect(page.getByTestId("ocena-konkret")).toHaveText(
    "Stan rynku: wysoka zmienność · ryzyko: podwyższone · zmiana ceny w 24 h w 9 na 10 przypadków: od −9,8% do 11,1%",
  );
  // ADR-0011 pkt 2: przy braku przewagi bez liczby „około 50%”
  await expect(ocena).not.toContainText("Szansa wzrostu 24 h");
  await expect(ocena).not.toContainText("51,9%");
  await expect(ocena).toContainText(/Czas oceny\d{2}\.\d{2}\.\d{4}, \d{2}:00 GMT-8/);
  await expect(ocena).toContainText("5 z 5");
  // pięciu agentów z etykietami, bez nazw technicznych
  for (const [id, nazwa] of [
    ["trend", "Trend"],
    ["risk", "Ryzyko i zmienność"],
    ["regime", "Stan rynku"],
    ["historical", "Historyczny (analogie)"],
    ["ml_forecaster", "Model ML"],
  ] as const) {
    await expect(page.getByTestId(`agent-${id}`).getByRole("heading", { level: 3 })).toContainText(
      nazwa,
    );
  }
  await expect(page.locator("main")).not.toContainText(
    /ml_forecaster|baseline_freq|high_volatility/,
  );
  // „Na czym opiera się ta ocena” rozwija fakty, warunek unieważnienia i czasy
  const trend = page.getByTestId("agent-trend");
  // decyzja S21 i recenzja S26, B1: agent bez potwierdzonej przewagi, bez liczby
  await expect(trend).toContainText("Kierunek w 24 h: bez potwierdzonej przewagi");
  await expect(trend).not.toContainText("53%");
  await expect(trend).toContainText(
    "Trafność w historii (test historyczny, n = 21 277): Brier 0,250",
  );
  await expect(trend).toContainText(
    "Trafność na żywo (prognozy rozliczone na żywo, n = 60): Brier 0,254",
  );
  await expect(trend.getByText("Siła trendu (ADX 14, skala 0–100)")).toBeHidden();
  await trend.getByText("Na czym opiera się ta ocena").click();
  await expect(trend.getByText("Siła trendu (ADX 14, skala 0–100)")).toBeVisible();
  await expect(trend).toContainText("Kiedy dowód traci ważność: Dowód traci ważność po 24 h");
  await expect(trend).toContainText(/Dane do\d{2}\.\d{2}\.\d{4}, \d{2}:00 GMT-8/);
  // zgodność agentów: żaden agent nie ma potwierdzonej przewagi (recenzja S26, B1), ocena
  // łączna 52%, więc zamiast osi jedno zdanie, bez liczb agentów
  await expect(page.getByTestId("lina-agentow")).toContainText(
    "Żaden model nie ma teraz potwierdzonej przewagi",
  );
  await expect(page.getByTestId("lina-agentow")).not.toContainText("52%");
  await expect(page.getByTestId("lina-agentow")).not.toContainText("71%");
  // wykres ceny: narysowany, przełącznik interwału, wskaźniki, dane w tabeli
  await page.getByTestId("wykres-ceny").scrollIntoViewIfNeeded();
  await expect(page.getByTestId("wykres-ceny").locator("canvas").first()).toBeVisible();
  await page.getByRole("link", { name: "4h" }).click();
  await expect(page).toHaveURL(/interwal=4h$/);
  await expect(page.getByRole("link", { name: "4h" })).toHaveAttribute("aria-current", "true");
  const bb = page.getByRole("button", { name: "Wstęgi Bollingera" });
  await expect(bb).toHaveAttribute("aria-pressed", "false");
  await bb.click();
  await expect(bb).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("wstęgi Bollingera (20, 2)")).toBeVisible();
  await page.getByText("Pokaż dane (ostatnie 24 świece)").click();
  await expect(
    page.getByRole("table", { name: /Ostatnie 24 świece BTC/ }).locator("tbody tr"),
  ).toHaveCount(24);
  const zadania = await zadaniaApi();
  expect(zadania.some((z) => z.sciezka.includes(`/v1/assets/${BTC}/indicators?timeframe=4h`))).toBe(
    true,
  );
  await zapiszTekst(page, "z2-aktywo");
});

test("Z3: jakie jest ryzyko i jakie są scenariusze", async ({ page }) => {
  await page.goto(`/aktywa/${BTC}`);
  const ryzyko = page.getByTestId("pasek-ryzyka");
  await expect(ryzyko).toContainText("Ryzyko: podwyższone");
  await expect(ryzyko.getByRole("listitem")).toHaveText([
    "Agenci wyraźnie różnią się w ocenie kierunku: ich szanse wzrostu dzieli 8,2 pkt proc.",
  ]);
  await expect(page.getByTestId("komunikaty")).toContainText(
    "Ostrzeżenie: Agenci wyraźnie różnią się",
  );
  await expect(page.getByTestId("komunikaty")).toContainText(
    "Podpowiedź: Szansa wzrostu w 24 h jest poniżej progu 60% w każdą stronę: brak przewagi.",
  );
  await expect(page.getByTestId("moneta")).toHaveAttribute("data-stan", "rzut");
  // stożek: wykres i te same liczby słowami (cena = zamknięcie · exp(kwantyl))
  // E12d: z WebGL stożek rysują cząstki z osią SVG `[data-kino-stozek]`; wykres ECharts
  // (`stozek`) jest zapasem bez WebGL (sprawdza go e2e/kino-bez-webgl.spec.ts)
  // bez WebGL (np. Firefox w CI) ten sam stożek pokazuje zapas ECharts (E12-8)
  const zWebgl = (await page.locator(".kino").getAttribute("data-webgl")) === "1";
  await expect(
    page.locator(zWebgl ? "[data-kino-stozek] svg" : "[data-kino-zapas] [data-testid=stozek]"),
  ).toBeVisible();
  // baza = zamknięcie świecy kończącej się w as_of (10:00–11:00, 44 119,60, ta sama cena co
  // w przeglądzie), cena = baza · exp(q); liczone niezależnie w Pythonie (audyt E12b, nr 2)
  await expect(page.getByTestId("stozek-opis")).toHaveText(
    "Jak czytać wykres: każda kropka to jeden możliwy scenariusz ceny za 24 h; im gęściej, tym bardziej prawdopodobny. Według modelu w 9 na 10 przypadków cena mieściłaby się między 39 815,99 a 49 002,54 USDT, a w połowie przypadków między 42 570,68 a 45 577,15 USDT. To rozkład możliwości, a nie pewna prognoza.",
  );
  // zapas ECharts rysuje się tylko widoczny (bez WebGL); w scenie z WebGL zostaje ukryty
  // i nienarysowany (components/useBlisko.ts), granice podaje wtedy opis wyżej
  if (!zWebgl) {
    await page.getByTestId("stozek").scrollIntoViewIfNeeded();
    await expect(page.getByTestId("stozek")).toContainText("górna granica: 49 002,54");
  }
  // ryzyko jest też w przeglądzie (Z3 częściowo na widoku przeglądu)
  await page.goto("/rynek");
  await expect(page.getByTestId("karta-ryzyko")).toContainText("podwyższone8");
});

test("Z4 i backtest: jak wypadłaby moja strategia na historii", async ({ page }) => {
  await otworzLaboratorium(page);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Laboratorium strategii");
  await expect(page.locator('[data-stan="pusty"]')).toContainText("Jeszcze nie ma wyniku");
  await expect(page.getByLabel("Aktywo")).toHaveValue(BTC);
  await expect(page.getByLabel("Kup i trzymaj")).toBeChecked();
  await zapiszTekst(page, "z4-laboratorium-pusty");
  // przecięcie EMA 20/50 z SL 5%
  await page.getByLabel("Przecięcie EMA").check();
  await expect(page.getByLabel("EMA szybka")).toHaveValue("20");
  await page.getByLabel("Stały SL (%), opcjonalnie").fill("5");
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  const wyniki = page.getByTestId("wyniki-testu");
  await expect(wyniki).toBeVisible();
  const kafle = wyniki.getByTestId("kafel-metryki");
  await expect(kafle).toHaveCount(8);
  await expect(kafle.nth(0)).toContainText("Zysk albo strata");
  await expect(kafle.nth(0)).toContainText("−56,8%");
  await expect(kafle.nth(0)).toContainText("samo posiadanie aktywa: −54,0%");
  await expect(kafle.nth(7)).toContainText("168");
  await page.getByTestId("krzywa-kapitalu").scrollIntoViewIfNeeded();
  await expect(page.getByTestId("krzywa-kapitalu").locator("svg")).toBeVisible();
  await expect(page.getByTestId("tabela-transakcji").locator("tbody tr")).toHaveCount(168);
  await expect(wyniki).toContainText("Koszty w wyniku: prowizja 0,1% i poślizg 0,05%");
  await expect(wyniki).toContainText("brak kosztu finansowania (funding)");
  // do API poszło dokładnie to, co w formularzu
  const zadanie = (await zadaniaApi()).find((z) => z.metoda === "POST");
  expect(zadanie?.sciezka).toBe("/v1/backtests");
  expect(zadanie?.cialo).toMatchObject({
    asset_id: BTC,
    initial_capital: 10000,
    costs: { taker_fee: 0.001, slippage: 0.0005 },
    strategy: { type: "ema_cross", fast: 20, slow: 50, stop_loss: 0.05, take_profit: null },
  });
  const cialo = zadanie?.cialo as { start: string; end: string };
  expect(cialo.start).toMatch(/^\d{4}-\d{2}-\d{2}T00:00:00Z$/);
  expect(Date.parse(cialo.end) - Date.parse(cialo.start)).toBe(730 * 86_400_000);
  await zapiszTekst(page, "z4-laboratorium-wynik");
});

test("Laboratorium: przed hydratacją przycisk nieaktywny, po niej aktywny", async ({ page }) => {
  // wysłanie formularza przed hydratacją idzie bez JS i gubi wynik walidacji (CI #203)
  const html = await (await page.request.get("/laboratorium")).text();
  expect(html).toMatch(/<button type="submit" class="przycisk przycisk--glowny" disabled="">/);
  expect(html).toContain('data-gotowy="nie"');
  await otworzLaboratorium(page);
  await expect(page.getByRole("button", { name: "Uruchom test na historii" })).toBeEnabled();
});

test("backtest: walidacja formularza zatrzymuje błędne dane przed API", async ({ page }) => {
  await otworzLaboratorium(page);
  await page.getByLabel("Okres od").fill("2022-06-01");
  await page.getByLabel("Przecięcie EMA").check();
  await page.getByLabel("EMA szybka").fill("60");
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  await expect(page.getByText("Dane są dostępne od 01.01.2023.")).toBeVisible();
  await expect(page.getByText("Okres wolnej EMA musi być większy niż szybkiej.")).toBeVisible();
  await expect(page.getByLabel("Okres od")).toHaveAttribute("aria-invalid", "true");
  await expect(page.getByTestId("wyniki-testu")).toHaveCount(0);
  expect((await zadaniaApi()).filter((z) => z.metoda === "POST")).toHaveLength(0);
});

test("backtest: błąd API (RFC 9457), strategia bez transakcji", async ({ page }) => {
  await scenariusz("backtest-brak-danych");
  await otworzLaboratorium(page);
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  const blad = page.locator('[data-stan="blad"]');
  await expect(blad).toContainText("Test na historii: Niepoprawne parametry zapytania");
  await expect(blad).toContainText("Brak świec referencyjnych aktywa w zakresie testu.");
  await expect(blad).toContainText("Dane są dostępne od 01.01.2023.");
  await zapiszTekst(page, "z4-laboratorium-blad");

  // 503 (2 backtesty naraz): bez dopisku o zakresie danych, który sugerowałby złą przyczynę
  // (drugi audyt E12b, U15)
  await scenariusz("backtest-zajety");
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  await expect(blad).toContainText("Test na historii: Usługa chwilowo niedostępna");
  await expect(blad).toContainText("Trwają już 2 backtesty; ponowna próba możliwa za 10 s.");
  await expect(blad).toContainText("Test można uruchomić ponownie za chwilę.");
  await expect(blad).not.toContainText("Dane są dostępne od 01.01.2023.");

  await scenariusz("backtest-bez-transakcji");
  await page.getByLabel("Sygnał oceny łącznej").check();
  await page.getByLabel("Próg początku transakcji (%)").fill("99");
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  const kafle = page.getByTestId("kafel-metryki");
  await expect(kafle.nth(5)).toContainText("nie dotyczy (0 transakcji)");
  await expect(kafle.nth(6)).toContainText("nie dotyczy (0 transakcji)");
  await expect(page.getByTestId("brak-transakcji")).toBeVisible();
  const zadanie = (await zadaniaApi()).find((z) => z.metoda === "POST");
  expect(zadanie?.cialo).toMatchObject({
    strategy: { type: "assessment_threshold", enter_above: 0.99, exit_below: 0.5 },
  });
  await zapiszTekst(page, "z4-laboratorium-bez-transakcji");
});

test("Trafność modeli: porównanie z punktami odniesienia, kalibracja, Brier w czasie", async ({
  page,
}) => {
  await page.goto("/metody");
  await expect(page.getByTestId("zdanie-odpowiedz")).toContainText(
    "przewidywało kierunek 0 z 4 modeli",
  );
  const tabela = page.getByTestId("tabela-metod");
  await expect(tabela.locator("tbody tr")).toHaveCount(7);
  await expect(tabela.getByRole("row", { name: /^Trend/ })).toContainText("0,2504");
  await expect(tabela.getByRole("row", { name: /^Historyczny/ })).toContainText("eksperymentalny");
  // E12d: przyrząd stacji kalibracji zamiast wyścigu (te same tory agentów)
  await expect(page.getByTestId("przyrzad-stacji").getByRole("listitem")).toHaveCount(5);
  await page.getByTestId("wykres-kalibracji").scrollIntoViewIfNeeded();
  await expect(page.getByTestId("wykres-kalibracji").locator("svg")).toBeVisible();
  await page.getByTestId("wykres-briera").scrollIntoViewIfNeeded();
  await expect(page.getByTestId("wykres-briera").locator("svg")).toBeVisible();
  await page.getByText("Pokaż dane (tabela koszyków)").click();
  await expect(page.getByRole("columnheader", { name: "Odsetek wzrostów" })).toBeVisible();
  await page
    .getByTestId("wybor-agenta")
    .getByRole("link", { name: "Model ML", exact: true })
    .click();
  await expect(page).toHaveURL(/agent=ml_forecaster/);
  await expect(
    page.getByRole("heading", {
      name: "Czy model „Model ML” jest lepszy niż zgadywanie dzień po dniu?",
    }),
  ).toBeVisible();
  await page.getByRole("link", { name: "prognozy sprawdzone na żywo" }).click();
  await expect(page.getByTestId("zdanie-odpowiedz")).toContainText("prognozy sprawdzone na żywo");
  await expect(page.getByRole("heading", { name: "Jak działają modele" })).toBeVisible();
  await zapiszTekst(page, "metody");
});
