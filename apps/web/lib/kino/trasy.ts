/**
 * Trasy kinowego frontendu (wizja „Grań”, docs/frontend-kinowy/wizja.md, ADR-0010). Scena
 * obsługuje zakładki panelu pod adresami głównymi i przechwytuje kliknięcia w linki do nich
 * (także we wspólnych komponentach: tabela przeglądu, baner porady), żeby przejść
 * z przejściem cząstkowym. Dawne adresy `/kino/*` przekierowuje `next.config.ts` (308).
 */

/** Miejsca sceny: intro i zakładki (kolejność = kierunek lotu kamery). „rozmowa” (Zapytaj
 * rynek) i „konto” nie są nowymi miejscami w świecie (plan zamiany, decyzja Z4): tło
 * Panoramy przygaszone, same panele. */
export type Miejsce =
  | "intro"
  | "panorama"
  | "obserwatorium"
  | "laboratorium"
  | "stacja"
  | "rozmowa"
  | "konto";
export const KOLEJNOSC_MIEJSC: readonly Miejsce[] = [
  "intro",
  "panorama",
  "obserwatorium",
  "laboratorium",
  "stacja",
  "rozmowa",
  "konto",
];

const AKTYWO = /^\/aktywa\/([^/]+)\/?$/;

/** Ścieżki zakładek bez aktywa (bez końcowego ukośnika) i ich miejsca w scenie. */
const ZAKLADKI: Readonly<Record<string, Exclude<Miejsce, "intro" | "obserwatorium">>> = {
  "/": "panorama",
  "/laboratorium": "laboratorium",
  "/metody": "stacja",
  "/zapytaj": "rozmowa",
  "/konto": "konto",
  // Polityka prywatności: panele na tle Konta (audyt końcowy rozszerzenia, K1)
  "/prywatnosc": "konto",
};

function bezUkosnika(sciezka: string): string {
  return sciezka.length > 1 && sciezka.endsWith("/") ? sciezka.slice(0, -1) : sciezka;
}

/**
 * Adres zakładki sceny dla linku `href` (względem strony `baza`), albo `null`, gdy link
 * prowadzi poza zakładki sceny (inna domena, inne podstrony): wtedy przeglądarka obsługuje
 * go zwyczajnie.
 */
export function trasaKina(href: string, baza: string): string | null {
  let url: URL;
  let start: URL;
  try {
    start = new URL(baza);
    url = new URL(href, start);
  } catch {
    return null;
  }
  if (url.origin !== start.origin) return null;
  const sciezka = bezUkosnika(url.pathname);
  let cel: string | null = null;
  if (Object.hasOwn(ZAKLADKI, sciezka)) cel = sciezka;
  else {
    const m = AKTYWO.exec(sciezka);
    if (m) cel = `/aktywa/${m[1]}`;
  }
  if (cel === null) return null;
  // parametry zostają (np. ?szukaj= z wyszukiwarki, ?interwal= wykresu); hash też
  return `${cel}${url.search}${url.hash}`;
}

/** Miejsce sceny dla ścieżki zakładki (bez parametrów). */
export function miejsceSciezki(sciezka: string): Exclude<Miejsce, "intro"> | null {
  const s = bezUkosnika(sciezka);
  if (Object.hasOwn(ZAKLADKI, s)) return ZAKLADKI[s] ?? null;
  return AKTYWO.test(s) ? "obserwatorium" : null;
}

/** Dawne adresy kina (przed zamianą, ADR-0010) przekierowywane 308 na adresy zakładek. */
export const DAWNE_ADRESY_KINA: readonly { source: string; destination: string }[] = [
  { source: "/kino", destination: "/" },
  { source: "/kino/aktywa/:id", destination: "/aktywa/:id" },
  { source: "/kino/laboratorium", destination: "/laboratorium" },
  { source: "/kino/metody", destination: "/metody" },
  { source: "/kino/zapytaj", destination: "/zapytaj" },
  { source: "/kino/konto", destination: "/konto" },
];

/** Kierunek lotu kamery z miejsca `od` do `do`: w prawo (1) dalej w kolejności, w lewo (-1). */
export function kierunekLotu(od: Miejsce, cel: Miejsce): 1 | -1 {
  return KOLEJNOSC_MIEJSC.indexOf(cel) >= KOLEJNOSC_MIEJSC.indexOf(od) ? 1 : -1;
}
