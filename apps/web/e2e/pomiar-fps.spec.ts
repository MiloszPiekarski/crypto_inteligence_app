import type { Page } from "@playwright/test";
import { expect, naglowekKina, scenariusz, test } from "./pomoc";

// Pomiar płynności sceny (ADR-0010, decyzja Z6: 60 fps poza bramką, bo CI nie ma GPU; pomiar
// lokalny w raporcie docs/gates/G12p3.md). Nie jest częścią bramki; uruchomienie na
// komputerze z GPU: `KINO_FPS=1 pnpm exec playwright test e2e/pomiar-fps.spec.ts`.
// Wynik: odstępy między klatkami requestAnimationFrame (średnie fps, mediana i 95. percentyl
// czasu klatki, udział klatek dłuższych niż 1,5 × 16,7 ms) oraz renderer WebGL, żeby było
// widać, czy pomiar szedł na GPU, czy na programowym SwiftShader.

test.skip(!process.env.KINO_FPS, "pomiar tylko na żądanie (KINO_FPS=1)");
test.use({ viewport: { width: 1440, height: 900 } });
test.afterAll(async () => scenariusz("dane"));

type Wynik = { klatki: number; fps: number; mediana: number; p95: number; dlugie: number };

async function zmierz(page: Page, ms: number): Promise<Wynik> {
  return page.evaluate(
    (czas) =>
      new Promise<Wynik>((gotowe) => {
        const odstepy: number[] = [];
        let poprzednia = 0;
        let start = 0;
        const klatka = (t: number) => {
          if (!start) start = t;
          else odstepy.push(t - poprzednia);
          poprzednia = t;
          if (t - start < czas) requestAnimationFrame(klatka);
          else {
            const s = [...odstepy].sort((a, b) => a - b);
            const q = (p: number) => s[Math.min(s.length - 1, Math.floor(p * s.length))] ?? 0;
            gotowe({
              klatki: odstepy.length,
              fps: (odstepy.length * 1000) / (t - start),
              mediana: q(0.5),
              p95: q(0.95),
              dlugie: odstepy.filter((d) => d > 25).length / Math.max(1, odstepy.length),
            });
          }
        };
        requestAnimationFrame(klatka);
      }),
    ms,
  );
}

function opis(nazwa: string, w: Wynik): string {
  return `${nazwa}: ${w.fps.toFixed(1)} fps, ${w.klatki} klatek, mediana ${w.mediana.toFixed(1)} ms, p95 ${w.p95.toFixed(1)} ms, klatki > 25 ms: ${(100 * w.dlugie).toFixed(1)}%`;
}

test("płynność sceny: spoczynek Panoramy i przelot do Laboratorium", async ({ page }) => {
  await scenariusz("dane");
  await page.goto("/rynek");
  await page.waitForLoadState("networkidle");
  const renderer = await page.evaluate(() => {
    const gl = document.createElement("canvas").getContext("webgl2");
    const ext = gl?.getExtension("WEBGL_debug_renderer_info");
    return ext && gl ? String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : "brak WebGL2";
  });
  const spoczynek = await zmierz(page, 5000);
  const pomiarLotu = zmierz(page, 1600);
  await naglowekKina(page)
    .getByRole("link", { name: /Laboratorium strategii$/ })
    .click();
  const lot = await pomiarLotu;
  await expect(page).toHaveURL(/\/laboratorium$/);
  console.log(
    [
      `renderer WebGL: ${renderer}`,
      opis("spoczynek Panoramy (5 s)", spoczynek),
      opis("przelot Panorama → Laboratorium (1,6 s)", lot),
    ].join("\n"),
  );
});
