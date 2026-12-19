/**
 * Liczby „co może się stać w 24 h” na stronie aktywa (poprawki interfejsu 10.12.2026, punkt 5;
 * opis metod: docs/praca/metody.md, sekcja 6b). Zakres 80%, szanse ruchu o więcej niż ±5%
 * i wahania na tle normy liczy API (`GET /v1/assets/{id}/outlook`, decyzja D5: zero analityki
 * w przeglądarce). Tu tylko przeliczenia jednostek z liczb API (cena = zamknięcie · e^x,
 * strata na kapitale z VaR) i odczyt faktów dowodów agentów.
 */
import { AGENCI_Z_PRZEWAGA, szansaDoPokazania } from "@/lib/sygnaly";
import type { Evidence, Outlook } from "@/lib/typy";

export type ZakresCeny = { od: number; srodek: number; do: number };

/** Zakres 80% w cenach: zamknięcie z chwili oceny · e^(zwrot logarytmiczny z API). */
export function zakresCeny(
  zamkniecie: number,
  z: NonNullable<Outlook["range_80"]>,
): ZakresCeny | null {
  if (!(zamkniecie > 0)) return null;
  return {
    od: zamkniecie * Math.exp(z.low),
    srodek: zamkniecie * Math.exp(z.mid),
    do: zamkniecie * Math.exp(z.high),
  };
}

/** Strata na kapitale `kapital` przy stracie logarytmicznej `v` (VaR, CVaR): k · (1 − e^−v). */
export function strataNaKapitale(v: number, kapital = 1000): number {
  return kapital * -Math.expm1(-v);
}

function liczbaFaktu(d: Evidence | undefined, klucz: string): number | null {
  const v = d?.facts?.[klucz];
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

export type RyzykoKwotowo = { kapital: number; var95: number; cvar95: number };

/** VaR i CVaR 95% agenta Ryzyko przeliczone na stratę przy 1000 USDT. */
export function ryzykoKwotowo(
  dowodRyzyka: Evidence | undefined,
  kapital = 1000,
): RyzykoKwotowo | null {
  const v = liczbaFaktu(dowodRyzyka, "var_95");
  const c = liczbaFaktu(dowodRyzyka, "cvar_95");
  if (v === null || c === null || v < 0 || c < 0) return null;
  return { kapital, var95: strataNaKapitale(v, kapital), cvar95: strataNaKapitale(c, kapital) };
}

/** Rozpoznany stan rynku agenta Reżim, bez liczby: prawdopodobieństwo stanu z filtra HMM nie ma
 * sprawdzonej trafności (audyt 19.12.2026, C2; decyzja S46). */
export function rezimRozpoznany(dowodRezimu: Evidence | undefined): { rezim: string } | null {
  const r = dowodRezimu?.regime_view;
  return r ? { rezim: r } : null;
}

export type Analogie = {
  k: number;
  wzrosty: number;
  spadki: number;
  mediana: number | null;
  /** Czy częstość wzrostów (z poprawką Laplace'a jak `p_up` agenta) ma przewagę ≥ 60% w którąś
   * stronę; inaczej liczniki „wzrost w 11, spadek w 9” to ukryte ~50% (audyt 14.12.2026, W3). */
  przewaga: boolean;
};

/** Częstość wzrostów z liczników (n_up z n), jak `p_up` agentów Historyczny i Częstość. */
export function udzialWzrostow(wzrosty: number, n: number): number {
  return (wzrosty + 1) / (n + 2);
}

/** Podobne sytuacje z historii (agent Historyczny): ile z k analogii skończyło się wzrostem po
 * 24 h, ile spadkiem lub bez zmiany, i mediana zwrotu prostego analogii (kwantyl q50). */
export function analogie(dowodHistoryczny: Evidence | undefined): Analogie | null {
  const k = liczbaFaktu(dowodHistoryczny, "k");
  const up = liczbaFaktu(dowodHistoryczny, "n_up");
  if (k === null || up === null || k <= 0 || up < 0 || up > k) return null;
  const q50 = dowodHistoryczny?.quantiles?.q50;
  return {
    k,
    wzrosty: up,
    spadki: k - up,
    mediana: typeof q50 === "number" && Number.isFinite(q50) ? Math.expm1(q50) : null,
    // recenzja S26, B1: licznik wzrostów to kierunek agenta Historyczny, więc tylko przy
    // potwierdzonej przewadze tego agenta (`AGENCI_Z_PRZEWAGA`, dziś żaden) i od 60%
    przewaga: AGENCI_Z_PRZEWAGA.has("historical") && szansaDoPokazania(udzialWzrostow(up, k)),
  };
}
