import { mkdirSync } from "node:fs";
import path from "node:path";
import type { Page } from "@playwright/test";
import { expect, scenariusz, test, zaloguj } from "./pomoc";

// Zrzuty sekcji „Moje konto” (E6, rozmowa 02): profil, bezpieczeństwo, zgody i panel
// administratora na komputerze 1440×900 i telefonie 390×844, w docs/praca/gui/konto/.
// Dane z atrapy API i atrapy OIDC (bez prawdziwych kont i adresów). Nie jest częścią bramki;
// odświeżenie: `KONTO_ZRZUTY=1 pnpm exec playwright test e2e/zrzuty-konta.spec.ts`.

const KATALOG = path.join(__dirname, "..", "..", "..", "docs", "praca", "gui", "konto");
const SEKCJE = ["profil", "bezpieczenstwo", "zgody", "admin"] as const;
const ROZMIARY = [
  { nazwa: "1440", width: 1440, height: 900 },
  { nazwa: "390", width: 390, height: 844 },
] as const;

test.skip(!process.env.KONTO_ZRZUTY, "zrzuty tylko na żądanie (KONTO_ZRZUTY=1)");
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

test("zrzuty sekcji konta z rolą administratora", async ({ page }) => {
  await zaloguj(page, { sub: "zrzuty-konta", email: "koza@example.com", name: "Koza z grani" });
  await scenariusz("konto-admin");
  for (const r of ROZMIARY) {
    await page.setViewportSize({ width: r.width, height: r.height });
    for (const s of SEKCJE) {
      await page.goto(`/konto?sekcja=${s}`);
      await expect(page.locator("#tytul-sekcji")).toBeVisible();
      if (s === "admin") {
        await expect(page.getByTestId("konta-admin").locator("[data-konto]")).toHaveCount(20);
      }
      // telefon: bez przewijania w poziomie (spojnosc.md, „Telefon”)
      const szerokosc = await page.evaluate(() => document.documentElement.scrollWidth);
      expect(szerokosc, `${s} ${r.nazwa}`).toBeLessThanOrEqual(r.width);
      await zrzut(page, `${s}-${r.nazwa}`);
    }
  }
});
