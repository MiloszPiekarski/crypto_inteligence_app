"""Strategie backtestu ścieżki pracy (roadmapa E11, punkt 2): kup i trzymaj, przecięcie EMA
(opcjonalnie ze stałym SL i TP, obsługiwanymi przez silnik) i sygnał oceny łącznej E9 z progiem.

Strategia widzi wyłącznie `DecisionContext` (dane znane w chwili decyzji) i zwraca pozycję
docelową: `LONG` (pozycja długa), `FLAT` (brak pozycji) albo `None` (bez zmiany). Silnik
wykonuje zmianę na otwarciu następnej świecy.
"""

from __future__ import annotations

from typing import Literal, Protocol

from goatcash.backtest._impl.config import (
    AssessmentThreshold,
    BuyAndHold,
    EmaCross,
    StrategyConfig,
)
from goatcash.backtest._impl.context import DecisionContext

Target = Literal["long", "flat"]
LONG: Target = "long"
FLAT: Target = "flat"
# Historia przed początkiem testu dla EMA: 10 okresów wolnej EMA (udział wartości startowej
# w EMA po 10·n świecach < e^−20 przy α = 2/(n+1); decyzja asystenta, karta E11, D4).
EMA_WARMUP_PERIODS = 10


class Strategy(Protocol):
    @property
    def warmup_bars(self) -> int:
        """Liczba świec 1 h historii potrzebnej przed początkiem testu."""
        ...

    def decide(self, ctx: DecisionContext) -> Target | None: ...


class BuyAndHoldStrategy:
    warmup_bars = 0

    def decide(self, ctx: DecisionContext) -> Target | None:
        return LONG


class Ema:
    """EMA przyrostowa: α = 2/(n+1), wartość startowa = średnia z pierwszych n zamknięć
    (konwencja TA-Lib); `None`, dopóki nie ma n zamknięć."""

    def __init__(self, period: int) -> None:
        self.period = period
        self.alpha = 2.0 / (period + 1)
        self._seed: list[float] = []
        self.value: float | None = None

    def update(self, x: float) -> float | None:
        if self.value is None:
            self._seed.append(x)
            if len(self._seed) == self.period:
                self.value = sum(self._seed) / self.period
            return self.value
        self.value = self.alpha * x + (1 - self.alpha) * self.value
        return self.value


class EmaCrossStrategy:
    """Wejście: szybka EMA > wolna w chwili t, a w poprzedniej świecy szybka ≤ wolna
    (przecięcie od dołu). Wyjście: szybka < wolna, a wcześniej szybka ≥ wolna. Bez
    przecięcia: bez zmiany (po wyjściu przez SL albo TP pozycja wraca dopiero przy
    następnym przecięciu od dołu)."""

    def __init__(self, cfg: EmaCross) -> None:
        self.cfg = cfg
        self.warmup_bars = EMA_WARMUP_PERIODS * cfg.slow
        self._fast = Ema(cfg.fast)
        self._slow = Ema(cfg.slow)
        self._seen = 0
        self._prev: tuple[float, float] | None = None
        self._cur: tuple[float, float] | None = None

    def _consume(self, ctx: DecisionContext) -> None:
        closes = ctx.close
        for i in range(self._seen, len(closes)):
            f = self._fast.update(closes[i])
            s = self._slow.update(closes[i])
            self._prev = self._cur
            self._cur = None if f is None or s is None else (f, s)
        self._seen = len(closes)

    def decide(self, ctx: DecisionContext) -> Target | None:
        self._consume(ctx)
        if self._prev is None or self._cur is None:
            return None
        (pf, ps), (f, s) = self._prev, self._cur
        if pf <= ps and f > s:
            return LONG
        if pf >= ps and f < s:
            return FLAT
        return None


class AssessmentThresholdStrategy:
    """Histereza na `p_up` najnowszej oceny znanej w chwili decyzji (nie starszej niż 2 h):
    `p_up ≥ enter_above` → pozycja długa; `p_up ≤ exit_below`, brak aktualnej oceny albo
    ocena bez kierunku (`p_up` null) → brak pozycji; pomiędzy progami bez zmiany."""

    warmup_bars = 0

    def __init__(self, cfg: AssessmentThreshold) -> None:
        self.cfg = cfg
        self.without_assessment = 0  # decyzje bez aktualnej oceny z kierunkiem

    def decide(self, ctx: DecisionContext) -> Target | None:
        a = ctx.assessment()
        if a is None or a.p_up is None:
            self.without_assessment += 1
            return FLAT
        if a.p_up >= self.cfg.enter_above:
            return LONG
        if a.p_up <= self.cfg.exit_below:
            return FLAT
        return None


def build_strategy(cfg: StrategyConfig) -> Strategy:
    match cfg:
        case BuyAndHold():
            return BuyAndHoldStrategy()
        case EmaCross():
            return EmaCrossStrategy(cfg)
        case AssessmentThreshold():
            return AssessmentThresholdStrategy(cfg)
