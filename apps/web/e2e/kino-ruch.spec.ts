import type { Page } from "@playwright/test";
import { expect, naglowekKina, naMiejscu, scenariusz, test } from "./pomoc";

// G12p3, `web-kino-ruch`: ustawienie systemu „ogranicz ruch” i przełącznik „Animacje” w nagłówku.
// W trybie spokojnym scena nie prowadzi lotu cząstek (kształt zmienia się skokiem), przejście
// między zakładkami (odlot + przylot, bez czekania na serwer) trwa najwyżej 1 s, animacje CSS
// są wyłączone, a fokus trafia na nagłówek `h1` nowej zakładki. Przy włączonych animacjach
// obowiązuje taki sam limit czasu. Znak zakładki docelowej, w który
// wiatr składa rozwiane cząstki (fala 3, 11.12.2026, `lib/kino/przedmioty.ts`; zastąpił wir
// i mapę z fali 2), pojawia się tylko przy włączonych animacjach.

test.beforeEach(async () => scenariusz("dane"));

const LIMIT_MS = 1000;

/** Zapisuje zmiany etapu sceny (`data-kino-etap` na `.kino`) z czasem i znaki zakładek
 * (`data-kino-znak`) pokazane w przejściu. */
async function nagrywajEtapy(page: Page): Promise<void> {
  await page.evaluate(() => {
    const kino = document.querySelector<HTMLElement>(".kino");
    if (!kino) throw new Error("brak sceny");
    const zapis: [string, number][] = [[kino.dataset.kinoEtap ?? "", performance.now()]];
    (window as unknown as { __etapy: [string, number][] }).__etapy = zapis;
    const okno = window as unknown as { __znaki: string[] };
    okno.__znaki = [];
    new MutationObserver(() => {
      zapis.push([kino.dataset.kinoEtap ?? "", performance.now()]);
      const z = kino.dataset.kinoZnak;
      if (z && !okno.__znaki.includes(z)) okno.__znaki.push(z);
    }).observe(kino, { attributeFilter: ["data-kino-etap", "data-kino-znak"] });
  });
}

/** Czas lotu (odlot + przylot) w ms z zapisanych etapów; czekanie na serwer się nie liczy. */
async function czasLotu(page: Page): Promise<{ lot: number; etapy: string[]; znaki: string[] }> {
  const zapis = await page.evaluate(
    () => (window as unknown as { __etapy: [string, number][] }).__etapy,
  );
  let lot = 0;
  for (let i = 0; i < zapis.length - 1; i++) {
    const [etap, od] = zapis[i] as [string, number];
    if (etap === "odlot" || etap === "przylot") lot += (zapis[i + 1] as [string, number])[1] - od;
  }
  const znaki = await page.evaluate(() => (window as unknown as { __znaki: string[] }).__znaki);
  return {
    lot,
    etapy: zapis.filter(([e], i) => i === 0 || e !== zapis[i - 1]?.[0]).map(([e]) => e),
    znaki,
  };
}

async function przejdzDoLaboratorium(
  page: Page,
): Promise<{ lot: number; etapy: string[]; znaki: string[] }> {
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
  const { lot, etapy, znaki } = await przejdzDoLaboratorium(page);
  expect(etapy, "przejście przez scenę").toContain("przylot");
  expect(lot, `czas lotu ${Math.round(lot)} ms`).toBeLessThanOrEqual(LIMIT_MS);
  expect(znaki, "bez znaku zakładki w trybie spokojnym").toEqual([]);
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
  const { lot, znaki } = await przejdzDoLaboratorium(page);
  expect(lot, `czas lotu ${Math.round(lot)} ms`).toBeLessThanOrEqual(LIMIT_MS);
  expect(znaki, "bez znaku zakładki w trybie spokojnym").toEqual([]);
  await page.reload();
  await expect(page.locator(".kino")).toHaveAttribute("data-kino-spokoj", "1");
  // przywrócenie animacji na koniec (wybór jest pamiętany w przeglądarce)
  await naglowekKina(page)
    .getByRole("button", { name: /^Animacje:/ })
    .click();
  await expect(page.locator(".kino")).toHaveAttribute("data-kino-spokoj", "0");
});

