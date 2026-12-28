"""Modele odpowiedzi API v1 (źródło specyfikacji OpenAPI w `packages/contracts/openapi`).

`Evidence` odpowiada kontraktowi `packages/contracts/evidence/evidence.v1.schema.json`
(test `test_openapi.py` sprawdza to na przykładach kontraktu).
"""

from datetime import UTC, date, timedelta
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from goatcash.backtest.api import Costs, Exits, Limits, Sizing, StrategyConfig, check_plan

Horizon = Literal["1h", "4h", "1d", "7d"]
# Ścieżka pracy (decyzja D3, 28.11.2026): 1h z `candles_ref`, 4h i 1d z pełnych okresów 1h;
# 1m, 5m i 15m wracają w ścieżce produktu (dane minutowe nie są zbierane).
Timeframe = Literal["1h", "4h", "1d"]
DqStatus = Literal["ok", "degraded", "stale", "down"]
Regime = Literal["trend_up", "trend_down", "range", "high_volatility", "crisis"]
Symbol = Annotated[str, Field(pattern=r"^[A-Z0-9]{2,15}$", examples=["BTC"])]
Decimal = Annotated[
    str,
    Field(pattern=r"^(0|[1-9][0-9]*)(\.[0-9]+)?$", description="liczba dziesiętna jako tekst"),
]
Probability = Annotated[float, Field(ge=0, le=1)]
# Czas zawsze ze strefą (UTC w odpowiedziach); czas bez strefy jest błędem kontraktu.
Timestamp = AwareDatetime


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Problem(Model):
    """Błąd w formacie RFC 9457 (Problem Details)."""

    type: str = Field(description="URI typu błędu", examples=["about:blank"])
    title: str
    status: int = Field(ge=400, le=599)
    detail: str | None = None


class Health(Model):
    status: Literal["ok"]
    version: str


class Asset(Model):
    id: UUID
    symbol: Symbol
    name: str


class Page[T](Model):
    """Paginacja kursorowa: `next_cursor` = null na ostatniej stronie."""

    items: list[T]
    next_cursor: str | None


class Candle(Model):
    ts: Timestamp = Field(description="początek okresu świecy (UTC)")
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal


RiskLevel = Literal["niskie", "podwyższone", "wysokie"]
Method = Literal["fusion", "best_agent"]
Direction = Literal["up", "down", "no_edge"]
DIRECTION_DESCRIPTION = (
    "werdykt kierunku w 24 h: `up`/`down` tylko przy przewadze zmierzonej w walk-forward i "
    "`p_up` ≥ 60% albo ≤ 40% (decyzja S21); `no_edge`: brak przewagi (ocena równa "
    "częstości wzrostów albo szansa poniżej 60% w każdą stronę); null: brak oceny kierunku"
)
Code = Annotated[str, Field(pattern=r"^[a-z][a-z_]{1,40}$")]
AgentName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,40}$")]


class OverviewAssessment(Model):
    """Skrót oceny w przeglądzie rynku (pełna ocena: `/v1/assets/{id}/assessment`)."""

    as_of: Timestamp
    p_up: Probability | None = Field(description="szansa wzrostu w 24 h; null: brak oceny kierunku")
    direction: Direction | None = Field(description=DIRECTION_DESCRIPTION)
    method: Method
    risk_level: RiskLevel
    regime: Regime | None


class OverviewItem(Model):
    """Stan aktywa w przeglądzie rynku (ostatnia świeca 1h ceny referencyjnej)."""

    asset: Asset
    ts: Timestamp = Field(description="początek ostatniej świecy 1h (UTC)")
    close: Decimal
    change_24h: float | None = Field(
        description="zmiana zamknięcia względem świecy sprzed 24 h (ułamek, 0.01 = 1%); "
        "null, gdy tamtej świecy brak"
    )
    volume_24h: Decimal | None = Field(
        description="wolumen 24 ostatnich świec 1h; null, gdy którejś brak"
    )
    dq_status: DqStatus | None = Field(
        description="najgorszy status jakości danych giełd pary; null, gdy brak oceny"
    )
    assessment: OverviewAssessment | None = Field(
        description="ostatnia ocena aktywa (horyzont 24 h, E9); null, gdy jeszcze jej nie ma"
    )


class MarketOverview(Model):
    items: list[OverviewItem]
    disclaimer: str = Field(
        description="informacja o braku porady inwestycyjnej (każda odpowiedź z oceną, F-37)"
    )


class AgentRef(Model):
    name: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
    version: Annotated[str, Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")]


class Quantiles(Model):
    q05: float
    q25: float
    q50: float
    q75: float
    q95: float

    @model_validator(mode="after")
    def non_decreasing(self) -> "Quantiles":
        values = [self.q05, self.q25, self.q50, self.q75, self.q95]
        if values != sorted(values):
            raise ValueError("kwantyle muszą być niemalejące")
        return self


class Evidence(Model):
    """Dowód agenta (kontrakt Evidence v1)."""

    evidence_id: UUID
    schema_version: Literal[1]
    agent: AgentRef
    model_version: str | None
    asset: Symbol
    horizon: Horizon
    as_of: Timestamp
    data_cutoff: Timestamp
    p_up: Probability | None
    quantiles: Quantiles | None
    regime_view: Regime | None
    facts: dict[str, float | str | bool] = Field(min_length=1, max_length=50)
    invalidation: str = Field(min_length=1, max_length=500)
    status: Literal["active", "invalidated", "expired", "settled"]

    @model_validator(mode="after")
    def forecasts_and_point_in_time(self) -> "Evidence":
        if self.p_up is None and self.quantiles is None:
            raise ValueError("dowód musi mieć p_up albo kwantyle")
        if self.data_cutoff > self.as_of:
            raise ValueError("data_cutoff późniejsze niż as_of (zaglądanie w przyszłość)")
        return self


FeatureName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,40}$")]


class ShapContribution(Model):
    """Udział jednej cechy w wyniku modelu (wartość Shapleya, TreeSHAP)."""

    rank: int = Field(ge=1, le=5, description="miejsce według |udziału| (1 = największy)")
    feature: FeatureName = Field(description="nazwa cechy fs-1p")
    description: str = Field(description="wzór cechy z definicji fs-1p")
    contribution: float = Field(description="udział w przestrzeni wyjaśnienia (`space`)")
    value: float | None = Field(description="wartość cechy w chwili `as_of`; null = brak")


class ShapPart(Model):
    """Wyjaśnienie jednego wyniku modelu: base + suma `top` + `rest` = `output`."""

    space: Literal["logit", "log_return"] = Field(
        description="`logit`: logit kierunku przed kalibracją izotoniczną; `log_return`: "
        "mediana zwrotu logarytmicznego 24 h przed korektą przedziałów"
    )
    base: float = Field(description="wartość bazowa (średni wynik modelu na danych uczących)")
    output: float = Field(description="wynik modelu w przestrzeni `space`")
    rest: float = Field(description="suma udziałów cech spoza top 5")
    top: list[ShapContribution] = Field(min_length=1, max_length=5)


class ForecastExplanation(Model):
    """„Dlaczego?”: wyjaśnienie prognozy modelu `ml_forecaster` (SHAP, rozszerzenie E8)."""

    asset: Symbol
    horizon: Horizon
    as_of: Timestamp
    evidence_id: UUID
    model_version: str | None
    p_up: Probability | None = Field(description="szansa wzrostu po kalibracji (z dowodu)")
    direction: ShapPart
    median: ShapPart
    note: str = Field(description="jak czytać wyjaśnienie i jego ograniczenia")
    disclaimer: str = Field(description="informacja o braku porady inwestycyjnej (F-37)")


class Chance(Model):
    """Szansa: liczba albo tylko granica tam, gdzie test nie potwierdził liczby."""

    kind: Literal["value", "below", "above"] = Field(
        description="value: szansa równa p; below: mniejsza niż p; above: większa niż p"
    )
    p: Probability


class PriceRange(Model):
    """Zakres zmiany ceny 24 h jako zwroty logarytmiczne."""

    p_low: Probability = Field(description="dolny percentyl zakresu (0,1)")
    p_high: Probability = Field(description="górny percentyl zakresu (0,9)")
    low: float = Field(description="zwrot logarytmiczny na dolnym percentylu")
    mid: float = Field(description="mediana zwrotu logarytmicznego")
    high: float = Field(description="zwrot logarytmiczny na górnym percentylu")


class VolatilityVsNorm(Model):
    """Prognozowane wahania 24 h agenta Ryzyko na tle zmienności dziennej pary."""

    sigma_24h: float = Field(gt=0, description="prognoza odchylenia zwrotu 24 h (agent Ryzyko)")
    norm: float = Field(gt=0, description="mediana zmienności dziennej w oknach 30 dni")
    ratio: float = Field(gt=0, description="sigma_24h / norm")
    percentile: Probability = Field(description="odsetek okien o mniejszej zmienności")
    window_days: int = Field(ge=2, description="długość okna w dniach")
    days: int = Field(ge=1, description="liczba świec dziennych w porównaniu")
    windows: int = Field(ge=1, description="liczba okien w porównaniu")


