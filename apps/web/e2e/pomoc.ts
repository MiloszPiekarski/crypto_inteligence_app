import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import { test as baza, expect, type Locator, type Page } from "@playwright/test";

export { expect };

/** Czeka, aż widok po pełnym wczytaniu strony jest gotowy do użycia (E12d, sposób dojścia
 * do widoku; raport G12p3):
 * 1. React 19.2 przenosi gotowy fragment z ukrytego `<div hidden id="S:n">` na miejsce
 *    szkieletu `loading.tsx` dopiero w `requestAnimationFrame`; do tego czasu ta sama treść
 *    jest w DOM dwa razy (ukryta kopia łamie tryb ścisły lokatorów), użytkownik widzi jedną;
 * 2. scena w trakcie przejścia trzyma treść jako `inert`; czekamy na spoczynek sceny (albo
 *    intro na stronie startowej).
 * Asercje widoku się nie zmieniają, tylko moment, w którym test zaczyna je sprawdzać. */
export async function gotowyWidok(page: Page): Promise<void> {
  await page.waitForFunction(
    () => {
      // ukryty fragment z treścią (sam `<template>` zostaje na stronie 404 i niczego nie dubluje)
      const ukryte = document.querySelectorAll('div[hidden][id^="S:"]');
      // Po błędzie strumieniowania React zostawia niedokończony fragment S:n w DOM.
      // W takim wypadku czekamy na widoczny ekran błędu z przyciskiem ponowienia.
      const blad = document.querySelector<HTMLElement>(
        '.kino-widoki > [data-stan="blad"][role="alert"] button',
      );
      if (
        !blad?.getClientRects().length &&
        [...ukryte].some((d) => d.querySelector(":scope > :not(template)"))
      )
        return false;
      const kino = document.querySelector<HTMLElement>(".kino");
      if (!kino) return true;
      return kino.dataset.kinoEtap === "spoczynek" || kino.dataset.kinoEtap === "intro";
    },
    undefined,
    { timeout: 20_000 },
  );
}

/** `test` z `page.goto` i `page.reload`, które wracają po odsłonięciu treści (wszystkie
 * specyfikacje e2e). `reload` to też pełne wczytanie strony z tym samym ukrytym fragmentem
 * (G6p2 na PR #239: `formularz-czatu` dwa razy po `page.reload()`); powrót z OIDC czeka
 * w `zaloguj`. */
export const test = baza.extend<{ rendererSprzetowy: boolean }>({
  // Chromium w CI i w sesji asystenta nie ma GPU (renderer programowy SwiftShader), a scena
  // przechodzi wtedy w tryb bez WebGL (lib/kino/gpu.ts, E12-10). Żeby e2e dalej sprawdzały
  // scenę z cząstkami, testy domyślnie widzą nazwę renderera sprzętowego (sam WebGL działa
  // jak dotąd); `test.use({ rendererSprzetowy: false })` sprawdza zachowanie bez GPU.
  // Działa tylko w Chromium (niżej).
  rendererSprzetowy: [true, { option: true }],
  // Ciasteczko strefy jak u powracającego użytkownika (strefa = `timezoneId` konfiguracji):
  // bez niego pierwsze wejście zapisuje strefę i odświeża widok, a na stronie 404 Next robi
  // z tego pełne przeładowanie dokumentu, które przerywało `page.evaluate` testu
  // (G12p3 na macOS, PR #250). Pierwszą wizytę sprawdzają osobne testy w `kino.spec.ts`
  // (własny kontekst bez ciasteczka).
  context: async ({ context, baseURL, rendererSprzetowy, browserName }, use, testInfo) => {
    const strefa = testInfo.project.use.timezoneId;
    expect(strefa, "timezoneId w playwright.config.ts").toBeTruthy();
    await context.addCookies([{ name: "strefa", value: String(strefa), url: String(baseURL) }]);
    // tylko Chromium: tam podmiana pilnuje pokrycia sceny z cząstkami; Firefox i WebKit idą
    // prawdziwą ścieżką wykrywania renderera (Firefox w CI z WebGL programowym i wymuszonymi
    // cząstkami ulegał awarii strony Laboratorium, G12)
    if (rendererSprzetowy && browserName === "chromium") {
      await context.addInitScript(() => {
        const RENDERER = 0x1f01;
        const UNMASKED_RENDERER_WEBGL = 0x9246;
        for (const proto of [WebGL2RenderingContext.prototype, WebGLRenderingContext.prototype]) {
          const oryginal = proto.getParameter;
          Object.defineProperty(proto, "getParameter", {
            value: function (this: WebGLRenderingContext, p: number) {
              if (p === RENDERER || p === UNMASKED_RENDERER_WEBGL) return "Testowy GPU (e2e)";
              return Reflect.apply(oryginal, this, [p]);
            },
          });
        }
      });
    }
    await use(context);
  },
  page: async ({ page }, use) => {
    const goto = page.goto.bind(page);
    page.goto = async (url, opcje) => {
      const odp = await goto(url, opcje);
      if (opcje?.waitUntil !== "commit") await gotowyWidok(page);
      return odp;
    };
    const reload = page.reload.bind(page);
    page.reload = async (opcje) => {
      const odp = await reload(opcje);
      if (opcje?.waitUntil !== "commit") await gotowyWidok(page);
      return odp;
    };
    await use(page);
  },
});

