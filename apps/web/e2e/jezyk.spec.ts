import type { Page } from "@playwright/test";
import {
  expect,
  naglowekKina,
  otworzLaboratorium,
  PORADA,
  scenariusz,
  test,
  zaloguj,
  zapiszTekst,
} from "./pomoc";

// E12-5 (G12): przełącznik PL/EN w nagłówku sceny. Język w ciasteczku `jezyk` (te same
// adresy), `<html lang>` zgodny z językiem, rama sceny (nawigacja, baner porady, stopka,
// przełącznik animacji) przetłumaczona; wybór przeżywa przeładowanie. Treści zakładek są
// tłumaczone stopniowo (docs/gates/G12.md), więc test sprawdza tylko ramę.
const PORADA_EN =
  "This is not investment advice. GoatCash shows analysis results for information only; investment decisions are yours.";

test.beforeEach(async () => scenariusz("dane"));

test("domyślnie polski: lang=pl, nawigacja i porada po polsku", async ({ page }) => {
  await page.goto("/rynek");
  await expect(page.locator("html")).toHaveAttribute("lang", "pl");
  await expect(naglowekKina(page).getByRole("link", { name: "Przegląd rynku" })).toBeVisible();
  await expect(page.getByTestId("baner-porady")).toContainText(PORADA);
});

test("przełącznik: angielska rama na tym samym adresie, po przeładowaniu i z powrotem", async ({
  page,
}) => {
  await page.goto("/rynek");
  await page.getByTestId("przelacznik-jezyka").click();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page).toHaveURL(/\/rynek$/);
  const naglowek = naglowekKina(page);
  await expect(naglowek.getByRole("link", { name: "Market overview" })).toBeVisible();
  await expect(naglowek.getByRole("navigation", { name: "Main" })).toBeVisible();
  await expect(page.getByTestId("baner-porady")).toContainText(PORADA_EN);
  await expect(page.getByTestId("porada-stopka")).toContainText(PORADA_EN);
  await expect(page.getByRole("button", { name: /^Animations: (on|off)$/ })).toBeVisible();

  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(naglowek.getByRole("link", { name: "Strategy lab" })).toBeVisible();

  await page.getByTestId("przelacznik-jezyka").click();
  await expect(page.locator("html")).toHaveAttribute("lang", "pl");
  await expect(naglowek.getByRole("link", { name: "Laboratorium strategii" })).toBeVisible();
  await expect(page.getByTestId("baner-porady")).toContainText(PORADA);
});

// EN część 2 (rozmowa 07, E12): strona startowa i Przegląd rynku w całości po angielsku przy
// ciasteczku `jezyk=en`. W treści strony nie zostaje żadna polska litera poza treścią z API
// (nazwy aktywów; na stronie aktywa teksty komunikatów, powodów ryzyka, narracji i dowodów,
// oznaczone `data-z-api`) i panelami ścieżki sygnałów (E19, inna rozmowa: plan transakcji,
// wykres przyszłości, prognoza wahań). Sala sceny, jej przyciski, plan biura, biuro agentów
// i podglądy zakładek (EN część 3) są sprawdzane. Polski domyślnie bez zmian: te same
// nagłówki i zdania co przed tłumaczeniem.
const POLSKIE = /[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]/;
// przełącznik języka ma z definicji napis „Polski” / „Przełącz na polski”
const POZA_ZAKRESEM = [
  "[data-testid='przelacznik-jezyka']",
  "[data-z-api]",
  "[data-testid='plan-transakcji']",
  "[data-testid='przyszlosc']",
  "[data-testid='prognoza-wahan']",
].join(", ");

async function polskieWTresci(page: Page, pominTez = ""): Promise<string[]> {
  return wTresci(page, POLSKIE, pominTez);
}

// EN część 6: liczby i daty platformy po angielsku, czyli bez przecinka dziesiętnego
// („0,245”, „3,2%”, „1,5”), bez dat „08.12.2026”, bez nazw miesięcy i skrótów „tys./mln/mld”.
// Przecinek tysięcy („1,234.56”) jest dozwolony: po nim zawsze trzy cyfry i nigdy nie stoi po
// samym „0”.
const POLSKIE_LICZBY =
  /(^|[^\d,.])0,\d|\d,\d{1,2}(?!\d)|\d,\d{4,}|\b\d{2}\.\d{2}\.\d{4}\b|\b\d{2}\.\d{2} \d{2}:\d{2}\b|\d (tys\.|mln|mld)(?!\w)|\b(stycznia|lutego|marca|kwietnia|maja|czerwca|lipca|sierpnia|wrze\u015bnia|pa\u017adziernika|listopada|grudnia)\b/;

