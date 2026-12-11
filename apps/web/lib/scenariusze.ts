/**
 * Liczby „co może się stać w 24 h” na stronie aktywa (poprawki interfejsu 10.12.2026, punkt 5;
 * opis metod: docs/praca/metody.md, „Liczby na stronie aktywa”). Wszystkie liczby wynikają
 * z danych API: kwantyli oceny łącznej, faktów dowodów agentów i świec dziennych. Nic nie jest
 * wpisane na stałe poza progami pytań (±5%, 1000 USDT, 8 na 10 przypadków).
 *
 * Kwantyle oceny to zwroty logarytmiczne w 24 h w pięciu punktach (5, 25, 50, 75, 95%).
 * Między punktami rozkład przybliżamy linią prostą w skali prawdopodobieństwa (dystrybuanta
 * kawałkami liniowa); poza 5% i 95% kształtu ogona nie znamy, więc podajemy tylko granicę
 * („mniej niż 5%”), bez zgadywania.
 */
import type { Evidence, Quantiles } from "@/lib/typy";

/** Węzły rozkładu: (prawdopodobieństwo, kwantyl zwrotu logarytmicznego). */
const WEZLY_P = [0.05, 0.25, 0.5, 0.75, 0.95] as const;
const KLUCZE: readonly (keyof Quantiles)[] = ["q05", "q25", "q50", "q75", "q95"];

function wezly(q: Quantiles): [number, number][] {
  return KLUCZE.map((k, i) => [WEZLY_P[i] as number, q[k]]);
}

/** Czy kwantyle tworzą poprawny rozkład (skończone i niemalejące). */
export function poprawneKwantyle(q: Quantiles): boolean {
  const x = KLUCZE.map((k) => q[k]);
  return x.every(Number.isFinite) && x.every((v, i) => i === 0 || v >= (x[i - 1] as number));
}

/** Kwantyl zwrotu logarytmicznego dla prawdopodobieństwa p z [0,05; 0,95] (interpolacja
 * liniowa między sąsiednimi węzłami). */
export function kwantyl(q: Quantiles, p: number): number {
  if (!(p >= 0.05 && p <= 0.95)) throw new RangeError("p poza [0,05; 0,95]");
  const w = wezly(q);
  for (let i = 1; i < w.length; i++) {
    const [p0, x0] = w[i - 1] as [number, number];
    const [p1, x1] = w[i] as [number, number];
    if (p <= p1) return x0 + ((p - p0) / (p1 - p0)) * (x1 - x0);
  }
  return (w.at(-1) as [number, number])[1];
}

/** Prawdopodobieństwo jako liczba albo jako granica poza znanym zakresem rozkładu. */
export type Szansa =
  | { rodzaj: "liczba"; p: number }
  | { rodzaj: "mniej_niz"; granica: number }
  | { rodzaj: "wiecej_niz"; granica: number };

/** P(zwrot logarytmiczny ≤ x) z dystrybuanty kawałkami liniowej. Poniżej q05: „mniej niż 5%”,
 * powyżej q95: „więcej niż 95%”. Płaski odcinek (dwa równe kwantyle) daje górny koniec. */
export function dystrybuanta(q: Quantiles, x: number): Szansa {
  const w = wezly(q);
  const [pMin, xMin] = w[0] as [number, number];
  const [pMax, xMax] = w.at(-1) as [number, number];
  if (x < xMin) return { rodzaj: "mniej_niz", granica: pMin };
  if (x > xMax) return { rodzaj: "wiecej_niz", granica: pMax };
  let p: number = pMin;
  for (let i = 1; i < w.length; i++) {
    const [p0, x0] = w[i - 1] as [number, number];
    const [p1, x1] = w[i] as [number, number];
    if (x >= x1) p = p1;
    else if (x >= x0) {
      p = x1 > x0 ? p0 + ((x - x0) / (x1 - x0)) * (p1 - p0) : p1;
      break;
    }
  }
  return { rodzaj: "liczba", p };
}

function dopelnienie(s: Szansa): Szansa {
  if (s.rodzaj === "liczba") return { rodzaj: "liczba", p: 1 - s.p };
  if (s.rodzaj === "mniej_niz") return { rodzaj: "wiecej_niz", granica: 1 - s.granica };
  return { rodzaj: "mniej_niz", granica: 1 - s.granica };
}

