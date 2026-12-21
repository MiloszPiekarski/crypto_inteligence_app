"""Konfiguracja backtestu jako walidowany JSON: DSL strategii (roadmapa E11, „Zakres prac”,
punkt 1; ścieżka produktu, rozmowa 06).

Bloki DSL (bez dowolnego kodu użytkownika):

- **sygnał** (`strategy`): kup i trzymaj, przecięcie EMA, RSI, próg oceny łącznej E9 i rebalans
  do stałego udziału; strategie sygnałowe mają kierunek (`long`, `short`, `long_short`);
- **wyjścia** (`Exits`): stały SL i TP, trailing stop, limit czasu trzymania; sygnał
  przeciwny daje sama strategia;
- **wielkość pozycji** (`Sizing`): stały ułamek kapitału, targetowanie zmienności, stałe
  ryzyko na transakcję (ułamek kapitału tracony przy SL);
- **limity** (`Limits`): maks. ekspozycja (bez dźwigni: ≤ 100% kapitału) i wyłącznik przy
  obsunięciu kapitału;
- **uniwersum**: jedno aktywo na backtest (`asset_id` żądania); portfel wielu aktywów jest
  poza tym PR (decyzja w `docs/produkt/stan/06.md`).

Spójność bloków między sobą sprawdza `check_plan` (używa jej żądanie API i silnik).
Walidacja: modele pydantic z `extra="forbid"` (nieznane pole
= błąd) i dyskryminatorem `type`; JSON Schema tych modeli trafia do OpenAPI (E11, PR 2).

Wartości domyślne (decyzje asystenta, zgoda ogólna właściciela 04.12.2026; karta E11):

- prowizja taker 0,10%: podstawowy poziom spot na OKX i Bybit (giełdy ceny referencyjnej E4);
- poślizg stały 0,05% na każde wypełnienie;
- przecięcie EMA 12/26 (konwencja MACD), bez SL i TP;
- próg oceny łącznej E9: wejście przy `p_up ≥ 0,55`, wyjście przy `p_up ≤ 0,50`.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal, Self, cast

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

TAKER_FEE = 0.001
SLIPPAGE = 0.0005


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False, strict=True)


def _whole(value: object) -> int:
    """Liczba całkowita z JSON: `12` i `12.0` (JSON Schema `integer` dopuszcza oba zapisy),
    bez tekstu (`"12"`), wartości logicznych i ułamków."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError("oczekiwana liczba całkowita")
    if isinstance(value, float) and not value.is_integer():
        raise ValueError("oczekiwana liczba całkowita")
    return int(value)


Whole = Annotated[int, BeforeValidator(_whole)]


def _type_required(schema: dict[str, Any]) -> None:
    """`type` ma wartość domyślną (wygoda w Pythonie), ale w JSON jest wymagany: wybiera
    strategię (dyskryminator), więc schemat OpenAPI musi go wymagać."""
    required = cast(list[str], schema.setdefault("required", []))
    if "type" not in required:
        required.insert(0, "type")


class _Strategy(_Model):
    model_config = ConfigDict(json_schema_extra=_type_required)


Direction = Literal["long", "short", "long_short"]
DIRECTION_DESCRIPTION = (
    "kierunek: long (tylko pozycje długie), short (tylko krótkie), long_short (sygnał "
    "przeciwny odwraca pozycję); pozycje krótkie bez fundingu i kosztu pożyczki (ostrzeżenie "
    "w wyniku)"
)


class BuyAndHold(_Strategy):
    """Kup i trzymaj: pozycja długa od pierwszej decyzji do końca testu."""

    type: Literal["buy_and_hold"] = "buy_and_hold"


class EmaCross(_Strategy):
    """Przecięcie EMA: wejście, gdy szybka EMA przetnie wolną od dołu, wyjście, gdy od góry;
    opcjonalnie stały SL i TP liczone od ceny otwarcia świecy wejścia."""

    type: Literal["ema_cross"] = "ema_cross"
    fast: Whole = Field(
        default=12, ge=2, le=500, strict=False, description="okres szybkiej EMA (świece 1 h)"
    )
    slow: Whole = Field(
        default=26, ge=3, le=1000, strict=False, description="okres wolnej EMA (świece 1 h)"
    )
    stop_loss: float | None = Field(
        default=None, gt=0, lt=1, description="stały SL: ułamek ceny wejścia (0,05 = 5% poniżej)"
    )
    take_profit: float | None = Field(
        default=None, gt=0, le=10, description="stały TP: ułamek ceny wejścia (0,1 = 10% powyżej)"
    )
    direction: Direction = Field(default="long", description=DIRECTION_DESCRIPTION)

    @model_validator(mode="after")
    def _periods(self) -> Self:
        if self.fast >= self.slow:
            raise ValueError("okres szybkiej EMA musi być mniejszy niż wolnej")
        return self


