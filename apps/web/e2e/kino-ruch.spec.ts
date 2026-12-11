import type { Page } from "@playwright/test";
import { expect, naglowekKina, naMiejscu, scenariusz, test } from "./pomoc";

// G12p3, `web-kino-ruch`: ustawienie systemu „ogranicz ruch” i przełącznik „Animacje” w nagłówku.
// W trybie spokojnym scena nie prowadzi lotu cząstek (kształt zmienia się skokiem), przejście
// między zakładkami (odlot + przylot, bez czekania na serwer) trwa najwyżej 1 s, animacje CSS
// są wyłączone, a fokus trafia na nagłówek `h1` nowej zakładki. Kontrola rozróżnia: ten sam
// pomiar przy włączonych animacjach pokazuje dłuższy lot. Mapa świata z przelotu (fala 2,
// 11.12.2026, `lib/kino/mapa.ts`) pojawia się tylko przy włączonych animacjach.

test.beforeEach(async () => scenariusz("dane"));

const LIMIT_MS = 1000;

/** Zapisuje zmiany etapu sceny (`data-kino-etap` na `.kino`) z czasem i największe krycie
 * mapy świata (`.kino-mapa`, widocznej) w kolejnych klatkach. */
async function nagrywajEtapy(page: Page): Promise<void> {
  await page.evaluate(() => {
    const kino = document.querySelector<HTMLElement>(".kino");
    if (!kino) throw new Error("brak sceny");
    const zapis: [string, number][] = [[kino.dataset.kinoEtap ?? "", performance.now()]];
    (window as unknown as { __etapy: [string, number][] }).__etapy = zapis;
    new MutationObserver(() =>
      zapis.push([kino.dataset.kinoEtap ?? "", performance.now()]),
    ).observe(kino, { attributeFilter: ["data-kino-etap"] });
    const okno = window as unknown as { __mapaMaks: number };
    okno.__mapaMaks = 0;
    const mapa = document.querySelector<HTMLElement>(".kino-mapa");
    const probka = () => {
      if (mapa) {
        const st = getComputedStyle(mapa);
        if (st.visibility === "visible")
          okno.__mapaMaks = Math.max(okno.__mapaMaks, Number.parseFloat(st.opacity));
      }
      requestAnimationFrame(probka);
    };
    requestAnimationFrame(probka);
  });
}

/** Czas lotu (odlot + przylot) w ms z zapisanych etapów; czekanie na serwer się nie liczy. */
async function czasLotu(page: Page): Promise<{ lot: number; etapy: string[]; mapa: number }> {
  const zapis = await page.evaluate(
    () => (window as unknown as { __etapy: [string, number][] }).__etapy,
  );
  let lot = 0;
  for (let i = 0; i < zapis.length - 1; i++) {
    const [etap, od] = zapis[i] as [string, number];
    if (etap === "odlot" || etap === "przylot") lot += (zapis[i + 1] as [string, number])[1] - od;
  }
  const mapa = await page.evaluate(() => (window as unknown as { __mapaMaks: number }).__mapaMaks);
  return { lot, etapy: zapis.map(([e]) => e), mapa };
}

async function przejdzDoLaboratorium(
  page: Page,
): Promise<{ lot: number; etapy: string[]; mapa: number }> {
  await nagrywajEtapy(page);
  await naglowekKina(page)
    .getByRole("link", { name: /Laboratorium/ })
    .click();
  await naMiejscu(page, /\/laboratorium$/, "Laboratorium");
  await expect(page.locator(".kino")).toHaveAttribute("data-kino-etap", "spoczynek");
  return czasLotu(page);
}

async function animacjeCss(page: Page): Promise<string[]> {
  return page.evaluate(() =>
    document
      .getAnimations()
      .filter((a) => a.playState === "running")
      .map((a) => (a as CSSAnimation).animationName ?? "?"),
  );
}

test("„ogranicz ruch” w systemie: bez lotu cząstek, przejście ≤ 1 s, fokus na h1", async ({
  browser,
}) => {
  const kontekst = await browser.newContext({ reducedMotion: "reduce" });
  const page = await kontekst.newPage();
  await page.goto("/rynek");
  await expect(page.locator(".kino")).toHaveAttribute("data-kino-spokoj", "1");
  expect(await animacjeCss(page)).toEqual([]);
  const { lot, etapy, mapa } = await przejdzDoLaboratorium(page);
  expect(etapy, "przejście przez scenę").toContain("przylot");
  expect(lot, `czas lotu ${Math.round(lot)} ms`).toBeLessThanOrEqual(LIMIT_MS);
  expect(mapa, "mapa świata ukryta w trybie spokojnym").toBe(0);
  expect(await animacjeCss(page)).toEqual([]);
  await kontekst.close();
});

test("przełącznik „Animacje: wyłączone”: tryb spokojny od razu i po przeładowaniu", async ({
  page,
}) => {
  await page.goto("/rynek");
  await expect(page.locator(".kino")).toHaveAttribute("data-kino-spokoj", "0");
  const przelacznik = naglowekKina(page).getByRole("button", { name: /^Animacje:/ });
  await przelacznik.click();
  await expect(przelacznik).toHaveText("Animacje: wyłączone");
  await expect(page.locator(".kino")).toHaveAttribute("data-kino-spokoj", "1");
  expect(await animacjeCss(page)).toEqual([]);
  const { lot, mapa } = await przejdzDoLaboratorium(page);
  expect(lot, `czas lotu ${Math.round(lot)} ms`).toBeLessThanOrEqual(LIMIT_MS);
  expect(mapa, "mapa świata ukryta w trybie spokojnym").toBe(0);
  await page.reload();
  await expect(page.locator(".kino")).toHaveAttribute("data-kino-spokoj", "1");
  // przywrócenie animacji na koniec (wybór jest pamiętany w przeglądarce)
  await naglowekKina(page)
    .getByRole("button", { name: /^Animacje:/ })
    .click();
  await expect(page.locator(".kino")).toHaveAttribute("data-kino-spokoj", "0");
});

test("kontrola rozróżnia: z animacjami lot cząstek trwa dłużej niż w trybie spokojnym", async ({
  page,
}) => {
  await page.goto("/rynek");
  await expect(page.locator(".kino")).toHaveAttribute("data-kino-spokoj", "0");
  const { lot, mapa } = await przejdzDoLaboratorium(page);
  // odlot w wir 0,85 s + przelot po mapie 1,4 s (Scena.tsx); w trybie spokojnym 2 × 0,2 s
  expect(lot, `czas lotu ${Math.round(lot)} ms`).toBeGreaterThan(LIMIT_MS);
  // przelot po mapie świata: mapa w pełni widoczna w środku lotu
  expect(mapa, "mapa świata w przelocie").toBeGreaterThan(0.9);
});
