"""Wskaźniki na wykres ceny (E12b, bramka G12p): EMA 20/50, wstęgi Bollingera, RSI 14.

- wartości referencyjne liczone niezależnie: TA-Lib (C) i przykłady policzone ręcznie,
  kryterium |nasza − wzorcowa| < 1e-9 (jak w G5p);
- zgodność z cechami `fs-1p` (jedna definicja wskaźnika w projekcie, lekcja E9):
  `ema_20_dist` = c / EMA20 − 1, `bb_pctb_20` = (c − dolna) / (górna − dolna), `rsi_14`;
- luka w świecach: wskaźniki startują od nowa, brak wartości jest jawny (None);
- krok inny niż 1 h (świece 4 h i 1 d) i dane w złej kolejności.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
import talib
from fs_helpers import T0, H, close_enough, drop_hours, gbm_bars

from goatcash.features.api import (
    IndicatorPoint,
    InMemoryRefSource,
    MarketView,
    Pair,
    indicator_series,
    pair_frame,
)

FIELDS = ("ema_20", "ema_50", "bb_middle", "bb_upper", "bb_lower", "rsi_14")
FIRST = {"ema_20": 19, "ema_50": 49, "bb_middle": 19, "bb_upper": 19, "bb_lower": 19, "rsi_14": 14}


def _closes(points: list[tuple[int, float]]) -> list[IndicatorPoint]:
    return indicator_series(points, H)


def _talib(c: np.ndarray) -> dict[str, np.ndarray]:
    upper, middle, lower = talib.BBANDS(c, 20, 2.0, 2.0)
    return {
        "ema_20": talib.EMA(c, 20),
        "ema_50": talib.EMA(c, 50),
        "bb_middle": middle,
        "bb_upper": upper,
        "bb_lower": lower,
        "rsi_14": talib.RSI(c, 14),
    }


@pytest.mark.parametrize("seed", [1, 7, 20261205])
def test_indicators_match_talib(seed: int) -> None:
    bars = gbm_bars(600, seed=seed, price=3_000.0, sigma=0.015)
    got = _closes([(b.ts_ms, b.close) for b in bars])
    ref = _talib(np.array([b.close for b in bars]))
    assert [p.ts_ms for p in got] == [b.ts_ms for b in bars]
    compared = dict.fromkeys(FIELDS, 0)
    for i, point in enumerate(got):
        for name in FIELDS:
            ours = getattr(point, name)
            theirs = float(ref[name][i])
            if i < FIRST[name]:
                assert ours is None, (name, i)
                assert math.isnan(theirs), (name, i)
            else:
                assert ours is not None, (name, i)
                assert close_enough(ours, theirs), (name, i, ours, theirs)
                compared[name] += 1
    assert compared == {name: 600 - FIRST[name] for name in FIELDS}


def test_hand_computed_values() -> None:
    # Zamknięcia 1, 2, …, 60 (co godzinę).
    got = _closes([(T0 + i * H, float(i + 1)) for i in range(60)])
    # EMA 20 startuje od SMA(1..20) = 10,5; krok: e + (c − e)·2/21 → 10,5 + (21 − 10,5)·2/21 = 11,5.
    assert got[18].ema_20 is None
    assert got[19].ema_20 == pytest.approx(10.5, abs=1e-12)
    assert got[20].ema_20 == pytest.approx(11.5, abs=1e-12)
    # Dla ciągu liniowego EMA rośnie dalej o 1 na krok: indeks 59 → 10,5 + 40 = 50,5.
    assert got[59].ema_20 == pytest.approx(50.5, abs=1e-9)
    # EMA 50 startuje od SMA(1..50) = 25,5 na indeksie 49.
    assert got[48].ema_50 is None
    assert got[49].ema_50 == pytest.approx(25.5, abs=1e-12)
    # Wstęgi na indeksie 19: SMA = 10,5; wariancja populacji 1..20 = (20² − 1)/12 = 33,25;
    # sigma = 5,766281297…; górna = 10,5 + 2·sigma, dolna = 10,5 − 2·sigma.
    sigma = math.sqrt(33.25)
    assert got[19].bb_middle == pytest.approx(10.5, abs=1e-12)
    assert got[19].bb_upper == pytest.approx(10.5 + 2 * sigma, abs=1e-9)
    assert got[19].bb_lower == pytest.approx(10.5 - 2 * sigma, abs=1e-9)
    # Same wzrosty: RSI = 100 od indeksu 14 (14 zmian).
    assert got[13].rsi_14 is None
    assert got[14].rsi_14 == pytest.approx(100.0, abs=1e-12)
    # Same spadki: RSI = 0; brak ruchu: stan neutralny 50 (reguła fs-1p).
    down = _closes([(T0 + i * H, 100.0 - i) for i in range(20)])
    assert down[14].rsi_14 == pytest.approx(0.0, abs=1e-12)
    flat = _closes([(T0 + i * H, 100.0) for i in range(25)])
    assert flat[14].rsi_14 == pytest.approx(50.0, abs=1e-12)
    assert flat[19].bb_upper == pytest.approx(100.0, abs=1e-12)
    assert flat[19].bb_lower == pytest.approx(100.0, abs=1e-12)


def test_indicators_agree_with_fs1p_features() -> None:
    bars = gbm_bars(400, seed=11, price=250.0, sigma=0.02)
    pair = Pair("X", "USDT")
    frame = pair_frame(MarketView(InMemoryRefSource({pair: bars}), bars[-1].ts_ms + H), pair)
    features = {int(r["as_of"]) - H: r for r in frame.iter_rows(named=True)}
    checked = 0
    for bar, point in zip(bars, _closes([(b.ts_ms, b.close) for b in bars]), strict=True):
        row = features[bar.ts_ms]
        if point.ema_20 is not None:
            assert close_enough(bar.close / point.ema_20 - 1.0, float(row["ema_20_dist"]))
        if point.bb_upper is not None and point.bb_lower is not None:
            pctb = (bar.close - point.bb_lower) / (point.bb_upper - point.bb_lower)
            assert close_enough(pctb, float(row["bb_pctb_20"]))
            assert point.bb_middle is not None
            width = (point.bb_upper - point.bb_lower) / point.bb_middle
            assert close_enough(width, float(row["bb_width_20"]))
        if point.rsi_14 is not None:
            assert close_enough(point.rsi_14, float(row["rsi_14"]))
            checked += 1
    assert checked == 400 - 14


def test_gap_restarts_indicators_and_missing_is_explicit() -> None:
    bars = gbm_bars(300, seed=3)
    with_gap = drop_hours(bars, [150, 151])
    got = {p.ts_ms: p for p in _closes([(b.ts_ms, b.close) for b in with_gap])}
    assert T0 + 150 * H not in got  # brakującej świecy nie dorabiamy
    after = [b for b in with_gap if b.ts_ms >= T0 + 152 * H]
    alone = _closes([(b.ts_ms, b.close) for b in after])
    for k, point in enumerate(alone):
        assert got[point.ts_ms] == point, k  # odcinek po luce = seria liczona od nowa
    # pierwsza świeca po luce: żadnej wartości (nie ciągniemy EMA przez lukę)
    first = got[T0 + 152 * H]
    assert [getattr(first, n) for n in FIELDS] == [None] * len(FIELDS)
    assert got[T0 + (152 + 18) * H].ema_20 is None
    assert got[T0 + (152 + 19) * H].ema_20 is not None
    # przed luką bez zmian względem serii bez luki
    full = {p.ts_ms: p for p in _closes([(b.ts_ms, b.close) for b in bars])}
    assert got[T0 + 149 * H] == full[T0 + 149 * H]
    assert got[T0 + 200 * H].ema_50 is None
    assert full[T0 + 200 * H].ema_50 is not None


@pytest.mark.parametrize("hours", [4, 24])
def test_step_of_timeframe(hours: int) -> None:
    step = hours * H
    closes = [100.0 + math.sin(i / 3.0) * 5 + i * 0.1 for i in range(120)]
    points = [(T0 + i * step, c) for i, c in enumerate(closes)]
    got = indicator_series(points, step)
    ref = _talib(np.array(closes))
    for name in FIELDS:
        assert close_enough(getattr(got[-1], name), float(ref[name][-1])), name
    # te same świece z krokiem 1 h to 120 osobnych odcinków: żadnej wartości
    if hours > 1:
        assert all(p.ema_20 is None and p.rsi_14 is None for p in indicator_series(points, H))


def test_empty_and_unsorted_input() -> None:
    assert indicator_series([], H) == []
    with pytest.raises(ValueError, match="rosnąco"):
        indicator_series([(T0 + H, 1.0), (T0, 2.0)], H)
    with pytest.raises(ValueError, match="rosnąco"):
        indicator_series([(T0, 1.0), (T0, 2.0)], H)
