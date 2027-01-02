import { mkdirSync } from "node:fs";
import path from "node:path";
import { BTC, expect, naglowekKina, scenariusz, test } from "./pomoc";

// Zrzuty panelu „Surowe liczby” na stronie aktywa (E12-2, persona quant, rozmowa 07) na
// komputerze 1440×900 i telefonie 390×844, w trybie zwykłym i zaawansowanym, ciemnym i jasnym,
// w docs/praca/gui/e12-2-quant/ (lista kontrolna spojnosc.md). Dane z atrapy API. Nie jest
// częścią bramki; odświeżenie: `QUANT_ZRZUTY=1 pnpm exec playwright test e2e/zrzuty-quant.spec.ts`.

const KATALOG = path.join(__dirname, "..", "..", "..", "docs", "praca", "gui", "e12-2-quant");
const ROZMIARY = [
  { nazwa: "1440", width: 1440, height: 900 },
  { nazwa: "390", width: 390, height: 844 },
] as const;

test.skip(!process.env.QUANT_ZRZUTY, "zrzuty tylko na żądanie (QUANT_ZRZUTY=1)");
test.use({ reducedMotion: "reduce" });
test.afterAll(async () => scenariusz("dane"));

for (const tryb of ["zwykly", "zaawansowany"] as const) {
  for (const motyw of ["ciemny", "jasny"] as const) {
    for (const r of ROZMIARY) {
      test(`zrzut: surowe liczby ${tryb} ${r.nazwa} ${motyw}`, async ({ page, context }) => {
        await scenariusz("dane");
        const url = "http://127.0.0.1:3210";
        await context.addCookies([
          { name: "tryb", value: tryb, url },
          ...(motyw === "jasny" ? [{ name: "motyw", value: "jasny", url }] : []),
        ]);
        await page.setViewportSize({ width: r.width, height: r.height });
        await page.goto(`/aktywa/${BTC}`);
        const panel = page.getByTestId("surowe-liczby");
        await expect(panel).toHaveAttribute("data-tryb", tryb);
        await page.waitForLoadState("networkidle");
        // przypięty nagłówek sceny nie wchodzi w zrzut panelu wyższego niż okno
        await naglowekKina(page).evaluate((e) => {
          for (const el of [e, ...e.querySelectorAll(":scope > nav")])
            (el as HTMLElement).style.position = "static";
        });
        await panel.scrollIntoViewIfNeeded();
        mkdirSync(KATALOG, { recursive: true });
        await panel.screenshot({
          path: path.join(KATALOG, `surowe-${tryb}-${r.nazwa}-${motyw}.jpg`),
          type: "jpeg",
          quality: 70,
          animations: "disabled",
        });
      });
    }
  }
}
