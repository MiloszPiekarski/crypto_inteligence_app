/**
 * Trasy kinowego frontendu (wizja „Grań”, docs/frontend-kinowy/wizja.md, ADR-0010). Scena
 * obsługuje zakładki panelu pod adresami głównymi i przechwytuje kliknięcia w linki do nich
 * (także we wspólnych komponentach: tabela przeglądu, baner porady), żeby przejść
 * z przejściem cząstkowym. Dawne adresy `/kino/*` przekierowuje `next.config.ts` (308).
 */

/** Miejsca sceny: intro i zakładki (kolejność = kierunek lotu kamery). „start” to strona
 * główna (poprawki interfejsu 10.12.2026, pkt 1), na tym samym kadrze grani co Przegląd
 * rynku („panorama”). „rozmowa” (Zapytaj rynek) i „konto” nie są nowymi miejscami w świecie
 * (plan zamiany, decyzja Z4): tło przygaszone, same panele. Nazwy miejsc są wewnętrzne;
 * użytkownik widzi nazwy zakładek (Strona główna, Przegląd rynku, Aktywo…). */
export type Miejsce =
  | "intro"
  | "start"
  | "panorama"
  | "obserwatorium"
  | "laboratorium"
  | "stacja"
  | "rozmowa"
  | "konto";
export const KOLEJNOSC_MIEJSC: readonly Miejsce[] = [
  "intro",
  "start",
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
  "/": "start",
  "/rynek": "panorama",
  "/laboratorium": "laboratorium",
  "/metody": "stacja",
  // Sygnały (E19b, ADR-0011): panele na tle Trafności modeli
  "/sygnaly": "stacja",
  // Mózg AI, krok M1 (decyzja M39): dane zbierane na żywo, panele na tle Trafności modeli
  "/mozg": "stacja",
  "/zapytaj": "rozmowa",
  // Skaner Solana (E18, rozmowa 11): panele na przygaszonym tle, jak Zapytaj rynek
  "/skaner": "rozmowa",
  "/konto": "konto",
  // Polityka prywatności: panele na tle Konta (audyt końcowy rozszerzenia, K1)
  "/prywatnosc": "konto",
  // Alerty (E13, rozmowa 08): ustawienia konta, panele na tle Konta (bez nowego tła)
  "/alerty": "konto",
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
  { source: "/kino", destination: "/rynek" },
  { source: "/kino/aktywa/:id", destination: "/aktywa/:id" },
  { source: "/kino/laboratorium", destination: "/laboratorium" },
  { source: "/kino/metody", destination: "/metody" },
  { source: "/kino/zapytaj", destination: "/zapytaj" },
  { source: "/kino/konto", destination: "/konto" },
];

/**
 * Dawne odnośniki do Przeglądu rynku pod `/` (przed stroną główną, poprawki interfejsu
 * 10.12.2026): wyszukiwanie `/?szukaj=…` prowadzi do `/rynek?szukaj=…` (308, parametry
 * zostają). Sam adres `/` to teraz strona główna.
 */
export const DAWNY_PRZEGLAD = {
  source: "/",
  has: [{ type: "query", key: "szukaj" }],
  destination: "/rynek",
} as const;