class OutlookCheck(Model):
    """Wynik testu panelu na prawdziwych cenach (S27d; `docs/praca/raport-sygnaly-s27d.md`)."""

    period_from: date
    period_to: date
    cases: int = Field(ge=1, description="prognozy w teście (para × godzina decyzji × dzień)")
    days: int = Field(ge=1)
    pairs: int = Field(ge=1)
    range_80_coverage: Probability = Field(description="odsetek przypadków w zakresie 80%")
    range_80_bucket_min: Probability = Field(
        description="najniższe pokrycie w komórce godzina decyzji × koszyk wahań"
    )
    range_80_bucket_max: Probability = Field(
        description="najwyższe pokrycie w komórce godzina decyzji × koszyk wahań"
    )
    chance_max_abs_error: Probability = Field(
        description="największy błąd podanej liczby szansy ruchu (przedziały co 2,5 pkt w każdym "
        "koszyku wahań i każdej grupie 4 godzin, ≥ 100 przypadków)"
    )


class Outlook(Model):
    """„Co może się stać w ciągu 24 h”: zakres ceny, szanse ruchu i wahania (10.12.2026)."""

    asset: Symbol
    horizon: Horizon
    as_of: Timestamp = Field(description="czas oceny łącznej, z której pochodzą kwantyle")
    assessment_id: UUID
    move_threshold: float = Field(gt=0, lt=1, description="próg ruchu ceny (0,05 = 5%)")
    range_80: PriceRange | None = Field(
        description="zakres 80% (null bez świeżej prognozy agenta Ryzyko albo koszyka wahań "
        "i w dni FOMC/CPI)"
    )
    drop: Chance | None = Field(description="szansa spadku ceny o więcej niż próg")
    rise: Chance | None = Field(description="szansa wzrostu ceny o więcej niż próg")
    chances_hidden: Literal["macro", "no_range"] | None = Field(
        default=None,
        description="dlaczego bez szans: macro: w ciągu 24 h publikacja FOMC/CPI (w teście "
        "szanse były wtedy wyraźnie niższe od prognozy, a zakres obejmował ok. 75% przypadków, "
        "więc bez zakresu i szans); no_range: bez zakresu",
    )
    checked: OutlookCheck | None = Field(
        default=None, description="wynik testu na prawdziwych cenach (null bez zakresu)"
    )
    volatility: VolatilityVsNorm | None = Field(
        description="wahania na tle normy (null bez prognozy Ryzyka albo historii)"
    )
    note: str = Field(description="jak powstały liczby i ich ograniczenia")
    disclaimer: str = Field(description="informacja o braku porady inwestycyjnej (F-37)")


class NarrativeDriver(Model):
    text: str
    evidence: list[UUID] = Field(min_length=1, max_length=3, description="dowody agentów")


class NarrativeContent(Model):
    headline: str
    summary: str
    drivers: list[NarrativeDriver] = Field(min_length=1, max_length=4)
    risks: list[str] = Field(max_length=3)
    invalidation: str
    confidence_text: str


class CounterpointContent(Model):
    argument: str
    evidence: list[UUID] = Field(min_length=1, max_length=3, description="dowody agentów")


class TextSource(Model):
    source: Literal["llm", "template"] = Field(
        description="llm: tekst modelu językowego po walidatorze liczb i nazw aktywów; "
        "template: szablon platformy (model wyłączony, niedostępny albo tekst odrzucony)"
    )
    model: str = Field(description="identyfikator modelu albo `szablon`")
    prompt: str = Field(description="rola i wersja promptu, np. narrator/v1")
    generated_at: Timestamp


class NarrativeBlock(TextSource):
    content: NarrativeContent


class CounterpointBlock(TextSource):
    content: CounterpointContent


class AssetNarrative(Model):
    """Narrator i Adwokat diabła do oceny aktywa (rozszerzenie 07.12.2026, ADR-0009 pkt 6)."""

    asset: Symbol
    horizon: Horizon
    assessment_id: UUID
    as_of: Timestamp = Field(description="chwila opisanej oceny")
    narrative: NarrativeBlock
    counterpoint: CounterpointBlock | None
    note: str = Field(description="skąd pochodzi tekst i jak jest sprawdzany")
    disclaimer: str = Field(description="informacja o braku porady inwestycyjnej (F-37)")


class Agent(Model):
    name: str
    version: str
    description: str
    horizons: list[Horizon]
    kind: str = Field(description="rodzaj agenta (metoda), np. trend, risk, baseline_50")
    calibrated: bool = Field(description="agent z parametrami dopasowanymi na historii")
    status: Literal["active", "experimental", "disabled"] = Field(
        description="experimental: ECE > 0,05 w raporcie walk-forward (G7p, G8p); disabled: "
        "brak parametrów kalibracji albo przypiętego artefaktu modelu ML"
    )
    model_version: str | None = Field(
        description="wersja parametrów (skrót sekcji i danych) albo identyfikator artefaktu "
        "modelu ML; null: agent bez kalibracji"
    )


class CalibrationBin(Model):
    bin: int = Field(ge=0, le=9, description="koszyk p: [b/10, (b+1)/10), ostatni domknięty")
    n: int = Field(ge=1)
    mean_p: Probability
    freq_up: Probability


class RegimeMetrics(Model):
    regime: Literal["trend_up", "trend_down", "range", "high_volatility", "crisis", "unknown"]
    n: int = Field(ge=0)
    brier: float | None
    ece: float | None
    coverage_90: float | None


class IndicatorPoint(Model):
    """Wskaźniki jednej świecy; null = brak wartości (rozgrzewka albo świeca po luce)."""

    ts: Timestamp = Field(description="początek okresu świecy (UTC)")
    ema_20: float | None = Field(description="EMA 20 zamknięć (jak w cechach fs-1p)")
    ema_50: float | None = Field(description="EMA 50 zamknięć")
    bb_middle: float | None = Field(description="środek wstęg Bollingera: SMA 20")
    bb_upper: float | None = Field(description="górna wstęga: SMA 20 + 2 odchylenia")
    bb_lower: float | None = Field(description="dolna wstęga: SMA 20 − 2 odchylenia")
    rsi_14: float | None = Field(description="RSI 14 (Wilder), 0..100")


class Indicators(Model):
    """Wskaźniki na wykres ceny, od najnowszej świecy (te same świece co `/candles`)."""

    timeframe: Timeframe
    warmup: int = Field(description="liczba świec przed pierwszą zwróconą, użytych do rozgrzewki")
    items: list[IndicatorPoint]


class BrierPoint(Model):
    """Średni Brier prognoz z jednego dnia UTC (dzień chwili oceny `as_of`)."""

    day: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$", description="dzień UTC (RRRR-MM-DD)")
    n: int = Field(ge=1, description="rozliczone prognozy agenta z p_up z tego dnia")
    brier: float
    brier_baseline_50: float | None = Field(description="baseline_50 na tych samych chwilach")
    brier_baseline_freq: float | None = Field(description="baseline_freq na tych samych chwilach")


class MetricsBlock(Model):
    """Metryki Ledgera dla zbioru rozliczonych prognoz (wzory: `docs/praca/metody.md`)."""

    n: int = Field(ge=0, description="rozliczone prognozy")
    enough: bool = Field(description="n ≥ min_settled: metryki można pokazać")
    brier: float | None
    log_loss: float | None
    ece: float | None
    pinball: float | None
    coverage_90: float | None = Field(description="odsetek wyników w q05–q95 (nominalnie 0,9)")
    coverage_50: float | None = Field(description="odsetek wyników w q25–q75 (nominalnie 0,5)")
    brier_baseline_50: float | None = Field(description="Brier baseline_50 na tych samych chwilach")
    brier_baseline_freq: float | None = Field(
        description="Brier baseline_freq na tych samych chwilach"
    )
    experimental: bool | None = Field(description="ECE > 0,05; null dla agenta bez p_up")
    calibration: list[CalibrationBin]
    by_regime: list[RegimeMetrics]


class AgentMetrics(Model):
    agent: str
    horizon: Horizon
    min_settled: int
    live: MetricsBlock = Field(
        description="Ledger na żywo, prognozy z as_of o 00:00 UTC (bez nakładania okien 24 h)"
    )
    live_all_hours: MetricsBlock = Field(
        description="Ledger na żywo, wszystkie prognozy godzinowe: okna 24 h się nakładają, "
        "efektywna liczba niezależnych prognoz jest ok. 24 razy mniejsza niż n"
    )
    live_unsettleable: int = Field(ge=0, description="prognozy nierozliczalne (brak ceny)")
    walk_forward: MetricsBlock | None = Field(
        description="raport walk-forward z kalibracji na historii; null przed kalibracją"
    )
    walk_forward_period: str | None = Field(description="zakres chwil oceny walk-forward (UTC)")
    brier_by_day: list[BrierPoint] = Field(
        description="Brier w czasie: Ledger na żywo, wszystkie prognozy godzinowe pogrupowane "
        "po dniu UTC chwili oceny, rosnąco; pusta lista dla agenta bez p_up"
    )


