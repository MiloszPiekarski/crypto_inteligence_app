"""Konfiguracja backtestu jako walidowany JSON (roadmapa E11, ścieżka pracy, punkt 2).

Podzbiór DSL z „Zakresu prac” (punkt 1): tylko trzy strategie z parametrami i model kosztów,
bez dowolnego kodu użytkownika. Walidacja: modele pydantic z `extra="forbid"` (nieznane pole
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

    @model_validator(mode="after")
    def _thresholds(self) -> Self:
        if self.exit_below >= self.enter_above:
            raise ValueError("próg wyjścia musi być mniejszy niż próg wejścia")
        return self


StrategyConfig = Annotated[BuyAndHold | EmaCross | AssessmentThreshold, Field(discriminator="type")]


class Costs(_Model):
    """Model kosztów ścieżki pracy: prowizja taker i stały poślizg, na każde wypełnienie."""

    taker_fee: float = Field(
        default=TAKER_FEE, ge=0, le=0.01, description="prowizja taker (ułamek)"
    )
    slippage: float = Field(
        default=SLIPPAGE, ge=0, le=0.01, description="poślizg stały (ułamek ceny)"
    )
