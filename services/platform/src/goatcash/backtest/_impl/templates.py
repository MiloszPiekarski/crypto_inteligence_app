"""Szablony strategii DSL (`GET /v1/strategies/templates`, E11-9; rozmowa 06).

Pięć strategii referencyjnych bramki G11 (kup i trzymaj, przecięcie EMA, RSI, stały SL/TP,
rebalans) i trzy przykłady łączenia bloków DSL. Parametry są punktem startu do własnych prób,
nie wynikiem optymalizacji ani rekomendacją.
"""

from __future__ import annotations

from dataclasses import dataclass

from goatcash.backtest._impl.config import (
    AssessmentThreshold,
    BuyAndHold,
    EmaCross,
    Exits,
    FixedFraction,
    Limits,
    Rebalance,
    Rsi,
    Sizing,
    StrategyConfig,
    VolatilityTarget,
)


@dataclass(frozen=True, slots=True)
class Template:
    id: str
    name: str
    description: str
    strategy: StrategyConfig
    exits: Exits | None = None
    sizing: Sizing | None = None
    limits: Limits | None = None
    reference: bool = False


TEMPLATES: tuple[Template, ...] = (
    Template(
        "kup-i-trzymaj",
        "Kup i trzymaj",
        "Cały kapitał w aktywie od pierwszej godziny do końca testu.",
        BuyAndHold(),
        reference=True,
    ),
    Template(
        "przeciecie-ema",
        "Przecięcie EMA 12/26",
        "Wejście, gdy EMA 12 przetnie EMA 26 od dołu; wyjście przy przecięciu od góry.",
        EmaCross(),
        reference=True,
    ),
    Template(
        "rsi-14",
        "RSI 14 (30/70)",
        "Wejście przy RSI 14 ≤ 30 (wyprzedanie); wyjście przy RSI ≥ 70 (wykupienie).",
        Rsi(),
        reference=True,
    ),
    Template(
        "staly-sl-tp",
        "Stały SL i TP",
        "Kup i trzymaj z wyjściem przy spadku o 5% albo wzroście o 10% od ceny wejścia; "
        "po wyjściu bez ponownego wejścia.",
        BuyAndHold(),
        exits=Exits(stop_loss=0.05, take_profit=0.1),
        reference=True,
    ),
    Template(
        "rebalans-50",
        "Rebalans 50/50",
        "Połowa kapitału w aktywie, połowa w walucie kwotowania; wyrównanie raz w tygodniu, "
        "gdy udział odbiega od 50% o więcej niż 5 punktów procentowych.",
        Rebalance(weight=0.5, every_hours=168, band=0.05),
        reference=True,
    ),
    Template(
        "trend-trailing",
        "Trend z trailing stopem",
        "Przecięcie EMA 20/50, trailing stop 8% od najwyższej ceny, wielkość pozycji "
        "dobierana do zmienności (cel 40% rocznie, okno 30 dni).",
        EmaCross(fast=20, slow=50),
        exits=Exits(trailing_stop=0.08),
        sizing=VolatilityTarget(target_volatility=0.4, lookback=720),
    ),
    Template(
        "rsi-obie-strony",
        "RSI w obie strony",
        "RSI 14: pozycja długa przy wyprzedaniu, krótka przy wykupieniu; połowa kapitału, "
        "wyjście najpóźniej po 48 h, wyłącznik przy obsunięciu 20%. Pozycje krótkie bez "
        "fundingu i kosztu pożyczki.",
        Rsi(direction="long_short"),
        exits=Exits(max_hold_hours=48),
        sizing=FixedFraction(fraction=0.5),
        limits=Limits(max_drawdown_stop=0.2),
    ),
    Template(
        "ocena-laczna",
        "Ocena łączna (próg)",
        "Pozycja długa przy p_up ≥ 55% oceny łącznej 24 h, wyjście przy p_up ≤ 50% albo braku "
        "aktualnej oceny.",
        AssessmentThreshold(),
    ),
)