async function liczbyPoPolsku(page: Page, pominTez = ""): Promise<string[]> {
  return wTresci(page, POLSKIE_LICZBY, pominTez);
}

async function wTresci(page: Page, wzorzec: RegExp, pominTez = ""): Promise<string[]> {
  const pomin = pominTez ? `${POZA_ZAKRESEM}, ${pominTez}` : POZA_ZAKRESEM;
  return page.evaluate(
    ({ pomin, wzor }) => {
      const tresc = document.querySelector("main") as HTMLElement;
      const kopia = tresc.cloneNode(true) as HTMLElement;
      for (const el of kopia.querySelectorAll(`${pomin}, script, style, template`)) el.remove();
      // nazwy aktywów to treść z API (CoinGecko), nie tekst platformy
      for (const el of kopia.querySelectorAll(".drugorzedny, .kino-start__nazwa")) {
        if (/^[A-Z][\w .-]*$/.test(el.textContent ?? "")) el.remove();
      }
      for (const el of kopia.querySelectorAll("p, li, td, th, dt, dd, h1, h2, h3, span, div"))
        el.append("\n");
      const atrybuty = [...kopia.querySelectorAll("[aria-label], [title], [placeholder]")].flatMap(
        (el) => ["aria-label", "title", "placeholder"].map((a) => el.getAttribute(a) ?? ""),
      );
      return [...(kopia.textContent ?? "").split("\n"), ...atrybuty]
        .map((l) => l.replace(/\s+/g, " ").trim())
        .filter((l) => new RegExp(wzor).test(l));
    },
    { pomin, wzor: wzorzec.source },
  );
}

async function poAngielsku(page: Page) {
  const adres = new URL(test.info().project.use.baseURL as string);
  await page
    .context()
    .addCookies([{ name: "jezyk", value: "en", domain: adres.hostname, path: "/" }]);
}

test("EN: strona startowa po angielsku, bez polskich liter w treści", async ({ page }) => {
  await poAngielsku(page);
  await page.goto("/?intro=0");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page).toHaveTitle("GoatCash");
  await expect(page.locator("h1")).toHaveText("Understand the crypto market before you decide");
  await expect(page.getByRole("link", { name: "Go to Market overview" })).toBeVisible();
  await expect(page.getByTestId("start-rynki")).toContainText("Markets now");
  await expect(page.getByTestId("start-rynki").locator("thead")).toContainText("Price (USDT)");
  await expect(page.getByText("Frequently asked questions")).toBeVisible();
  expect(await polskieWTresci(page)).toEqual([]);
  await zapiszTekst(page, "kino-start-en");
  // zakładka „Rising” tabeli „Markets now” (adres jak po polsku)
  await page.goto("/?intro=0&rynki=rosna");
  await expect(
    page.getByTestId("start-rynki").getByRole("link", { name: "Rising" }),
  ).toHaveAttribute("aria-current", "true");
  expect(await polskieWTresci(page)).toEqual([]);
});

test("EN: Przegląd rynku po angielsku, bez polskich liter w treści", async ({ page }) => {
  await poAngielsku(page);
  await page.goto("/rynek");
  await expect(page).toHaveTitle("Market overview · GoatCash");
  await expect(page.locator("h1")).toHaveText("Market overview");
  await expect(page.getByTestId("zdanie-odpowiedz")).toContainText("In the last 24 h");
  await expect(page.getByTestId("karta-ryzyko")).toContainText("Risk (number of pairs)");
  await expect(page.getByTestId("gran-zmian")).toContainText("Price change in the last 24 h");
  // sala sceny na górze strony (na telefonie pierwsza rzecz na ekranie) i plan biura
  await expect(page.locator(".sala-podpis")).toHaveText(
    "02 / Market Illustration of the agents at work",
  );
  await expect(page.locator(".do-tresci")).toContainText("To content");
  await expect(page.locator(".sala-etykieta")).toHaveText("Office map");
  await expect(page.locator("#plan-biura h2")).toHaveText("Office map");
  const tabela = page.getByTestId("tabela-przegladu");
  await expect(tabela.locator("thead")).toContainText("Market state");
  await expect(page.getByLabel("Filter table")).toHaveAttribute("placeholder", "symbol or name");
  expect(await polskieWTresci(page)).toEqual([]);
  await zapiszTekst(page, "kino-przeglad-en");
  // filtr bez wyników: komunikat po angielsku
  await page.getByLabel("Filter table").fill("zzz");
  await expect(page.getByRole("region", { name: "All pairs" }).getByRole("status")).toHaveText(
    "No pair matches the filter “zzz”.",
  );
});

