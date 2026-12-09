import {
  BEZ_POCZTY,
  BTC,
  ETH,
  expect,
  gotowyWidok,
  scenariusz,
  test,
  zaloguj,
  zapiszTekst,
} from "./pomoc";

// Audyt końcowy rozszerzenia 09.12.2026 (F3): stany, które miały tylko test jednostkowy albo
// żadnego: werdykt kierunku ze stroną (▲/▼), sesja wygasła między wejściem a wysłaniem
// (czat, generator), konto bez obserwowanych aktywów i strategii, logowanie Google bez poczty.

test.afterEach(async () => scenariusz("dane"));

test("werdykt ze stroną: ▲ i ▼ z szansą na stronie aktywa i w przeglądzie", async ({ page }) => {
  await scenariusz("werdykt");
  await page.goto(`/aktywa/${BTC}`);
  const werdykt = page.getByTestId("werdykt-kierunku");
  await expect(werdykt).toHaveAttribute("data-kierunek", "up");
  await expect(werdykt).toContainText("Kierunek na 24 h: ▲ przewaga wzrostu");
  await expect(werdykt).toContainText("Szansa wzrostu w 24 h: 61,2%");
  await expect(page.getByTestId("moneta")).toHaveAttribute("data-stan", "wzrost");
  await zapiszTekst(page, "stan-werdykt-wzrost");
  await page.goto(`/aktywa/${ETH}`);
  await expect(werdykt).toHaveAttribute("data-kierunek", "down");
  await expect(werdykt).toContainText("Kierunek na 24 h: ▼ przewaga spadku");
  await expect(werdykt).toContainText("Szansa wzrostu w 24 h: 38,7%");
  await expect(page.getByTestId("moneta")).toHaveAttribute("data-stan", "spadek");
  await page.goto("/?intro=0");
  const wiersze = page.getByTestId("tabela-przegladu").locator("tbody tr");
  await expect(wiersze).toHaveCount(20);
  await expect(wiersze.filter({ hasText: "przewaga wzrostu" })).toHaveCount(1);
  await expect(wiersze.filter({ hasText: "przewaga spadku" })).toHaveCount(1);
  await expect(wiersze.filter({ hasText: "brak przewagi" })).toHaveCount(18);
  await zapiszTekst(page, "stan-werdykt-przeglad");
});

test("sesja wygasła przed wysłaniem: czat i generator mówią to wprost", async ({
  page,
  context,
}) => {
  await zaloguj(page);
  await page.goto("/zapytaj");
  await expect(page.getByTestId("formularz-czatu")).toHaveAttribute("data-gotowy", "tak");
  await context.clearCookies();
  await page.getByLabel("Pytanie o rynek").fill("Jak wygląda ocena BTC?");
  await page.getByRole("button", { name: "Zapytaj" }).click();
  await expect(page.locator('[data-stan="bez-sesji"]')).toContainText("Sesja wygasła");
  await zapiszTekst(page, "stan-czat-bez-sesji");

  await zaloguj(page);
  await page.goto("/laboratorium");
  await expect(page.getByTestId("formularz-generatora")).toHaveAttribute("data-gotowy", "tak");
  await context.clearCookies();
  await page.getByLabel("Opis strategii jednym zdaniem").fill("EMA 20 i 50 na ETH przez rok");
  await page.getByRole("button", { name: "Pokaż konfigurację" }).click();
  await expect(page.locator('[data-stan="bez-sesji"]')).toBeVisible();
  await zapiszTekst(page, "stan-generator-bez-sesji");
});

test("konto bez obserwowanych aktywów i strategii: puste listy opisane", async ({ page }) => {
  await scenariusz("konto-puste");
  await zaloguj(page);
  await page.goto("/konto?sekcja=dane");
  await expect(page.locator('[data-stan="brak-obserwowanych"]')).toBeVisible();
  await expect(page.locator('[data-stan="brak-strategii"]')).toContainText(
    "Brak zapisanych strategii.",
  );
  await expect(page.getByTestId("obserwowane")).toHaveCount(0);
  await expect(page.getByTestId("strategie")).toHaveCount(0);
  await zapiszTekst(page, "stan-konto-puste");
});

test("logowanie Google bez poczty: rejestracja e-mailem wyłączona, Google działa", async ({
  page,
}) => {
  await page.goto(`${BEZ_POCZTY}/konto`);
  await gotowyWidok(page);
  await expect(page.locator('[data-stan="email-wylaczony"]')).toContainText(
    "Rejestracja i logowanie e-mailem są wyłączone na tym serwerze",
  );
  await expect(page.getByRole("button", { name: "Zaloguj przez Google" })).toBeEnabled();
  await expect(page.getByRole("button", { name: "Załóż konto" })).toHaveCount(0);
  await zapiszTekst(page, "stan-konto-bez-poczty");
});
