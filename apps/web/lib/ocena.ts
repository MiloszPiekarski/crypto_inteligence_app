/** Reguły pokazywania oceny (przekazane z E9): ocena starsza niż 2 h nie jest „aktualna”. */
import type { Quantiles } from "@/lib/typy";
import type { Swieca } from "@/lib/wykresy";

export const MAKS_WIEK_OCENY_MS = 2 * 3_600_000;

/** Aktualna = nie starsza niż 2 h i nie z przyszłości (audyt E12b, nr 14: ocena z przyszłym
 * `as_of` to błąd danych, nie „świeża” ocena; tolerancja 5 min na różnicę zegarów, jak
 * odczyt ocen w API). */
const TOLERANCJA_ZEGARA_MS = 5 * 60_000;

export function czyAktualna(asOf: string, teraz: Date): boolean {
  const t = new Date(asOf).getTime();
  const wiek = teraz.getTime() - t;
  return !Number.isNaN(t) && wiek >= -TOLERANCJA_ZEGARA_MS && wiek <= MAKS_WIEK_OCENY_MS;
}

/** Zwrot prosty exp(x) − 1 ze zwrotu logarytmicznego (decyzja D13, obserwacja O3 trzeciego
 * audytu E9): ludzie czytają „−14%” jako zmianę ceny, a −0,151 logarytmicznie to −14,0%. */
export function zwrotProsty(zwrotLogarytmiczny: number): number {
  return Math.expm1(zwrotLogarytmiczny);
}

/** Strata prosta 1 − exp(−v) dla straty zapisanej jako −(zwrot logarytmiczny), np. VaR 95%. */
export function strataProsta(strataLogarytmiczna: number): number {
  return -Math.expm1(-strataLogarytmiczna);
}

/** Kwantyle z API to zwroty logarytmiczne w 24 h; cena = ostatnie zamknięcie · exp(q).
 * To przeliczenie jednostek do pokazania na osi ceny, nie analityka. */
export function cenyScenariuszy(zamkniecie: number, q: Quantiles): Record<keyof Quantiles, number> {
  return {
    q05: zamkniecie * Math.exp(q.q05),
    q25: zamkniecie * Math.exp(q.q25),
    q50: zamkniecie * Math.exp(q.q50),
    q75: zamkniecie * Math.exp(q.q75),
    q95: zamkniecie * Math.exp(q.q95),
  };
}

const GODZINA_MS = 3_600_000;
export const HISTORIA_STOZKA_H = 72;

/** Historia ceny pod stożek scenariuszy: świece 1 h zamknięte najpóźniej w chwili oceny,
 * z ostatnią kończącą się dokładnie w `as_of` (audyt E12b, ustalenie 2). Kwantyle oceny
 * opisują zwrot od ceny z chwili oceny, więc bazą jest zamknięcie tej świecy, a nie
 * późniejszej. Brak tej świecy (luka w danych) = `null`, czyli jawny stan zamiast stożka
 * na złej podstawie. */
export function historiaDoOceny(swiece: Swieca[], asOf: string): Swieca[] | null {
  const koniec = new Date(asOf).getTime();
  if (Number.isNaN(koniec)) return null;
  const zamkniete = swiece.filter((s) => s.ts + GODZINA_MS <= koniec);
  const ostatnia = zamkniete.at(-1);
  if (!ostatnia || ostatnia.ts + GODZINA_MS !== koniec) return null;
  return zamkniete.slice(-HISTORIA_STOZKA_H);
}

/** API nie zwraca oceny starszej niż 2 h (404 „Brak aktualnej oceny…”, w przeglądzie `null`),
 * więc panel nie wie, czy ocena była kiedykolwiek: opis mówi tylko o ostatnich 2 h
 * (drugi audyt E12b, U2). */
export const BRAK_AKTUALNEJ_OCENY =
  "Nie ma oceny łącznej z ostatnich 2 h. Starszej oceny nie pokazujemy jako aktualnej.";
