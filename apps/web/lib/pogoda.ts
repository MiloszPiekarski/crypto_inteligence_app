/**
 * Pogoda rynkowa i najnowsze wiadomości na Przeglądzie rynku (E12-4, rozmowa 07). Każda liczba
 * w panelu pochodzi z odpowiedzi API (`GET /v1/market/overview`, `GET /v1/brain/data-status`)
 * albo jest z niej policzona tutaj, z testem w `lib/pogoda.test.ts` (zasada spójności 12).
 *
 * Bez Indeksu Gotowości i Radaru okazji: Indeks nie powstaje jako osobna liczba obok karty
 * decyzji Mózgu AI (roadmapa E9, decyzja 4; W1), a Radar czeka na skanery okazji M3 i panel M5
 * (decyzja 5). Panel nie liczy własnego rankingu „okazji”: pokazuje tylko to, co ocena z API
 * już mówi (stan rynku i werdykt kierunku).
 */
import type { Jezyk } from "@/lib/jezyk";
import type { Wiersz } from "@/lib/przeglad";
import type { BrainDataStatus, Regime } from "@/lib/typy";

/** Kolejność stanów przy remisie liczebności (ta sama co w opisie stanu rynku). */
export const KOLEJNOSC_STANOW: readonly Regime[] = [
  "trend_up",
  "trend_down",
  "range",
  "high_volatility",
  "crisis",
];

export type Para = { id: string; symbol: string };

export type GrupaStanu = { rezim: Regime; pary: Para[] };

export type Pogoda = {
  /** pary z aktualną oceną (nie starszą niż 2 h), z rozpoznanym stanem albo bez */
  zOcena: number;
  /** pary bez aktualnej oceny (nie wchodzą do żadnej liczby panelu) */
  bezOceny: number;
  /** stany z co najmniej jedną parą, od najliczniejszego; remis: `KOLEJNOSC_STANOW` */
  stany: GrupaStanu[];
  /** pary z aktualną oceną, dla których model nie rozpoznał stanu (`regime: null`) */
  bezStanu: Para[];
  /** pary z werdyktem „przewaga wzrostu” albo „przewaga spadku”, w kolejności z API */
  przewaga: (Para & { kierunek: "up" | "down" })[];
};

export function pogoda(w: Wiersz[]): Pogoda {
  const zOcena = w.filter((x) => x.ocena !== null);
  const grupy = new Map<Regime, Para[]>();
  const bezStanu: Para[] = [];
  for (const x of zOcena) {
    const para = { id: x.id, symbol: x.symbol };
    const r = x.ocena?.rezim ?? null;
    if (r === null || !KOLEJNOSC_STANOW.includes(r)) bezStanu.push(para);
    else grupy.set(r, [...(grupy.get(r) ?? []), para]);
  }
  const stany = KOLEJNOSC_STANOW.flatMap((rezim) => {
    const pary = grupy.get(rezim);
    return pary ? [{ rezim, pary }] : [];
  }).sort((a, b) => b.pary.length - a.pary.length);
  const przewaga = zOcena.flatMap((x) => {
    const k = x.ocena?.kierunek;
    return k === "up" || k === "down" ? [{ id: x.id, symbol: x.symbol, kierunek: k }] : [];
  });
  return { zOcena: zOcena.length, bezOceny: w.length - zOcena.length, stany, bezStanu, przewaga };
}

/** „z 20 par”, „z 1 pary”; po angielsku „of 20 pairs”, „of 1 pair”. */
function zPar(m: number, jezyk: Jezyk): string {
  if (jezyk === "en") return `of ${m} ${m === 1 ? "pair" : "pairs"}`;
  return `z ${m} ${m === 1 ? "pary" : "par"}`;
}

/** Udział grupy: „17 z 20 par” / „17 of 20 pairs”. */
export function udzial(n: number, m: number, jezyk: Jezyk = "pl"): string {
  return `${n} ${zPar(m, jezyk)}`;
}

function lista(slowa: string[], jezyk: Jezyk): string {
  if (slowa.length <= 1) return slowa.join("");
  const spojnik = jezyk === "en" ? " and " : " i ";
  return `${slowa.slice(0, -1).join(", ")}${spojnik}${slowa.at(-1)}`;
}

