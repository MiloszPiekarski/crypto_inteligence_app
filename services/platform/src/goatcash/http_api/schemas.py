"""Modele odpowiedzi API v1 (źródło specyfikacji OpenAPI w `packages/contracts/openapi`).

`Evidence` odpowiada kontraktowi `packages/contracts/evidence/evidence.v1.schema.json`
(test `test_openapi.py` sprawdza to na przykładach kontraktu).
"""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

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
Code = Annotated[str, Field(pattern=r"^[a-z][a-z_]{1,40}$")]
AgentName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,40}$")]


class OverviewAssessment(Model):
    """Skrót oceny w przeglądzie rynku (pełna ocena: `/v1/assets/{id}/assessment`)."""

    as_of: Timestamp
    p_up: Probability | None = Field(description="szansa wzrostu w 24 h; null: brak oceny kierunku")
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
