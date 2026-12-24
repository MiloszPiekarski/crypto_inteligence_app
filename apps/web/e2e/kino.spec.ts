import {
  BEZ_LOGOWANIA,
  BTC,
  ETH,
  expect,
  gotowyWidok,
  naglowekKina,
  naMiejscu,
  PRZEJSCIE,
  scenariusz,
  test,
  zadaniaApi,
  zaloguj,
  zapiszTekst,
} from "./pomoc";

// Frontend kinowy „Grań” (docs/frontend-kinowy/wizja.md, ADR-0010, bramka G12p3): wszystkie
// funkcje panelu działają w scenie pod adresami głównymi, z danymi z API. Scena prowadzi przejście
// cząstkowe (albo przenikanie bez WebGL), więc po każdym przejściu czekamy na nagłówek nowej
// zakładki i fokus na nim.

test.beforeEach(async () => scenariusz("dane"));
test.afterAll(async () => scenariusz("dane"));

/** Adres Przeglądu rynku bez parametrów (strona główna jest pod `/`). */
const START = /\/rynek$/;

test("kino: intro, strona główna, Przegląd rynku, słupki zmian, tabela, aktywo", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Pomiń intro" }).click();
  // strona główna (poprawki interfejsu 10.12.2026): hero, pasek danych z API, przycisk do rynku
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Zrozum rynek kryptowalut, zanim podejmiesz decyzję",
    PRZEJSCIE,
  );
  await expect(page.locator(".kino")).toHaveAttribute("data-kino-etap", "spoczynek", PRZEJSCIE);
  await expect(page.getByTestId("start-BTC")).toContainText("44 119,60 USDT");
  await expect(page.getByTestId("start-pasek")).toContainText("Stan rynku (BTC)");
  // fala 4 (12.12.2026): tabela „Rynki teraz” z zakładkami (adres `?rynki=…`); z atrapy
  // wszystkie pary spadają, więc „Rosną” mówi to wprost; największy spadek BCH
  const rynki = page.getByTestId("start-rynki");
  await expect(rynki.getByRole("link", { name: "Popularne" })).toHaveAttribute(
    "aria-current",
    "true",
  );
  // cena w kolumnie „Cena (USDT)”, bez jednostki w komórce
  await expect(rynki.getByTestId("rynki-BTC")).toContainText("44 119,60");
  await rynki.getByRole("link", { name: "Spadają" }).click();
  await expect(page).toHaveURL(/rynki=spadaja/);
  await expect(rynki.getByRole("link", { name: "Spadają" })).toHaveAttribute(
    "aria-current",
    "true",
  );
  await expect(rynki.locator("tbody tr").first()).toContainText("BCH");
  await expect(rynki.locator("tbody tr").first()).toContainText("−19,05%");
  await rynki.getByRole("link", { name: "Rosną" }).click();
  await expect(rynki).toContainText("Żadna para nie rośnie w ostatnich 24 h.");
  await rynki.getByRole("link", { name: "Najwyższe ryzyko" }).click();
  await expect(rynki.locator("tbody tr").first()).toContainText("wysokie");
  // panele zakładek: każdy z jedną główną czynnością prowadzącą do zakładki
  for (const [nazwa, adres] of [
    ["Przejdź do Przeglądu rynku", "/rynek"],
    ["Przejdź do laboratorium", "/laboratorium"],
    ["Przejdź do trafności modeli", "/metody"],
    ["Przejdź do czatu", "/zapytaj"],
  ] as const) {
    await expect(page.getByRole("link", { name: nazwa })).toHaveAttribute("href", adres);
  }
  await zapiszTekst(page, "kino-start");
  await page
    .locator(".kino-start__przyciski")
    .getByRole("link", { name: "Przegląd rynku" })
    .click();
  await naMiejscu(page, START, "Przegląd rynku");
  // Scena w spoczynku po intro, nie sama widoczność nagłówka: w przebiegu CI 47924753473
  // (próba 1, macOS) najechanie na słup BTC tuż po odsłonięciu nagłówka nie zmieniło
  // szczegółów grani, choć mysz trafiła w słup (ślad Playwright).
  await expect(page.locator(".kino")).toHaveAttribute("data-kino-etap", "spoczynek", PRZEJSCIE);
  await expect(page.getByTestId("zdanie-odpowiedz")).not.toBeEmpty();
  await expect(page.getByTestId("karta-rezim")).toContainText("wysoka zmienność");
  await expect(page.getByTestId("karta-jakosc")).toContainText("20/20");
  await expect(
    page.getByText(
      /^Dane na \d{2}\.\d{2}\.\d{4}, \d{2}:00 GMT-8 \(ostatnia pełna godzina, \d{2}:00 GMT-8–\d{2}:00 GMT-8\)$/,
    ),
  ).toBeVisible();

  // grań rynku: 20 słupów, lider na start, mysz i klawiatura zmieniają szczegóły
  const gran = page.getByTestId("gran-zmian");
  await expect(gran.locator("a.kgran__para")).toHaveCount(20);
  const szczegoly = page.getByTestId("gran-szczegoly");
  await expect(szczegoly).toContainText("XLM");
  await expect(szczegoly).toContainText("najmniejszy spadek w 24 h");
  await gran.getByRole("link", { name: /^BTC, Bitcoin/ }).hover();
  await expect(szczegoly).toContainText("44 119,60 USDT");
  await gran.getByRole("link", { name: /^ETH, Ethereum/ }).focus();
  await expect(szczegoly).toContainText("ETH Ethereum");

  // tabela: sortowanie i filtr jak w dotychczasowym przeglądzie
  const wiersze = page.getByTestId("tabela-przegladu").locator("tbody tr");
  await expect(wiersze).toHaveCount(20);
  const cena = page.getByRole("columnheader", { name: /Cena/ });
  await cena.getByRole("button").click();
  await expect(cena).toHaveAttribute("aria-sort", "descending");
  await expect(wiersze.first()).toContainText("BTC");
  await page.getByLabel("Filtr tabeli").fill("eth");
  await expect(wiersze).toHaveCount(2);
  await page.getByLabel("Filtr tabeli").fill("");
  await zapiszTekst(page, "kino-przeglad");

  // słup grani prowadzi do Obserwatorium pary
  await gran.getByRole("link", { name: /^BTC, Bitcoin/ }).click();
  await naMiejscu(page, new RegExp(`/aktywa/${BTC}$`), "BTC");
  await expect(page.getByTestId("cena-aktywa")).toHaveText("44 119,60 USDT");
  await expect(naglowekKina(page).getByRole("link", { name: /^Aktywo/ })).toHaveAttribute(
    "aria-current",
    "page",
  );
  // zmiana interwału: ta sama zakładka, bez przejścia
  await page.getByRole("link", { name: "4h", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`/aktywa/${BTC}\\?interwal=4h$`));
  await expect(page.getByRole("heading", { level: 1 })).toContainText("BTC");
  await zapiszTekst(page, "kino-aktywo");

  // okruszki wracają do Panoramy, wiersz tabeli prowadzi do ETH
  await page.getByRole("navigation", { name: "Okruszki" }).getByRole("link").first().click();
  await naMiejscu(page, START, "Przegląd rynku");
  await wiersze.getByRole("link", { name: /^ETH Ethereum/ }).click();
  await naMiejscu(page, new RegExp(`/aktywa/${ETH}$`), "ETH");
  // wstecz w historii przeglądarki: scena wraca do Panoramy (fokus zostaje przy przeglądarce)
  await page.goBack();
  await expect(page).toHaveURL(START, PRZEJSCIE);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Przegląd rynku", PRZEJSCIE);
  await expect(page.getByTestId("gran-zmian").locator("a.kgran__para")).toHaveCount(20);
});

