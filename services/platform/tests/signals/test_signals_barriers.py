"""G19a: etykieta trzech barier = niezależne przeliczenie świeca po świecy (ADR-0011, E19a pkt 1).

Wzorzec liczony w czystym Pythonie (`statistics.stdev`, `math`), pętla po każdej świecy
decyzji i każdej świecy horyzontu; porównanie z wektorową implementacją na losowych seriach
(Hypothesis), w tym świece dotykające obu barier (= stop) i brak dotknięcia (koniec czasu).
"""

from __future__ import annotations

import math
import statistics

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.signals.api import (
    HOUR_MS,
    ROUND_TRIP_COST,
    SL,
    TIME,
    TP,
    UNKNOWN,
    VOL_WINDOW,
    BarrierSpec,
    Side,
    calendar_month,
    hourly_sigma,
    label,
)

T0 = 1_700_000_000_000 - 1_700_000_000_000 % HOUR_MS


def reference(
    ohlc: list[tuple[float, float, float, float]], spec: BarrierSpec, side: Side
) -> list[tuple[int, float | None, int]]:
    """(wynik, netto, indeks wyjścia) dla każdej świecy, świeca po świecy."""
    closes = [c for _, _, _, c in ohlc]
    out: list[tuple[int, float | None, int]] = []
    for i in range(len(ohlc)):
        if i < VOL_WINDOW or i + spec.hours >= len(ohlc):
            out.append((UNKNOWN, None, -1))
            continue
        rets = [math.log(closes[j] / closes[j - 1]) for j in range(i - VOL_WINDOW + 1, i + 1)]
        d = spec.k * statistics.stdev(rets) * math.sqrt(spec.hours)
        entry = ohlc[i + 1][0]
        sign = 1 if side == "long" else -1
        tp, sl = entry * math.exp(sign * d), entry * math.exp(-sign * d)
        result: tuple[int, float, int] | None = None
        for j in range(i + 1, i + spec.hours + 1):
            op, hi, lo, _ = ohlc[j]
            hit_sl = lo <= sl if side == "long" else hi >= sl
            hit_tp = hi >= tp if side == "long" else lo <= tp
            if hit_sl:
                # luka przez stop: wyjście po otwarciu, jeśli jest gorsze niż stop
                px = min(op, sl) if side == "long" else max(op, sl)
                result = (SL, px, j)
                break
            if hit_tp:
                result = (TP, tp, j)
                break
        if result is None:
            result = (TIME, closes[i + spec.hours], i + spec.hours)
        kind, px, j = result
        out.append((kind, sign * math.log(px / entry) - ROUND_TRIP_COST, j))
    return out


Ohlc = tuple[float, float, float, float]


def random_ohlc(seed: int, n: int, vol: float) -> list[Ohlc]:
    rng = np.random.default_rng(seed)
    price = 100.0
    rows: list[Ohlc] = []
    for _ in range(n):
        o = price
        c = o * math.exp(rng.normal(0, vol))
        hi = max(o, c) * math.exp(abs(rng.normal(0, vol)))
        lo = min(o, c) * math.exp(-abs(rng.normal(0, vol)))
        rows.append((o, hi, lo, c))
        price = c * math.exp(rng.normal(0, vol / 10))  # luka między zamknięciem a otwarciem
    return rows


def arrays(rows: list[tuple[float, float, float, float]]):
    a = np.array(rows, dtype=np.float64)
    ts = T0 + np.arange(len(rows), dtype=np.int64) * HOUR_MS
    return ts, a[:, 0], a[:, 1], a[:, 2], a[:, 3]


@settings(max_examples=60, deadline=None)
@given(
    seed=st.integers(0, 10_000),
    hours=st.integers(1, 30),
    k=st.sampled_from([0.25, 0.5, 1.0, 1.5]),
    side=st.sampled_from(["long", "short"]),
    vol=st.sampled_from([0.002, 0.01, 0.03]),
)
def test_labels_match_candle_by_candle_reference(
    seed: int, hours: int, k: float, side: Side, vol: float
) -> None:
    rows = random_ohlc(seed, VOL_WINDOW + 80, vol)
    spec = BarrierSpec(hours, k)
    ts, o, h, lo, c = arrays(rows)
    got = label(ts, o, h, lo, c, spec=spec, side=side)
    want = reference(rows, spec, side)
    for i, (kind, net, j) in enumerate(want):
        assert got.outcome[i] == kind, i
        assert got.exit_idx[i] == j, i
        if net is None:
            assert math.isnan(got.net[i])
            assert got.known_ms[i] == -1
        else:
            assert got.net[i] == pytest.approx(net, abs=1e-12)
            assert got.known_ms[i] == ts[j] + HOUR_MS


