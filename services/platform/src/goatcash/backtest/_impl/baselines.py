"""Dwie strategie odniesienia bez ML (krok M2, karta M2 pkt 4): punkt odniesienia dla M3.

Obie działają na zdarzeniach silnika minutowego (`EventStrategy`), widzą tylko świece znane do
chwili decyzji, ryzykują stałą kwotę `risk` (1 R) na transakcję i wchodzą zleceniem market
z parą OCO: stop (−1 R) i limit zysku (+`target_r` R); po `max_bars` minutach bez wyjścia
zamykają pozycję zleceniem market. Kierunek short tylko na kontraktach.

- **Wybicie z konsolidacji zgodne z trendem:** zamknięcie powyżej najwyższego szczytu
  `lookback` poprzednich minut, a średnia `trend` minut rośnie (zamknięcie > średnia);
  stop pod najniższym dołkiem okna. Short symetrycznie.
- **Powrót do średniej:** z-score zamknięcia względem średniej i odchylenia `lookback`
  minut poniżej `−entry_z` (long) albo powyżej `entry_z` (short); stop o `stop_z` odchyleń
  dalej, cel: średnia (limit), więc `target_r` wynika z odległości.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from statistics import fmean, pstdev

from goatcash.backtest._impl.minute_engine import Bar, Context, Event, Order
from goatcash.bot_core.api import Instrument

ZERO = Decimal(0)


@dataclass(slots=True)
class _State:
    opened_bar: int | None = None
    oco: int = 0
    exit_ids: list[int] = field(default_factory=list[int])


def _bracket(  # noqa: PLR0913, PLR0917
    ctx: Context,
    inst: Instrument,
    long: bool,
    qty: Decimal,
    stop: Decimal,
    target: Decimal,
    state: _State,
) -> None:
    state.oco += 1
    group = f"{inst.symbol}-{state.oco}"
    entry_side = "buy" if long else "sell"
    exit_side = "sell" if long else "buy"
    ctx.submit(Order(inst, entry_side, "market", qty, tag="wejście"))
    state.exit_ids = [
        ctx.submit(
            Order(inst, exit_side, "stop", qty, stop, oco=group, reduce_only=True, tag="stop")
        ),
        ctx.submit(
            Order(inst, exit_side, "limit", qty, target, oco=group, reduce_only=True, tag="cel")
        ),
    ]


def _manage(ctx: Context, inst: Instrument, state: _State, n: int, max_bars: int) -> bool:
    """Zwraca prawdę, gdy strategia jest zajęta (pozycja albo zlecenia w toku)."""
    pos = ctx.position(inst)
    if pos == 0 and state.opened_bar is not None and not _entry_pending(ctx, inst):
        for order_id in state.exit_ids:  # pozycja zamknięta: resztki zleceń precz
            ctx.cancel(order_id)
        state.opened_bar = None
        state.exit_ids = []
    if state.opened_bar is None:
        return bool(ctx.open_orders())
    if pos != 0 and n - state.opened_bar >= max_bars:
        for order_id in state.exit_ids:
            ctx.cancel(order_id)
        state.exit_ids = []
        side = "sell" if pos > 0 else "buy"
        ctx.submit(Order(inst, side, "market", abs(pos), reduce_only=True, tag="czas"))
        state.opened_bar = n  # czekamy na wypełnienie zamknięcia
    return True


def _entry_pending(ctx: Context, inst: Instrument) -> bool:
    return any(o.instrument == inst and o.kind == "market" for _, o in ctx.open_orders())


@dataclass(slots=True)
class TrendBreakout:
    instrument: Instrument
    risk: Decimal
    lookback: int = 240
    trend: int = 1440
    target_r: Decimal = Decimal(2)
    max_bars: int = 720
    state: _State = field(default_factory=_State)

    def on_event(self, event: Event, ctx: Context) -> None:
        if not isinstance(event, Bar) or event.instrument != self.instrument:
            return
        bars = ctx.bars(self.instrument)
        n = len(bars)
        if _manage(ctx, self.instrument, self.state, n, self.max_bars):
            return
        if n < max(self.lookback, self.trend) + 1:
            return
        window = bars[-self.lookback - 1 : -1]
        high = max(b.high for b in window)
        low = min(b.low for b in window)
        mean = sum((b.close for b in bars[-self.trend :]), ZERO) / self.trend
        close = event.close
        perp = self.instrument.market == "perp"
        if close > high and close > mean:
            long, stop = True, low
        elif perp and close < low and close < mean:
            long, stop = False, high
        else:
            return
        dist = abs(close - stop)
        if dist <= 0:
            return
        target = close + dist * self.target_r if long else close - dist * self.target_r
        _bracket(ctx, self.instrument, long, self.risk / dist, stop, target, self.state)
        self.state.opened_bar = n


@dataclass(slots=True)
class MeanReversion:
    instrument: Instrument
    risk: Decimal
    lookback: int = 240
    entry_z: float = 2.5
    stop_z: float = 1.5
    max_bars: int = 240
    state: _State = field(default_factory=_State)

    def on_event(self, event: Event, ctx: Context) -> None:
        if not isinstance(event, Bar) or event.instrument != self.instrument:
            return
        bars = ctx.bars(self.instrument)
        n = len(bars)
        if _manage(ctx, self.instrument, self.state, n, self.max_bars):
            return
        if n < self.lookback:
            return
        closes = [float(b.close) for b in bars[-self.lookback :]]
        mean, sd = fmean(closes), pstdev(closes)
        if sd <= 0:
            return
        z = (closes[-1] - mean) / sd
        perp = self.instrument.market == "perp"
        if z <= -self.entry_z:
            long = True
        elif perp and z >= self.entry_z:
            long = False
        else:
            return
        close = event.close
        offset = Decimal(str(round(self.stop_z * sd, 12)))
        stop = close - offset if long else close + offset
        target = Decimal(str(round(mean, 12)))
        if stop <= 0 or offset <= 0:
            return
        _bracket(ctx, self.instrument, long, self.risk / offset, stop, target, self.state)
        self.state.opened_bar = n