test("kino: wyszukiwarka, przełącznik animacji, baner porady prowadzi do Metod w scenie", async ({
  page,
}) => {
  await page.goto("/rynek");
  await page.locator("#kino-szukaj").fill("sol");
  await naglowekKina(page).getByRole("button", { name: "Szukaj" }).click();
  await expect(page).toHaveURL(/\/rynek\?szukaj=sol$/);
  await expect(page.getByTestId("tabela-przegladu").locator("tbody tr")).toHaveCount(1);

  const animacje = naglowekKina(page).getByRole("button", { name: /^Animacje/ });
  await animacje.click();
  await expect(page.locator("html")).toHaveAttribute("data-animacje", "wyl");
  await animacje.click();
  await expect(page.locator("html")).not.toHaveAttribute("data-animacje", "wyl");

  // jeden baner porady, nad treścią; jego odnośnik prowadzi do zakładki Metod w scenie
  await expect(page.getByTestId("baner-porady")).toHaveCount(1);
  await page.getByTestId("baner-porady").getByRole("link", { name: "Trafność modeli" }).click();
  await naMiejscu(page, /\/metody/, "Trafność modeli");
});

// Prośba właściciela 08.12.2026: przy pisaniu lista propozycji, wybór prowadzi od razu na
// stronę aktywa (przez scenę); zwykłe „Szukaj” dalej filtruje tabelę Panoramy.
test("kino: podpowiedzi wyszukiwarki prowadzą na stronę aktywa", async ({ page }) => {
  await page.goto("/rynek");
  const pole = page.getByRole("combobox", { name: "Szukaj aktywa" });
  const lista = page.getByRole("listbox", { name: "Podpowiedzi aktywów" });
  await expect(lista).toBeHidden();
  await pole.fill("eth");
  await expect(lista.getByRole("option")).toHaveText(["ETH Ethereum", "ETC Ethereum Classic"]);
  await expect(pole).toHaveAttribute("aria-expanded", "true");
  // Escape zamyka listę, tekst zostaje
  await pole.press("Escape");
  await expect(lista).toBeHidden();
  await expect(pole).toHaveValue("eth");
  // strzałki wybierają podpowiedź, Enter przechodzi na stronę aktywa
  await pole.press("ArrowDown");
  await expect(lista.getByRole("option", { name: "ETH Ethereum", exact: true })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await pole.press("Enter");
  await naMiejscu(page, new RegExp(`/aktywa/${ETH}$`), "ETH");
  // myszą: nazwa też pasuje („bitcoin”: najpierw dokładna nazwa)
  await pole.fill("bitcoin");
  await expect(lista.getByRole("option")).toHaveText(["BTC Bitcoin", "BCH Bitcoin Cash"]);
  await lista.getByRole("option", { name: "BTC Bitcoin", exact: true }).click();
  await naMiejscu(page, new RegExp(`/aktywa/${BTC}$`), "BTC");
  await expect(pole).toHaveValue("");
  // brak dopasowania: bez listy
  await pole.fill("zzz");
  await expect(lista).toBeHidden();
  await zapiszTekst(page, "kino-podpowiedzi");
});

test("kino: Laboratorium (stół reliefowy) z wynikiem, walidacją i błędem API", async ({ page }) => {
  await page.goto("/rynek");
  await naglowekKina(page)
    .getByRole("link", { name: /Laboratorium/ })
    .click();
  await naMiejscu(page, /\/laboratorium$/, "Laboratorium");
  await expect(page.getByTestId("formularz-strategii")).toHaveAttribute("data-gotowy", "tak");
  await expect(page.locator("[data-kino-relief]")).toBeVisible();
  await zapiszTekst(page, "kino-laboratorium-pusty");

  // walidacja zatrzymuje błędne dane przed API
  await page.getByLabel("Przecięcie EMA").check();
  await page.getByLabel("EMA szybka").fill("60");
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  await expect(page.getByText("Okres wolnej EMA musi być większy niż szybkiej.")).toBeVisible();
  expect((await zadaniaApi()).filter((z) => z.metoda === "POST")).toHaveLength(0);

  // wynik: te same liczby co dotychczasowe Laboratorium
  await page.getByLabel("EMA szybka").fill("20");
  await page.getByLabel("Stały SL (%), opcjonalnie").fill("5");
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  const kafle = page.getByTestId("wyniki-testu").getByTestId("kafel-metryki");
  await expect(kafle).toHaveCount(8);
  await expect(kafle.nth(0)).toContainText("−56,8%");
  await expect(kafle.nth(0)).toContainText("samo posiadanie aktywa: −54,0%");
  await expect(page.locator(".kino-relief")).toContainText("Strategia: 4 315,44 USDT");
  // podsumowanie zwykłym językiem: te same liczby z API (kapitał końcowy strategii i odniesienia)
  await expect(page.getByTestId("wyniki-podsumowanie")).toContainText(
    "po kosztach byłoby 4 315,44 USDT",
  );
  await expect(page.getByTestId("wyniki-podsumowanie")).toContainText(
    "Samo posiadanie aktywa przez cały okres dałoby 4 601,00 USDT",
  );
  const zadanie = (await zadaniaApi()).find((z) => z.metoda === "POST");
  expect(zadanie?.cialo).toMatchObject({
    asset_id: BTC,
    strategy: { type: "ema_cross", fast: 20, slow: 50, stop_loss: 0.05, take_profit: null },
  });
  await zapiszTekst(page, "kino-laboratorium-wynik");

  // błąd API: komunikat w miejscu wyniku
  await scenariusz("backtest-zajety");
  await page.getByRole("button", { name: "Uruchom test na historii" }).click();
  await expect(page.locator('[data-stan="blad"]')).toContainText(
    "Test na historii: Usługa chwilowo niedostępna",
  );
  await zapiszTekst(page, "kino-laboratorium-blad");
});

test("kino: Metody (stacja kalibracji): źródło, agent, tabele, przyrząd", async ({ page }) => {
  await page.goto("/rynek");
  await naglowekKina(page)
    .getByRole("link", { name: /Trafność modeli/ })
    .click();
  await naMiejscu(page, /\/metody$/, "Trafność modeli");
  await expect(page.getByTestId("zdanie-odpowiedz")).toContainText(
    "przewidywało kierunek 0 z 4 modeli",
  );
  const przyrzad = page.getByTestId("przyrzad-stacji");
  await expect(przyrzad.locator(".stacja__tor")).toHaveCount(5);
  await expect(przyrzad.locator(".stacja__wynik--lepszy")).toHaveCount(0);
  await expect(page.getByTestId("tabela-metod").locator("tbody tr")).toHaveCount(7);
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
  await expect(page.getByTestId("zdanie-odpowiedz")).toContainText("2 z 4", PRZEJSCIE);
  await expect(przyrzad.locator(".stacja__wynik--lepszy")).toHaveCount(2);
  await expect(page.getByRole("heading", { name: "Jak działają modele" })).toBeVisible();
  await zapiszTekst(page, "kino-metody");
});

test("kino: polityka prywatności w scenie (stopka, tło Konta, powrót do Konta)", async ({
  page,
}) => {
  // audyt końcowy rozszerzenia 09.12.2026, K1: roadmapa wiersz 11, E6 pkt 4, E12c pkt 2
  await page.goto("/rynek");
  await page.locator(".kino-stopka").getByRole("link", { name: "Polityka prywatności" }).click();
  await naMiejscu(page, /\/prywatnosc$/, "Polityka prywatności");
  const dane = page.getByTestId("tabela-danych");
  await expect(dane.locator("tbody tr")).toHaveCount(8);
  await expect(dane).toContainText("Do usunięcia konta");
  await expect(dane).toContainText("30 dni");
  const odbiorcy = page.locator("section", {
    has: page.getByRole("heading", { name: "Kto jeszcze widzi dane" }),
  });
  for (const odbiorca of ["Oracle Cloud", "Cloudflare", "Google", "Resend", "Anthropic"]) {
    await expect(odbiorcy.getByText(odbiorca, { exact: true })).toBeVisible();
  }
  // lista ciasteczek zgodna z kodem (audyt końcowy rozszerzenia 12.12.2026, macierz kont,
  // poz. 39): sesja, stan logowania Google, `strefa` i `porada`
  const ciasteczka = page.getByTestId("lista-ciasteczek");
  for (const nazwa of ["state", "strefa", "porada", "gc_kapital"]) {
    await expect(ciasteczka.locator("code", { hasText: nazwa })).toHaveCount(1);
  }
  await expect(page.getByTestId("baner-porady")).toHaveCount(1);
  await zapiszTekst(page, "kino-prywatnosc");
  await page.locator("[data-kino-panel]").getByRole("link", { name: "Moje konto" }).click();
  await naMiejscu(page, /\/konto$/, "Moje konto");
});

test("kino: sygnały w scenie (zakładka, plan na stronie waluty, ścieżki, kalkulator)", async ({
  page,
}) => {
  // E19b (ADR-0011): zakładka Sygnały na tle Trafności modeli, plan transakcji z atrapy API
  await page.goto("/rynek");
  await naglowekKina(page)
    .getByRole("link", { name: /Sygnały$/ })
    .click();
  await naMiejscu(page, /\/sygnaly$/, "Sygnały");
  await expect(naglowekKina(page).getByRole("link", { name: /Sygnały$/ })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(
    naglowekKina(page).getByRole("link", { name: /Trafność modeli$/ }),
  ).not.toHaveAttribute("aria-current", "page");
  await expect(page.getByTestId("karta-sygnalu")).toHaveCount(1);
  await expect(page.getByTestId("karta-sygnalu")).toContainText("Kup BTC");
  await expect(page.getByTestId("tabela-dziennika").locator("tbody tr")).toHaveCount(3);
  await expect(page.getByTestId("tabela-typow")).toContainText("wyłączony");
  // S12a: kontrakt kwartalny z planem (BTC) i brakiem sygnału z powodem (ETH)
  await expect(page.getByTestId("karta-kwartalna")).toContainText("Zysk znany przy wejściu");
  await expect(page.getByTestId("kwartalny-brak")).toContainText("brak sygnału");
  // S16, S18, S20: tryb cienia bez sygnałów (rozliczone decyzje H1, H2 i H3)
  await expect(page.getByTestId("tabela-cienia")).toHaveCount(3);
  await expect(page.getByTestId("tabela-cienia").first().locator("tbody tr")).toHaveCount(4);
  await expect(page.getByTestId("tabela-cienia").nth(1).locator("tbody tr")).toHaveCount(3);
  const h3 = page.getByTestId("tabela-cienia").nth(2);
  await expect(h3.locator("tbody tr")).toHaveCount(2);
  // H3 to same nogi long: jedna kolumna „Long”, bez pustej kolumny short
  await expect(h3.locator("thead th")).toHaveText(["Decyzja", "Long", "Stan", "Wynik"]);
  await expect(h3.locator("tbody tr").first()).toContainText("BTC, ETH");
  await expect(page.getByTestId("cien-hipotezy")).toContainText("trafione 4 z 4 decyzji");
  await expect(page.getByTestId("cien-hipotezy")).toContainText("trafione 2 z 3 decyzji");
  await expect(page.getByTestId("cien-hipotezy")).toContainText("trafione 1 z 2 decyzji");
  await expect(page.getByTestId("cien-hipotezy")).not.toContainText("jeszcze nie działa");
  await zapiszTekst(page, "kino-sygnaly");
  await page.getByRole("link", { name: "Plan krok po kroku: BTC" }).click();
  await naMiejscu(page, /\/aktywa\//, "BTC");
  const plan = page.getByTestId("plan-transakcji");
  await expect(plan.getByTestId("plan-wniosek")).toContainText("Kup BTC");
  await expect(plan.getByTestId("plan-pewnosc")).toHaveText("66%");
  await expect(plan.getByTestId("plan-kroki").locator("li")).toHaveCount(5);
  const przyszlosc = page.getByTestId("przyszlosc");
  await expect(przyszlosc.getByTestId("przyszlosc-opis")).toContainText(
    "w paśmie 90% (skalibrowanym)",
  );
  // S10a: pewne prognozy z najgorszym rokiem i pominiętymi, 30 dni wprost bez prognoz
  await expect(przyszlosc.getByTestId("przyszlosc-pewne")).toContainText("w najgorszym roku");
  await expect(przyszlosc.getByTestId("przyszlosc-pewne")).toContainText("pomijamy");
  await expect(przyszlosc.getByTestId("przyszlosc-pewne-od")).toContainText("Prognozy liczone od");
  await expect(przyszlosc.getByTestId("przyszlosc-miesiac")).toContainText(
    "Na 30 dni nie pokazujemy żadnej prognozy",
  );
  // S10b: funding w kolejnym rozliczeniu z atrapy (stawka niska: przedziały i znak)
  await expect(przyszlosc.getByTestId("przyszlosc-funding")).toContainText(
    "Kolejne rozliczenie fundingu BTCUSDT na Bybit",
  );
  await expect(przyszlosc.getByTestId("przyszlosc-funding")).toContainText(
    "stawka w kolejnym rozliczeniu od",
  );
  await przyszlosc.getByRole("button", { name: "7 dni" }).click();
  await expect(przyszlosc.getByTestId("przyszlosc-opis")).toContainText("Za 7 dni");
  // decyzja S46: przed 30 dniami na żywo „Granica dotknięcia X%: … cena ani razu poniżej …”
  await expect(przyszlosc.getByTestId("przyszlosc-pewne")).toContainText("cena ani razu poniżej");
  // S27b: prognoza wahań na stronie BTC (atrapa: „spokojniej”, wynik testu BTC)
  const wahania = page.getByTestId("prognoza-wahan");
  await expect(wahania.getByTestId("wahania-wniosek")).toContainText(
    "ceny BTC będą prawdopodobnie wahać się mniej niż wczoraj",
  );
  await expect(wahania.getByRole("heading")).toHaveText(
    "Dziś spokojniej czy burzliwiej niż wczoraj?",
  );
  await expect(wahania).toContainText("nie kierunku");
  const kalkulator = page.getByTestId("kalkulator-stopu");
  await kalkulator.getByLabel("Stop w procentach od obecnej ceny").fill("5");
  await expect(kalkulator.getByTestId("kalkulator-wynik")).toContainText("5,0% poniżej");
  await zapiszTekst(page, "kino-sygnal-aktywa");
});

test("kino: Mózg AI, dane zbierane na żywo (zakładka, połączenia, ceny, likwidacje, newsy)", async ({
  page,
}) => {
  // Mózg AI, krok M1 (decyzja M39): zakładka na tle Trafności modeli, dane z atrapy API
  await page.goto("/rynek");
  await naglowekKina(page)
    .getByRole("link", { name: /Mózg AI$/ })
    .click();
  await naMiejscu(page, /\/mozg$/, "Mózg AI");
  await expect(naglowekKina(page).getByRole("link", { name: /Mózg AI$/ })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(
    naglowekKina(page).getByRole("link", { name: /Trafność modeli$/ }),
  ).not.toHaveAttribute("aria-current", "page");
  await expect(page.getByTestId("mozg-wniosek")).toContainText("OKX i Bybit");
  await expect(page.getByTestId("mozg-wniosek")).toContainText("sygnałów jeszcze nie ma");
  await expect(page.getByTestId("tabela-polaczen").locator("tbody tr")).toHaveCount(2);
  await expect(page.getByTestId("tabela-rynkow-mozgu").locator("tbody tr")).toHaveCount(1);
  await expect(page.getByTestId("tabela-likwidacji").locator("tbody tr")).toHaveCount(1);
  await expect(page.getByTestId("likwidacje-razem")).toContainText("OKX 3, Bybit 7");
  const newsy = page.getByTestId("lista-newsow").locator("li");
  await expect(newsy).toHaveCount(2);
  // adres newsa tylko https (API odrzuca inne); link otwiera się w nowej karcie bez opener
  await expect(newsy.first().getByRole("link")).toHaveAttribute(
    "href",
    "https://www.coindesk.com/a",
  );
  await expect(newsy.first().getByRole("link")).toHaveAttribute("rel", /noopener/);
  await expect(newsy.nth(1).getByRole("link")).toHaveCount(0);
  await expect(page.getByTestId("baner-porady")).toHaveCount(1);
  await zapiszTekst(page, "kino-mozg");
});

test("kino: 404 w scenie i stany braku danych", async ({ page }) => {
  await page.goto("/aktywa/00000000-0000-0000-0000-000000000000");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Nie ma takiej strony");
  await zapiszTekst(page, "kino-404");
  await scenariusz("braki");
  await page.goto("/rynek");
  await expect(page.getByTestId("gran-zmian")).toContainText(
    "Pary bez danych o zmianie (poza wykresem): 1.",
  );
  await expect(page.getByTestId("karta-kierunek")).toContainText("brak danych o zmianie: 1");
  await zapiszTekst(page, "kino-braki-przeglad");
  await scenariusz("blad");
  await page.goto("/rynek");
  await expect(page.getByText("Usługa chwilowo niedostępna")).toBeVisible();
  await zapiszTekst(page, "kino-blad");
});

// Rozszerzenie 07.12.2026 w scenie (plan zamiany, decyzja Z4): „Dlaczego?” i ocena słowami
// w Obserwatorium, generator pod stołem reliefowym, Zapytaj rynek i Konto jako zakładki.
test("kino: „Dlaczego?” i ocena słowami w Obserwatorium", async ({ page }) => {
  await page.goto(`/aktywa/${BTC}`);
  const shap = page.getByTestId("wyjasnienie-shap");
  await expect(shap.getByTestId("shap-logit").locator("tbody tr")).toHaveCount(6);
  await expect(
    page.getByTestId("karta-narratora").getByRole("heading", { level: 3 }),
  ).toBeVisible();
  await expect(page.getByTestId("karta-adwokata").getByRole("link")).toHaveCount(1);
  // odnośnik zdania Narratora: kotwica karty agenta na tej samej stronie, bez przejścia sceny
  await page
    .getByTestId("karta-narratora")
    .getByRole("link", { name: "Trend", exact: true })
    .first()
    .click();
  await expect(page).toHaveURL(new RegExp(`/aktywa/${BTC}#agent-trend$`));
  await zapiszTekst(page, "kino-aktywo-ai");
});

test("kino: niezalogowany widzi zaproszenia; Zapytaj rynek i Konto w nawigacji sceny", async ({
  page,
}) => {
  await page.goto("/rynek");
  await naglowekKina(page)
    .getByRole("link", { name: /Zapytaj rynek/ })
    .click();
  await naMiejscu(page, /\/zapytaj$/, "Pytania o rynek");
  await expect(page.locator('[data-stan="niezalogowany"]')).toBeVisible();
  await expect(page.getByTestId("formularz-czatu")).toHaveCount(0);
  await zapiszTekst(page, "kino-czat-niezalogowany");
  // zaproszenie do logowania prowadzi do Konta w scenie
  await page.getByRole("link", { name: "Logowanie i nowe konto" }).click();
  await naMiejscu(page, /\/konto$/, "Moje konto");
  await expect(page.locator('[data-stan="gosc"]')).toBeVisible();
  await zapiszTekst(page, "kino-konto-niezalogowany");
  // Moje konto: ikona w prawym rogu nagłówka, poza paskiem zakładek (prośba właściciela
  // 08.12.2026); na stronie konta oznaczona jako bieżąca
  const ikona = naglowekKina(page).getByRole("link", { name: "Moje konto" });
  await expect(ikona).toHaveAttribute("aria-current", "page");
  await expect(
    naglowekKina(page)
      .getByRole("navigation", { name: "Główna" })
      .getByRole("link", { name: /Konto/ }),
  ).toHaveCount(0);
  await naglowekKina(page)
    .getByRole("link", { name: /Laboratorium/ })
    .click();
  await naMiejscu(page, /\/laboratorium$/, "Laboratorium");
  await expect(
    page.getByTestId("sekcja-generatora").locator('[data-stan="niezalogowany"]'),
  ).toBeVisible();
});

test("kino: zalogowany: Konto, czat i generator w scenie", async ({ page }) => {
  await zaloguj(page);
  await page.goto("/konto");
  await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible();
  await expect(page.getByText("koza.testowa@example.com")).toBeVisible();
  await zapiszTekst(page, "kino-konto-zalogowany");

  await naglowekKina(page)
    .getByRole("link", { name: /Zapytaj rynek/ })
    .click();
  await naMiejscu(page, /\/zapytaj$/, "Pytania o rynek");
  await expect(page.getByTestId("formularz-czatu")).toHaveAttribute("data-gotowy", "tak");
  await page.getByLabel("Pytanie o rynek").fill("Jak wygląda ocena BTC?");
  await page.getByRole("button", { name: "Zapytaj" }).click();
  const w = page.getByTestId("wymiana").first();
  await expect(w).toHaveAttribute("data-status", "answered");
  await zapiszTekst(page, "kino-czat-zalogowany");
  // odnośnik odpowiedzi do dowodów aktywa prowadzi do Obserwatorium w scenie
  await w.getByRole("link", { name: /BTC/ }).first().click();
  await expect(page).toHaveURL(new RegExp(`/aktywa/${BTC}#agenci-tytul$`), PRZEJSCIE);

  await page.goto("/laboratorium");
  await expect(page.getByTestId("formularz-generatora")).toHaveAttribute("data-gotowy", "tak");
  await page
    .getByLabel("Opis strategii jednym zdaniem")
    .fill("EMA 20 i 50 na ETH przez ostatni rok, stop loss 5%");
  await page.getByRole("button", { name: "Pokaż konfigurację" }).click();
  const podglad = page.getByTestId("podglad-szkicu");
  await expect(podglad).toContainText("20 / 50 świec 1 h");
  expect((await zadaniaApi()).filter((z) => z.sciezka === "/v1/backtests")).toHaveLength(0);
  await podglad.getByRole("button", { name: "Uruchom test z tą konfiguracją" }).click();
  await expect(podglad.getByTestId("wyniki-testu")).toBeVisible();
  const testy = (await zadaniaApi()).filter((z) => z.sciezka === "/v1/backtests");
  expect(testy[0]?.cialo).toMatchObject({
    asset_id: ETH,
    strategy: { type: "ema_cross", fast: 20, slow: 50, stop_loss: 0.05 },
  });
  await zapiszTekst(page, "kino-generator-wynik");
});

test("kino: logowanie wyłączone na serwerze", async ({ page }) => {
  await page.goto(`${BEZ_LOGOWANIA}/konto`);
  await expect(page.getByRole("button", { name: "Zaloguj przez Google" })).toBeDisabled();
  await page.goto(`${BEZ_LOGOWANIA}/zapytaj`);
  await expect(page.locator('[data-stan="logowanie-wylaczone"]')).toBeVisible();
});

test("kino: dawne adresy /kino/* przekierowane 308, obrazy sceny pod /kino zostają", async ({
  request,
}) => {
  const dawne: [string, string][] = [
    // dawna Panorama to dziś Przegląd rynku (strona główna jest pod /)
    ["/kino", "/rynek"],
    ["/kino?intro=0", "/rynek?intro=0"],
    [`/kino/aktywa/${BTC}?interwal=4h`, `/aktywa/${BTC}?interwal=4h`],
    ["/kino/laboratorium", "/laboratorium"],
    ["/kino/metody", "/metody"],
    ["/kino/zapytaj", "/zapytaj"],
    ["/kino/konto", "/konto"],
  ];
  for (const [z, na] of dawne) {
    const odp = await request.get(z, { maxRedirects: 0 });
    expect(odp.status(), z).toBe(308);
    expect(odp.headers().location, z).toBe(na);
  }
  const obraz = await request.get("/kino/panorama.webp", { maxRedirects: 0 });
  expect(obraz.status()).toBe(200);
  expect(obraz.headers()["content-type"]).toBe("image/webp");
});

// Decyzja właściciela 08.12.2026: czasy w strefie przeglądarki, z datą i nazwą strefy.
// Pierwsza wizyta: serwer nie zna strefy (UTC), przeglądarka zapisuje ją w ciasteczku
// `strefa` i raz odświeża widok; kolejne strony serwer renderuje już w tej strefie.
test("kino: czas danych w strefie przeglądarki (Polska), jedno odświeżenie", async ({
  browser,
}) => {
  const kontekst = await browser.newContext({ timezoneId: "Europe/Warsaw", locale: "pl-PL" });
  const page = await kontekst.newPage();
  const odswiezenia: string[] = [];
  page.on("request", (r) => {
    const h = r.headers();
    if (h.rsc === "1" && !h["next-router-prefetch"]) odswiezenia.push(r.url());
  });
  await page.goto("/rynek");
  await expect(page.getByTestId("czas-danych")).toHaveText(
    /^Dane do \d{2}\.\d{2}\.\d{4}, \d{2}:00 CET$/,
  );
  await expect
    .poll(async () => (await kontekst.cookies()).find((c) => c.name === "strefa")?.value)
    .toBe("Europe/Warsaw");
  // strefa w ciasteczku = strefa przeglądarki, więc widok nie odświeża się w kółko
  await page.waitForTimeout(1500);
  expect(odswiezenia.length).toBeLessThanOrEqual(1);
  // następna strona od razu z serwera w strefie użytkownika (bez odświeżenia po stronie klienta)
  await page.goto(`/aktywa/${BTC}`);
  // własny kontekst, więc bez `page.goto` z pomoc.ts: czekamy na odsłonięcie treści (do tego
  // czasu karta jest w DOM dwa razy, ukryta kopia React; G12p3 na PR #252)
  await gotowyWidok(page);
  await expect(page.getByTestId("karta-oceny")).toHaveCount(1);
  await expect(page.getByTestId("karta-oceny")).toContainText(
    /Czas oceny\d{2}\.\d{2}\.\d{4}, \d{2}:00 CET/,
  );
  await kontekst.close();
});

// Pierwsza wizyta na stronie 404: zapis strefy i odświeżenie to w Next pełne przeładowanie
// dokumentu (raz); potem ciasteczko = strefa przeglądarki i strona stoi (bez pętli).
test("kino: pierwsza wizyta na stronie 404 przeładowuje ją raz i zapisuje strefę", async ({
  browser,
}) => {
  const kontekst = await browser.newContext({ timezoneId: "Europe/Warsaw", locale: "pl-PL" });
  const page = await kontekst.newPage();
  let wczytania = 0;
  page.on("load", () => {
    wczytania += 1;
  });
  const odp = await page.goto("/nie-ma-takiej-strony");
  expect(odp?.status()).toBe(404);
  await expect
    .poll(async () => (await kontekst.cookies()).find((c) => c.name === "strefa")?.value)
    .toBe("Europe/Warsaw");
  // nagłówek 404 nie ma czasu danych („Dane do —”); liczy się brak pętli przeładowań
  await page.waitForTimeout(1500);
  expect(wczytania).toBeLessThanOrEqual(2);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await kontekst.close();
});

test("kino: podmienione ciasteczko strefy nie psuje strony (serwer: UTC)", async ({ request }) => {
  for (const zla of ["Mars/Olympus", "%3Cscript%3E", "x".repeat(100)]) {
    const odp = await request.get("/rynek", { headers: { cookie: `strefa=${zla}` } });
    expect(odp.status(), zla).toBe(200);
    // nagłówek sceny wypełnia klient; czas danych z serwera stoi w „Dane na …” Przeglądu
    expect(await odp.text(), zla).toMatch(
      /\d{2}\.\d{2}\.\d{4}, \d{2}:00 UTC \(ostatnia pełna godzina/,
    );
  }
});
