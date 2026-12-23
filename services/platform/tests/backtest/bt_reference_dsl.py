"""Niezależne przeliczenie strategii pełnego DSL (E11, bramka G11; rozmowa 06).

Napisane osobno od silnika (bez kodu modułu `backtest`):

- wskaźniki z TA-Lib (EMA, RSI; biblioteka C), sygnały liczone na całych kolumnach z góry
  (decyzja na otwarciu świecy k z danych do k − 1);
- wypełnienie do udziału kapitału rozwiązywane **bisekcją** warunku „po wypełnieniu
  ilość · cena = udział · kapitał” (silnik rozwiązuje go wzorem zamkniętym), na liczbach
  `float` z tolerancją 1e-13 względnie;
- reguły wyjść zapisane wprost z karty E11: najpierw SL albo trailing stop, potem TP, potem
  likwidacja pozycji krótkiej (kapitał przy high ≤ 0; potem bez handlu); po wyjściu przez SL,
  TP, trailing albo czas ponowne wejście w tym samym kierunku dopiero po innym sygnale.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import talib

from goatcash.features.api import RefBar

H = 3_600_000


@dataclass(frozen=True)
class DslTrade:
    entry_bar_ms: int
    exit_bar_ms: int
    reason: str
    side: str
    pnl: float


def ema_signals(closes: list[float], fast: int, slow: int) -> list[str | None]:
    """Sygnał po zamknięciu świecy j: "up" (przecięcie od dołu), "down" albo None."""
    arr = np.array(closes, dtype=float)
    f, s = talib.EMA(arr, timeperiod=fast), talib.EMA(arr, timeperiod=slow)
    out: list[str | None] = [None] * len(closes)
    for j in range(1, len(closes)):
        if any(math.isnan(v) for v in (f[j - 1], s[j - 1], f[j], s[j])):
            continue
        if f[j - 1] <= s[j - 1] and f[j] > s[j]:
            out[j] = "up"
        elif f[j - 1] >= s[j - 1] and f[j] < s[j]:
            out[j] = "down"
    return out


def rsi_signals(closes: list[float], period: int, low: float, high: float) -> list[str | None]:
    r = talib.RSI(np.array(closes, dtype=float), timeperiod=period)
    out: list[str | None] = [None] * len(closes)
    for j, v in enumerate(r):
        if math.isnan(v):
            continue
        out[j] = "up" if v <= low else "down" if v >= high else None
    return out


def to_target(sig: str | None, direction: str) -> str | None:
    if sig is None:
        return None
    if sig == "up":
        return "flat" if direction == "short" else "long"
    return "flat" if direction == "long" else "short"


class _Account:
    def __init__(self, capital: float, fee: float, slip: float) -> None:
        self.cash, self.q, self.fee, self.slip = capital, 0.0, fee, slip
        self.bought = self.sold = 0.0

    def trade(self, dq: float, p: float) -> None:
        if dq > 0:
            cost = dq * p * (1 + self.slip) * (1 + self.fee)
            self.cash -= cost
            self.bought += cost
        elif dq < 0:
            got = -dq * p * (1 - self.slip) * (1 - self.fee)
            self.cash += got
            self.sold += got
        self.q += dq

    def fill_to(self, w: float, p: float) -> None:
        """Bisekcja: dq, po którym (q + dq)·p = w·(gotówka po wypełnieniu + (q + dq)·p)."""

        def gap(dq: float) -> float:
            c = self.cash
            if dq > 0:
                c -= dq * p * (1 + self.slip) * (1 + self.fee)
            else:
                c += -dq * p * (1 - self.slip) * (1 - self.fee)
            qq = self.q + dq
            return qq * p - w * (c + qq * p)

        span = abs(self.q) + 4 * abs(self.cash) / p + 1.0
        lo, hi = -span, span  # gap rośnie z dq
        for _ in range(400):
            mid = (lo + hi) / 2
            if gap(mid) < 0:
                lo = mid
            else:
                hi = mid
            if hi - lo <= 1e-13 * span:
                break
        self.trade((lo + hi) / 2, p)


def reference_dsl(  # noqa: PLR0912, PLR0913, PLR0915 (przeliczenie w jednym miejscu)
    bars: list[RefBar],
    *,
    start_ms: int,
    end_ms: int,
    history_bars: int,
    wanted: list[str | None] | None = None,
    rebalance: tuple[float, int, float] | None = None,
    fraction: float = 1.0,
    stop_loss: float | None = None,
    take_profit: float | None = None,
    trailing: float | None = None,
    max_hold_hours: int | None = None,
    max_drawdown_stop: float | None = None,
    fee: float = 0.001,
    slip: float = 0.0005,
    capital: float = 10_000.0,
) -> tuple[list[DslTrade], float]:
    """Transakcje i kapitał końcowy. `wanted[k]` = pozycja docelowa sygnału po zamknięciu
    świecy k (dla wierszy od `start − history_bars`); `rebalance` = (udział, co ile h, band)."""
    rows = [b for b in bars if start_ms - history_bars * H <= b.ts_ms < end_ms]
    first = next(i for i, b in enumerate(rows) if b.ts_ms >= start_ms)
    acc = _Account(capital, fee, slip)
    trades: list[DslTrade] = []
    side: str | None = None
    entry = 0
    lv: dict[str, float | None] = {"stop": None, "take": None}  # poziomy SL i TP
    extreme = 0.0
    blocked: str | None = None
    due: int | None = None
    halted = False
    eq_prev = peak = capital

    def close(ms: int, price: float, reason: str) -> None:
        """Zamknięcie; kapitał przy cenie zamknięcia ≤ 0 (tylko krótka) = likwidacja:
        kapitał 0, koniec handlu."""
        nonlocal side, halted
        if acc.q < 0 and acc.cash + acc.q * price * (1 + slip) * (1 + fee) <= 0:
            reason = "liquidation"
        acc.trade(-acc.q, price)
        trades.append(DslTrade(entry, ms, reason, side or "", acc.sold - acc.bought))
        acc.bought = acc.sold = 0.0
        side = None
        if acc.cash <= 0:
            acc.cash = 0.0
            halted = True

    def cur() -> str | None:  # strona pozycji (zmieniana przez close/open_)
        return side

    def open_(s: str, w: float, ms: int, o: float) -> None:
        nonlocal side, entry, extreme
        side, entry, extreme = s, ms, o
        sg = 1 if s == "long" else -1
        lv["stop"] = None if stop_loss is None else o * (1 - sg * stop_loss)
        lv["take"] = None if take_profit is None else o * (1 + sg * take_profit)
        acc.fill_to(sg * w, o)

    for k in range(first, len(rows)):
        b = rows[k]
        t, o = b.ts_ms, b.open
        peak = max(peak, eq_prev)
        if (
            not halted
            and max_drawdown_stop is not None
            and eq_prev <= peak * (1 - max_drawdown_stop)
        ):
            halted = True
            if side is not None:
                close(t, o, "drawdown_stop")
        if side is not None and max_hold_hours is not None and t - entry >= max_hold_hours * H:
            blocked = side
            close(t, o, "time_limit")
        if rebalance is not None:
            w_target, every, band = rebalance
            if not halted and (due is None or t >= due):
                due = t + every * H
                w_now = acc.q * rows[k - 1].close / eq_prev if k > 0 else 0.0
                if abs(w_now - w_target) > band:
                    if side is None:
                        open_("long", w_target, t, o)
                    else:
                        acc.fill_to(w_target, o)
        else:
            assert wanted is not None
            target = wanted[k - 1] if k > 0 and not halted else None
            if target is not None and target == blocked:
                target = None
            elif target is not None:
                blocked = None
            if target is not None:
                want = None if target == "flat" else target
                if side is not None and side != want:
                    close(t, o, "signal")
                if want is not None and side is None and not halted:
                    open_(want, fraction, t, o)
        stop, take = lv["stop"], lv["take"]
        now = cur()
        if now == "long":
            tr = None if trailing is None else extreme * (1 - trailing)
            lvl = [x for x in (stop, tr) if x is not None]
            st = max(lvl) if lvl else None
            if st is not None and b.low <= st:
                why = "stop_loss" if st == stop else "trailing_stop"
                close(t, min(o, st), why)
                blocked = "long"
            elif take is not None and b.high >= take:
                close(t, take, "take_profit")
                blocked = "long"
            else:
                extreme = max(extreme, b.high)
        elif now == "short":
            # poziomy straty rosnąco (pierwszy dotknięty przy wzroście ceny); likwidacja tam,
            # gdzie gotówka po odkupieniu (z kosztami) spada do zera; najpierw strata, potem TP
            liq = acc.cash / (-acc.q * (1 + slip) * (1 + fee))  # gotówka po odkupieniu = 0
            losses = [(liq, 1, "liquidation")]
            if stop is not None:
                losses.append((stop, 0, "stop_loss"))
            if trailing is not None:
                losses.append((extreme * (1 + trailing), 0, "trailing_stop"))
            level, _, why = min(losses, key=lambda x: (x[0], x[1], x[2] != "stop_loss"))
            if b.high >= level:
                close(t, max(o, level), why)
                if why != "liquidation":
                    blocked = "short"
            elif take is not None and b.low <= take:
                close(t, take, "take_profit")
                blocked = "short"
            else:
                extreme = min(extreme, b.low)
        eq_prev = acc.cash + acc.q * b.close
    if side is not None:
        close(rows[-1].ts_ms, rows[-1].close, "end_of_test")
    return trades, acc.cash