class RiskReason(Model):
    code: Code = Field(description="kod reguły z `fusion/config/risk.yaml`")
    severity: Literal["krytyczny", "zwykly"]
    text: str = Field(description="opis powodu z szablonu (komunikat ostrzegawczy)")


class Risk(Model):
    level: RiskLevel = Field(description="poziom ryzyka z reguł E9 (wersja `rules_version`)")
    reasons: list[RiskReason]


class Message(Model):
    """Komunikat ostrzegawczy albo podpowiedź z szablonu (opisowe, bez porady)."""

    id: Code
    kind: Literal["ostrzeżenie", "podpowiedź"]
    text: str


class Disagreement(Model):
    n: int = Field(ge=2, description="liczba agentów z `p_up` (bez punktów odniesienia)")
    spread: float = Field(ge=0, le=0.5, description="odchylenie standardowe `p_up` agentów")
    js: float = Field(ge=0, le=1, description="dywergencja Jensena-Shannona (bity)")


class Assessment(Model):
    """Ocena aktywa po fuzji dowodów agentów (E9): kierunek, scenariusze, ryzyko, komunikaty."""

    assessment_id: UUID
    asset: Symbol
    quote: Symbol
    horizon: Horizon
    as_of: Timestamp
    p_up: Probability | None = Field(
        description="szansa wzrostu w horyzoncie; null, gdy agent potrzebny do oceny łącznej "
        "nie ma aktualnego dowodu"
    )
    direction: Direction | None = Field(description=DIRECTION_DESCRIPTION)
    method: Method = Field(
        description="`fusion`: łączenie agentów; `best_agent`: reguła awaryjna (w teście na "
        "historii fuzja miała gorszy Brier niż najlepszy agent)"
    )
    source_agent: AgentName | None = Field(description="agent reguły awaryjnej")
    quantiles: Quantiles | None = Field(description="kwantyle zwrotu logarytmicznego w horyzoncie")
    regime: Regime | None
    risk: Risk
    messages: list[Message] = Field(min_length=1)
    disagreement: Disagreement | None = Field(description="null przy mniej niż 2 agentach")
    missing_agents: list[AgentName] = Field(description="agenci bez aktualnego dowodu")
    evidence_ids: list[UUID] = Field(min_length=1)
    fusion_version: Annotated[str, Field(pattern=r"^f-[0-9a-f]{16}$")]
    rules_version: int = Field(ge=1)
    templates_version: int = Field(ge=1)
    disclaimer: str = Field(description="informacja o braku porady inwestycyjnej (F-37)")


# --- Backtest (E11, ścieżka pracy; karta E11, decyzje D3 i D10) ---------------------------

BACKTEST_MAX_DAYS = 1096  # 3 lata z dniem przestępnym
HOURLY_CURVE_MAX_DAYS = 90  # krzywa kapitału co godzinę do 90 dni, dłużej dziennie
MAX_TRADES_LISTED = 2000  # lista transakcji w odpowiedzi (audyt E11, P8; ok. 0,75 MB)
ExitReason = Literal[
    "signal",
    "stop_loss",
    "take_profit",
    "trailing_stop",
    "time_limit",
    "drawdown_stop",
    "liquidation",
    "end_of_test",
]


class BacktestRequest(Model):
    """Backtest jednej strategii na świecach 1 h aktywa w zakresie [start, end)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    asset_id: UUID = Field(description="publiczny identyfikator aktywa (`/v1/assets`)")
    start: Timestamp = Field(
        description="początek testu: pełna godzina", examples=["2025-01-01T00:00:00Z"]
    )
    end: Timestamp = Field(
        description=(
            "koniec testu (wyłącznie): pełna godzina, nie później niż ostatnia pełna godzina; "
            f"zakres od 1 h do {BACKTEST_MAX_DAYS} dni"
        ),
        examples=["2025-07-01T00:00:00Z"],
    )
    strategy: StrategyConfig
    costs: Costs = Field(default_factory=Costs)
    initial_capital: float = Field(
        default=10_000.0,
        gt=0,
        le=1e9,
        strict=True,
        description="kapitał początkowy (w walucie kwotowania)",
    )
    exits: Exits | None = Field(
        default=None, description="wyjścia: SL, TP, trailing stop, limit czasu (E11, pełny DSL)"
    )
    sizing: Sizing | None = Field(
        default=None, description="wielkość pozycji (domyślnie cały kapitał)"
    )
    limits: Limits | None = Field(
        default=None, description="limity: maks. ekspozycja, wyłącznik obsunięcia"
    )

    @model_validator(mode="after")
    def _plan(self) -> Self:
        check_plan(self.strategy, self.exits, self.sizing, self.limits)
        return self

    @model_validator(mode="after")
    def _range(self) -> Self:
        for name, value in (("start", self.start), ("end", self.end)):
            utc = value.astimezone(UTC)  # strefa zapisu dowolna (np. +05:30), godzina w UTC
            if (utc.minute, utc.second, utc.microsecond) != (0, 0, 0):
                raise ValueError(f"{name} musi być pełną godziną UTC")
        if self.end <= self.start:
            raise ValueError("end musi być po start")
        if self.end - self.start > timedelta(days=BACKTEST_MAX_DAYS):
            raise ValueError(f"zakres testu najwyżej {BACKTEST_MAX_DAYS} dni")
        return self


class BacktestTrade(Model):
    entry_ts: Timestamp = Field(description="początek świecy wejścia (wykonanie na jej otwarciu)")
    entry_price: float = Field(description="cena rynkowa wejścia (otwarcie świecy)")
    entry_fill: float = Field(description="cena wejścia z poślizgiem")
    exit_ts: Timestamp = Field(description="początek świecy wyjścia")
    exit_price: float = Field(
        description="cena rynkowa wyjścia (otwarcie, SL, TP albo ostatnie zamknięcie)"
    )
    exit_fill: float = Field(description="cena wyjścia z poślizgiem")
    exit_reason: ExitReason
    quantity: float = Field(description="ilość przy otwarciu (dodatnia także dla krótkiej)")
    side: Literal["long", "short"] = Field(description="pozycja długa albo krótka")
    pnl: float = Field(description="zysk netto transakcji po kosztach")
    trade_return: float = Field(
        description="zwrot netto transakcji (ułamek): zysk / gotówka zaangażowana (suma kupn "
        "pozycji długiej, suma sprzedaży krótkiej; bez rebalansu = wartość otwarcia)"
    )


class EquityPoint(Model):
    ts: Timestamp = Field(description="chwila wyceny (początek testu albo zamknięcie świecy)")
    equity: float
    drawdown: float = Field(le=0, description="obsunięcie od najwyższego kapitału (ułamek, ≤ 0)")


class BacktestMetrics(Model):
    """Metryki z krzywej kapitału co godzinę (annualizacja 365 × 24, stopa wolna 0)."""

    total_return: float
    cagr: float | None = Field(description="null dla testu krótszego niż 30 dni")
    volatility: float | None
    sharpe: float | None
    sortino: float | None
    max_drawdown: float = Field(le=0)
    max_drawdown_duration_hours: int = Field(ge=0)
    win_rate: float | None = Field(
        description="udział transakcji z zyskiem netto; null bez transakcji"
    )
    profit_factor: float | None = Field(description="null bez transakcji ze stratą")
    exposure: float = Field(ge=0, le=1)
    trades: int = Field(ge=0)


class BacktestRun(Model):
    final_capital: float
    metrics: BacktestMetrics
    equity: list[EquityPoint]
    trades: list[BacktestTrade] = Field(
        description=f"transakcje w kolejności czasu, najwyżej {MAX_TRADES_LISTED} pierwszych "
        "(liczba wszystkich: `metrics.trades`; metryki ze wszystkich)"
    )


class BacktestCoverage(Model):
    bars: int = Field(ge=0, description="świece 1 h w zakresie testu")
    missing_bars: int = Field(
        ge=0,
        description=(
            "godziny zakresu bez świecy: przed pierwszą świecą w bazie, w lukach w okresie "
            "z danymi i po ostatniej świecy (podział w uwadze)"
        ),
    )
    history_bars: int = Field(ge=0, description="świece przed startem (rozgrzewka wskaźników)")
    history_bars_needed: int = Field(
        ge=0, description="świece historii potrzebne strategii (rozgrzewka wskaźników)"
    )
    data_start: Timestamp = Field(
        description="otwarcie pierwszej świecy w zakresie: początek krzywej kapitału i metryk"
    )
    data_end: Timestamp = Field(
        description="zamknięcie ostatniej świecy w zakresie: koniec krzywej kapitału i metryk"
    )
    decisions: int = Field(ge=0)
    decisions_without_assessment: int | None = Field(
        description="decyzje bez aktualnej oceny łącznej z kierunkiem: bez oceny albo z oceną "
        "bez `p_up` (tylko strategia oceny E9)"
    )
    entries_without_size: int = Field(
        ge=0, description="sygnały wejścia pominięte: za krótka historia zmienności (sizing)"
    )
    halted_at: Timestamp | None = Field(
        description="chwila wyłącznika obsunięcia albo likwidacji (potem bez transakcji)"
    )


class BacktestRegime(Model):
    """Wynik w reżimie rynku (reguła: średnia 200 h i jej zmiana w 24 h, z danych sprzed
    decyzji; opis w dokumentacji API)."""

    regime: Literal["wzrostowy", "spadkowy", "boczny", "brak_historii"]
    hours: int = Field(ge=0, description="godziny testu w tym reżimie")
    strategy_return: float = Field(description="zwrot złożony strategii w tych godzinach")
    benchmark_return: float = Field(description="zwrot złożony kup-i-trzymaj w tych godzinach")
    trades: int = Field(ge=0, description="transakcje otwarte w tym reżimie")
    win_rate: float | None = Field(description="trafność tych transakcji; null bez transakcji")


class Backtest(Model):
    """Wynik backtestu: przebieg strategii i kup-i-trzymaj z tymi samymi kosztami."""

    asset: Asset
    quote: Symbol
    start: Timestamp
    end: Timestamp
    strategy: StrategyConfig
    costs: Costs
    initial_capital: float
    exits: Exits
    sizing: Sizing | None
    limits: Limits
    equity_resolution: Literal["1h", "1d"] = Field(
        description=f"krok krzywej kapitału: 1h do {HOURLY_CURVE_MAX_DAYS} dni, dłużej 1d"
    )
    coverage: BacktestCoverage
    result: BacktestRun
    benchmark: BacktestRun = Field(
        description="wynik odniesienia: cały kapitał w aktywie przez cały okres z danymi, "
        "te same koszty"
    )
    regimes: list[BacktestRegime] = Field(description="wyniki per reżim rynku (E11-8)")
    notes: list[str] = Field(description="uwagi do wyniku (język opisowy)")
    disclaimer: str = Field(description="informacja o braku porady inwestycyjnej (F-37)")


class StrategyTemplate(Model):
    """Szablon strategii DSL do `POST /v1/backtests` (E11-9)."""

    id: str = Field(description="stały identyfikator szablonu")
    name: str
    description: str = Field(description="opis zasad strategii (język opisowy)")
    strategy: StrategyConfig
    exits: Exits | None
    sizing: Sizing | None
    limits: Limits | None
    reference: bool = Field(description="jedna z 5 strategii referencyjnych bramki G11")


class StrategyTemplates(Model):
    templates: list[StrategyTemplate]
    disclaimer: str


# --- Konto (rozszerzenie 07.12.2026, G6p2: logowanie Google, dane konta) -------------------

StrategyName = Annotated[
    str,
    Field(
        min_length=1,
        max_length=80,
        pattern=r"^[^\x00-\x1f\x7f]+$",
        description="nazwa strategii (bez znaków sterujących)",
        examples=["Przecięcie EMA 20/50"],
    ),
]


class Me(Model):
    """Konto zalogowanego użytkownika (rola z bazy, nie z tokena; ADR-0004 pkt 3)."""

    id: UUID | None = Field(
        default=None,
        description="publiczny identyfikator konta (jak `actor` i `target` w dzienniku audytu "
        "i `id` na liście kont administratora)",
    )
    role: Literal["user", "pro_tester", "admin"]
    created_at: Timestamp
    # profil (pełny E6, rozmowa 02; edycja: `PATCH /v1/me`)
    display_name: str | None = Field(default=None, description="nazwa wyświetlana (opcjonalna)")
    language: Literal["pl", "en"] = "pl"
    timezone: str = Field(default="Europe/Warsaw", description="strefa czasowa IANA")
    risk_profile: Literal["ostrozny", "zrownowazony", "dynamiczny"] | None = None
    blocked: bool = Field(
        default=False,
        description="konto zablokowane przez administratora (dostęp tylko do "
        "podglądu konta, wycofania zgód i usunięcia konta)",
    )


class Watchlist(Model):
    """Obserwowane aktywa w kolejności użytkownika (bez powtórzeń)."""

    assets: list[UUID] = Field(
        max_length=20, description="publiczne identyfikatory aktywów (`/v1/assets`)"
    )


class SavedStrategyInput(Model):
    """Strategia do zapisania na koncie: konfiguracja i koszty jak w `POST /v1/backtests`."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    name: StrategyName
    strategy: StrategyConfig
    costs: Costs = Field(default_factory=Costs)