const AKTYWO = "/aktywa/2aa59170-4043-1bce-2e3f-7dec46717990";

test("EN: strona aktywa po angielsku, bez polskich liter poza treścią z API i E19", async ({
  page,
}) => {
  await poAngielsku(page);
  await page.goto(AKTYWO);
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator(".kino-kicker")).toHaveText("Asset");
  await expect(page.getByRole("navigation", { name: "Breadcrumbs" })).toContainText(
    "Market overview",
  );
  await expect(page.getByTestId("karta-oceny")).toContainText("Price direction");
  await expect(page.getByTestId("pasek-ryzyka")).toContainText("Risk");
  await expect(page.locator("#scenariusze-tytul")).toHaveText("Possible prices in 24 h");
  await expect(page.locator("#agenci-tytul")).toHaveText("What the agents say");
  await expect(page.getByRole("navigation", { name: "Agent desks" })).toBeVisible();
  await expect(page.locator(".biuro-wybor")).toContainText("Whole office");
  await expect(page.locator(".sala-podpis")).toHaveText(
    "04 / Asset analysis Illustration of the agents at work",
  );
  expect(await polskieWTresci(page)).toEqual([]);
  await zapiszTekst(page, "kino-aktywo-en");
  // stanowisko w biurze: opis agenta po angielsku
  await page.locator(".biuro-wybor button").nth(1).click();
  await expect(page.locator(".biuro-opis p")).not.toHaveText(POLSKIE);
});

test("EN: biuro agentów i podglądy zakładek na stronie startowej po angielsku", async ({
  page,
}) => {
  await poAngielsku(page);
  await page.goto("/?intro=0");
  await expect(page.locator(".biuro-wybor")).toContainText("Whole office");
  await expect(page.locator(".pokaz--laboratorium")).toContainText("Choosing a strategy");
  await expect(page.locator(".pokaz--stacja")).toContainText("How we check forecasts");
  await expect(page.locator(".pokaz--rozmowa")).toContainText("Example questions");
  await page.locator(".pokaz--rozmowa button").nth(2).click();
  await expect(page.locator(".pokaz--rozmowa p")).toContainText("What the agents say");
});

// EN część 4: Trafność modeli, Laboratorium (nagłówek i generator; formularz, wyniki i stół
// reliefowy zostają na kolejną część, docs/gates/G12.md), Zapytaj rynek z czatem, polityka
// prywatności, 404 i błąd widoku. Opisy agentów z API (`data-z-api`) poza zakresem.
test("EN: Trafność modeli po angielsku, bez polskich liter poza opisami z API", async ({
  page,
}) => {
  await poAngielsku(page);
  await page.goto("/metody");
  await expect(page).toHaveTitle("Model accuracy · GoatCash");
  await expect(page.locator("h1")).toHaveText("Model accuracy");
  await expect(page.getByTestId("przyrzad-stacji")).toContainText(
    "Do the models guess direction better than chance?",
  );
  await expect(page.getByTestId("tabela-metod").locator("thead")).toContainText(
    "90% interval coverage",
  );
  await expect(page.locator("#metody-tytul")).toHaveText("How the models work");
  expect(await polskieWTresci(page)).toEqual([]);
  await zapiszTekst(page, "kino-metody-en");
  // drugie źródło (prognozy na żywo) też po angielsku
  await page.getByRole("link", { name: "forecasts checked live" }).click();
  await expect(page.getByRole("link", { name: "forecasts checked live" })).toHaveAttribute(
    "aria-current",
    "true",
  );
  expect(await polskieWTresci(page)).toEqual([]);
});

