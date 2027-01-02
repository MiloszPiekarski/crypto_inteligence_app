/** Dane do testów komponentów: prawdziwe odpowiedzi staging (te same pliki co w testach E2E;
 * ich zgodność ze schematem OpenAPI sprawdza `scripts/web_fixtures_check.py`, stąd rzutowanie)
 * i pomocnicze funkcje do budowania przypadków brzegowych. */
import agenci from "@/e2e/fixtures/agents.json";
import ocenaBtc from "@/e2e/fixtures/assessment-BTC.json";
import testEma from "@/e2e/fixtures/backtest-ema.json";
import testProg from "@/e2e/fixtures/backtest-thr.json";
import swieceBtc from "@/e2e/fixtures/candles-BTC-1h.json";
import dowodyBtc from "@/e2e/fixtures/evidence-BTC.json";
import metrykiRyzyko from "@/e2e/fixtures/metrics-risk.json";
import metrykiTrend from "@/e2e/fixtures/metrics-trend.json";
import przeglad from "@/e2e/fixtures/overview.json";
import type {
  Agent,
  AgentMetrics,
  Assessment,
  Backtest,
  Candle,
  Evidence,
  MarketOverview,
  OverviewItem,
} from "@/lib/typy";
import dowodyWszystkich from "@/test/dowody-wszystkich-agentow.json";

export const PRZEGLAD = przeglad as unknown as MarketOverview;
export const OCENA = ocenaBtc as unknown as Assessment;
export const DOWODY = dowodyBtc.items as unknown as Evidence[];
/** Dowody wszystkich agentów rejestru z pełnymi kluczami faktów, wygenerowane prawdziwym
 * kodem agentów na danych syntetycznych testów Pythona (źródło w polu `_zrodlo` pliku;
 * recenzja E12-2, W2). Tylko do testów reguł prezentacji, nie do testów E2E. */
export const DOWODY_WSZYSTKICH = dowodyWszystkich.items as unknown as Evidence[];
export const AGENCI = agenci as unknown as Agent[];
export const METRYKI_TREND = metrykiTrend as unknown as AgentMetrics;
export const METRYKI_RYZYKO = metrykiRyzyko as unknown as AgentMetrics;
export const TEST_EMA = testEma as unknown as Backtest;
export const TEST_PROG = testProg as unknown as Backtest;
export const SWIECE = swieceBtc.items as unknown as Candle[];
/** Chwila, w której dane testowe są aktualne (ocena z 11:00 UTC). */
export const TERAZ = new Date("2026-12-05T11:30:00Z");

export function pozycja(symbol: string, zmiany: Partial<OverviewItem> = {}): OverviewItem {
  const wzor = PRZEGLAD.items.find((i) => i.asset.symbol === symbol);
  if (!wzor) throw new Error(`brak ${symbol} w danych testowych`);
  return { ...wzor, ...zmiany };
}

export function dowod(nazwa: string, zmiany: Partial<Evidence> = {}): Evidence {
  const wzor = DOWODY.find((d) => d.agent.name === nazwa);
  if (!wzor) throw new Error(`brak dowodu ${nazwa} w danych testowych`);
  return { ...wzor, ...zmiany };
}