class PaperBacktest(Model):
    """Backtest, po którym strategia weszła na konto."""

    start: Timestamp
    end: Timestamp
    trades: int
    final_capital: float
    final_capital_double_costs: float = Field(
        description="ten sam test z podwojoną prowizją i poślizgiem, co najmniej od domyślnych"
    )


class PaperDefinition(Model):
    """Konto papierowe strategii: co i od kiedy prowadzi (`GET /v1/me/strategies/{id}/paper`)."""

    asset_id: UUID
    started_at: Timestamp
    initial_capital: float
    exits: Exits | None = None
    sizing: Sizing | None = None
    limits: Limits | None = None
    engine: str = Field(description="wersja silnika testów z chwili włączenia")
    backtest: PaperBacktest


class SavedStrategy(Model):
    id: UUID
    name: StrategyName
    strategy: StrategyConfig
    costs: Costs
    created_at: Timestamp
    paper: PaperDefinition | None = Field(
        default=None, description="konto papierowe strategii; null: nie działa na nim"
    )


class SavedStrategyList(Model):
    items: list[SavedStrategy] = Field(max_length=50)


class ChatQuestion(Model):
    """Pytanie do czatu „Zapytaj rynek” (bez danych osobowych; pytanie nie jest zapisywane,
    poprzednie tury wraca klient w podpisanym tokenie `context`)."""

    question: str = Field(
        min_length=1, max_length=500, pattern=r"\S", description="pytanie po polsku"
    )
    context: str | None = Field(
        default=None,
        max_length=1900,
        pattern=r"^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{43}$",
        description="token pamięci rozmowy z pola `context` poprzedniej odpowiedzi (pytania "
        "uzupełniające, np. „a Ethereum?”); bez niego pytanie jest pierwszym w rozmowie. "
        "Podpisany przez serwer, ważny 30 min, tylko dla tego konta; serwer go nie zapisuje",
    )


class ChatStep(Model):
    """Krok agenta czatu: wywołane narzędzie tylko do odczytu i jego argumenty."""

    tool: str = Field(description="nazwa narzędzia, np. ocena_aktywa")
    label: str = Field(description="nazwa narzędzia do pokazania")
    args: dict[str, str] = Field(description="argumenty wywołania (np. symbol aktywa)")
    ok: bool = Field(description="false: narzędzie nie zwróciło danych")


class ChatEvidence(Model):
    """Dowód agenta, na którym opiera się odpowiedź (łącze do dowodów aktywa)."""

    evidence_id: UUID
    agent: str = Field(description="agent (nazwa do pokazania)")
    asset: Symbol


class ChatAnswer(Model):
    """Odpowiedź czatu „Zapytaj rynek” (rozszerzenie 07.12.2026, ADR-0009 pkt 7)."""

    status: Literal["answered", "declined", "unavailable"] = Field(
        description="answered: odpowiedź z danych platformy albo z wiedzy ogólnej; declined: "
        "pytanie poza zakresem (temat niezwiązany, dane osobowe, prośba o rekomendację, aktywo "
        "spoza listy); unavailable: funkcja AI niedostępna albo odpowiedź nie przeszła kontroli"
    )
    source: Literal["data", "general"] | None = Field(
        description="źródło odpowiedzi (tylko przy answered): data: wyniki narzędzi platformy "
        "(każda liczba sprawdzona); general: wiedza ogólna o kryptowalutach i inwestowaniu, "
        "bez liczb i bez dowodów (w interfejsie etykieta „Wiedza ogólna”)"
    )
    answer: str = Field(description="tekst odpowiedzi, odmowy albo komunikatu")
    evidence: list[ChatEvidence]
    steps: list[ChatStep] = Field(description="wywołane narzędzia, w kolejności")
    note: str = Field(description="skąd pochodzi tekst i jak jest sprawdzany")
    disclaimer: str = Field(description="informacja o braku porady inwestycyjnej (F-37)")
    context: str | None = Field(
        default=None,
        description="token pamięci rozmowy do odesłania z następnym pytaniem (ostatnie 3 tury, "
        "ważny 30 min); null: pamięć rozmów wyłączona",
    )


class StrategySentence(Model):
    """Opis strategii po polsku dla generatora (bez danych osobowych; zdanie nie jest
    zapisywane)."""

    sentence: str = Field(
        min_length=1,
        max_length=400,
        pattern=r"\S",
        description="opis strategii, np. „przecięcie EMA 9/21 na ETH ze stop lossem 4%”",
    )