// EN część 5: formularz testu, wynik (kafle, krzywa, transakcje), stół reliefowy, błędy
// walidacji z akcji serwera i generator strategii po angielsku; komunikaty z API (błąd testu,
// uwagi wyniku, opis i notatka szkicu) zostają w `data-z-api`.
test("EN: Laboratorium po angielsku: formularz, wynik testu i błędy walidacji", async ({
  page,
}) => {
  await poAngielsku(page);
  await otworzLaboratorium(page);
  await expect(page).toHaveTitle("Strategy lab · GoatCash");
  await expect(page.locator("h1")).toHaveText("Strategy lab");
  await expect(page.locator(".kino-tytul")).toContainText("Available assets");
  await expect(page.locator("#generator-tytul")).toHaveText("Strategy described in words");
  await expect(page.locator("#relief-tytul")).toHaveText("BTC price");
  await expect(page.getByTestId("przyklady-strategii")).toContainText(
    "Buy and hold: BTC, last year",
  );
  expect(await polskieWTresci(page)).toEqual([]);

  await page.getByLabel("EMA crossover").check();
  await page.getByRole("button", { name: "Run the test on history" }).click();
  const wyniki = page.getByTestId("wyniki-testu");
  await expect(wyniki).toBeVisible();
  await expect(page.getByTestId("wyniki-podsumowanie")).toContainText("following the");
  await expect(page.locator("#relief-tytul")).toHaveText(
    "The strategy versus just holding the asset",
  );
  await expect(wyniki.getByTestId("kafel-metryki").first()).toContainText("Profit or loss");
  await expect(wyniki.getByTestId("tabela-transakcji").locator("thead")).toContainText(
    "Exit reason",
  );
  expect(await polskieWTresci(page)).toEqual([]);
  await zapiszTekst(page, "kino-laboratorium-wynik-en");

  await page.getByLabel("Fast EMA").fill("abc");
  await page.getByRole("button", { name: "Run the test on history" }).click();
  await expect(page.getByText("A whole number from 2 to 500.")).toBeVisible();
  await expect(
    page.getByRole("alert").filter({ hasText: "The form has errors: 1." }),
  ).toBeVisible();
  expect(await polskieWTresci(page)).toEqual([]);
});

test("EN: generator strategii po angielsku: podgląd i wynik", async ({ page }) => {
  await zaloguj(page);
  await poAngielsku(page);
  await page.goto("/laboratorium");
  await expect(page.getByTestId("formularz-generatora")).toHaveAttribute("data-gotowy", "tak");
  await page.getByLabel("Strategy description in one sentence").fill("EMA 20 and 50 on ETH");
  await page.getByRole("button", { name: "Show the configuration" }).click();
  const podglad = page.getByTestId("podglad-szkicu");
  await expect(podglad).toContainText("Configuration preview");
  await expect(podglad).toContainText("20 / 50 (1 h candles)");
  await expect(page.getByTestId("wartosci-domyslne")).toContainText("starting capital");
  await podglad.getByRole("button", { name: "Run the test with this configuration" }).click();
  await expect(podglad.getByTestId("wyniki-testu")).toBeVisible();
  await expect(podglad.getByTestId("konto-papierowe-generator")).toContainText(
    "Turn on in a paper account",
  );
  expect(await polskieWTresci(page)).toEqual([]);
});

test("EN: Zapytaj rynek z czatem po angielsku", async ({ page }) => {
  await zaloguj(page);
  await poAngielsku(page);
  await page.goto("/zapytaj");
  await expect(page).toHaveTitle("Questions about the market · GoatCash");
  await expect(page.locator("h1")).toHaveText("Questions about the market (chat)");
  await expect(page.getByLabel("Question about the market")).toBeVisible();
  await expect(page.getByRole("button", { name: "Ask" })).toBeVisible();
  expect(await polskieWTresci(page)).toEqual([]);
});

test("EN: polityka prywatności po angielsku, z ciasteczkiem języka", async ({ page }) => {
  await poAngielsku(page);
  await page.goto("/prywatnosc");
  await expect(page).toHaveTitle("Privacy policy · GoatCash");
  await expect(page.locator("h1")).toHaveText("Privacy policy");
  const ciasteczka = page.getByTestId("lista-ciasteczek");
  for (const nazwa of ["state", "strefa", "porada", "jezyk", "gc_kapital"]) {
    await expect(ciasteczka.locator("code", { hasText: nazwa })).toHaveCount(1);
  }
  expect(await polskieWTresci(page)).toEqual([]);
  await zapiszTekst(page, "kino-prywatnosc-en");
});

test("EN: 404 i błąd widoku po angielsku", async ({ page }) => {
  await poAngielsku(page);
  await page.goto("/nie-ma-takiej-strony");
  await expect(page.locator("h1")).toHaveText("Page not found");
  await expect(page.locator("[data-widok='brak']").getByRole("link")).toHaveText("Market overview");
  expect(await polskieWTresci(page)).toEqual([]);
  await scenariusz("awaria-widoku");
  await page.goto("/rynek");
  await expect(page.locator("[data-stan='blad']")).toContainText("This view could not be shown");
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
});

