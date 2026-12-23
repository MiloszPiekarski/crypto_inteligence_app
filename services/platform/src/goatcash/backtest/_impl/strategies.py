"""Strategie backtestu (roadmapa E11, punkt 2; ścieżka produktu, rozmowa 06): kup i trzymaj,
przecięcie EMA, RSI, sygnał oceny łącznej E9 z progiem i rebalans do stałego udziału.

Strategia widzi wyłącznie `DecisionContext` (dane znane w chwili decyzji) i zwraca pozycję
docelową: `LONG` (pozycja długa), `SHORT` (krótka), `FLAT` (brak pozycji), `Weight(w)`
(udział aktywa w kapitale, rebalans) albo `None` (bez zmiany). Wielkość pozycji kierunkowej
ustala silnik (`Sizing`, `Limits`); zmianę wykonuje na otwarciu świecy decyzji.

Kierunek (`direction`) strategii sygnałowych: sygnał wzrostowy daje `LONG` (przy `short`:
wyjście `FLAT`), spadkowy `FLAT` (przy `short` i `long_short`: `SHORT`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

from goatcash.backtest._impl.config import (
    AssessmentThreshold,
    BuyAndHold,
    Direction,
    EmaCross,
    Rebalance,
    Rsi,
    StrategyConfig,
)
from goatcash.backtest._impl.context import DecisionContext
from goatcash.marketdata.api import HOUR_MS

Target = Literal["long", "short", "flat"]
LONG: Target = "long"
SHORT: Target = "short"
FLAT: Target = "flat"


@dataclass(frozen=True, slots=True)
class Weight:
    """Docelowy udział aktywa w kapitale (ułamek ze znakiem; rebalans)."""

    value: float


Decision = Target | Weight | None


def directed(direction: Direction, *, bullish: bool) -> Target:
    """Pozycja docelowa sygnału wzrostowego albo spadkowego przy danym kierunku."""
    if bullish:
        return FLAT if direction == "short" else LONG
    return FLAT if direction == "long" else SHORT


# Historia przed początkiem testu dla EMA: 10 okresów wolnej EMA (udział wartości startowej
# w EMA po 10·n świecach < e^−20 przy α = 2/(n+1); decyzja asystenta, karta E11, D4).
EMA_WARMUP_PERIODS = 10


class Strategy(Protocol):
    @property
    def warmup_bars(self) -> int:
        """Liczba świec 1 h historii potrzebnej przed początkiem testu."""
        ...

    def decide(self, ctx: DecisionContext) -> Decision: ...


class BuyAndHoldStrategy:
    warmup_bars = 0

    def decide(self, ctx: DecisionContext) -> Decision:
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

    def decide(self, ctx: DecisionContext) -> Decision:
        self._consume(ctx)
        if self._prev is None or self._cur is None:
            return None
        (pf, ps), (f, s) = self._prev, self._cur
        if pf <= ps and f > s:
            return directed(self.cfg.direction, bullish=True)
        if pf >= ps and f < s:
            return directed(self.cfg.direction, bullish=False)
        return None


class RsiValue:
    """RSI Wildera przyrostowo (TA-Lib, jak cecha `rsi` w `fs-1p`): średnie zysków i strat
    z pierwszych n zmian zamknięcia, potem wygładzanie α = 1/n; brak ruchu (suma zer) = 50;
    `None`, dopóki nie ma n zmian."""

    def __init__(self, period: int) -> None:
        self.period = period
        self._prev: float | None = None
        self._gains: list[float] = []
        self._losses: list[float] = []
        self._ag: float | None = None
        self._al = 0.0
        self.value: float | None = None

    def update(self, x: float) -> float | None:
        prev, self._prev = self._prev, x
        if prev is None:
            return None
        d = x - prev
        g, lo = max(d, 0.0), max(-d, 0.0)
        n = self.period
        if self._ag is None:
            self._gains.append(g)
            self._losses.append(lo)
            if len(self._gains) < n:
                return None
            self._ag, self._al = sum(self._gains) / n, sum(self._losses) / n
        else:
            self._ag = (self._ag * (n - 1) + g) / n
            self._al = (self._al * (n - 1) + lo) / n
        total = self._ag + self._al
        self.value = 50.0 if total == 0 else 100.0 * self._ag / total
        return self.value


class RsiStrategy:
    """RSI ≤ `oversold`: sygnał wzrostowy; RSI ≥ `overbought`: spadkowy; pomiędzy bez zmiany.
    Historia przed testem: 10 okresów RSI (wygładzanie Wildera, udział startu < e^−10)."""

    def __init__(self, cfg: Rsi) -> None:
        self.cfg = cfg
        self.warmup_bars = EMA_WARMUP_PERIODS * cfg.period + 1
        self._rsi = RsiValue(cfg.period)
        self._seen = 0

    def decide(self, ctx: DecisionContext) -> Decision:
        closes = ctx.close
        for i in range(self._seen, len(closes)):
            self._rsi.update(closes[i])
        self._seen = len(closes)
        r = self._rsi.value
        if r is None:
            return None
        if r <= self.cfg.oversold:
            return directed(self.cfg.direction, bullish=True)
        if r >= self.cfg.overbought:
            return directed(self.cfg.direction, bullish=False)
        return None


class RebalanceStrategy:
    """Pierwsza decyzja testu i potem co `every_hours` (po luce: pierwsza decyzja po
    terminie): `Weight(weight)`, gdy |udział − cel| > `band` (udział z zamknięcia
    poprzedniej świecy, `ctx.weight`); poza terminem bez zmiany."""

    warmup_bars = 0

    def __init__(self, cfg: Rebalance) -> None:
        self.cfg = cfg
        self._due: int | None = None

    def decide(self, ctx: DecisionContext) -> Decision:
        if self._due is not None and ctx.as_of_ms < self._due:
            return None
        self._due = ctx.as_of_ms + self.cfg.every_hours * HOUR_MS
        if abs(ctx.weight - self.cfg.weight) > self.cfg.band:
            return Weight(self.cfg.weight)
        return None


class AssessmentThresholdStrategy:
    """Histereza na `p_up` najnowszej oceny znanej w chwili decyzji (nie starszej niż 2 h):
    `p_up ≥ enter_above` → pozycja długa; `p_up ≤ exit_below`, brak aktualnej oceny albo
    ocena bez kierunku (`p_up` null) → brak pozycji; pomiędzy progami bez zmiany."""

    warmup_bars = 0

    def __init__(self, cfg: AssessmentThreshold) -> None:
        self.cfg = cfg
        self.without_assessment = 0  # decyzje bez aktualnej oceny z kierunkiem

    def decide(self, ctx: DecisionContext) -> Decision:
        a = ctx.assessment()
        if a is None or a.p_up is None:
            self.without_assessment += 1
            return FLAT
        if a.p_up >= self.cfg.enter_above:
            return directed(self.cfg.direction, bullish=True)
        if a.p_up <= self.cfg.exit_below:
            return directed(self.cfg.direction, bullish=False)
        return None


def build_strategy(cfg: StrategyConfig) -> Strategy:
    match cfg:
        case BuyAndHold():
            return BuyAndHoldStrategy()
        case EmaCross():
            return EmaCrossStrategy(cfg)
        case AssessmentThreshold():
            return AssessmentThresholdStrategy(cfg)
        case Rsi():
            return RsiStrategy(cfg)
        case Rebalance():
            return RebalanceStrategy(cfg)