class StrategyDraftAnswer(Model):
    """Podgląd konfiguracji backtestu z generatora strategii (ADR-0009 pkt 8). Backtest
    uruchamia dopiero użytkownik: `POST /v1/backtests` z polem `request`."""

    status: Literal["ready", "declined", "invalid", "unavailable"] = Field(
        description="ready: konfiguracja E11 do podglądu; declined: zdanie poza zakresem "
        "generatora (porada, inna strategia, aktywo spoza listy); invalid: parametry ze zdania "
        "poza zakresami E11; unavailable: funkcja AI niedostępna albo szkic nie przeszedł kontroli"
    )
    message: str | None = Field(description="stały tekst odmowy albo komunikatu (bez podglądu)")
    request: BacktestRequest | None = Field(
        description="konfiguracja backtestu E11 (ciało `POST /v1/backtests`), gdy status ready"
    )
    defaults: list[str] = Field(
        description="pola z wartością domyślną (zdanie ich nie podaje), np. costs.taker_fee"
    )
    invalid_fields: list[str] = Field(description="pola poza zakresem (status invalid)")
    period_skipped: str | None = Field(
        default=None,
        description="okres ze zdania spoza listy obsługiwanych okresów testu, np. „50 dni”, "
        "gdy podgląd liczy okres domyślny (tylko przy status ready). Obsługiwane okresy: 1, 3 "
        "i 6 miesięcy oraz 1, 2 i 3 lata (kody generatora: 1m, 3m, 6m, 1y, 2y, 3y); null: zdanie "
        "nie podaje okresu spoza listy",
    )
    note: str = Field(description="skąd pochodzi konfiguracja i jak jest sprawdzana")
    disclaimer: str = Field(description="informacja o braku porady inwestycyjnej (F-37)")


# Sygnały transakcyjne (E19a, ADR-0011): plan transakcji z pewnością ≥ 0,60 albo brak sygnału.
SignalSide = Literal["long", "short"]
SignalState = Literal["active", "open", "closed_tp", "closed_sl", "closed_time", "invalidated"]
SignalTypeStatus = Literal["testowy", "potwierdzony", "wyłączony"]
SignalTypeKey = Annotated[str, Field(pattern=r"^H[0-9]+_k[0-9.]+$", examples=["H24_k1"])]
DisabledReason = Literal[
    "za_malo_sygnalow",
    "za_malo_miesiecy",
    "za_malo_miesiecy_z_zyskiem",
    "trafnosc_ponizej_progu",
    "pewnosc_zawyzona",
    "wynik_niedodatni",
    "brak_przewagi_w_ostatnim_roku",
    "brak_przewagi_przy_wejsciu_po_1h",
    "model_nieaktualny",
]
Price = Annotated[float, Field(gt=0)]


class TradeSignal(Model):
    """Plan transakcji zapisany przed faktem i jego rozliczenie (Ledger sygnałów)."""

    signal_id: UUID
    asset: Symbol
    quote: Symbol
    side: SignalSide = Field(description="long: kup; short: sprzedaj")
    signal_type: SignalTypeKey
    horizon_hours: int = Field(ge=1)
    type_status: Literal["testowy", "potwierdzony"]
    as_of: Timestamp = Field(description="chwila decyzji (zamknięcie świecy 1 h)")
    price: Price = Field(description="cena w chwili decyzji")
    entry_low: Price
    entry_high: Price
    stop: Price
    target1: Price
    target2: Price
    entry_valid_until: Timestamp = Field(description="bez wejścia do tej chwili: unieważniony")
    close_by: Timestamp = Field(description="zamknij najpóźniej")
    confidence: float = Field(ge=0.6, le=1, description="skalibrowana szansa celu przed stopem")
    expected_net: float = Field(gt=0, description="oczekiwany wynik po kosztach (zwrot log)")
    status: SignalState
    entry_at: Timestamp | None
    entry_price: Price | None
    exit_at: Timestamp | None
    exit_price: Price | None
    net: float | None = Field(description="wynik po kosztach (zwrot log), po zamknięciu")
    recorded_at: Timestamp | None = Field(
        description="chwila zapisu w dzienniku (najpóźniej godzinę po decyzji, przed wynikiem)"
    )


class SignalTypeInfo(Model):
    """Typ sygnału i status strażnika przewagi (walk-forward i rozliczenia na żywo)."""

    signal_type: SignalTypeKey
    side: SignalSide
    horizon_hours: int = Field(ge=1)
    k: float = Field(gt=0)
    status: SignalTypeStatus
    walk_forward_n: int = Field(ge=0)
    walk_forward_hit_rate: float = Field(ge=0, le=1)
    walk_forward_mean_net: float
    walk_forward_months: int = Field(ge=0)
    walk_forward_months_positive: int = Field(ge=0)
    walk_forward_mean_p: float = Field(
        ge=0,
        le=1,
        description="średnia skalibrowana pewność wybranych sygnałów (co obiecywał model)",
    )
    disabled_reasons: list[DisabledReason] = Field(
        description="warunki strażnika (walk-forward), których typ nie spełnia; pusta = spełnia"
    )
    live_settled: int = Field(ge=0)
    live_hit_rate: float | None = Field(ge=0, le=1)
    live_mean_net: float | None


class CarrySignal(Model):
    """Sygnał carry (S9, decyzja S25): kup spot i sprzedaj kontrakt wieczysty na tę samą
    ilość, zleceniami z limitem, do `enter_until`; zamknij obie nogi po `close_by`."""

    signal_id: UUID
    asset: Symbol
    quote: Symbol
    exchange: Literal["bybit", "okx"]
    type_status: Literal["testowy", "potwierdzony"]
    as_of: Timestamp = Field(description="chwila decyzji")
    hours: int = Field(ge=8, description="horyzont trzymania")
    enter_until: Timestamp = Field(
        description="otwarcie tylko do tej chwili (pewność dotyczy wejścia przy decyzji)"
    )
    close_by: Timestamp = Field(description="zamknięcie obu nóg po tej chwili (po rozliczeniu)")
    confidence: float = Field(ge=0.6, le=1, description="szansa wyniku po kosztach > 0")
    expected_net: float = Field(
        gt=0, description="średni wynik po kosztach sygnałów w teście (nominał jednej nogi)"
    )
    price: Price = Field(description="cena spot przy decyzji")
    premium_entry: float = Field(description="premia kontraktu przy wejściu")
    status: Literal["open", "closed", "invalidated"]
    funding_sum: float | None
    premium_exit: float | None
    net: float | None = Field(
        description="wynik po kosztach: funding + spadek premii − koszty (nominał jednej nogi)"
    )
    closed_at: Timestamp | None
    recorded_at: Timestamp | None = Field(
        description="chwila zapisu (najpóźniej godzinę po decyzji)"
    )


class CarryYear(Model):
    year: int = Field(ge=2000)
    n: int = Field(ge=0)
    hit_rate: float = Field(ge=0, le=1)
    mean_net: float


class CarryTypeInfo(Model):
    """Typ carry: wynik walk-forward (polityka jak na żywo) i rozliczenia na żywo."""

    exchange: Literal["bybit", "okx"]
    hours: int = Field(ge=8)
    cost: float = Field(gt=0, description="koszt czterech stron zleceniami z limitem")
    status: SignalTypeStatus
    walk_forward_n: int = Field(ge=0)
    walk_forward_hit_rate: float = Field(ge=0, le=1)
    walk_forward_mean_net: float
    walk_forward_months: int = Field(ge=0)
    walk_forward_months_positive: int = Field(ge=0)
    walk_forward_mean_p: float = Field(ge=0, le=1)
    disabled_reasons: list[DisabledReason]
    walk_forward_from: date
    walk_forward_to: date
    recent_n: int = Field(ge=0, description="sygnały w ostatnich 365 dniach testu")
    recent_hit_rate: float = Field(ge=0, le=1)
    recent_mean_net: float
    entry_1h_recent_n: int = Field(
        ge=0, description="sygnały w ostatnich 365 dniach testu przy wejściu godzinę po decyzji"
    )
    entry_1h_recent_hit_rate: float = Field(ge=0, le=1)
    entry_1h_recent_mean_net: float
    trained_at: Timestamp = Field(description="ostatni trening modelu (worker, raz w tygodniu)")
    retrain_days: int = Field(ge=1, description="co ile dni model trenuje się od nowa")
    max_model_age_days: int = Field(
        ge=1, description="po tylu dniach od ostatniego udanego treningu typ się wyłącza"
    )
    recent_min_n: int = Field(
        ge=1, description="najmniej sygnałów w ostatnich 365 dniach testu, żeby typ działał"
    )
    by_year: list[CarryYear] = Field(description="wynik testu w kolejnych latach")
    live_settled: int = Field(ge=0)
    live_hit_rate: float | None = Field(ge=0, le=1)
    live_mean_net: float | None


