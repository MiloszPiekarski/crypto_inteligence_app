import type { Page } from "@playwright/test";
import { expect, naglowekKina, PORADA, scenariusz, test, zapiszTekst } from "./pomoc";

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

async function polskieWTresci(page: Page): Promise<string[]> {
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
    { pomin: POZA_ZAKRESEM, wzor: POLSKIE.source },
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