class AssessmentThreshold(_Strategy):
    """Sygnał oceny łącznej E9 z progiem (histereza): pozycja długa od `p_up ≥ enter_above`,
    zamknięta przy `p_up ≤ exit_below` albo przy braku aktualnej oceny."""

    type: Literal["assessment_threshold"] = "assessment_threshold"
    enter_above: float = Field(default=0.55, gt=0, lt=1, description="próg wejścia na `p_up` oceny")
    exit_below: float = Field(default=0.5, gt=0, lt=1, description="próg wyjścia na `p_up` oceny")
    direction: Direction = Field(default="long", description=DIRECTION_DESCRIPTION)

    @model_validator(mode="after")
    def _thresholds(self) -> Self:
        if self.exit_below >= self.enter_above:
            raise ValueError("próg wyjścia musi być mniejszy niż próg wejścia")
        return self


class Rsi(_Strategy):
    """RSI Wildera (jak cecha `rsi` w `fs-1p`, TA-Lib): RSI ≤ `oversold` → pozycja długa,
    RSI ≥ `overbought` → wyjście (przy `short` i `long_short` pozycja krótka); pomiędzy
    progami bez zmiany."""

    type: Literal["rsi"] = "rsi"
    period: Whole = Field(default=14, ge=2, le=500, strict=False, description="okres RSI")
    oversold: float = Field(default=30.0, gt=0, lt=100, description="próg wyprzedania (RSI)")
    overbought: float = Field(default=70.0, gt=0, lt=100, description="próg wykupienia (RSI)")
    direction: Direction = Field(default="long", description=DIRECTION_DESCRIPTION)

    @model_validator(mode="after")
    def _levels(self) -> Self:
        if self.oversold >= self.overbought:
            raise ValueError("próg wyprzedania musi być mniejszy niż próg wykupienia")
        return self


class Rebalance(_Strategy):
    """Rebalans do stałego udziału aktywa w kapitale (reszta w walucie kwotowania) co
    `every_hours` godzin, tylko gdy udział odbiega od celu o więcej niż `band`."""

    type: Literal["rebalance"] = "rebalance"
    weight: float = Field(
        default=0.5, gt=0, le=1, description="docelowy udział aktywa w kapitale (ułamek)"
    )
    every_hours: Whole = Field(
        default=168, ge=1, le=8760, strict=False, description="odstęp rebalansu (godziny)"
    )
    band: float = Field(
        default=0.0, ge=0, lt=1, description="tolerancja: rebalans przy |udział − cel| > band"
    )


StrategyConfig = Annotated[
    BuyAndHold | EmaCross | AssessmentThreshold | Rsi | Rebalance, Field(discriminator="type")
]
# 26 304 h = 3 lata z dniem przestępnym (najdłuższy zakres backtestu, D10)
MAX_HOLD_HOURS = 26_304
# Granice przed walidatorem w typie: przy `Whole | None` z `Field(ge=…, le=…)` pydantic zapisywał
# w JSON Schema surowe `ge`/`le` zamiast `minimum`/`maximum` (Schemathesis: poprawne dane
# odrzucone); kolejność „ograniczenia, potem BeforeValidator” daje poprawny schemat.
HoldHours = Annotated[int, Field(ge=1, le=MAX_HOLD_HOURS, strict=False), BeforeValidator(_whole)]


class Exits(_Model):
    """Wyjścia z pozycji (poza sygnałem strategii): poziomy od ceny otwarcia świecy wejścia,
    sprawdzane na high/low od świecy wejścia, najpierw strata (konserwatywnie)."""

    stop_loss: float | None = Field(
        default=None, gt=0, lt=1, description="stały SL: ułamek ceny wejścia (0,05 = 5%)"
    )
    take_profit: float | None = Field(
        default=None, gt=0, le=10, description="stały TP: ułamek ceny wejścia (0,1 = 10%)"
    )
    trailing_stop: float | None = Field(
        default=None,
        gt=0,
        lt=1,
        description="trailing stop: ułamek od najkorzystniejszej ceny od wejścia",
    )
    max_hold_hours: HoldHours | None = Field(
        default=None,
        description="limit czasu trzymania: wyjście na otwarciu świecy po tylu godzinach",
    )

    @property
    def empty(self) -> bool:
        return all(
            v is None
            for v in (self.stop_loss, self.take_profit, self.trailing_stop, self.max_hold_hours)
        )