class QuarterlyPlan(Model):
    """Kup spot, sprzedaj kontrakt kwartalny, trzymaj do wygaśnięcia (S12a, decyzja S28): zysk
    znany przy wejściu; sygnał tylko przy premii po kosztach ≥ progu w skali roku i 14–120 dniach
    do wygaśnięcia (w teście zysk w 100% takich wejść). Od S25 także Deribit (kontrakty
    miesięczne i kwartalne rozliczane w BTC/ETH, test S24)."""

    asset: Symbol
    exchange: Literal["binance", "deribit"]
    contract_type: Literal["linear", "inverse"] = Field(
        description="linear: USDT-M (Binance); inverse: wartość w USD, rozliczenie w BTC/ETH "
        "(Deribit; depozyt w BTC/ETH na Deribit zabezpiecza kontrakt bez dopłat)"
    )
    contract: str = Field(
        description="kontrakt z datą wygaśnięcia, np. BTCUSDT_270326, BTC-26MAR27"
    )
    expiry: Timestamp = Field(
        description="wygaśnięcie 08:00 UTC (rozliczenie: średnia indeksu z 07:30–08:00)"
    )
    as_of: Timestamp = Field(description="zamknięcie świecy 1 h, z której są ceny")
    spot: Price
    future: Price
    days: float = Field(gt=0, description="dni do wygaśnięcia")
    premium: float = Field(description="cena kontraktu / spot − 1")
    locked: float = Field(description="zysk do wygaśnięcia po kosztach (nominał jednej nogi)")
    annual: float = Field(description="`locked` w skali roku")
    signal: bool
    no_signal: Literal["ponizej_progu", "za_krotko", "za_dlugo"] | None
    threshold_annual: float = Field(gt=0, description="próg sygnału w skali roku")
    min_days: int = Field(ge=1, description="najmniej dni do wygaśnięcia przy sygnale")
    max_days: int = Field(ge=1, description="najwięcej dni do wygaśnięcia przy sygnale")
    cost: float = Field(ge=0, description="koszty obu nóg i opłata za rozliczenie")
    test_entries: int = Field(ge=1, description="wejścia z premią ≥ progu w teście")
    test_contracts: int = Field(ge=1)
    test_positive: float = Field(ge=0, le=1, description="odsetek wejść z zyskiem w teście")
    test_mean: float
    test_min: float = Field(description="najgorszy wynik w teście")
    test_worst_short: float = Field(
        ge=0,
        description="najgorszy ruch przeciw krótkiej nodze w teście w USD (zamknięcia "
        "godzinowe, dolne oszacowanie); na Binance tyle depozytu w USDT potrzeba bez "
        "zabezpieczenia spotem, na Deribit przy depozycie w walucie kontraktu nie dotyczy",
    )
    test_exit_gap: float = Field(
        ge=0, description="najwięcej: sprzedaż spotu przy wyjściu z planu vs cena rozliczenia"
    )
    test_from: date
    test_to: date
    exit_in_window: float | None = Field(
        default=None,
        gt=0,
        le=1,
        description="Deribit: część wartości kontraktu sprzedawana w oknie rozliczenia, reszta "
        "po rozliczeniu (zostaje jako depozyt); Binance: brak (całość w oknie)",
    )


class SignalsNow(Model):
    """Sygnały aktywne (czekają na wejście) i otwarte, typy sygnałów i ich status."""

    as_of: Timestamp
    signals: list[TradeSignal]
    carry: list[CarrySignal] = Field(description="otwarte sygnały carry")
    carry_type: CarryTypeInfo | None = Field(description="typ carry (null: niedostępny)")
    quarterly: list[QuarterlyPlan] = Field(
        description="kontrakty kwartalne (S12a): plan albo brak sygnału z powodem; pusto bez "
        "świeżych cen"
    )
    types: list[SignalTypeInfo]
    enabled_types: int = Field(ge=0)
    walk_forward_from: date = Field(description="pierwszy dzień wyniku walk-forward poza próbą")
    walk_forward_to: date = Field(description="ostatni dzień danych walk-forward")
    min_signals: int = Field(
        ge=1, description="najmniejsza liczba sygnałów, od której strażnik ocenia wynik (S8)"
    )
    next_check: Timestamp
    note: str
    disclaimer: str = Field(description="informacja o braku porady inwestycyjnej (F-37)")


class SignalHistory(Model):
    """Dziennik sygnałów (najnowsze pierwsze) z wynikiem łącznym rozliczonych."""

    signals: list[TradeSignal]
    settled: int = Field(ge=0)
    hits: int = Field(ge=0)
    hit_rate: float | None = Field(ge=0, le=1)
    total_net: float = Field(description="suma wyników po kosztach (zwrot log)")
    mean_net: float | None = Field(description="średni wynik na transakcję (zwrot log)")
    first_settled_at: Timestamp | None = Field(
        description="chwila decyzji pierwszego rozliczonego sygnału (początek porównań)"
    )
    carry: list[CarrySignal] = Field(description="dziennik carry od najnowszego")
    types: list[SignalTypeInfo]
    walk_forward_from: date = Field(description="pierwszy dzień wyniku walk-forward poza próbą")
    walk_forward_to: date = Field(description="ostatni dzień danych walk-forward")
    min_signals: int = Field(
        ge=1, description="najmniejsza liczba sygnałów, od której strażnik ocenia wynik (S8)"
    )
    disclaimer: str = Field(description="informacja o braku porady inwestycyjnej (F-37)")


class AssetSignal(Model):
    """Bieżący sygnał waluty albo „Brak sygnału” z powodem."""

    asset: Symbol
    signal: TradeSignal | None = Field(description="aktywny albo otwarty sygnał; null: brak")
    signal_type_info: SignalTypeInfo | None = Field(
        description="typ sygnału z trafnością w teście i na żywo (null bez sygnału)"
    )
    reason: str | None = Field(description="dlaczego brak sygnału (null, gdy sygnał jest)")
    last_closed: TradeSignal | None = Field(description="ostatni zamknięty sygnał waluty")
    carry: CarrySignal | None = Field(description="otwarty sygnał carry tej waluty")
    quarterly: list[QuarterlyPlan] = Field(description="kontrakty kwartalne tej waluty (S12a)")
    enabled_types: int = Field(ge=0)
    min_signals: int = Field(
        ge=1, description="najmniejsza liczba sygnałów, od której strażnik ocenia wynik (S8)"
    )
    next_check: Timestamp
    disclaimer: str = Field(description="informacja o braku porady inwestycyjnej (F-37)")


class FutureLevel(Model):
    p: float = Field(gt=0, lt=1, description="poziom kwantyla")
    prices: list[Price] = Field(description="cena kwantyla w każdym kroku")


class TouchChance(Model):
    move: float = Field(gt=0, lt=1, description="odległość od ceny (0,05 = 5%)")
    down: float = Field(ge=0, le=1, description="szansa, że cena spadnie choć raz o tyle")
    up: float = Field(ge=0, le=1, description="szansa, że cena wzrośnie choć raz o tyle")


class FutureCheck(Model):
    """Sprawdzenie symulacji na prawdziwych świecach (poza próbą): jak często cena po
    horyzoncie była w pasmach, o ile szanse dotknięcia poziomów do 5% różniły się od
    rzeczywistych, największe ich zaniżenie w dół i w górę oraz rzadkie ruchy (< 10%)."""

    period_from: date
    period_to: date
    cases: int = Field(ge=1)
    pairs: int = Field(ge=1)
    coverage_90: float = Field(ge=0, le=1, description="cena po H między kwantylami 5 i 95%")
    coverage_50: float = Field(ge=0, le=1, description="cena po H między kwantylami 25 i 75%")
    touch_mean_abs_error: float = Field(ge=0, le=1, description="poziomy do 5%")
    down_underestimate_max: float = Field(ge=0, le=1, description="zrealizowana − przewidziana")
    up_underestimate_max: float = Field(ge=0, le=1)
    rare_predicted: float = Field(ge=0, le=1, description="przewidziana szansa < 10%: średnia")
    rare_realized: float = Field(ge=0, le=1, description="… i odsetek dotknięć w rzeczywistości")


class ConfidenceBand(Model):
    """Prognoza z pewnością sprawdzoną poza próbą: cena między `low` i `high` (null: bez tej
    granicy, prognoza jednostronna) z obiecaną pewnością `level` i zmierzonym pokryciem."""

    level: float = Field(gt=0, lt=1, description="obiecana pewność (0,9 = 90%)")
    low: Price | None
    high: Price | None
    measured: float = Field(
        ge=0, le=1, description="pokrycie w sprawdzeniu walk-forward (przy wahaniach jak teraz)"
    )
    cases: int = Field(ge=1)
    worst_year: float = Field(ge=0, le=1, description="najniższe pokrycie w jednym roku testu")
    months: int = Field(ge=1, description="miesiące testu (przypadki w miesiącu są zależne)")
    live_cases: int | None = Field(
        default=None,
        ge=0,
        description="na żywo (krok S14): rozliczone zapisy tej prognozy z ostatnich 90 dni, "
        "wszystkie pary; null: bez dziennika",
    )
    live_hits: int | None = Field(default=None, ge=0, description="… z nich trafione")
    live_days: int | None = Field(
        default=None, ge=0, description="… z tylu różnych dni decyzji (przypadki z dnia są zależne)"
    )


