import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import {
  expect,
  naglowekKina,
  PORADA,
  scenariusz,
  test,
  zadaniaApi,
  zaloguj,
  zapiszTekst,
} from "./pomoc";

// Biurko Mózgu AI (E21b, BA8) w zakładce „Mózg AI”: tylko administrator po silnym logowaniu.
// Dane: `fixtures/brain-desk.json` z prawdziwego silnika i zespołu agentów (zgodność z OpenAPI
// sprawdza scripts/web_fixtures_check.py).

test.afterEach(async () => scenariusz("dane"));

let numer = 0;
async function administrator(page: Page): Promise<void> {
  numer += 1;
  const email = `biurko.${Date.now()}.${numer}@example.com`;
  await zaloguj(page, { sub: `biurko-${email}`, email, name: "Właściciel" });
  await scenariusz("konto-admin");
}

async function stanWidoku(page: Page, nazwa: string): Promise<void> {
  await page.waitForLoadState("networkidle");
  await zapiszTekst(page, `kino-biurko-${nazwa}`);
  // po przejściu do kotwicy pasek nagłówka zasłania część pola, a axe liczy to jako mały cel
  await page.evaluate(() => window.scrollTo(0, 0));
  const wynik = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"])
    .analyze();
  const powazne = wynik.violations
    .filter((v) => v.impact === "critical" || v.impact === "serious")
    .map((v) => `${v.id} (${v.impact}): ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
  expect(powazne, nazwa).toEqual([]);
  await expect(page.getByTestId("porada-stopka")).toContainText(PORADA);
}

test("gość i zwykłe konto: bez biurka i bez pytania API o nie", async ({ page }) => {
  await page.goto("/mozg");
  await expect(page.getByTestId("mozg-wniosek")).toBeVisible();
  await expect(page.getByTestId("biurko")).toHaveCount(0);
  await zaloguj(page, { sub: "biurko-zwykly", email: "zwykly.biurko@example.com", name: "Ktoś" });
  await page.goto("/mozg");
  await expect(page.getByTestId("mozg-wniosek")).toBeVisible();
  await expect(page.getByTestId("biurko")).toHaveCount(0);
  expect((await zadaniaApi()).some((z) => z.sciezka.startsWith("/v1/admin/"))).toBe(false);
});

test("administrator widzi stan, pozycje, okazje z głosami i limity", async ({ page }) => {
  await administrator(page);
  await page.goto("/mozg");
  await expect(page.getByTestId("biurko-zdanie")).toHaveText(
    "Mózg działa i co minutę sprawdza rynek.",
  );
  await expect(page.getByTestId("biurko-wirtualne")).toContainText(
    "wirtualne, bez dowodu przewagi",
  );
  await expect(page.getByTestId("biurko")).toContainText("10 056,00 USD");
  await expect(page.getByTestId("biurko-pozycje").locator("tbody tr")).toHaveCount(2);
  await expect(page.getByTestId("biurko-pozycje")).toContainText("czeka na cenę wejścia");
  const okazje = page.getByTestId("biurko-okazje-lista").locator("[data-okazja]");
  await expect(okazje).toHaveCount(3);
  const pierwsza = okazje.first();
  await expect(pierwsza).toContainText("odrzucona (reżim rynku nieznany)");
  await expect(pierwsza.getByTestId("sceptyk")).toContainText("Cena Bitcoina spadła");
  await pierwsza.locator("summary").click();
  await expect(pierwsza).toContainText("Arkusz zleceń:");
  await expect(okazje.nth(1)).toContainText("przyjęta");
  await expect(okazje.nth(2)).toContainText("Agenci nie zdążyli ocenić tej okazji.");
  await expect(page.getByTestId("biurko-limity-tabela").locator("tbody tr")).toHaveCount(8);
  await expect(page.getByTestId("biurko-strategie-tabela")).toContainText("poniżej 100");
  await stanWidoku(page, "dane");
});

test("zatrzymanie: prośba czeka, druga taka sama odmówiona, zamknięcie wymaga zgody", async ({
  page,
}) => {
  await administrator(page);
  await page.goto("/mozg");
  const stop = page.getByTestId("prosba-stop");
  await expect(stop).toHaveAttribute("data-gotowy", "tak", { timeout: 20_000 });
  await stop.getByRole("button", { name: "Zatrzymaj" }).click();
  await expect(stop.locator('[data-stan="ok"]')).toContainText("Prośba wysłana");
  // wysłana to nie wykonana: stan mózgu bez zmian, prośba czeka
  await expect(page.getByTestId("biurko-prosby").locator("li").first()).toContainText(
    "Zatrzymaj: czeka",
  );
  await expect(page.getByTestId("biurko-zdanie")).toHaveAttribute("data-stan-mozgu", "working");
  await stop.getByRole("button", { name: "Zatrzymaj" }).click();
  await expect(stop.locator('[data-stan="blad"]')).toContainText("już czeka");
  // zamknięcie pozycji: bez zaznaczenia zgody przeglądarka nie wyśle formularza
  await page.locator("summary", { hasText: "Zatrzymaj i zamknij" }).click();
  const zamknij = page.getByTestId("prosba-stop_flatten");
  await zamknij.getByRole("button").click();
  const wyslane = async () =>
    (await zadaniaApi())
      .filter((z) => z.sciezka === "/v1/admin/brain/requests")
      .map((z) => z.cialo);
  expect(await wyslane()).toEqual([{ kind: "stop" }, { kind: "stop" }]);
  await zamknij.getByRole("checkbox").check();
  await zamknij.getByRole("button").click();
  await expect(zamknij.locator('[data-stan="ok"]')).toContainText("Prośba wysłana");
  expect(await wyslane()).toEqual([{ kind: "stop" }, { kind: "stop" }, { kind: "stop_flatten" }]);
  await stanWidoku(page, "prosby");
});

test("mózg nie ruszył, stoi albo baza nie odpowiada: ekran mówi to wprost", async ({ page }) => {
  await administrator(page);
  await scenariusz("biurko-puste");
  await page.goto("/mozg");
  const zdanie = page.getByTestId("biurko-zdanie");
  await expect(zdanie).toHaveText("Mózg jeszcze nie zaczął pracy.");
  // bez liczb, których nie ma: brak kapitału, pozycji i limitów zamiast zer
  await expect(page.getByTestId("biurko-wirtualne")).toHaveCount(0);
  await expect(page.getByTestId("biurko-limity-tabela")).toHaveCount(0);
  await expect(page.getByText("Ostatnie okazje")).toHaveCount(0);
  await stanWidoku(page, "puste");

  await scenariusz("biurko-nie-dziala");
  await page.goto("/mozg");
  await expect(zdanie).toHaveAttribute("data-stan-mozgu", "down");
  await expect(zdanie).toContainText("Mózg nie działa");
  await expect(page.getByTestId("biurko-stare-ceny")).toContainText("ceny i wyniki są z chwili");
  await expect(page.getByTestId("biurko-pozycje")).toContainText("Ostatnia znana cena");
  await expect(page.getByTestId("biurko")).not.toContainText("Cena teraz");
  await expect(page.getByTestId("biurko")).not.toContainText("Ostatnia minuta");
  await stanWidoku(page, "nie-dziala");

  await scenariusz("biurko-awaria");
  await page.goto("/mozg");
  await expect(page.getByTestId("mozg-wniosek")).toBeVisible();
  await expect(page.getByTestId("biurko")).toHaveCount(0);
  await expect(page.getByText("Biurko Mózgu AI").first()).toBeVisible();
  await stanWidoku(page, "awaria");
});

test("światła i pogoda: słowo obok barwy, a przerwa w pracy mózgu jest przerwą", async ({
  page,
}) => {
  await administrator(page);
  await page.goto("/mozg");
  const swiatla = page.getByTestId("biurko-swiatla-lista").locator("li");
  await expect(swiatla).toHaveCount(4);
  await expect(page.locator('[data-swiatlo="data"]')).toContainText("w porządku");
  await expect(page.locator('[data-swiatlo="regime"]')).toContainText("uwaga");
  await expect(page.getByTestId("biurko-pogoda-zdanie")).toContainText(
    "Rynek: spokojny wzrost, od",
  );
  await expect(page.getByTestId("biurko-pogoda-zdanie")).toContainText("wybicie na wzrost");
  await page.locator("summary", { hasText: "Historia stanów rynku" }).click();
  const wiersze = page.getByTestId("biurko-pogoda-tabela").locator("tbody tr");
  await expect(wiersze).toHaveCount(6);
  await expect(wiersze.first()).toContainText("teraz");
  await expect(page.getByTestId("biurko-pogoda-tabela")).toContainText("mózg nie działał");
  await stanWidoku(page, "pogoda");
  await scenariusz("biurko-nie-dziala");
  await page.goto("/mozg");
  await expect(page.locator('[data-swiatlo][data-stan="unknown"]')).toHaveCount(4);
  await expect(page.getByTestId("biurko-pogoda-zdanie")).toHaveText(
    "Nie wiadomo: mózg nie działa.",
  );
});

test("zepsuty wpis zabiera tylko to, czego nie wiadomo: pozycje i „zatrzymaj” zostają", async ({
  page,
}) => {
  await administrator(page);
  await scenariusz("biurko-nieczytelne");
  await page.goto("/mozg");
  await expect(page.getByTestId("biurko-bez-wyniku")).toContainText("nie da się policzyć");
  await expect(page.getByTestId("biurko")).not.toContainText("Zamknięte transakcje");
  await expect(page.getByTestId("biurko-strategie-tabela")).toHaveCount(0);
  await expect(page.getByTestId("biurko-pozycje").locator("tbody tr")).toHaveCount(2);
  await expect(page.locator('[data-swiatlo][data-stan="unknown"]')).toHaveCount(4);
  await expect(page.getByTestId("biurko-pogoda-zdanie")).toHaveText(
    "Nie wiadomo: ostatniej decyzji nie da się odczytać.",
  );
  await expect(page.getByTestId("prosba-stop").getByRole("button")).toBeVisible();
  await stanWidoku(page, "nieczytelne");
});

test("dziennik: pyta dopiero po wysłaniu, filtruje, odtwarza decyzję", async ({ page }) => {
  await administrator(page);
  await page.goto("/mozg");
  const pytania = async () =>
    (await zadaniaApi()).filter((z) => z.sciezka.startsWith("/v1/admin/brain/decisions"));
  const formularz = page.getByTestId("formularz-dziennika");
  await expect(formularz).toBeVisible();
  expect(await pytania()).toHaveLength(0);
  await formularz.getByLabel("Dzień").fill("2026-12-05");
  await formularz.getByLabel("Pokaż").selectOption("all");
  await formularz.getByRole("button").click();
  const lista = page.getByTestId("biurko-dziennik-lista").locator("[data-wpis]");
  await expect(lista).toHaveCount(6);
  await expect(lista.nth(0)).toContainText("Zmniejszenie ryzyka");
  await expect(lista.nth(1)).toContainText("Zatrzymanie z panelu");
  await expect(lista.nth(2)).toContainText("(decyzji: 22)");
  await expect(lista.nth(5)).toContainText("Wynik po kosztach: ▲ 49,79 USD");
  await stanWidoku(page, "dziennik");
  await page.getByRole("link", { name: "Wcześniejsze wpisy" }).click();
  await expect(lista.last()).toContainText("Start: kapitał wirtualny");
  await formularz.getByLabel("Waluta").fill("eth");
  await formularz.getByLabel("Pokaż").selectOption("accepted");
  await formularz.getByRole("button").click();
  await expect(lista).toHaveCount(1);
  await expect(lista).toContainText("przyjęta");
  await page.getByRole("link", { name: "Odtwórz decyzję 2" }).click();
  const wpis = page.getByTestId("biurko-wpis");
  await expect(wpis.locator('[data-odtworzenie="same"]')).toContainText("wynik jest ten sam");
  await wpis.locator("summary", { hasText: "Pełny opis karty" }).click();
  await expect(wpis).toContainText("wirtualne, bez dowodu przewagi");
  await stanWidoku(page, "odtworzenie");
  await page.getByRole("link", { name: "Zamknij dziennik" }).click();
  await expect(lista).toHaveCount(0);
});

test("dziennik: zły dzień, zła waluta, brak wpisu", async ({ page }) => {
  await administrator(page);
  await page.goto("/mozg?dzien=2026-02-31");
  const panel = page.locator('section[aria-labelledby="biurko-dziennik"]');
  await expect(panel).toContainText("Dzień ma postać");
  await page.goto("/mozg?dzien=2026-12-05&waluta=%25%27");
  await expect(panel).toContainText("Waluta to skrót");
  await page.goto("/mozg?dzien=2026-12-04");
  await expect(panel).toContainText("Tego dnia nie ma takich wpisów.");
  await page.goto("/mozg?dzien=2026-12-05&wpis=77");
  await expect(page.locator("#biurko-wpis")).toContainText("Nie ma decyzji z tym numerem");
});

test("raport tygodnia: pyta dopiero po otwarciu, liczby z dziennika", async ({ page }) => {
  await administrator(page);
  await page.goto("/mozg");
  const panel = page.locator('section[aria-labelledby="biurko-tydzien"]');
  await expect(panel.getByRole("link", { name: "Poprzedni tydzień" })).toBeVisible();
  const pytania = async () =>
    (await zadaniaApi()).filter((z) => z.sciezka.startsWith("/v1/admin/brain/week"));
  expect(await pytania()).toHaveLength(0);
  await panel.getByRole("link", { name: "Poprzedni tydzień" }).click();
  await expect(page.getByTestId("tydzien-zdania")).toContainText(
    "Znalezione okazje: 7. Przyjęte 1, odrzucone 6, zauważone za późno 0.",
  );
  await expect(panel).toContainText(
    "Najlepsza transakcja: ETH na wzrost, wybicie (koniec: cel), wynik ▲ 49,79",
  );
  await expect(page.getByTestId("tydzien-strategie").locator("tbody tr")).toHaveCount(1);
  await expect(page.getByTestId("tydzien-odmowy")).toContainText("stan rynku nieznany");
  await panel.locator("summary").click();
  await expect(page.getByTestId("tydzien-agenci").locator("tbody tr")).toHaveCount(15);
  await stanWidoku(page, "tydzien");
  await panel.getByRole("link", { name: "Ten tydzień" }).click();
  await expect(panel).toContainText("tydzień jeszcze trwa");
  await expect(panel).toContainText("Polecenia właściciela: zatrzymania 1.");
  await page.goto("/mozg?tydzien=5");
  await expect(panel).toContainText("W tym tygodniu mózg nie pracował.");
  await panel.getByRole("link", { name: "Zamknij raport" }).click();
  await expect(page.getByTestId("tydzien-zdania")).toHaveCount(0);
});

test("telefon 390 px: bez przewijania w poziomie", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await administrator(page);
  await page.goto("/mozg");
  await expect(page.getByTestId("biurko")).toBeVisible();
  await expect(naglowekKina(page)).toBeVisible();
  await page.getByTestId("biurko-okazje-lista").locator("summary").first().click();
  const miesciSie = async () => {
    const { szer, okno } = await page.evaluate(() => ({
      szer: document.documentElement.scrollWidth,
      okno: window.innerWidth,
    }));
    expect(szer).toBeLessThanOrEqual(okno);
  };
  await miesciSie();
  await page.goto("/mozg?tydzien=1");
  await page.locator('section[aria-labelledby="biurko-tydzien"] summary').click();
  await expect(page.getByTestId("tydzien-agenci")).toBeVisible();
  await miesciSie();
  await page.goto("/mozg?dzien=2026-12-05&pokaz=all&wpis=2");
  await expect(page.getByTestId("biurko-wpis")).toBeVisible();
  await page.locator("summary", { hasText: "Historia stanów rynku" }).click();
  await page
    .getByTestId("biurko-wpis")
    .locator("summary", { hasText: "Szczegóły dla zaawansowanych" })
    .click();
  await miesciSie();
  await stanWidoku(page, "telefon");
});
