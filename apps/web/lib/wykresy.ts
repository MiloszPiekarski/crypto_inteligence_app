/** Przygotowanie danych do wykresów (czyste funkcje, testowane w Vitest). Żadnych obliczeń
 * analitycznych: tylko porządek, jednostki osi i jawne luki. */
import type { Candle, IndicatorPoint, Timeframe } from "@/lib/typy";

export const KROK_MS: Record<Timeframe, number> = {
  "1h": 3_600_000,
  "4h": 4 * 3_600_000,
  "1d": 24 * 3_600_000,
};

export type Swieca = { ts: number; open: number; high: number; low: number; close: number };
export type Luka = { od: number; do: number; brakuje: number };

/** Świece rosnąco w czasie (API zwraca od najnowszej) jako liczby do osi wykresu. */
export function swieceRosnaco(items: Candle[]): Swieca[] {
  return items
    .map((c) => ({
      ts: new Date(c.ts).getTime(),
      open: Number(c.open),
      high: Number(c.high),
      low: Number(c.low),
      close: Number(c.close),
    }))
    .sort((a, b) => a.ts - b.ts);
}

/** Luki: miejsca, gdzie kolejna świeca jest dalej niż jeden krok interwału. */
export function luki(swiece: Swieca[], krokMs: number): Luka[] {
  const wynik: Luka[] = [];
  for (let i = 1; i < swiece.length; i += 1) {
    const poprzednia = swiece[i - 1] as Swieca;
    const biezaca = swiece[i] as Swieca;
    const odstep = biezaca.ts - poprzednia.ts;
    if (odstep > krokMs) {
      wynik.push({
        od: poprzednia.ts + krokMs,
        do: biezaca.ts,
        brakuje: Math.round(odstep / krokMs) - 1,
      });
    }
  }
  return wynik;
}

/** Czasy brakujących świec (do pustych punktów na osi, żeby linie nie łączyły brzegów luki). */
export function brakujaceCzasy(l: Luka[], krokMs: number): number[] {
  return l.flatMap((x) => Array.from({ length: x.brakuje }, (_, i) => x.od + i * krokMs));
}

export type NazwaWskaznika = "ema_20" | "ema_50" | "bb_upper" | "bb_middle" | "bb_lower" | "rsi_14";

/** Seria wskaźnika rosnąco w czasie; punkt bez wartości (`null`) zostaje pusty. */
export function seriaWskaznika(
  items: IndicatorPoint[],
  nazwa: NazwaWskaznika,
): { ts: number; wartosc: number | null }[] {
  return items
    .map((p) => ({ ts: new Date(p.ts).getTime(), wartosc: p[nazwa] }))
    .sort((a, b) => a.ts - b.ts);
}