test("z animacjami zmiana zakładki również trwa poniżej sekundy", async ({ page }) => {
  await page.goto("/rynek");
  await expect(page.locator(".kino")).toHaveAttribute("data-kino-spokoj", "0");
  const { lot, etapy, znaki } = await przejdzDoLaboratorium(page);
  expect(lot, `czas przejścia ${Math.round(lot)} ms`).toBeLessThanOrEqual(LIMIT_MS);
  expect(znaki, "znak zakładki docelowej w przejściu").toEqual(["laboratorium"]);
  // „czekanie” trwa zero klatek, gdy nowa strona przyszła przed końcem odlotu (scena przechodzi
  // od razu do przylotu i atrybut etapu go nie pokazuje); czekanie sprawdza test z wolnym API
  expect(etapy).toEqual(expect.arrayContaining(["odlot", "przylot", "spoczynek"]));
});

// Fala 4 (prośba właściciela 12.12.2026, „animacja lekko nie działa dla zakładki Trafność
// modeli … cokolwiek ma się pokazać dopiero po szali”): przy wolnym API szkielet strony (tytuł
// i pusta tabela) wchodził na wagę w czasie czekania, a waga wracała przy przylocie. Teraz na
// każdej klatce, w której scena pokazuje znak zakładki, szkielet i treść nowej strony są
// niewidoczne; widać tylko napis „Wczytywanie zakładki…”. Kontrola rozróżnia: znak musi się
// pojawić, a strona po odpowiedzi API musi przyjść.
test("przejście do Trafności modeli przy wolnym API: nic z nowej strony, póki widać wagę", async ({
  page,
}) => {
  await page.goto("/rynek");
  await expect(page.locator(".kino")).toHaveAttribute("data-kino-etap", "spoczynek", {
    timeout: 20_000,
  });
  await page.evaluate(() => {
    const okno = window as unknown as {
      __kolizje: string[];
      __znak: number;
      __napis: number;
      __szkielet: number;
    };
    okno.__kolizje = [];
    okno.__znak = 0;
    okno.__napis = 0;
    okno.__szkielet = 0;
    const widac = (e: Element | null) =>
      !!e &&
      getComputedStyle(e).display !== "none" &&
      Number(getComputedStyle(e).opacity) > 0.05 &&
      e.getBoundingClientRect().height > 0;
    const krok = () => {
      const kino = document.querySelector<HTMLElement>(".kino");
      // waga złożona albo składana (odlot, czekanie); w przylocie rozwiewa się w nową stronę
      const etap = kino?.dataset.kinoEtap;
      if (kino?.dataset.kinoZnak === "stacja" && (etap === "odlot" || etap === "czekanie")) {
        okno.__znak++;
        const szkielet = document.querySelector(".kino-ladowanie");
        if (szkielet) okno.__szkielet++;
        if (widac(szkielet)) okno.__kolizje.push("szkielet");
        const tresc = document.querySelector(".kino-tresc");
        if (tresc?.querySelector("h1")?.textContent?.includes("Trafność") && widac(tresc))
          okno.__kolizje.push("treść");
        if (widac(document.querySelector(".kino-czekanie"))) okno.__napis++;
      }
      requestAnimationFrame(krok);
    };
    requestAnimationFrame(krok);
  });
  await scenariusz("wolno");
  await nagrywajEtapy(page);
  await naglowekKina(page).getByRole("link", { name: "Trafność modeli" }).click();
  // znak trzyma się w czasie czekania na wolne API, potem strona (zakładka bez `loading.tsx`
  // od E12-10: czeka sama scena; szkielet, gdyby był, nadal liczy się jako kolizja)
  await expect
    .poll(() => page.evaluate(() => (window as unknown as { __znak: number }).__znak), {
      timeout: 6_000,
    })
    .toBeGreaterThan(10);
  await page.waitForTimeout(1_500);
  await scenariusz("dane");
  await naMiejscu(page, /\/metody$/, "Trafność modeli");
  expect((await czasLotu(page)).etapy).toContain("czekanie");
  const wynik = await page.evaluate(() => {
    const o = window as unknown as { __kolizje: string[]; __znak: number; __napis: number };
    return { kolizje: o.__kolizje, znak: o.__znak, napis: o.__napis };
  });
  expect(wynik.napis, "napis „Wczytywanie zakładki…” pod wagą").toBeGreaterThan(0);
  expect(wynik.znak, "klatki ze znakiem wagi").toBeGreaterThan(10);
  expect(wynik.kolizje.slice(0, 5), "nowa strona widoczna na wadze").toEqual([]);
});
