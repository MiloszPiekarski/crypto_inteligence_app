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

test("telefon 390 px: bez przewijania w poziomie", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await administrator(page);
  await page.goto("/mozg");
  await expect(page.getByTestId("biurko")).toBeVisible();
  await expect(naglowekKina(page)).toBeVisible();
  await page.getByTestId("biurko-okazje-lista").locator("summary").first().click();
  const { szer, okno } = await page.evaluate(() => ({
    szer: document.documentElement.scrollWidth,
    okno: window.innerWidth,
  }));
  expect(szer).toBeLessThanOrEqual(okno);
  await stanWidoku(page, "telefon");
});