class _Sizing(_Model):
    model_config = ConfigDict(json_schema_extra=_type_required)


class FixedFraction(_Sizing):
    """Stały ułamek kapitału na pozycję (1 = cały kapitał, jak w ścieżce pracy)."""

    type: Literal["fixed_fraction"] = "fixed_fraction"
    fraction: float = Field(default=1.0, gt=0, le=1, description="ułamek kapitału na pozycję")


class VolatilityTarget(_Sizing):
    """Targetowanie zmienności: ułamek = cel / zmienność zrealizowana (log-zwroty 1 h z okna
    `lookback` świec przed wejściem, annualizacja √8760), najwyżej `max_fraction`; liczony
    przy wejściu i stały do wyjścia."""

    type: Literal["volatility_target"] = "volatility_target"
    target_volatility: float = Field(
        default=0.5, gt=0, le=5, description="docelowa zmienność roczna (0,5 = 50%)"
    )
    lookback: Whole = Field(
        default=720, ge=24, le=8760, strict=False, description="okno zmienności (świece 1 h)"
    )
    max_fraction: float = Field(default=1.0, gt=0, le=1, description="maks. ułamek kapitału")


class FixedRisk(_Sizing):
    """Stałe ryzyko: ułamek = `risk` / SL (przy SL traci się ok. `risk` kapitału); wymaga
    stałego SL w `exits`."""

    type: Literal["fixed_risk"] = "fixed_risk"
    risk: float = Field(
        default=0.01, gt=0, le=0.1, description="ułamek kapitału tracony przy SL (0,01 = 1%)"
    )


Sizing = Annotated[FixedFraction | VolatilityTarget | FixedRisk, Field(discriminator="type")]


class Limits(_Model):
    """Limity ryzyka: maks. ekspozycja (|wartość pozycji| / kapitał przy wejściu, bez dźwigni)
    i wyłącznik: po obsunięciu kapitału o `max_drawdown_stop` pozycja jest zamykana i backtest
    nie otwiera nowych."""

    max_exposure: float = Field(default=1.0, gt=0, le=1, description="maks. ekspozycja (ułamek)")
    max_drawdown_stop: float | None = Field(
        default=None, gt=0, lt=1, description="wyłącznik przy obsunięciu kapitału (ułamek)"
    )


def strategy_direction(strategy: StrategyConfig) -> Direction:
    return getattr(strategy, "direction", "long")


def check_plan(
    strategy: StrategyConfig, exits: Exits | None, sizing: Sizing | None, limits: Limits | None
) -> None:
    """Spójność bloków DSL (ValueError z opisem po polsku)."""
    del limits  # limity pasują do każdej strategii
    exits = exits or Exits()
    if isinstance(strategy, Rebalance):
        if not exits.empty or sizing is not None:
            raise ValueError("rebalans ma własny udział: bez bloków exits i sizing")
        return
    if (
        isinstance(strategy, EmaCross)
        and (strategy.stop_loss is not None or strategy.take_profit is not None)
        and (exits.stop_loss is not None or exits.take_profit is not None)
    ):
        raise ValueError("SL i TP podaj w jednym miejscu: w strategii albo w exits")
    stop = exits.stop_loss
    take = exits.take_profit
    if isinstance(strategy, EmaCross):
        stop = stop if stop is not None else strategy.stop_loss
        take = take if take is not None else strategy.take_profit
    if isinstance(sizing, FixedRisk) and stop is None:
        raise ValueError("wielkość fixed_risk wymaga stałego SL (exits.stop_loss)")
    if strategy_direction(strategy) != "long" and take is not None and take >= 1:
        raise ValueError("TP pozycji krótkiej musi być mniejszy niż 1 (100% ceny wejścia)")


class Costs(_Model):
    """Model kosztów ścieżki pracy: prowizja taker i stały poślizg, na każde wypełnienie."""

    taker_fee: float = Field(
        default=TAKER_FEE, ge=0, le=0.01, description="prowizja taker (ułamek)"
    )
    slippage: float = Field(
        default=SLIPPAGE, ge=0, le=0.01, description="poślizg stały (ułamek ceny)"
    )
