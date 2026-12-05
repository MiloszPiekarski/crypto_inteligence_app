import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";
import { BTC, otworzLaboratorium, scenariusz, WIDOKI } from "./pomoc";

test.afterAll(async () => scenariusz("dane"));

/** axe (WCAG 2.2 A i AA): zero naruszeń krytycznych i poważnych (NF-06, G12p). */
async function sprawdz(page: Page, opis: string): Promise<void> {
  // animacje wejścia zmieniają przezroczystość i pozycję: axe ma widzieć stan końcowy,
  // także dla sekcji dosłanych strumieniem po pierwszym nagłówku
  await page.waitForLoadState("networkidle");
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
      await scenariusz(stan);
      await page.goto(widok.adres);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await sprawdz(page, `${widok.adres} [${stan}]`);
    });
  }
}

test("axe: strona aktywa z rozwiniętymi szczegółami i podpowiedzią", async ({ page }) => {
  await scenariusz("dane");
  await page.goto(`/aktywa/${BTC}?interwal=1d`);
  await page.getByTestId("agent-trend").getByText("Dlaczego?").click();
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
  await page.goto("/");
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
