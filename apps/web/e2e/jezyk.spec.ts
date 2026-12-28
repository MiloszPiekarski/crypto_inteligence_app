import { expect, naglowekKina, PORADA, scenariusz, test } from "./pomoc";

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