export const ATRAPA = `http://127.0.0.1:${process.env.E2E_ATRAPA_PORT ?? 4010}`;
export const BTC = "2aa59170-4043-1bce-2e3f-7dec46717990";
export const ETH = "5748fec5-6da9-cc4a-d82b-e5065796569c";
export const PORADA =
  "To nie jest porada inwestycyjna. GoatCash pokazuje wyniki analizy w formie informacyjnej; decyzje inwestycyjne należą do Ciebie.";

export async function scenariusz(nazwa: string): Promise<void> {
  const odp = await fetch(`${ATRAPA}/__scenariusz`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ nazwa }),
  });
  expect(odp.status, `scenariusz ${nazwa}`).toBe(200);
}

export async function zadaniaApi(): Promise<
  { metoda: string; sciezka: string; cialo?: unknown; token?: boolean; ip?: string | null }[]
> {
  return (await fetch(`${ATRAPA}/__zadania`)).json();
}

/** Widoki panelu: adres i scenariusze atrapy, w których widok jest sprawdzany. Lista stron
 * w `app/` jest porównywana z tą tabelą (test „100% widoków”), więc nowa strona bez wpisu
 * tutaj zatrzymuje bramkę. */
export type Widok = {
  adres: string;
  scenariusze: string[];
  /** stan ładowania (`loading.tsx`): przejście po stronie klienta z tej strony przez ten
   * odnośnik, przy wolnym API (drugi audyt E12b, U9) */
  ladowanieZ?: { start: string; odnosnik: (page: Page) => Locator };
};

