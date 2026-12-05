/** Reguły pokazywania oceny (przekazane z E9): ocena starsza niż 2 h nie jest „aktualna”. */
import type { Quantiles } from "@/lib/typy";

export const MAKS_WIEK_OCENY_MS = 2 * 3_600_000;

export function czyAktualna(asOf: string, teraz: Date): boolean {
  const t = new Date(asOf).getTime();
  return !Number.isNaN(t) && teraz.getTime() - t <= MAKS_WIEK_OCENY_MS;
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
