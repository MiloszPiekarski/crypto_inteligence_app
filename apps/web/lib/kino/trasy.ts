/**
 * Trasy kinowego frontendu (wizja „Grań”, docs/frontend-kinowy/wizja.md). Do czasu podmiany
 * tras kinowy frontend działa obok dotychczasowego pod `/kino`, a wspólne komponenty
 * (tabela przeglądu, baner porady) linkują do dotychczasowych adresów. Scena przechwytuje
 * kliknięcia w takie linki i prowadzi do odpowiednika w `/kino` z przejściem cząstkowym.
 */

/** Miejsca sceny: intro i zakładki (kolejność = kierunek lotu kamery). */
export type Miejsce = "intro" | "panorama" | "obserwatorium" | "laboratorium" | "stacja";
export const KOLEJNOSC_MIEJSC: readonly Miejsce[] = [
  "intro",
  "panorama",
  "obserwatorium",
  "laboratorium",
  "stacja",
];

const AKTYWO = /^\/(?:kino\/)?aktywa\/([^/]+)\/?$/;

/**
 * Adres w kinowym frontendzie odpowiadający linkowi `href` (względem strony `baza`), albo
 * `null`, gdy link prowadzi poza zakładki sceny (inna domena, inne podstrony):
 * wtedy przeglądarka obsługuje go zwyczajnie.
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
  const sciezka = url.pathname;
  let cel: string | null = null;
  if (sciezka === "/" || sciezka === "/kino" || sciezka === "/kino/") cel = "/kino";
  else if (/^\/(?:kino\/)?laboratorium\/?$/.test(sciezka)) cel = "/kino/laboratorium";
  else if (/^\/(?:kino\/)?metody\/?$/.test(sciezka)) cel = "/kino/metody";
  else {
    const m = AKTYWO.exec(sciezka);
    if (m) cel = `/kino/aktywa/${m[1]}`;
  }
  if (cel === null) return null;
  // parametry zostają (np. ?szukaj= z wyszukiwarki, ?interwal= wykresu); hash też
  return `${cel}${url.search}${url.hash}`;
}

/** Miejsce sceny dla ścieżki w `/kino` (bez parametrów). */
export function miejsceSciezki(sciezka: string): Exclude<Miejsce, "intro"> | null {
  if (sciezka === "/kino" || sciezka === "/kino/") return "panorama";
  if (AKTYWO.test(sciezka) && sciezka.startsWith("/kino/")) return "obserwatorium";
  if (sciezka === "/kino/laboratorium" || sciezka === "/kino/laboratorium/") return "laboratorium";
  if (sciezka === "/kino/metody" || sciezka === "/kino/metody/") return "stacja";
  return null;
}

/** Kierunek lotu kamery z miejsca `od` do `do`: w prawo (1) dalej w kolejności, w lewo (-1). */
export function kierunekLotu(od: Miejsce, cel: Miejsce): 1 | -1 {
  return KOLEJNOSC_MIEJSC.indexOf(cel) >= KOLEJNOSC_MIEJSC.indexOf(od) ? 1 : -1;
}
