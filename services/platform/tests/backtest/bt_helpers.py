"""Pomocnicze dane i niezależne przeliczenie strategii referencyjnych (E11, bramka G11p).

`reference_run` to przeliczenie „arkuszowe”, napisane osobno od silnika: EMA z TA-Lib
(biblioteka C, inna implementacja niż EMA przyrostowa strategii i EMA cech `fs-1p`), sygnały
liczone na całych kolumnach z góry (świece do k − 1 włącznie dla decyzji na otwarciu
świecy k), kwoty w ułamkach dokładnych (`Fraction`), bez użycia kodu modułu `backtest`.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from fractions import Fraction

import numpy as np
import talib

from goatcash.features.api import InMemoryRefSource, Pair, RefBar

H = 3_600_000
T0 = 1_672_531_200_000  # 2023-01-01 00:00 UTC
PAIR = Pair("BTC", "USDT")


def random_bars(  # noqa: PLR0913 (parametry danych syntetycznych jawnie)
    seed: int,
    n: int,
    *,
    start_ms: int = T0,
    vol: float = 0.01,
    drift: float = 0.0,
    wick: float = 0.004,
    gaps: tuple[int, ...] = (),
) -> list[RefBar]:
    """Losowe świece 1 h (geometryczny ruch Browna); `gaps` = indeksy świec pominiętych."""
    rnd = random.Random(seed)
    out: list[RefBar] = []
    price = 100.0
    for i in range(n):
        o = price * math.exp(rnd.gauss(0, vol / 4))  # luka między zamknięciem a otwarciem
        c = o * math.exp(rnd.gauss(drift, vol))
        hi = max(o, c) * (1 + abs(rnd.gauss(0, wick)))
        lo = min(o, c) * (1 - abs(rnd.gauss(0, wick)))
        ts = start_ms + i * H
        if i not in gaps:
            out.append(RefBar(ts, o, hi, lo, c, 1.0 + i % 7, ts + H))
        price = c
    return out


def source(bars: list[RefBar]) -> InMemoryRefSource:
    return InMemoryRefSource({PAIR: bars})


@dataclass(frozen=True)
class RefTrade:
    entry_bar_ms: int
    entry_price: Fraction
    exit_bar_ms: int
    exit_price: Fraction
    reason: str
    pnl: Fraction


def _signals(closes: list[float], fast: int, slow: int) -> list[str | None]:
    """Sygnał po zamknięciu świecy j (do decyzji na otwarciu j + 1): przecięcie EMA z TA-Lib."""
    arr = np.array(closes, dtype=float)
    f = talib.EMA(arr, timeperiod=fast)
    s = talib.EMA(arr, timeperiod=slow)
    out: list[str | None] = [None] * len(closes)
    for j in range(1, len(closes)):
        if any(math.isnan(v) for v in (f[j - 1], s[j - 1], f[j], s[j])):
            continue
        if f[j - 1] <= s[j - 1] and f[j] > s[j]:
            out[j] = "long"
        elif f[j - 1] >= s[j - 1] and f[j] < s[j]:
            out[j] = "flat"
    return out


def reference_run(  # noqa: PLR0913 (przeliczenie krok po kroku w jednym miejscu)
    bars: list[RefBar],
    *,
    start_ms: int,
    end_ms: int,
    kind: str,
    fast: int = 12,
    slow: int = 26,
    stop_loss: float | None = None,
    take_profit: float | None = None,
    fee: float = 0.001,
    slip: float = 0.0005,
    capital: float = 10_000.0,
) -> tuple[list[RefTrade], Fraction]:
    """Transakcje i kapitał końcowy strategii referencyjnej (dane bez luk)."""
    history = start_ms - (10 * slow * H if kind == "ema_cross" else 0)
    rows = [b for b in bars if history <= b.ts_ms < end_ms]
    first = next(i for i, b in enumerate(rows) if b.ts_ms >= start_ms)
    if kind == "ema_cross":
        sig = _signals([b.close for b in rows], fast, slow)
        wanted = [None, *sig[:-1]]  # decyzja na otwarciu k = sygnał po zamknięciu k − 1
    else:
        wanted = ["long"] * len(rows)
    one = Fraction(1)
    fee_f, slip_f = Fraction(fee), Fraction(slip)
    cash = Fraction(capital)
    qty = Fraction(0)
    trades: list[RefTrade] = []
    entry_bar = 0
    entry_price = cost = Fraction(0)
    sl = tp = None

    def leave(bar_ms: int, price: Fraction, reason: str) -> Fraction:
        proceeds = qty * price * (one - slip_f) * (one - fee_f)
        trades.append(RefTrade(entry_bar, entry_price, bar_ms, price, reason, proceeds - cost))
        return proceeds

    for k in range(first, len(rows)):
        b = rows[k]
        o, h, lo = Fraction(b.open), Fraction(b.high), Fraction(b.low)
        if wanted[k] == "long" and qty == 0:
            entry_bar, entry_price, cost = b.ts_ms, o, cash
            qty = cash / (o * (one + slip_f) * (one + fee_f))
            cash = Fraction(0)
            sl = None if stop_loss is None else o * (one - Fraction(stop_loss))
            tp = None if take_profit is None else o * (one + Fraction(take_profit))
        elif wanted[k] == "flat" and qty > 0:
            cash += leave(b.ts_ms, o, "signal")
            qty = Fraction(0)
        if qty > 0:
            if sl is not None and lo <= sl:
                cash += leave(b.ts_ms, min(o, sl), "stop_loss")
                qty = Fraction(0)
            elif tp is not None and h >= tp:
                cash += leave(b.ts_ms, tp, "take_profit")
                qty = Fraction(0)
    if qty > 0:
        last = rows[-1]
        cash += leave(last.ts_ms, Fraction(last.close), "end_of_test")
    return trades, cash
