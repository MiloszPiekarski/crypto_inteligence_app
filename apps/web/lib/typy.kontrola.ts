/** Kontrola typów klienta API (G12p): typy panelu pochodzą z OpenAPI, więc pole spoza
 * kontraktu jest błędem kompilacji. Każdy `@ts-expect-error` niżej musi „trafić”: gdyby typy
 * przestały pochodzić z kontraktu (np. `any`), `tsc` zgłosi nieużytą dyrektywę i bramka stanie. */
import type {
  AgentMetrics,
  Assessment,
  BacktestRequest,
  Candle,
  ChatAnswer,
  ForecastExplanation,
  IndicatorPoint,
  Me,
  NarrativeContent,
  OverviewItem,
  ShapContribution,
  StrategyDraftAnswer,
  Timeframe,
} from "@/lib/typy";

type Rowne<A, B> =
  (<T>() => T extends A ? 1 : 2) extends <T>() => T extends B ? 1 : 2 ? true : false;
function sprawdz<_T extends true>(): void {}

// pola z kontraktu mają dokładnie te typy
sprawdz<Rowne<Assessment["p_up"], number | null>>();
sprawdz<Rowne<Candle["close"], string>>();
sprawdz<Rowne<IndicatorPoint["ema_20"], number | null>>();
sprawdz<Rowne<Timeframe, "1h" | "4h" | "1d">>();
sprawdz<Rowne<OverviewItem["change_24h"], number | null>>();
// E12c (G12p2): wyjaśnienie, narracja, czat, generator i konto też z kontraktu
sprawdz<Rowne<ForecastExplanation["p_up"], number | null>>();
sprawdz<Rowne<ShapContribution["value"], number | null>>();
sprawdz<Rowne<ShapContribution["contribution"], number>>();
sprawdz<Rowne<ChatAnswer["status"], "answered" | "declined" | "unavailable">>();
sprawdz<Rowne<StrategyDraftAnswer["status"], "ready" | "declined" | "invalid" | "unavailable">>();
sprawdz<Rowne<StrategyDraftAnswer["request"], BacktestRequest | null>>();
sprawdz<Rowne<Me["role"], "user" | "pro_tester" | "admin">>();

// @ts-expect-error pola spoza OpenAPI nie ma w typie oceny
export type BrakPola = Assessment["rekomendacja"];
// @ts-expect-error metryki agenta nie mają pola spoza OpenAPI
export type BrakMetryki = AgentMetrics["accuracy"];
// @ts-expect-error interwał spoza OpenAPI
export const zlyInterwal: Timeframe = "15m";
export const zlaStrategia: BacktestRequest = {
  asset_id: "x",
  start: "2026-01-01T00:00:00Z",
  end: "2026-02-01T00:00:00Z",
  // @ts-expect-error strategia spoza OpenAPI
  strategy: { type: "martingale" },
};
// @ts-expect-error konto nie zwraca e-maila (ADR-0004: bez danych osobowych w API)
export type BrakEmaila = Me["email"];
// @ts-expect-error narracja nie ma pola z poradą
export type BrakPorady = NarrativeContent["recommendation"];
// @ts-expect-error status czatu spoza OpenAPI
export const zlyStatus: ChatAnswer["status"] = "buy";
