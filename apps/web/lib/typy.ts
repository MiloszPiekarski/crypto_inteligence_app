import type { components } from "@goatcash/contracts";

type S = components["schemas"];
export type Agent = S["Agent"];
export type AgentMetrics = S["AgentMetrics"];
export type Assessment = S["Assessment"];
export type Asset = S["Asset"];
export type Backtest = S["Backtest"];
export type SavedStrategyInput = S["SavedStrategyInput"];
export type PaperAccount = S["PaperAccountOut"];
export type PaperAccountInput = S["PaperAccountInput"];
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
export type VolatilityForecast = S["VolatilityForecast"];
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
// E21b (BA8): biurko Mózgu AI dla administratora
export type BrainDesk = S["BrainDesk"];
export type DeskRequestKind = S["BrainRequestInput"]["kind"];
// pełny E6 (rozmowa 02): profil, zgody i panel administratora
export type ProfileInput = S["ProfileInput"];
export type Language = S["Me"]["language"];
export type RiskProfile = NonNullable<S["Me"]["risk_profile"]>;
export type Role = S["Me"]["role"];
export type ConsentList = S["ConsentList"];
export type ConsentState = S["ConsentState"];
export type ConsentKind = S["ConsentState"]["kind"];
export type ConsentInput = S["ConsentInput"];
export type AdminUser = S["AdminUser"];
export type AdminUserList = S["AdminUserList"];
export type AssignableRole = S["RoleInput"]["role"];
export type AuditItem = S["AuditItem"];
export type AdminDqItem = S["AdminDqItem"];
export type AuditList = S["AuditList"];
export type QuarterlyLedger = S["QuarterlyLedger"];
export type QuarterlyLedgerEntry = S["QuarterlyLedgerEntry"];
// E13 (rozmowa 08): alerty użytkownika (reguły, kanały, ustawienia, skrzynka, wypisanie)
export type AlertRule = S["AlertRule"];
export type AlertRuleList = S["AlertRuleList"];
export type RuleInput = S["RuleInput"];
export type RulePatch = S["RulePatch"];
export type NotificationChannel = S["NotificationChannel"];
export type ChannelKind = S["NotificationChannel"]["kind"];
export type ChannelInput = S["ChannelInput"];
export type TelegramLinkCode = S["TelegramLinkCode"];
export type PushKey = S["PushKey"];
export type AlertSettings = S["AlertSettingsBody"];
export type AlertInbox = S["Inbox"];
export type AlertInboxEntry = S["InboxEntry"];
export type UnsubscribeResult = S["UnsubscribeResult"];
// E18 (rozmowa 11): skaner tokenów Solana
export type OnchainScan = S["OnchainScan"];
export type OnchainHolder = S["OnchainHolder"];
export type OnchainOperator = S["OnchainOperator"];
