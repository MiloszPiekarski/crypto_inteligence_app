import { expect, scenariusz, test } from "./pomoc";

// E12-10 (G12) i G12p3 (`web-kino-bez-webgl`): przeglądarka z WebGL liczonym na procesorze
// (Chromium bez GPU: SwiftShader) dostaje tryb bez WebGL, bo cząstki na procesorze blokowały
// wątek główny (Lighthouse). Ten test widzi prawdziwą nazwę renderera (bez podmiany z pomoc.ts).
test.beforeEach(async () => scenariusz("dane"));

test.describe("renderer programowy", () => {
  test.use({ rendererSprzetowy: false });
  test("scena bez WebGL, słupy grani z CSS, bez błędów w konsoli", async ({ page }) => {
    const bledy: string[] = [];
    page.on("console", (m) => {
      if (m.type() === "error") bledy.push(m.text());
    });
    page.on("pageerror", (e) => bledy.push(e.message));
    const renderer = await (async () => {
      await page.goto("about:blank");
      return page.evaluate(() => {
        const gl = document.createElement("canvas").getContext("webgl2");
        if (!gl) return "";
        const info = gl.getExtension("WEBGL_debug_renderer_info");
        return String(info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : "");
      });
    })();
    test.skip(!/swiftshader|llvmpipe|softpipe|software/i.test(renderer), `GPU: ${renderer}`);
    await page.goto("/rynek");
    await expect(page.locator(".kino")).toHaveAttribute("data-webgl", "0");
    const slup = page.locator("[data-kino-gran] .kgran__slup").first();
    await expect(slup).toBeVisible();
    await expect(page.getByTestId("tabela-przegladu")).toBeVisible();
    expect(bledy).toEqual([]);
  });
});

test.describe("renderer sprzętowy (podmiana nazwy jak w pozostałych e2e)", () => {
  test.use({ rendererSprzetowy: true });
  test("scena z WebGL: pozostałe e2e nadal sprawdzają cząstki", async ({ page }) => {
    await page.goto("/rynek");
    await expect(page.locator(".kino")).toHaveAttribute("data-webgl", "1");
  });
});