export const WIDOKI: Record<string, Widok> = {
  // Strona główna (poprawki interfejsu 10.12.2026) bez intro (intro zakrywa treść; intro
  // sprawdza e2e/kino.spec.ts); Przegląd rynku pod /rynek ze wszystkimi stanami danych
  "page.tsx": { adres: "/?intro=0", scenariusze: ["dane", "blad"] },
  "rynek/page.tsx": {
    adres: "/rynek",
    scenariusze: ["dane", "braki", "pusto", "blad", "ocena-stara"],
  },
  "aktywa/[id]/page.tsx": {
    adres: `/aktywa/${BTC}`,
    scenariusze: ["dane", "braki", "pusto", "blad", "ocena-stara"],
  },
  "laboratorium/page.tsx": { adres: "/laboratorium", scenariusze: ["dane", "blad"] },
  "metody/page.tsx": { adres: "/metody", scenariusze: ["dane", "braki", "pusto", "blad"] },
  // E19b (ADR-0011): sygnały; „pusto” = stan po S0 (wszystkie typy wyłączone, brak sygnału)
  "sygnaly/page.tsx": { adres: "/sygnaly", scenariusze: ["dane", "pusto", "blad"] },
  // Mózg AI, krok M1 (decyzja M39): dane na żywo; „pusto” = proces jeszcze bez stanu
  "mozg/page.tsx": { adres: "/mozg", scenariusze: ["dane", "pusto", "blad"] },
  "not-found.tsx": { adres: "/nie-ma-takiej-strony", scenariusze: ["dane"] },
  // E12c: strony konta i czatu (stan bez sesji; stany zalogowane w e2e/ai.spec.ts)
  "konto/page.tsx": { adres: "/konto", scenariusze: ["dane"] },
  "zapytaj/page.tsx": { adres: "/zapytaj", scenariusze: ["dane"] },
  // E13 (rozmowa 08): Alerty na tle Konta; stan bez sesji (zalogowany w e2e/alerty.spec.ts)
  "alerty/page.tsx": { adres: "/alerty", scenariusze: ["dane"] },
  "alerty/loading.tsx": {
    adres: "/alerty",
    scenariusze: ["wolno"],
    ladowanieZ: {
      start: "/rynek",
      odnosnik: (page) => naglowekKina(page).getByRole("link", { name: /Alerty$/ }),
    },
  },
  // E18 (rozmowa 11): skaner Solana; bez sesji strona nie woła API, więc dane, pusto i błąd
  // dają stan „zaloguj się” (stany po zalogowaniu: wynik, niepełny, bez klucza, limit,
  // awaria API, z axe i telefonem 390 px w e2e/kino-skaner.spec.ts)
  "skaner/page.tsx": { adres: "/skaner", scenariusze: ["dane", "pusto", "blad"] },
  // audyt końcowy rozszerzenia (K1): polityka prywatności, zakładka na tle Konta
  "prywatnosc/page.tsx": { adres: "/prywatnosc", scenariusze: ["dane"] },
  // drugi audyt E12b, U9: strona błędu aplikacji i stan ładowania w tych samych kontrolach
  "error.tsx": { adres: "/rynek", scenariusze: ["awaria-widoku"] },
  "loading.tsx": {
    adres: "/",
    scenariusze: ["wolno"],
    ladowanieZ: {
      start: "/metody",
      odnosnik: (page) => naglowekKina(page).getByRole("link", { name: /Strona główna$/ }),
    },
  },
  "rynek/loading.tsx": {
    adres: "/rynek",
    scenariusze: ["wolno"],
    ladowanieZ: {
      start: "/metody",
      odnosnik: (page) => naglowekKina(page).getByRole("link", { name: /Przegląd rynku$/ }),
    },
  },
  // E12d: szkielety ładowania zakładek w scenie (dojście z nawigacji sceny)
  "laboratorium/loading.tsx": {
    adres: "/laboratorium",
    scenariusze: ["wolno"],
    ladowanieZ: {
      start: "/rynek",
      odnosnik: (page) => naglowekKina(page).getByRole("link", { name: /Laboratorium strategii$/ }),
    },
  },
  "metody/loading.tsx": {
    adres: "/metody",
    scenariusze: ["wolno"],
    ladowanieZ: {
      start: "/rynek",
      odnosnik: (page) => naglowekKina(page).getByRole("link", { name: /Trafność modeli$/ }),
    },
  },
  "sygnaly/loading.tsx": {
    adres: "/sygnaly",
    scenariusze: ["wolno"],
    ladowanieZ: {
      start: "/rynek",
      odnosnik: (page) => naglowekKina(page).getByRole("link", { name: /Sygnały$/ }),
    },
  },
  "skaner/loading.tsx": {
    adres: "/skaner",
    scenariusze: ["wolno"],
    ladowanieZ: {
      start: "/rynek",
      odnosnik: (page) => naglowekKina(page).getByRole("link", { name: /Skaner Solana$/ }),
    },
  },
  "mozg/loading.tsx": {
    adres: "/mozg",
    scenariusze: ["wolno"],
    ladowanieZ: {
      start: "/rynek",
      odnosnik: (page) => naglowekKina(page).getByRole("link", { name: /Mózg AI$/ }),
    },
  },
  "aktywa/[id]/loading.tsx": {
    adres: `/aktywa/${BTC}`,
    scenariusze: ["wolno"],
    ladowanieZ: {
      start: "/rynek",
      odnosnik: (page) => page.getByTestId("tabela-przegladu").getByRole("link", { name: /^BTC/ }),
    },
  },
};

