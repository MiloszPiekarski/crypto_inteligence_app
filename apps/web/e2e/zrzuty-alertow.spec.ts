import { mkdirSync } from "node:fs";
import path from "node:path";
import type { Page } from "@playwright/test";
import { expect, scenariusz, test, zaloguj } from "./pomoc";

// Zrzuty widoku „Alerty” (E13, rozmowa 08): skrzynka, reguły, kanały, ustawienia i wypisanie
// z e-maili na komputerze 1440×900 i telefonie 390×844, w docs/praca/gui/alerty/ (lista
// kontrolna spojnosc.md). Dane z atrapy API i atrapy OIDC. Nie jest częścią bramki;
// odświeżenie: `ALERTY_ZRZUTY=1 pnpm exec playwright test e2e/zrzuty-alertow.spec.ts`.

const KATALOG = path.join(__dirname, "..", "..", "..", "docs", "praca", "gui", "alerty");
const ROZMIARY = [
  { nazwa: "1440", width: 1440, height: 900 },
  { nazwa: "390", width: 390, height: 844 },
] as const;
const WIDOKI = [
  { nazwa: "skrzynka", adres: "/alerty" },
  { nazwa: "reguly", adres: "/alerty?sekcja=reguly" },
  { nazwa: "kanaly", adres: "/alerty?sekcja=kanaly" },
  { nazwa: "ustawienia", adres: "/alerty?sekcja=ustawienia" },
] as const;

test.skip(!process.env.ALERTY_ZRZUTY, "zrzuty tylko na żądanie (ALERTY_ZRZUTY=1)");
test.afterAll(async () => scenariusz("dane"));

async function zrzut(page: Page, nazwa: string): Promise<void> {
  mkdirSync(KATALOG, { recursive: true });
  await page.waitForLoadState("networkidle");
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: path.join(KATALOG, `${nazwa}.jpg`),
    type: "jpeg",
    quality: 72,
    fullPage: true,
    animations: "disabled",
  });
}

test("zrzuty widoku Alerty", async ({ page }) => {
  await scenariusz("dane");
  for (const r of ROZMIARY) {
    await page.setViewportSize({ width: r.width, height: r.height });
    await page.goto("/alerty/wypisz?token=atrapa-wypisz");
    await expect(page.getByTestId("wypisanie")).toBeVisible();
    await zrzut(page, `wypisanie-${r.nazwa}`);
  }
  await zaloguj(page, { sub: "zrzuty-alertow", email: "koza@example.com", name: "Koza z grani" });
  for (const r of ROZMIARY) {
    await page.setViewportSize({ width: r.width, height: r.height });
    for (const w of WIDOKI) {
      await page.goto(w.adres);
      await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible();
      const szerokosc = await page.evaluate(() => document.documentElement.scrollWidth);
      expect(szerokosc, `${w.nazwa} ${r.nazwa}`).toBeLessThanOrEqual(r.width);
      await zrzut(page, `${w.nazwa}-${r.nazwa}`);
    }
  }
});