def test_candle_touching_both_barriers_counts_as_stop() -> None:
    rows = [
        (100.0, 100.0, 100.0, 100.0 * math.exp(0.01 * ((-1) ** i))) for i in range(VOL_WINDOW + 1)
    ]
    rows.append((100.0, 1000.0, 1.0, 100.0))  # świeca wejścia dotyka obu barier
    rows += [(100.0, 100.0, 100.0, 100.0)] * 5
    ts, o, h, lo, c = arrays(rows)
    for side in ("long", "short"):
        got = label(ts, o, h, lo, c, spec=BarrierSpec(3, 1.0), side=side)
        assert got.outcome[VOL_WINDOW] == SL
        assert got.net[VOL_WINDOW] < 0


def test_flat_market_times_out_at_horizon_close() -> None:
    rows = [
        (100.0, 100.0, 100.0, 100.0 * math.exp(0.01 * ((-1) ** i))) for i in range(VOL_WINDOW + 10)
    ]
    ts, o, h, lo, c = arrays(rows)
    got = label(ts, o, h, lo, c, spec=BarrierSpec(4, 2.0), side="long")
    i = VOL_WINDOW
    assert got.outcome[i] == TIME
    assert got.exit_idx[i] == i + 4


def test_future_candles_do_not_change_past_labels_known_earlier() -> None:
    """Brak zaglądania w przyszłość: zmiana świec po chwili, w której etykieta jest znana,
    nie zmienia etykiety; σ w T nie zależy od świec po T."""
    rows = random_ohlc(7, VOL_WINDOW + 120, 0.01)
    ts, o, h, lo, c = arrays(rows)
    spec = BarrierSpec(12, 1.0)
    base = label(ts, o, h, lo, c, spec=spec, side="long")
    sig = hourly_sigma(c)
    cut = VOL_WINDOW + 60
    c2, h2, lo2, o2 = c.copy(), h.copy(), lo.copy(), o.copy()
    c2[cut:] *= 3.0
    h2[cut:] *= 3.0
    lo2[cut:] *= 3.0
    o2[cut:] *= 3.0
    other = label(ts, o2, h2, lo2, c2, spec=spec, side="long")
    assert np.array_equal(hourly_sigma(c2)[:cut], sig[:cut], equal_nan=True)
    known_before = (base.known_ms > 0) & (base.exit_idx < cut)
    assert known_before.sum() > 10
    assert np.array_equal(base.outcome[known_before], other.outcome[known_before])
    assert np.array_equal(base.net[known_before], other.net[known_before])


def test_gap_in_candles_rejected() -> None:
    rows = random_ohlc(1, VOL_WINDOW + 10, 0.01)
    ts, o, h, lo, c = arrays(rows)
    ts[50] += HOUR_MS
    with pytest.raises(ValueError, match="nieciągła"):
        label(ts, o, h, lo, c, spec=BarrierSpec(4, 1.0), side="long")


def test_spec_validation() -> None:
    with pytest.raises(ValueError, match="horyzont"):
        BarrierSpec(0, 1.0)
    with pytest.raises(ValueError, match="horyzont"):
        BarrierSpec(4, 0.0)
    assert BarrierSpec(24, 0.5).key == "H24_k0.5"


@pytest.mark.parametrize("side", ["long", "short"])
def test_gap_through_stop_exits_at_open(side: Side) -> None:
    """Świeca otwierająca się za stopem: wyjście po otwarciu (gorzej niż stop; audyt D8)."""
    rows: list[Ohlc] = [(100.0, 100.2, 99.8, 100.0 * math.exp(0.001 * (-1) ** i))
                        for i in range(VOL_WINDOW + 1)]  # fmt: skip
    gap = 0.9 if side == "long" else 1.1
    rows += [(100.0, 100.1, 99.9, 100.0), (100.0 * gap, 100.0 * gap, 100.0 * gap, 100.0 * gap)]
    rows += [(100.0, 100.1, 99.9, 100.0)] * 3
    ts, o, h, lo, c = arrays(rows)
    got = label(ts, o, h, lo, c, spec=BarrierSpec(4, 1.0), side=side)
    i = VOL_WINDOW
    sign = 1 if side == "long" else -1
    assert got.outcome[i] == SL
    assert got.exit_idx[i] == i + 2
    assert got.net[i] == pytest.approx(sign * math.log(gap) - ROUND_TRIP_COST, abs=1e-12)


def test_calendar_month_groups_by_utc_calendar() -> None:
    """Audyt D3: miesiące kalendarzowe UTC, nie przedziały 30-dniowe od epoki."""
    jan31 = 1_738_281_600_000  # 2025-01-31 00:00 UTC
    feb1 = jan31 + 24 * HOUR_MS  # 2025-02-01
    feb28 = feb1 + 27 * 24 * HOUR_MS + 23 * HOUR_MS  # 2025-02-28 23:00
    m = calendar_month(np.array([jan31, feb1, feb28], dtype=np.int64))
    assert m.tolist() == [(2025 - 1970) * 12, (2025 - 1970) * 12 + 1, (2025 - 1970) * 12 + 1]
