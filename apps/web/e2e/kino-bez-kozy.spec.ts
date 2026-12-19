import { expect, scenariusz, test } from "./pomoc";

// Znak kozy nad szczytem grani (fala 4, 12.12.2026) usunięty 17.12.2026 na prośbę właściciela
// („na górze tej jakby góry jest koza - usuń ją”): w kadrze Przeglądu rynku nad granią nie ma
// płótna kozy, a warstwa podpisów kadru ma tylko etykiety tekstowe. Koza zostaje w intro
// i w nagłówku.

test.beforeEach(async () => scenariusz("dane"));

test("Przegląd rynku: nad szczytem grani nie ma kozy", async ({ page }) => {
  await page.goto("/rynek");
  await expect(page.getByRole("heading", { level: 1, name: "Przegląd rynku" })).toBeVisible();
  // dawny znak pojawiał się ok. 0,9 s po starcie sceny; czekamy dłużej
  await page.waitForTimeout(2000);
  await expect(page.locator("canvas.kino-koza")).toHaveCount(0);
  await expect(page.locator(".kino-etykiety canvas")).toHaveCount(0);
  await expect(page.locator(".kino-etykiety .kino-etykieta--stacja")).toContainText("GoatCash");
});