/** Czeka, aż przez `ms` żadne żądanie strony nie jest w toku (pobrania tras z wyprzedzeniem
 * po przewinięciu). `waitForLoadState("networkidle")` tu nie pomaga: po pierwszym spokoju sieci
 * wraca od razu. */
async function ciszaSieci(page: Page, ms = 500, limit = 15_000): Promise<void> {
  const wToku = new Set<unknown>();
  let ostatnia = Date.now();
  const start = (r: unknown) => {
    wToku.add(r);
    ostatnia = Date.now();
  };
  const koniec = (r: unknown) => {
    wToku.delete(r);
    ostatnia = Date.now();
  };
  page.on("request", start);
  page.on("requestfinished", koniec);
  page.on("requestfailed", koniec);
  try {
    const od = Date.now();
    while (wToku.size > 0 || Date.now() - ostatnia < ms) {
      if (Date.now() - od > limit) throw new Error(`sieć nie ucichła w ${limit} ms`);
      await page.waitForTimeout(50);
    }
  } finally {
    page.off("request", start);
    page.off("requestfinished", koniec);
    page.off("requestfailed", koniec);
  }
}

/** Otwiera widok w stanie atrapy; dla `loading.tsx` zatrzymuje się na szkielecie ładowania. */
export async function otworzWidok(page: Page, widok: Widok, stan: string): Promise<void> {
  if (!widok.ladowanieZ) {
    await scenariusz(stan);
    await page.goto(widok.adres);
    return;
  }
  await scenariusz("dane");
  await page.goto(widok.ladowanieZ.start);
  // Router Next pobiera trasę z wyprzedzeniem, gdy odnośnik wejdzie w widok; szkielet
  // `loading.tsx` przychodzi z tego pobrania. Odnośnik do aktywa jest pod linią przewijania:
  // bez przewinięcia przy szybkim API kliknięcie (które samo przewija) trafiało na pobranie
  // w toku i przejście czekało na dane bez szkieletu (E12d, PR #238; raport G12p3). Test
  // odpowiada użytkownikowi, który widzi odnośnik, zanim go kliknie.
  const odnosnik = widok.ladowanieZ.odnosnik(page);
  const menu = naglowekKina(page).getByRole("button", { name: "Menu", exact: true });
  if (!(await odnosnik.isVisible()) && (await menu.isVisible())) await menu.click();
  await odnosnik.scrollIntoViewIfNeeded();
  await ciszaSieci(page);
  await scenariusz(stan);
  await odnosnik.click();
  // szkielet przychodzi z przejściem sceny: ten sam limit co przy przejściach (E12d, PR 3)
  await expect(page.locator('[data-stan="ladowanie"]').first()).toBeVisible(PRZEJSCIE);
}

const TEKSTY = path.join(__dirname, ".out", "teksty");

/** Zapisuje cały tekst widoku, który widzi albo słyszy człowiek, do pliku;
 * `scripts/web_text_check.py` sprawdza go tą samą kontrolą języka co komunikaty E9. Bez
 * wyjątków dla przycisków, etykiet, odnośników, tekstu tylko dla czytnika i napisów w SVG,
 * plus atrybuty `aria-label`, `title`, `placeholder` i `alt` (audyt E12b, nr 6). Pominięty
 * jest tylko baner porady (jego treść to sama informacja o braku porady) i jego kopia
 * w stopce (`data-porada`, druga fala 11.12.2026: baner da się zamknąć, tekst zostaje
 * w stopce); kopia jest pomijana tylko wtedy, gdy zawiera dokładnie ten tekst i odnośnik
 * „Trafność modeli”, więc nic innego nie schowa się pod tym znacznikiem. */
