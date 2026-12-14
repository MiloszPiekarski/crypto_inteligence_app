"""Wykresy przyszłości i kalkulator stopu (E19b, pkt 6 i 7; S3): EWMA z niezależnego
przeliczenia, właściwości kwantyli i szans dotknięcia, powtarzalność, luki w świecach, API."""

from __future__ import annotations

import itertools
import math
import random

import numpy as np
import pytest

from goatcash.marketdata.api import HOUR_MS
from goatcash.signals.api import PATH_LEVELS, TOUCH_GRID, simulate

T0 = 1_760_000_000_000 // HOUR_MS * HOUR_MS


def _closes(n: int, seed: int, vol: float = 0.01) -> list[float]:
    rng = random.Random(seed)
    price, out = 100.0, list[float]()
    for _ in range(n):
        price *= math.exp(rng.gauss(0, vol))
        out.append(price)
    return out


def _ewma_reference(closes: list[float]) -> float:
    """Niezależnie: wariancja z próby 24 pierwszych zwrotów, potem rekurencja RiskMetrics."""
    r = [math.log(b / a) for a, b in itertools.pairwise(closes)]
    m = sum(r[:24]) / 24
    v = sum((x - m) ** 2 for x in r[:24]) / 23
    for x in r[24:]:
        v = 0.94 * v + 0.06 * x * x
    return math.sqrt(v)


def test_paths_reference_and_properties() -> None:
    closes = _closes(1500, 1)
    f = simulate(closes, 24, seed=7)
    assert f.price == closes[-1]
    assert f.sigma_h == pytest.approx(_ewma_reference(closes), rel=1e-12)
    assert f.steps == tuple(range(25))
    assert len(f.paths) == 100
    assert all(len(p) == 25 and p[0] == pytest.approx(f.price) for p in f.paths)
    q = np.asarray(f.quantiles)
    assert q.shape == (len(PATH_LEVELS), 25)
    assert np.allclose(q[:, 0], f.price)
    assert np.all(np.diff(q, axis=0) >= 0)  # kwantyle niemalejące w poziomie
    assert q[-1, -1] - q[0, -1] > q[-1, 1] - q[0, 1]  # rozrzut rośnie z czasem
    # szansa dotknięcia maleje z odległością i leży w [0, 1]
    for touch in (f.touch_down, f.touch_up):
        assert all(0 <= x <= 1 for x in touch)
        assert all(a >= b for a, b in itertools.pairwise(touch))
    assert simulate(closes, 24, seed=7) == f  # powtarzalne przy tym samym ziarnie


def test_touch_chance_close_to_brownian_reference() -> None:
    """Przy stałej zmienności szansa dotknięcia −x w H godzinach ≈ 2·Φ(−x/(σ√H)) (zasada
    odbicia; dyskretne kroki dają trochę mniej). Sprawdzenie rzędu wielkości, nie dokładności."""
    closes = _closes(3000, 2, vol=0.01)
    f = simulate(closes, 168, seed=3)
    sigma = f.sigma_h * math.sqrt(168)
    for x, p in zip(TOUCH_GRID, f.touch_down, strict=True):
        ref = 2 * 0.5 * math.erfc(-math.log(1 - x) / sigma / math.sqrt(2))
        ref = min(ref, 1.0)
        assert p <= ref + 0.05
        assert p >= ref * 0.6 - 0.03


def test_gaps_and_errors() -> None:
    closes = _closes(800, 4)
    ts = [T0 + i * HOUR_MS for i in range(800)]
    short, ts_short = closes[:721], ts[:721]  # 720 zwrotów: dokładnie 30 dni
    assert simulate(short, 24, seed=1, ts_ms=ts_short).price == short[-1]
    gap = ts_short[:300] + [t + HOUR_MS for t in ts_short[300:]]
    with pytest.raises(ValueError, match="30 dni"):  # zwrot przez lukę pominięty: 719
        simulate(short, 24, seed=1, ts_ms=gap)
    with pytest.raises(ValueError, match="30 dni"):
        simulate(closes[:700], 24, seed=1)
    with pytest.raises(ValueError, match="horyzont"):
        simulate(closes, 48, seed=1)
    with pytest.raises(ValueError, match="≤ 0"):
        simulate([*closes[:-1], 0.0], 24, seed=1)
    assert simulate(closes, 24, seed=1, ts_ms=ts).sigma_h == simulate(closes, 24, seed=1).sigma_h