class ConfidentMonth(Model):
    """Prognozy conformal na 30 dni (S10, decyzja S27); tylko te, które trzymały pewność."""

    horizon_hours: Literal[720]
    bands: list[ConfidenceBand] = Field(description="dwustronne (tylko sprawdzone)")
    floors: list[ConfidenceBand] = Field(description="„za 30 dni nie niżej niż” (sprawdzone)")
    ceilings: list[ConfidenceBand] = Field(description="„za 30 dni nie wyżej niż” (sprawdzone)")
    touch_floors: list[ConfidenceBand] = Field(description="„ani razu nie spadnie poniżej”")
    touch_ceilings: list[ConfidenceBand] = Field(description="„ani razu nie wzrośnie powyżej”")
    omitted: int = Field(
        ge=0, description="prognozy pominięte: w teście nie trzymały pewności albo na żywo (S14)"
    )
    live_omitted: int = Field(
        default=0, ge=0, description="część `omitted`: na żywo trafiały za rzadko (krok S14)"
    )
    months: int = Field(ge=1, description="miesiące testu w bieżącym koszyku wahań")


class MacroEventOut(Model):
    """Publikacja makro w horyzoncie prognozy (krok S13, decyzja S31): decyzja Fed (FOMC,
    komunikat 14:00 czasu Nowego Jorku) albo dane o inflacji w USA (CPI, 8:30)."""

    kind: Literal["FOMC", "CPI"]
    at: Timestamp


class ConfidentForecast(Model):
    """Pasma conformal (wysoka i prawdziwa pewność) i prognoza wahań na dobę (S8, S25), granice
    dotknięcia i 30 dni (S10, S27). Kalibracja i pokrycie w koszyku wahań takim jak teraz. Tylko
    prognozy, które w teście poza próbą trafiały najwyżej 1 pkt proc. rzadziej, niż obiecują,
    w każdym roku najwyżej 5 pkt proc., z dolną granicą przedziału najwyżej 2 pkt proc. niżej."""

    bands: list[ConfidenceBand] = Field(description="dwustronne 80, 90 i 95%")
    floors: list[ConfidenceBand] = Field(description="„nie spadnie poniżej” 90 i 95%")
    ceilings: list[ConfidenceBand] = Field(description="„nie wzrośnie powyżej” 90 i 95%")
    touch_floors: list[ConfidenceBand] = Field(
        description="„w ciągu horyzontu ani razu nie spadnie poniżej” 90 i 95% (dołki świec)"
    )
    touch_ceilings: list[ConfidenceBand] = Field(
        description="„w ciągu horyzontu ani razu nie wzrośnie powyżej” 90 i 95% (szczyty świec)"
    )
    omitted: int = Field(
        ge=0,
        description="prognozy pominięte: w teście (także w dni z publikacją, S13) "
        "albo na żywo (S14)",
    )
    volatility_regime: (
        Literal["bardzo_niskie", "niskie", "zwykle", "wysokie", "bardzo_wysokie"] | None
    ) = Field(
        description="wahania teraz wobec ostatnich 30 dni (kalibracja i pokrycie tego koszyka); "
        "null: nieznane, bez prognoz"
    )
    month: ConfidentMonth | None = Field(
        description="prognozy na 30 dni (null: koszyk wahań nieznany albo bez pomiaru)"
    )
    volatility_higher: bool | None = Field(
        description="wahania w kolejnej dobie wyższe niż zwykle (null: horyzont bez prognozy)"
    )
    volatility_accuracy: float | None = Field(ge=0, le=1, description="trafność tej prognozy")
    volatility_cases: int | None = Field(ge=1)
    period_from: date
    period_to: date
    macro_event: MacroEventOut | None = Field(
        description="pierwsza publikacja makro w horyzoncie (null: brak w znanym kalendarzu)"
    )
    macro_unknown: bool = Field(
        description="horyzont poza znanym kalendarzem publikacji (traktowany jak z publikacją)"
    )
    macro_omitted: int = Field(
        ge=0,
        description="część `omitted`: prognozy pominięte, bo w dni z publikacją w horyzoncie "
        "w teście nie trzymały pewności (krok S13)",
    )
    live_omitted: int = Field(
        default=0,
        ge=0,
        description="część `omitted`: prognozy, które przeszły test, ale na żywo trafiają "
        "rzadziej, niż obiecują (strażnik dziennika prognoz, krok S14)",
    )
    live_unavailable: bool = Field(
        default=False,
        description="stan strażnika prognoz na żywo chwilowo nieznany (błąd odczytu): prognozy "
        "z pewnością ukryte, żeby nie pokazać wyłączonej (krok S14, recenzja W1)",
    )


class FundingBandOut(Model):
    """Przedział stawki fundingu w kolejnym rozliczeniu z pewnością sprawdzoną poza próbą."""

    level: float = Field(gt=0, lt=1, description="obiecana pewność (0,9 = 90%)")
    low: float = Field(description="stawka na jedno rozliczenie (0,0001 = 0,01%)")
    high: float
    measured: float = Field(ge=0, le=1, description="pokrycie w teście (stan stawki jak teraz)")
    cases: int = Field(ge=1)
    worst_year: float = Field(ge=0, le=1)
    months: int = Field(ge=1)


class FundingSignOut(Model):
    """Znak stawki w kolejnym rozliczeniu (dodatni: płacą kupujący kontrakt)."""

    positive: bool
    level: float = Field(ge=0.6, le=0.95, description="obiecana pewność (60–95%)")
    measured: float = Field(ge=0, le=1, description="trafność prognoz z tą obietnicą w teście")
    cases: int = Field(ge=1)
    worst_year: float = Field(ge=0, le=1)
    months: int = Field(ge=1)


class FundingForecast(Model):
    """Prognoza fundingu kontraktu wieczystego w kolejnym rozliczeniu (S10b, decyzja S27): tylko
    prognozy, które w teście trzymały pewność przy stawce w takim stanie jak teraz."""

    exchange: Literal["bybit"]
    last_rate: float = Field(description="ostatnia rozliczona stawka")
    last_at: Timestamp
    next_at: Timestamp = Field(description="kolejne rozliczenie (interwał z ostatnich dwóch)")
    interval_hours: Literal[8] = Field(description="interwał rozliczeń (pomiar tylko dla 8 h)")
    regime: Literal["ujemny", "niski", "bazowy", "wysoki"]
    bands: list[FundingBandOut] = Field(description="przedziały 90 i 95% (tylko sprawdzone)")
    sign: FundingSignOut | None = Field(description="znak (null: zob. `sign_omitted`)")
    sign_omitted: Literal["ponizej_60", "nie_przeszedl_testu", "brak_pomiaru"] | None = Field(
        description="powód braku znaku: obietnica poniżej 60%, ten poziom obietnicy nie trzymał "
        "pewności w teście albo nie został w nim zmierzony; null: znak pokazany"
    )
    omitted: int = Field(ge=0, description="prognozy pominięte: w teście nie trzymały pewności")
    period_from: date
    period_to: date


class FutureRegimeCheck(Model):
    """Wynik testu wachlarza i szans dotknięcia w obecnym stanie rynku (S27e)."""

    regime: Regime | None = Field(
        description="stan rynku agenta Reżim; null: brak świeżej oceny stanu (recenzja W4: "
        "wtedy strona nie podaje szans dotknięcia)"
    )
    days: int | None = Field(default=None, ge=1, description="dni testu w tym stanie")
    coverage_90: Probability | None = Field(
        default=None, description="pokrycie pasma 90% w tym stanie"
    )
    touch_max_abs_error: Probability | None = Field(
        default=None, description="największy błąd szansy dotknięcia"
    )
    reliable: bool = Field(
        description="pokrycie w ±3 pkt i błąd szans ≤ 3 pkt (w pomiarze walk-forward i na "
        "etykietach produkcji); false: strona pokazuje pokrycie zmierzone w tym stanie zamiast "
        "„90%” (gdy stan znany) i nie podaje szans dotknięcia ani pasma 50%"
    )


class FutureChart(Model):
    """Możliwe ścieżki ceny (bootstrap zwrotów 1 h z 30 dni, zmienność EWMA) i szanse
    dotknięcia poziomów (kalkulator stopu). Rozrzut, nie kierunek."""

    asset: Symbol
    horizon_hours: Literal[24, 168]
    as_of: Timestamp = Field(description="koniec ostatniej świecy 1 h")
    step_hours: int = Field(ge=1)
    price: Price
    sigma_1h: float = Field(gt=0, description="bieżąca zmienność godzinowa (EWMA)")
    steps: list[int] = Field(description="godziny od teraz dla kolejnych punktów")
    quantiles: list[FutureLevel]
    paths: list[list[Price]] = Field(description="przykładowe ścieżki (100)")
    touch: list[TouchChance]
    checked: FutureCheck
    recalibrated: bool = Field(
        description="pasma i szanse dotknięcia z mapy kalibracji koszyka wahań (S27c); false: "
        "surowa symulacja (koszyk nieznany), `checked` dotyczy wersji skalibrowanej"
    )
    regime_check: FutureRegimeCheck | None = Field(
        default=None,
        description="wynik testu w obecnym stanie rynku (null: brak świeżego dowodu agenta Reżim)",
    )
    confident: ConfidentForecast
    funding: FundingForecast | None = Field(
        description="funding w kolejnym rozliczeniu (null: brak świeżych danych albo pomiaru)"
    )
    note: str
    disclaimer: str = Field(description="informacja o braku porady inwestycyjnej (F-37)")