export async function zapiszTekst(page: Page, nazwa: string): Promise<void> {
  const tekst = await page.evaluate((porada) => {
    const STEROWANIE = "button, a, label, legend, summary, option";
    const ZNACZNIK = "⟦S⟧ ";
    // pominięte: baner porady i tekst wpisany przez użytkownika (pytanie w historii czatu,
    // `data-tekst-uzytkownika`; E12c): to nie są teksty platformy
    const KOPIA_PORADY = `${porada} Trafność modeli`;
    const kopiaPorady = (el: Element | null) =>
      !!el && (el.textContent ?? "").replace(/\s+/g, " ").trim() === KOPIA_PORADY;
    const baner = (el: Element) =>
      !!el.closest(".baner-porady, [data-testid='baner-porady'], [data-tekst-uzytkownika]") ||
      kopiaPorady(el.closest("[data-porada]"));
    const INTERAKTYWNE = `${STEROWANIE}, input, select, textarea`;
    const linie: string[] = [];
    // teksty sterowania (etykiety przycisków i pól) oznaczone znacznikiem; od ADR-0011 kontrola
    // tekstów sprawdza tylko integralność (decyzja S12)
    for (const el of document.body.querySelectorAll(STEROWANIE)) {
      if (!baner(el)) linie.push(ZNACZNIK + (el.textContent ?? ""));
    }
    for (const el of document.body.querySelectorAll("*")) {
      if (baner(el)) continue;
      for (const a of ["aria-label", "title", "placeholder", "alt"]) {
        const w = el.getAttribute(a);
        if (w) linie.push((el.matches(INTERAKTYWNE) ? ZNACZNIK : "") + w);
      }
    }
    const kopia = document.body.cloneNode(true) as HTMLElement;
    const usun = `script, style, template, .baner-porady, [data-testid='baner-porady'], [data-tekst-uzytkownika], ${STEROWANIE}`;
    // kopia porady sprawdzana przed usunięciem odnośników (jej treść obejmuje „Trafność modeli”)
    for (const el of kopia.querySelectorAll("[data-porada]")) if (kopiaPorady(el)) el.remove();
    for (const el of kopia.querySelectorAll(usun)) el.remove();
    const bloki =
      "p, li, td, th, dt, dd, h1, h2, h3, h4, div, figcaption, caption, text, tspan, title, span";
    for (const el of kopia.querySelectorAll(bloki)) el.append("\n");
    linie.unshift(kopia.textContent ?? "");
    return linie
      .flatMap((l) => {
        const sterowanie = l.startsWith(ZNACZNIK);
        return l
          .slice(sterowanie ? ZNACZNIK.length : 0)
          .split("\n")
          .map((x) => x.replace(/\s+/g, " ").trim())
          .filter((x) => x !== "")
          .map((x) => (sterowanie ? ZNACZNIK + x : x));
      })
      .join("\n");
  }, PORADA);
  mkdirSync(TEKSTY, { recursive: true });
  writeFileSync(path.join(TEKSTY, `${nazwa}.txt`), `${tekst}\n`, "utf-8");
}

/** Czy element jest naprawdę czytelny dla człowieka (audyt E12b, nr 4): sama obecność w DOM
 * i `toBeVisible` przepuszczają ukrycie CSS-em (przezroczystość, przezroczysty tekst,
 * wysunięcie poza ekran, `clip-path`, czcionka 1 px, przykrycie innym elementem). Zwraca
 * listę problemów (pusta = czytelny). */
