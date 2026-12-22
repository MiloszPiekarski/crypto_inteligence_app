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

from collections import deque
from dataclasses import dataclass, field
from decimal import Decimal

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
) -> bool:
    """Wejście z OCO (stop i cel); bez wejścia, gdy któraś cena wyjścia nie jest dodatnia.

    Przy wybiciu w dół o zakresie większym niż połowa ceny (pierwsze minuty notowań, krach)
    cel 2 R wypada poniżej zera: takiego układu nie da się zagrać, więc go pomijamy zamiast
    przerywać przebieg (lab-report 50969477445, 22.12.2026)."""
    if stop <= 0 or target <= 0:
        return False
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
    return True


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


class Extreme:
    """Maksimum (albo minimum) ostatnich `size` wartości: kolejka monotoniczna, O(1) średnio."""

    def __init__(self, size: int, *, largest: bool) -> None:
        self.size = size
        self.largest = largest
        self.items: deque[tuple[int, Decimal]] = deque()
        self.count = 0

    def push(self, value: Decimal) -> None:
        while self.items and (
            value >= self.items[-1][1] if self.largest else value <= self.items[-1][1]
        ):
            self.items.pop()
        self.items.append((self.count, value))
        self.count += 1
        while self.items[0][0] <= self.count - 1 - self.size:
            self.items.popleft()

    @property
    def full(self) -> bool:
        return self.count >= self.size

    @property
    def value(self) -> Decimal:
        return self.items[0][1]


class RollingWindow:
    """Suma, średnia i odchylenie populacyjne ostatnich `size` wartości.

    Sumy wartości i kwadratów w `Decimal`: ceny giełd mają kilka cyfr znaczących, więc obie
    sumy są dokładne (bez odejmowania wielkich liczb zmiennoprzecinkowych przy wariancji);
    zaokrąglenie tylko przy dzieleniu (28 cyfr)."""

    def __init__(self, size: int) -> None:
        self.size = size
        self.values: deque[Decimal] = deque()
        self.total = ZERO
        self.squares = ZERO

    def push(self, value: Decimal) -> None:
        self.values.append(value)
        self.total += value
        self.squares += value * value
        if len(self.values) > self.size:
            old = self.values.popleft()
            self.total -= old
            self.squares -= old * old

    @property
    def full(self) -> bool:
        return len(self.values) == self.size

    def mean_std(self) -> tuple[float, float]:
        n = len(self.values)
        mean = self.total / n
        var = self.squares / n - mean * mean
        return float(mean), float(var.sqrt()) if var > 0 else 0.0


@dataclass(slots=True)
class TrendBreakout:
    instrument: Instrument
    risk: Decimal
    lookback: int = 240
    trend: int = 1440
    target_r: Decimal = Decimal(2)
    max_bars: int = 720
    state: _State = field(default_factory=_State)
    n: int = 0
    _high: Extreme | None = None
    _low: Extreme | None = None
    _closes: RollingWindow | None = None

    def on_event(self, event: Event, ctx: Context) -> None:
        if not isinstance(event, Bar) or event.instrument != self.instrument:
            return
        if self._high is None or self._low is None or self._closes is None:
            self._high = Extreme(self.lookback, largest=True)
            self._low = Extreme(self.lookback, largest=False)
            self._closes = RollingWindow(self.trend)
        self.n += 1
        self._closes.push(event.close)
        ready = self._high.full and self._closes.full
        high, low = (self._high.value, self._low.value) if ready else (ZERO, ZERO)
        self._high.push(event.high)  # okno wybicia: poprzednie minuty, bez bieżącej
        self._low.push(event.low)
        if _manage(ctx, self.instrument, self.state, self.n, self.max_bars) or not ready:
            return
        mean = self._closes.total / self.trend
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
        if _bracket(ctx, self.instrument, long, self.risk / dist, stop, target, self.state):
            self.state.opened_bar = self.n


@dataclass(slots=True)
class MeanReversion:
    instrument: Instrument
    risk: Decimal
    lookback: int = 240
    entry_z: float = 2.5
    stop_z: float = 1.5
    max_bars: int = 240
    state: _State = field(default_factory=_State)
    n: int = 0
    _closes: RollingWindow | None = None

    def on_event(self, event: Event, ctx: Context) -> None:
        if not isinstance(event, Bar) or event.instrument != self.instrument:
            return
        if self._closes is None:
            self._closes = RollingWindow(self.lookback)
        self.n += 1
        self._closes.push(event.close)
        if _manage(ctx, self.instrument, self.state, self.n, self.max_bars):
            return
        if not self._closes.full:
            return
        mean, sd = self._closes.mean_std()
        if sd <= 0:
            return
        z = (float(event.close) - mean) / sd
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
        if offset <= 0:
            return
        if _bracket(ctx, self.instrument, long, self.risk / offset, stop, target, self.state):
            self.state.opened_bar = self.n
