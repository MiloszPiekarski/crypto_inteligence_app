"""Pewność modelu na żywo (`ModelPredictor`, E19a pkt 8; audyt 13.12.2026, ustalenia 6 i 12):
zmiana świec po chwili decyzji nie zmienia pewności ani ceny i σ (punkt w czasie), kolumny
modelu po nazwach, para z niepełnymi cechami pominięta."""

from __future__ import annotations

import math
import random

import numpy as np

from goatcash.features.api import FEATURE_NAMES, InMemoryRefSource, Pair, RefBar
from goatcash.signals.api import (
    EXTRA,
    Backtest,
    BarrierSpec,
    ModelPredictor,
    SignalType,
    Status,
    fit,
)

HOUR = 3_600_000
T0 = 1_700_000_000_000 // HOUR * HOUR
N = 800
PAIRS = [Pair("BTC", "USDT"), Pair("ETH", "USDT"), Pair("SOL", "USDT")]


def _bars(seed: int, n: int = N) -> list[RefBar]:
    rng = random.Random(seed)
    price, out = 100.0, list[RefBar]()
    for i in range(n):
        o = price
        c = o * math.exp(rng.gauss(0, 0.01))
        out.append(RefBar(T0 + i * HOUR, o, max(o, c) * 1.002, min(o, c) * 0.998, c, 10.0, T0))
        price = c
    return out


def _model() -> object:
    names = (*FEATURE_NAMES, *EXTRA)
    rng = np.random.default_rng(0)
    n = 3000
    x = rng.normal(size=(n, len(names)))
    y = (rng.random(n) < 1 / (1 + np.exp(-x[:, 0]))).astype(np.int8)
    as_of = np.arange(n, dtype=np.int64) * HOUR
    return fit(x, y, as_of, as_of + HOUR, np.ones(n, dtype=bool), feature_names=names, threads=1)


TYPE = SignalType(BarrierSpec(24, 1.0), "long", Backtest(100, 0.62, 0.01, 10, 7, 0.64), Status.TEST)


def test_live_confidence_is_point_in_time_and_uses_named_columns() -> None:
    model = _model()
    data = {p: _bars(i) for i, p in enumerate(PAIRS)}
    as_of = T0 + 700 * HOUR
    pred = ModelPredictor(InMemoryRefSource(data), PAIRS, {(TYPE.key, "long"): model})  # type: ignore[dict-item]
    conf = pred.confidences(TYPE, as_of)
    market = pred.market(as_of)
    assert set(conf) == {str(p) for p in PAIRS}
    assert all(0 <= v <= 1 for v in conf.values())
    assert market["BTC/USDT"].price == data[PAIRS[0]][699].close  # świeca zamknięta w as_of
    future = {
        p: [
            b if b.ts_ms + HOUR <= as_of else RefBar(b.ts_ms, 1e6, 1e6, 1e6, 1e6, 1.0, T0)
            for b in bars
        ]
        for p, bars in data.items()
    }
    pred2 = ModelPredictor(InMemoryRefSource(future), PAIRS, {(TYPE.key, "long"): model})  # type: ignore[dict-item]
    assert pred2.confidences(TYPE, as_of) == conf
    assert pred2.market(as_of) == market
    # typ bez modelu: brak kandydatów
    short = SignalType(TYPE.spec, "short", TYPE.walk_forward, Status.TEST)
    assert pred.confidences(short, as_of) == {}


def test_pair_with_short_history_is_skipped() -> None:
    data = {PAIRS[0]: _bars(0), PAIRS[1]: _bars(1), PAIRS[2]: _bars(2, n=20)}
    pred = ModelPredictor(InMemoryRefSource(data), PAIRS, {(TYPE.key, "long"): _model()})  # type: ignore[dict-item]
    conf = pred.confidences(TYPE, T0 + 700 * HOUR)
    assert "SOL/USDT" not in conf  # 20 świec: cechy niepełne, brak pewności
    assert "SOL/USDT" not in pred.market(T0 + 700 * HOUR)