export async function problemyCzytelnosci(page: Page, testId: string): Promise<string[]> {
  return page.evaluate((id) => {
    const problemy: string[] = [];
    const el = document.querySelector(`[data-testid="${id}"]`);
    const tekst = el?.querySelector("p");
    if (!el || !tekst) return ["brak elementu albo akapitu"];
    const kanaly = (c: string) => (c.match(/[\d.]+/g) ?? []).map(Number);
    const lum = (c: number[]) => {
      const [r, g, b] = c.slice(0, 3).map((v) => {
        const s = v / 255;
        return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
      }) as [number, number, number];
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    let przezroczystosc = 1;
    let tlo: number[] | null = null;
    for (let w: Element | null = tekst; w; w = w.parentElement) {
      const st = getComputedStyle(w);
      przezroczystosc *= Number(st.opacity);
      if (st.visibility !== "visible") problemy.push(`visibility: ${st.visibility}`);
      if (st.clipPath !== "none") problemy.push(`clip-path: ${st.clipPath}`);
      if (st.filter !== "none") problemy.push(`filter: ${st.filter}`);
      if (st.transform !== "none" && w.closest(`[data-testid="${id}"]`)) {
        problemy.push(`transform: ${st.transform}`);
      }
      const t = kanaly(st.backgroundColor);
      if (!tlo && t.length >= 3 && (t[3] ?? 1) === 1) tlo = t;
    }
    if (przezroczystosc < 0.99) problemy.push(`opacity: ${przezroczystosc}`);
    const st = getComputedStyle(tekst);
    const kolor = kanaly(st.color);
    if ((kolor[3] ?? 1) < 1) problemy.push(`przezroczysty tekst: ${st.color}`);
    if (Number.parseFloat(st.fontSize) < 12) problemy.push(`czcionka ${st.fontSize}`);
    if (tlo) {
      const [a, b] = [lum(kolor), lum(tlo)].sort((x, y) => y - x) as [number, number];
      const kontrast = (a + 0.05) / (b + 0.05);
      if (kontrast < 4.5) problemy.push(`kontrast ${kontrast.toFixed(2)}`);
    } else problemy.push("brak nieprzezroczystego tła");
    const r = tekst.getBoundingClientRect();
    if (r.width < 200 || r.height < 12) problemy.push(`rozmiar ${r.width}×${r.height}`);
    if (r.left < 0 || r.top < 0 || r.right > innerWidth || r.top > 200) {
      problemy.push(`poza ekranem: ${Math.round(r.left)},${Math.round(r.top)}`);
    }
    const nad = document.elementFromPoint(r.left + 10, r.top + r.height / 2);
    if (!nad || !el.contains(nad)) problemy.push(`przykryty przez ${nad?.tagName ?? "nic"}`);
    return problemy;
  }, testId);
}

/** Udział pikseli zrzutu akapitu elementu, które różnią się od koloru dominującego (tła).
 * Narysowany tekst daje kilka procent; tekst przykryty (np. pseudoelementem) albo
 * niewidoczny daje ~0. Zrzut jest dekodowany w osobnej pustej karcie (bez CSP panelu). */
export async function udzialTekstuNaZrzucie(page: Page, testId: string): Promise<number> {
  const png = await page
    .getByTestId(testId)
    .locator("p")
    .first()
    .screenshot({ animations: "disabled" });
  const karta = await page.context().newPage();
  try {
    return await karta.evaluate(async (b64) => {
      const obraz = new Image();
      obraz.src = `data:image/png;base64,${b64}`;
      await obraz.decode();
      const plotno = document.createElement("canvas");
      plotno.width = obraz.width;
      plotno.height = obraz.height;
      const ctx = plotno.getContext("2d") as CanvasRenderingContext2D;
      ctx.drawImage(obraz, 0, 0);
      const d = ctx.getImageData(0, 0, obraz.width, obraz.height).data;
      const liczniki = new Map<number, number>();
      for (let i = 0; i < d.length; i += 4) {
        const k = ((d[i] ?? 0) >> 4) * 256 + ((d[i + 1] ?? 0) >> 4) * 16 + ((d[i + 2] ?? 0) >> 4);
        liczniki.set(k, (liczniki.get(k) ?? 0) + 1);
      }
      const wszystkie = d.length / 4;
      return 1 - Math.max(...liczniki.values()) / wszystkie;
    }, png.toString("base64"));
  } finally {
    await karta.close();
  }
}

/** Otwiera Laboratorium i czeka na hydratację formularza: wysłanie przed nią idzie bez JS
 * i gubi wynik walidacji (niestabilny test w CI #203, lekcja E12b). */
export async function otworzLaboratorium(page: Page): Promise<void> {
  await page.goto("/laboratorium");
  await expect(page.getByTestId("formularz-strategii")).toHaveAttribute("data-gotowy", "tak");
}

/** Nagłówek sceny (nawigacja zakładek). */
export function naglowekKina(page: Page): Locator {
  return page.locator(".kino-naglowek");
}

export const PRZEJSCIE = { timeout: 20_000 };

/** Zakładka po przejściu sceny: adres, nagłówek `h1` i fokus na nim. */
export async function naMiejscu(page: Page, adres: RegExp, h1: string | RegExp): Promise<void> {
  await expect(page).toHaveURL(adres, PRZEJSCIE);
  const naglowek = page.getByRole("heading", { level: 1 });
  await expect(naglowek).toContainText(h1, PRZEJSCIE);
  await expect(naglowek).toBeFocused(PRZEJSCIE);
}

export const OIDC = `http://127.0.0.1:${process.env.E2E_ATRAPA_OIDC_PORT ?? 4020}`;
export const BEZ_LOGOWANIA = "http://127.0.0.1:3211";
/** Panel z logowaniem Google bez poczty (rejestracja e-mailem wyłączona). */
export const BEZ_POCZTY = "http://127.0.0.1:3212";
export type Osoba = { sub: string; email: string; name: string; picture?: string };
export const KOZA: Osoba = { sub: "1001", email: "koza.testowa@example.com", name: "Koza Testowa" };

/** Kliknięcie „Zaloguj przez Google” na /konto i powrót z atrapy OIDC (pełne wczytanie strony
 * przez przekierowania) aż do odsłonięcia treści: każde logowanie Google w e2e przez tę
 * funkcję (G12p2 na PR #254: asercja po samym kliknięciu trafiła w ukrytą kopię widoku). */
export async function kliknijGoogle(page: Page): Promise<void> {
  // znacznik starego dokumentu: przed kliknięciem i tuż po nim adres to nadal /konto, a stan
  // „load” i `gotowyWidok` są spełnione na starej stronie, więc same nie czekają na powrót
  // z OIDC (G6p2 na PR #245: asercja trafiła w nową stronę w trakcie wczytywania)
  await page.evaluate(() => {
    (window as Window & { __przedLogowaniem?: boolean }).__przedLogowaniem = true;
  });
  await page.getByRole("button", { name: "Zaloguj przez Google" }).click();
  await expect
    .poll(
      () =>
        page
          .evaluate(
            () =>
              document.readyState === "complete" &&
              location.pathname === "/konto" &&
              !(window as Window & { __przedLogowaniem?: boolean }).__przedLogowaniem,
          )
          .catch(() => false), // dokument w trakcie zmiany (przekierowania OIDC)
      { timeout: 20_000 },
    )
    .toBe(true);
  // powrót z logowania to pełne wczytanie strony (przekierowania OIDC), nie `page.goto`:
  // przed asercjami czekamy na odsłonięcie treści, bo do tego czasu `[data-stan]` jest
  // w DOM dwa razy (ukryta kopia React; tryb ścisły lokatora padał w CI, PR #242)
  await gotowyWidok(page);
}

/** Logowanie przez atrapę dostawcy OIDC (G6p2): osoba „wybrana w Google”, przycisk na
 * stronie Konto, powrót na /konto z sesją. */
export async function zaloguj(page: Page, kto: Osoba = KOZA): Promise<void> {
  const odp = await fetch(`${OIDC}/__uzytkownik`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(kto),
  });
  expect(odp.status).toBe(200);
  await page.goto("/konto");
  await expect(page.locator('[data-stan="gosc"]')).toBeVisible();
  await kliknijGoogle(page);
  await expect(page).toHaveURL(/\/konto$/);
  await expect(page.locator('[data-stan="zalogowany"]')).toBeVisible();
  await expect(page.getByText(kto.email)).toBeVisible();
}