class VolatilityTest(Model):
    """Wynik twierdzenia w preregistrowanym teście S27b dla tej pary (dzień t)."""

    period_from: date
    period_to: date
    n: int = Field(ge=0, description="twierdzenia tej pary i strony w teście")
    accuracy: float | None = Field(description="trafność w teście (null: brak twierdzeń)")


class VolatilityLive(Model):
    """Wynik na żywo z dziennika (wszystkie pary; dzień jako obserwacja)."""

    days: int = Field(ge=0, description="dni z co najmniej jednym rozliczonym twierdzeniem")
    statements: int = Field(ge=0)
    hits: int = Field(ge=0)
    status: Literal["testowy", "potwierdzony", "wyłączony"] = Field(
        description="testowy do 100 dni na żywo; potwierdzony po teście sekwencyjnym; wyłączony "
        "przy trafności bliżej 75% albo poniżej 72% po 30 dniach"
    )
    reason: str | None = Field(description="powód wyłączenia (null: brak)")


class VolatilityForecast(Model):
    """Prognoza wahań na dzień UTC (S27b, decyzja S47): czy zakres ceny (najwyższa do
    najniższej) będzie mniejszy, czy większy niż wczoraj. Prognoza wahań, nie kierunku ceny."""

    asset: Symbol
    state: Literal[
        "prognoza",
        "abstencja",
        "para_bez_zaliczenia",
        "brak_decyzji",
        "model_nieaktualny",
        "wylaczona",
    ] = Field(
        description="prognoza: twierdzenie pokazane; abstencja: model nie widzi wyraźnej zmiany; "
        "para_bez_zaliczenia: twierdzenie tej pary nie przeszło testu; brak_decyzji: brak "
        "decyzji na dziś (przed 00:15 UTC albo brak świec); model_nieaktualny; wylaczona: "
        "strażnik na żywo"
    )
    target_day: date | None = Field(description="dzień UTC, którego dotyczy decyzja")
    made_at: Timestamp | None = Field(description="chwila decyzji (przed 00:15 UTC)")
    side: Literal["spokojniej", "burzliwiej"] | None = Field(
        description="twierdzenie (tylko w stanie `prognoza`)"
    )
    range_yesterday: float | None = Field(
        description="zakres dnia poprzedniego ln(najwyższa / najniższa)"
    )
    effect_median_ratio: float | None = Field(
        description="w teście: mediana zakres dnia / zakres dnia poprzedniego przy tym twierdzeniu"
    )
    test: VolatilityTest | None = Field(description="wynik tej pary i strony w teście")
    live: VolatilityLive
    model_version: str
    disclaimer: str = Field(description="informacja o braku porady inwestycyjnej (F-37)")


class ShadowLeg(Model):
    """Noga rozliczonej decyzji w trybie cienia."""

    asset: Symbol
    side: Literal["long", "short"]
    score: float = Field(
        description="w chwili decyzji: wynik rankingu (zwrot z okna, H1) albo skalibrowana "
        "pewność modelu (H2)"
    )
    ret: float | None = Field(description="zwrot nogi w okresie trzymania (null: brak świec)")


class ShadowWeek(Model):
    """Rozliczona decyzja hipotezy (decyzje w toku nie są pokazywane: to nie są sygnały)."""

    made_at: Timestamp = Field(description="chwila decyzji")
    due_at: Timestamp = Field(description="koniec trzymania")
    status: Literal["hit", "miss", "void"] = Field(
        description="trafienie (wynik po kosztach > 0), pudło albo brak danych (liczony jak pudło; "
        "także decyzja nierozliczona dobę po terminie)"
    )
    net: float | None = Field(description="wynik portfela po kosztach (null: brak danych)")
    legs: list[ShadowLeg]


class ShadowHypothesis(Model):
    """Hipoteza kierunkowa w trybie cienia: wynik obserwacji na żywo i stan testu SPRT."""

    hypothesis: str
    version: str = Field(
        description="wersja preregistracji tej hipotezy (test liczy tylko jej decyzje)"
    )
    title: str
    active: bool = Field(description="worker zapisuje decyzje (false: czeka na dane)")
    requires: str | None = Field(description="czego brakuje do uruchomienia (null: działa)")
    status: Literal["obserwacja", "potwierdzona", "odrzucona", "nieuruchomiona"]
    since: Timestamp | None = Field(description="pierwsza zapisana decyzja (null: brak)")
    settled: int = Field(ge=0, description="rozliczone decyzje (brak danych liczony jak pudło)")
    hits: int = Field(ge=0)
    void: int = Field(ge=0, description="decyzje bez pełnych świec (w teście jak pudło)")
    open: int = Field(ge=0, description="decyzje w toku")
    llr: float = Field(description="suma logarytmów ilorazu wiarygodności testu SPRT")
    upper: float = Field(description="granica potwierdzenia")
    lower: float = Field(description="granica odrzucenia")
    decided_at: Timestamp | None = Field(
        description="decyzja, przy której test przekroczył granicę (null: test trwa)"
    )
    recent: list[ShadowWeek] = Field(description="ostatnie rozliczone decyzje, najnowsze pierwsze")


class QuarterlyLedgerEntry(Model):
    """Wpis dziennika „kontrakt z datą wygaśnięcia” (S26b): plan zapisany przed faktem i wynik
    po wygaśnięciu."""

    exchange: Literal["binance", "deribit"]
    contract: str
    base: Symbol
    contract_type: Literal["linear", "inverse"]
    expiry: Timestamp
    as_of: Timestamp = Field(description="zamknięcie świecy, z której są ceny wejścia")
    recorded_at: Timestamp = Field(description="chwila zapisu w bazie (≤ 2 h po cenach)")
    spot: Price
    future: Price
    locked: float = Field(description="zysk zamknięty przy wejściu (premia po kosztach)")
    annual: float = Field(description="`locked` w skali roku")
    status: Literal["open", "settled", "void"] = Field(
        description="open: przed rozliczeniem; settled: wynik; void: brak cen po wygaśnięciu"
    )
    realized: float | None = Field(description="wynik po kosztach na nominał jednej nogi")
    settled_at: Timestamp | None


class QuarterlyLedger(Model):
    """Dziennik sygnałów „kontrakt z datą wygaśnięcia” (S26b): każdy sygnał zapisany przed
    faktem i rozliczony po wygaśnięciu, także straty i brak danych."""

    available: bool = Field(description="false: dziennik niedostępny (bez zer udających stan)")
    entries: list[QuarterlyLedgerEntry] = Field(description="od najnowszego, najwyżej 200")
    settled: int = Field(ge=0)
    positive: int = Field(ge=0, description="rozliczone z wynikiem > 0")
    void: int = Field(ge=0)
    note: str
    disclaimer: str = Field(description="informacja o braku porady inwestycyjnej (F-37)")


class ShadowMode(Model):
    """Tryb cienia (S16): preregistrowane hipotezy kierunkowe obserwowane na żywo, bez
    sygnałów „kup / sprzedaj”. Potwierdzenie w teście nie włącza sygnałów (decyzja właściciela
    i niezależna recenzja)."""

    available: bool = Field(
        description="false: dziennik chwilowo niedostępny (lista bez hipotez z dziennika)"
    )
    version: str
    preregistered: date
    document: str = Field(description="plik preregistracji w repozytorium")
    family: int = Field(ge=1, description="liczba hipotez (poprawka Bonferroniego)")
    p0: float
    p1: float
    alpha: float
    beta: float
    hypotheses: list[ShadowHypothesis]
    note: str
    disclaimer: str = Field(description="informacja o braku porady inwestycyjnej (F-37)")


class BacktestJob(Model):
    """Zlecenie backtestu w kolejce (E11-7): stan i, po zakończeniu, wynik albo błąd."""

    id: str = Field(description="identyfikator zlecenia (losowy, 32 znaki szesnastkowe)")
    status: Literal["queued", "running", "done", "failed"] = Field(
        description="queued: czeka w kolejce; running: liczy się; done: wynik w `result`; "
        "failed: błąd w `error`"
    )
    created_at: Timestamp
    finished_at: Timestamp | None = None
    result: Backtest | None = Field(default=None, description="wynik przy status=done")
    error: str | None = Field(default=None, description="opis błędu przy status=failed")
