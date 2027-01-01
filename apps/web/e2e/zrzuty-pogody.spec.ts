import { mkdirSync } from "node:fs";
import path from "node:path";
import { expect, scenariusz, test } from "./pomoc";

// Zrzuty paneli „Pogoda rynkowa” i „Najnowsze wiadomości” na Przeglądzie rynku (E12-4,
// rozmowa 07) na komputerze 1440×900 i telefonie 390×844, w trybie ciemnym i jasnym, w
// docs/praca/gui/e12-4-pogoda/ (lista kontrolna spojnosc.md). Dane z atrapy API, scenariusz
// „werdykt” (BTC i ETH z przewagą kierunku). Nie jest częścią bramki; odświeżenie:
// `POGODA_ZRZUTY=1 pnpm exec playwright test e2e/zrzuty-pogody.spec.ts`.

const KATALOG = path.join(__dirname, "..", "..", "..", "docs", "praca", "gui", "e12-4-pogoda");
const ROZMIARY = [
  { nazwa: "1440", width: 1440, height: 900 },
  { nazwa: "390", width: 390, height: 844 },
] as const;

test.skip(!process.env.POGODA_ZRZUTY, "zrzuty tylko na żądanie (POGODA_ZRZUTY=1)");
test.use({ reducedMotion: "reduce" });
test.afterAll(async () => scenariusz("dane"));

for (const motyw of ["ciemny", "jasny"] as const) {
  for (const r of ROZMIARY) {
    test(`zrzut: pogoda i wiadomości ${r.nazwa} ${motyw}`, async ({ page, context }) => {
      await scenariusz("werdykt");
      if (motyw === "jasny")
        await context.addCookies([{ name: "motyw", value: "jasny", url: "http://127.0.0.1:3210" }]);
      await page.setViewportSize({ width: r.width, height: r.height });
      await page.goto("/rynek");
      const pogoda = page.getByTestId("pogoda-rynkowa");
      await expect(pogoda).toBeVisible();
      await page.waitForLoadState("networkidle");
      mkdirSync(KATALOG, { recursive: true });
      for (const [id, nazwa] of [
        ["pogoda-rynkowa", "pogoda"],
        ["wiadomosci", "wiadomosci"],
      ] as const) {
        const panel = page.getByTestId(id);
        await panel.scrollIntoViewIfNeeded();
        await panel.screenshot({
          path: path.join(KATALOG, `${nazwa}-${r.nazwa}-${motyw}.jpg`),
          type: "jpeg",
          quality: 75,
          animations: "disabled",
        });
      }
    });
  }
}