/**
 * Zdanie o stanie rynku wszystkich par z aktualną oceną (prosty język na górze panelu,
 * zasada 12): większość, najczęstszy stan albo remis. `null`, gdy żadna para nie ma
 * aktualnej oceny (panel pokazuje wtedy stan „brak danych”).
 */
export function zdanieStanu(
  p: Pogoda,
  slowo: (r: Regime) => string,
  jezyk: Jezyk = "pl",
): string | null {
  const m = p.zOcena;
  if (m === 0) return null;
  const en = jezyk === "en";
  const ocena = en ? "with a current rating" : "z aktualną oceną";
  const pierwszy = p.stany[0];
  if (pierwszy === undefined)
    return en
      ? `The model did not recognise the market state of any of the ${m} ${m === 1 ? "pair" : "pairs"} with a current rating.`
      : `Model nie rozpoznał stanu rynku żadnej ${zPar(m, jezyk)} z aktualną oceną.`;
  const n = pierwszy.pary.length;
  const najliczniejsze = p.stany.filter((g) => g.pary.length === n).map((g) => slowo(g.rezim));
  const ile = `${udzial(n, m, jezyk)} ${ocena}`;
  if (najliczniejsze.length > 1)
    return en
      ? `No market state prevails: ${lista(najliczniejsze, jezyk)} (each ${ile}).`
      : `Żaden stan rynku nie przeważa: ${lista(najliczniejsze, jezyk)} (po ${ile}).`;
  if (n > m / 2)
    return en
      ? `Market state of most pairs: ${najliczniejsze[0]} (${ile}).`
      : `Stan rynku większości par: ${najliczniejsze[0]} (${ile}).`;
  return en
    ? `Most common market state: ${najliczniejsze[0]} (${ile}).`
    : `Najczęstszy stan rynku: ${najliczniejsze[0]} (${ile}).`;
}

/** Zdanie o werdyktach kierunku z API: ile par ma zmierzoną przewagę, albo że żadna. */
export function zdaniePrzewagi(p: Pogoda, jezyk: Jezyk = "pl"): string | null {
  const m = p.zOcena;
  if (m === 0) return null;
  const n = p.przewaga.length;
  if (jezyk === "en")
    return n === 0
      ? "No pair has a measured 24 h direction edge right now: ratings say “no edge” instead of guessing."
      : `Measured 24 h direction edge: ${udzial(n, m, jezyk)} with a current rating.`;
  return n === 0
    ? "Żadna para nie ma teraz zmierzonej przewagi kierunku na 24 h: oceny mówią „brak przewagi” zamiast zgadywać."
    : `Zmierzona przewaga kierunku na 24 h: ${udzial(n, m, jezyk)} z aktualną oceną.`;
}

/** Ile wiadomości pokazuje panel Przeglądu rynku (pełna lista: zakładka Mózg AI). */
export const WIADOMOSCI_NA_PRZEGLADZIE = 5;

export type Wiadomosc = {
  zrodlo: string;
  tytul: string;
  /** tylko adres https (API filtruje, panel sprawdza jeszcze raz) */
  adres: string | null;
  /** czas publikacji, a bez niego czas odbioru */
  kiedy: string;
};

/** Adres odnośnika tylko dla `https:`; każdy inny schemat (np. `javascript:`) i zły zapis = brak. */
export function adresHttps(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    return new URL(url).protocol === "https:" ? url : null;
  } catch {
    return null;
  }
}

/** Najnowsze wiadomości: od najnowszej (czas publikacji albo odbioru), najwyżej `n`. */
export function wiadomosci(
  s: Pick<BrainDataStatus, "news_recent">,
  n = WIADOMOSCI_NA_PRZEGLADZIE,
): Wiadomosc[] {
  return s.news_recent
    .map((x) => ({
      zrodlo: x.source,
      tytul: x.title,
      adres: adresHttps(x.url),
      kiedy: x.published_at ?? x.received_at,
    }))
    .sort((a, b) => Date.parse(b.kiedy) - Date.parse(a.kiedy))
    .slice(0, Math.max(0, n));
}

/** Nazwa źródła w języku interfejsu; nieznane źródło = identyfikator z API. */
export function nazwaZrodlaN(zrodla: Record<string, string>, zrodlo: string): string {
  return (Object.hasOwn(zrodla, zrodlo) ? zrodla[zrodlo] : undefined) ?? zrodlo;
}