test("PL domyślnie bez zmian: start i Przegląd rynku po polsku", async ({ page }) => {
  await page.goto("/?intro=0");
  await expect(page.locator("h1")).toHaveText("Zrozum rynek kryptowalut, zanim podejmiesz decyzję");
  await expect(page.getByTestId("start-rynki")).toContainText("Rynki teraz");
  await page.goto("/rynek");
  await expect(page).toHaveTitle("Przegląd rynku · GoatCash");
  await expect(page.getByTestId("zdanie-odpowiedz")).toContainText("W ostatnich 24 h");
  await expect(page.getByTestId("tabela-przegladu").locator("thead")).toContainText("Stan rynku");
  await expect(page.getByLabel("Filtr tabeli")).toHaveAttribute("placeholder", "symbol albo nazwa");
  await expect(page.locator(".sala-podpis")).toHaveText("02 / Rynek Ilustracja pracy agentów");
  await expect(page.locator(".sala-etykieta")).toHaveText("Plan biura");
});

test("PL domyślnie bez zmian: strona aktywa, biuro i podglądy po polsku", async ({ page }) => {
  await page.goto(AKTYWO);
  await expect(page.locator(".kino-kicker")).toHaveText("Aktywo");
  await expect(page.getByTestId("karta-oceny")).toContainText("Kierunek ceny");
  await expect(page.locator("#scenariusze-tytul")).toHaveText("Możliwe ceny za 24 h");
  await expect(page.locator("#agenci-tytul")).toHaveText("Co mówią agenci");
  await expect(page.locator(".biuro-wybor")).toContainText("Całe biuro");
  await page.goto("/?intro=0");
  await expect(page.locator(".pokaz--laboratorium")).toContainText("Wybór strategii");
  await expect(page.locator(".pokaz--laboratorium")).toContainText("Kup i trzymaj");
});

test("PL domyślnie bez zmian: Trafność modeli, Laboratorium i polityka prywatności", async ({
  page,
}) => {
  await page.goto("/metody");
  await expect(page).toHaveTitle("Trafność modeli · GoatCash");
  await expect(page.getByTestId("przyrzad-stacji")).toContainText(
    "Czy modele zgadują kierunek lepiej niż przypadek?",
  );
  await expect(page.locator("#metody-tytul")).toHaveText("Jak działają modele");
  await page.goto("/laboratorium");
  await expect(page.locator("h1")).toHaveText("Laboratorium strategii");
  await expect(page.locator("#generator-tytul")).toHaveText("Strategia opisana słowami");
  await expect(page.getByRole("button", { name: "Uruchom test na historii" })).toBeVisible();
  await expect(page.getByTestId("formularz-strategii")).toContainText(
    "Koszty (na każde wypełnienie)",
  );
  await page.goto("/prywatnosc");
  await expect(page.locator("h1")).toHaveText("Polityka prywatności");
  await expect(page.getByTestId("lista-ciasteczek")).toContainText("Ciasteczko sesji");
});

// EN część 6: liczby i daty w formacie angielskim na wszystkich przetłumaczonych zakładkach
// (poza treścią z API i panelami E19, jak w testach tekstu).
test("EN: liczby i daty po angielsku (kropka dziesiętna, „8 Dec 2026”)", async ({ page }) => {
  await poAngielsku(page);
  for (const adres of ["/?intro=0", "/rynek", AKTYWO, "/metody"]) {
    await page.goto(adres);
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    expect(await liczbyPoPolsku(page), adres).toEqual([]);
  }
  // nagłówek sceny „Data to …”: data po angielsku
  await expect(page.locator("main")).toContainText(/\d{1,2} [A-Z][a-z]{2} \d{4}, \d{2}:\d{2}/);
  // tabela Przeglądu: ceny z kropką dziesiętną
  await page.goto("/rynek");
  await expect(page.getByTestId("tabela-przegladu")).toContainText(/\d\.\d{2}/);
  await otworzLaboratorium(page);
  await page.getByLabel("EMA crossover").check();
  await page.getByRole("button", { name: "Run the test on history" }).click();
  await expect(page.getByTestId("wyniki-testu")).toBeVisible();
  expect(await liczbyPoPolsku(page), "laboratorium").toEqual([]);
  await expect(page.getByTestId("wyniki-podsumowanie")).toContainText(
    /\d{1,2} [A-Z][a-z]{2} \d{4}/,
  );
});

test("PL domyślnie bez zmian: liczby z przecinkiem i daty „08.12.2026”", async ({ page }) => {
  await page.goto("/rynek");
  await expect(page.locator("html")).toHaveAttribute("lang", "pl");
  await expect(page.getByTestId("tabela-przegladu")).toContainText(/\d,\d{2}/);
  await expect(page.locator("main")).toContainText(/\d{2}\.\d{2}\.\d{4}, \d{2}:\d{2}/);
});
