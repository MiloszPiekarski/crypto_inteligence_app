import { mkdirSync } from "node:fs";
import path from "node:path";
import type { Page } from "@playwright/test";
import {
  expect,
  otworzLaboratorium,
  otworzWidok,
  scenariusz,
  test,
  WIDOKI,
  zaloguj,
} from "./pomoc";

// Zrzuty sceny do pracy (plan zamiany, Z3: zrzuty zamiast makiet Figma): każdy widok w każdym
// stanie z WIDOKI na komputerze 1440×900 i główne widoki na telefonie 390×844, w
// docs/praca/gui/kino/. Nie jest częścią bramki; odświeżenie: `KINO_ZRZUTY=1 pnpm exec
// playwright test e2e/zrzuty-kina.spec.ts` (pierwszy ekran, JPEG, żeby repo nie puchło).

const KATALOG = path.join(__dirname, "..", "..", "..", "docs", "praca", "gui", "kino");
test.skip(!process.env.KINO_ZRZUTY, "zrzuty tylko na żądanie (KINO_ZRZUTY=1)");
test.afterAll(async () => scenariusz("dane"));

function nazwaPliku(plik: string): string {
  return plik
    .replace("/page.tsx", "")
    .replace(".tsx", "")
    .replace("[id]", "id")
    .replaceAll("/", "-");
}

async function zrzut(page: Page, nazwa: string): Promise<void> {
  mkdirSync(KATALOG, { recursive: true });
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: path.join(KATALOG, `${nazwa}.jpg`),
    type: "jpeg",
    quality: 72,
    animations: "disabled",
  });
}

async function zalogowane(page: Page, przedrostek: string): Promise<void> {
  await zaloguj(page);
  await zrzut(page, `${przedrostek}konto-zalogowany`);
  await page.goto("/zapytaj");
  await expect(page.getByTestId("formularz-czatu")).toHaveAttribute("data-gotowy", "tak");
  await page.getByLabel("Pytanie o rynek").fill("Jak wygląda ocena BTC?");
  await page.getByRole("button", { name: "Zapytaj" }).click();
  await expect(page.getByTestId("wymiana").first()).toHaveAttribute("data-status", "answered");
  await zrzut(page, `${przedrostek}czat-odpowiedz`);
  await page.goto("/laboratorium");
  await expect(page.getByTestId("formularz-generatora")).toHaveAttribute("data-gotowy", "tak");
  await page
    .getByLabel("Opis strategii jednym zdaniem")
    .fill("EMA 20 i 50 na ETH przez ostatni rok, stop loss 5%");
  await page.getByRole("button", { name: "Pokaż konfigurację" }).click();
  await expect(page.getByTestId("podglad-szkicu")).toContainText("ETH");
  await page.getByTestId("podglad-szkicu").scrollIntoViewIfNeeded();
  await page.screenshot({
    path: path.join(KATALOG, `${przedrostek}generator-podglad.jpg`),
    type: "jpeg",
    quality: 72,
    animations: "disabled",
  });
}

test.describe("komputer 1440×900", () => {
  test("intro, widoki i stany, wynik testu, zalogowany", async ({ page }) => {
    test.setTimeout(600_000);
    await scenariusz("dane");
    await page.goto("/");
    await page.waitForTimeout(2500);
    await zrzut(page, "intro");
    for (const [plik, widok] of Object.entries(WIDOKI)) {
      for (const stan of widok.scenariusze) {
        await otworzWidok(page, widok, stan);
        await zrzut(page, `${nazwaPliku(plik)}-${stan}`);
      }
    }
    await scenariusz("dane");
    await otworzLaboratorium(page);
    await page.getByRole("button", { name: "Uruchom test na historii" }).click();
    await expect(page.getByTestId("wyniki-testu").getByTestId("kafel-metryki")).toHaveCount(8);
    await zrzut(page, "laboratorium-wynik");
    await zalogowane(page, "");
  });
});

test.describe("telefon 390×844", () => {
  test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  test("główne widoki i zalogowany", async ({ page }) => {
    test.setTimeout(300_000);
    await scenariusz("dane");
    for (const plik of [
      "page.tsx",
      "aktywa/[id]/page.tsx",
      "laboratorium/page.tsx",
      "metody/page.tsx",
      "zapytaj/page.tsx",
      "konto/page.tsx",
    ]) {
      await otworzWidok(page, WIDOKI[plik] as (typeof WIDOKI)[string], "dane");
      await zrzut(page, `telefon-${nazwaPliku(plik)}`);
    }
    await zalogowane(page, "telefon-");
  });
});
