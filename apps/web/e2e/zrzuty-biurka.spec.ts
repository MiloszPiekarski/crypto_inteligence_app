import { mkdirSync } from "node:fs";
import path from "node:path";
import { expect, scenariusz, test, zaloguj } from "./pomoc";

// Zrzuty biurka Mózgu AI (BA8) na komputerze 1440×900 i telefonie 390×844, w
// docs/praca/gui/mozg/. Dane nagrane, nie z prawdziwego handlu. Nie jest częścią bramki;
// odświeżenie: `BIURKO_ZRZUTY=1 pnpm exec playwright test e2e/zrzuty-biurka.spec.ts`.

const KATALOG = path.join(__dirname, "..", "..", "..", "docs", "praca", "gui", "mozg");
const STANY = { dane: "konto-admin", puste: "biurko-puste", dziennik: "konto-admin" } as const;
const ROZMIARY = [
  { nazwa: "1440", width: 1440, height: 900 },
  { nazwa: "390", width: 390, height: 844 },
] as const;

test.skip(!process.env.BIURKO_ZRZUTY, "zrzuty tylko na żądanie (BIURKO_ZRZUTY=1)");
test.afterAll(async () => scenariusz("dane"));

test("zrzuty biurka", async ({ page }) => {
  mkdirSync(KATALOG, { recursive: true });
  await zaloguj(page, { sub: "zrzuty-biurka", email: "koza@example.com", name: "Koza z grani" });
  for (const r of ROZMIARY) {
    await page.setViewportSize({ width: r.width, height: r.height });
    for (const [nazwa, stan] of Object.entries(STANY)) {
      await scenariusz(stan);
      await page.goto(
        nazwa === "dziennik" ? "/mozg?dzien=2026-12-05&pokaz=all&przed=60&wpis=2" : "/mozg",
      );
      await expect(page.getByTestId("biurko")).toBeVisible();
      if (nazwa === "dane")
        await page.getByTestId("biurko-okazje-lista").locator("summary").first().click();
      await page.waitForLoadState("networkidle");
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({
        path: path.join(KATALOG, `biurko-${nazwa}-${r.nazwa}.jpg`),
        type: "jpeg",
        quality: 72,
        fullPage: true,
        animations: "disabled",
      });
    }
  }
});