export type Perspektywa = {
  /** Ceny: środek (mediana) i przedział 80% (od 10. do 90. percentyla). */
  cenaSrodek: number;
  cenaOd: number;
  cenaDo: number;
  /** Szansa spadku ceny o więcej niż `prog` i wzrostu o więcej niż `prog` (zwrot prosty). */
  spadek: Szansa;
  wzrost: Szansa;
  prog: number;
};

/** Perspektywa ceny na 24 h z kwantyli oceny łącznej i ceny z chwili oceny. */
export function perspektywa(zamkniecie: number, q: Quantiles, prog = 0.05): Perspektywa | null {
  if (!poprawneKwantyle(q) || !(zamkniecie > 0)) return null;
  return {
    cenaSrodek: zamkniecie * Math.exp(q.q50),
    cenaOd: zamkniecie * Math.exp(kwantyl(q, 0.1)),
    cenaDo: zamkniecie * Math.exp(kwantyl(q, 0.9)),
    // spadek o więcej niż 5%: cena < 0,95 · teraz, czyli zwrot logarytmiczny < ln(0,95)
    spadek: dystrybuanta(q, Math.log(1 - prog)),
    wzrost: dopelnienie(dystrybuanta(q, Math.log(1 + prog))),
    prog,
  };
}

/** Odchylenie standardowe z próby. */
function odchylenie(x: number[]): number {
  const n = x.length;
  const sr = x.reduce((a, b) => a + b, 0) / n;
  return Math.sqrt(x.reduce((a, b) => a + (b - sr) ** 2, 0) / (n - 1));
}

function mediana(x: number[]): number {
  const s = [...x].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? (s[m] as number) : ((s[m - 1] as number) + (s[m] as number)) / 2;
}

export type Zmiennosc = {
  /** Ile razy prognozowane wahania 24 h są większe od zwykłych (mediana z historii). */
  krotnosc: number;
  /** Odsetek okien z historii o mniejszych wahaniach niż prognoza (percentyl, 0..1). */
  percentyl: number;
  /** Liczba dni historii i liczba okien porównania. */
  dni: number;
  okna: number;
};

export const OKNO_ZMIENNOSCI = 30;
const MIN_OKIEN = 30;

/**
 * Wahania „dziś” na tle zwykłych wahań tej pary. `sigma24h`: prognozowane odchylenie
 * standardowe zwrotu logarytmicznego w 24 h (agent Ryzyko, fakt `sigma_24h`). Norma: zmienność
 * dzienna w każdym oknie 30 dni z historii (odchylenie zwrotów logarytmicznych kolejnych
 * zamknięć dziennych). Krotność = sigma / mediana okien; percentyl = odsetek okien z mniejszą
 * zmiennością. Za mało historii (mniej niż 30 okien): `null`.
 */
export function zmiennoscWzgledna(sigma24h: number, zamknieciaDzienne: number[]): Zmiennosc | null {
  if (!(sigma24h > 0)) return null;
  const zwroty: number[] = [];
  for (let i = 1; i < zamknieciaDzienne.length; i++) {
    const a = zamknieciaDzienne[i - 1] as number;
    const b = zamknieciaDzienne[i] as number;
    if (a > 0 && b > 0) zwroty.push(Math.log(b / a));
  }
  const okna: number[] = [];
  for (let i = OKNO_ZMIENNOSCI; i <= zwroty.length; i++) {
    okna.push(odchylenie(zwroty.slice(i - OKNO_ZMIENNOSCI, i)));
  }
  if (okna.length < MIN_OKIEN) return null;
  const norma = mediana(okna);
  if (!(norma > 0)) return null;
  return {
    krotnosc: sigma24h / norma,
    percentyl: okna.filter((s) => s < sigma24h).length / okna.length,
    dni: zamknieciaDzienne.length,
    okna: okna.length,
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

/** Prognozowane odchylenie zwrotu 24 h z dowodu agenta Ryzyko. */
export function sigma24h(dowodRyzyka: Evidence | undefined): number | null {
  return liczbaFaktu(dowodRyzyka, "sigma_24h");
}

/** Reżim z pewnością modelu: prawdopodobieństwo rozpoznanego stanu z filtra HMM agenta Reżim. */
export function rezimZPewnoscia(
  dowodRezimu: Evidence | undefined,
): { rezim: string; pewnosc: number } | null {
  const r = dowodRezimu?.regime_view;
  if (!r) return null;
  const p = liczbaFaktu(dowodRezimu, `prob_${r}`);
  return p === null || p < 0 || p > 1 ? null : { rezim: r, pewnosc: p };
}

export type Analogie = { k: number; wzrosty: number; spadki: number; mediana: number | null };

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
  };
}
