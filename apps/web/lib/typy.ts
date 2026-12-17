import type { components } from "@goatcash/contracts";

type S = components["schemas"];
export type Agent = S["Agent"];
export type AgentMetrics = S["AgentMetrics"];
export type Assessment = S["Assessment"];
export type Asset = S["Asset"];
export type Backtest = S["Backtest"];
export type SavedStrategyInput = S["SavedStrategyInput"];
export type BacktestRequest = S["BacktestRequest"];
export type BacktestRun = S["BacktestRun"];
export type BrierPoint = S["BrierPoint"];
export type Candle = S["Candle"];
export type Evidence = S["Evidence"];
export type IndicatorPoint = S["IndicatorPoint"];
export type Indicators = S["Indicators"];
export type MarketOverview = S["MarketOverview"];
export type MetricsBlock = S["MetricsBlock"];
export type OverviewItem = S["OverviewItem"];
export type Problem = S["Problem"];
export type Quantiles = S["Quantiles"];
export type Direction = NonNullable<S["Assessment"]["direction"]>;
export type Regime = NonNullable<S["Assessment"]["regime"]>;
export type RiskLevel = S["Risk"]["level"];
export type Timeframe = S["Indicators"]["timeframe"];
export type DqStatus = NonNullable<S["OverviewItem"]["dq_status"]>;
// rozszerzenie 07.12.2026 (E12c): wyjaśnienie SHAP, narracje, czat, generator, konto
export type ForecastExplanation = S["ForecastExplanation"];
export type Outlook = S["Outlook"];
export type Chance = S["Chance"];
export type ShapPart = S["ShapPart"];
export type ShapContribution = S["ShapContribution"];
export type AssetNarrative = S["AssetNarrative"];
export type NarrativeContent = S["NarrativeContent"];
export type CounterpointContent = S["CounterpointContent"];
export type ChatAnswer = S["ChatAnswer"];
export type ChatStep = S["ChatStep"];
export type StrategyDraftAnswer = S["StrategyDraftAnswer"];
export type Me = S["Me"];
// E19 (ADR-0011): sygnały transakcyjne, dziennik i ścieżki przyszłości
export type TradeSignal = S["TradeSignal"];
export type SignalTypeInfo = S["SignalTypeInfo"];
export type SignalsNow = S["SignalsNow"];
export type SignalHistory = S["SignalHistory"];
export type AssetSignal = S["AssetSignal"];
export type FutureChart = S["FutureChart"];
export type TouchChance = S["TouchChance"];
export type ConfidenceBand = S["ConfidenceBand"];
export type CarrySignal = S["CarrySignal"];
export type CarryTypeInfo = S["CarryTypeInfo"];
export type QuarterlyPlan = S["QuarterlyPlan"];
// S16 (decyzja S34): tryb cienia preregistrowanych hipotez kierunkowych
export type ShadowMode = S["ShadowMode"];
export type ShadowHypothesis = S["ShadowHypothesis"];
export type ShadowWeek = S["ShadowWeek"];
// Mózg AI, krok M1 (decyzja M39): dane zbierane na żywo
export type BrainDataStatus = S["BrainDataStatus"];
