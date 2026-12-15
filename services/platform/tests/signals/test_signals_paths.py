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


def _wicks(closes: list[float], seed: int, vol: float) -> tuple[list[float], list[float]]:
    rng = random.Random(seed)
    prev = [closes[0], *closes[:-1]]
    highs = [
        max(p, c) * math.exp(abs(rng.gauss(0, vol))) for p, c in zip(prev, closes, strict=True)
    ]
    lows = [
        min(p, c) * math.exp(-abs(rng.gauss(0, vol))) for p, c in zip(prev, closes, strict=True)
    ]
    return highs, lows


def test_wicks_never_lower_touch_chance_and_flat_wicks_equal_closes() -> None:
    """Audyt W2: knoty świec tylko podnoszą szansę dotknięcia (te same losowania); knot równy
    zamknięciu daje dokładnie wynik z samych zamknięć. Kwantyle ceny bez zmian."""
    closes = _closes(1500, 3, 0.008)
    highs, lows = _wicks(closes, 4, 0.006)
    base = simulate(closes, 24, seed=11)
    wick = simulate(closes, 24, seed=11, highs=highs, lows=lows)
    assert wick.quantiles == base.quantiles
    assert all(w >= b for w, b in zip(wick.touch_down, base.touch_down, strict=True))
    assert all(w >= b for w, b in zip(wick.touch_up, base.touch_up, strict=True))
    assert wick.touch_down[2] > base.touch_down[2] + 0.02  # stop 2%: realnie wyraźnie więcej
    flat = simulate(closes, 24, seed=11, highs=closes, lows=closes)
    assert flat.touch_down == base.touch_down
    assert flat.touch_up == base.touch_up


def test_wick_touch_close_to_continuous_brownian_reference() -> None:
    """Ruch Browna z 60 krokami na godzinę: knoty z tych samych kroków; szansa dotknięcia 2%
    w 24 h blisko wzoru odbicia 2·Φ(−x/(σ√H)) (bez zaniżenia o 4–7 pkt proc. z zamknięć)."""
    rng = np.random.default_rng(5)
    sigma_h, sub = 0.008, 60
    steps = rng.normal(0, sigma_h / math.sqrt(sub), size=(1500, sub))
    path = np.log(100.0) + np.cumsum(steps.ravel())
    hourly = path.reshape(1500, sub)
    closes = np.exp(hourly[:, -1]).tolist()
    highs = np.exp(hourly.max(axis=1)).tolist()
    lows = np.exp(hourly.min(axis=1)).tolist()
    f = simulate(closes, 24, seed=1, highs=highs, lows=lows)
    x = TOUCH_GRID.index(0.02)
    z = math.log(1 / 0.98) / (f.sigma_h * math.sqrt(24))
    ref = 2 * 0.5 * math.erfc(z / math.sqrt(2))
    assert f.touch_down[x] == pytest.approx(ref, abs=0.05)


def test_confident_bands_reference_and_nesting() -> None:
    """S8 (decyzja S25): pasma conformal = cena · e^(q · σ_EWMA · √H) z kwantyli w
    `config/conformal.json`; 80% ⊂ 90% ⊂ 95%; „nie poniżej” pod ceną, „nie powyżej” nad nią;
    zmierzone pokrycie z konfiguracji."""
    import json  # noqa: PLC0415
    from importlib.resources import files  # noqa: PLC0415

    from goatcash.signals.api import confident  # noqa: PLC0415

    doc = json.loads(files("goatcash.signals").joinpath("config/conformal.json").read_text("utf-8"))
    closes = _closes(1500, 9, 0.01)
    for hours in (24, 168):
        f = simulate(closes, hours, seed=4)
        v = confident(f)
        q = doc["horizons"][str(hours)]["quantiles_z"]
        s = f.sigma_h * math.sqrt(hours)
        b90 = next(b for b in v.bands if b.level == 0.9)
        assert b90.low == pytest.approx(f.price * math.exp(q["0.05"] * s), rel=1e-12)
        assert b90.high == pytest.approx(f.price * math.exp(q["0.95"] * s), rel=1e-12)
        lows = [b.low for b in v.bands]
        highs = [b.high for b in v.bands]
        assert all(x is not None for x in lows + highs)
        assert lows == sorted(lows, reverse=True)  # type: ignore[type-var]
        assert highs == sorted(highs)  # type: ignore[type-var]
        assert all(b.low is not None and b.low < f.price and b.high is None for b in v.floors)
        assert all(b.high is not None and b.high > f.price and b.low is None for b in v.ceilings)
        wf = doc["horizons"][str(hours)]["walk_forward"]
        assert b90.measured == wf["dwustronne_0.9"]["coverage"]
        # S10: granica dotknięcia = cena · e^(q_min · σ · √H); niżej niż granica zamknięcia
        qmin = doc["horizons"][str(hours)]["quantiles_zmin"]
        t95 = next(b for b in v.touch_floors if b.level == 0.95)
        assert t95.low == pytest.approx(f.price * math.exp(qmin["0.05"] * s), rel=1e-12)
        f95 = next(b for b in v.floors if b.level == 0.95)
        assert t95.low is not None
        assert f95.low is not None
        assert t95.low < f95.low
        assert v.month is not None
        assert v.month.hours == 720
        if v.month.bands:
            m95 = next(b for b in v.month.bands if b.level == 0.95)
            assert m95.low is not None
            assert b90.low is not None
            assert m95.low < b90.low
        assert (v.vol_higher is None) == (hours == 168)
        if v.vol_higher is not None:
            assert v.vol_higher == (f.sigma_h > f.vol_daily_median_30d)
            assert v.vol_accuracy is not None
            assert v.vol_accuracy > 0.6  # prognoza wahań pokazywana tylko z trafnością > 60%


def test_reliable_rule_overall_and_each_year() -> None:
    """S10 (decyzja S27): prognoza tylko przy pokryciu ≥ poziom − 1 pkt proc. w całym teście
    i ≥ poziom − 5 pkt proc. w każdym roku."""
    from goatcash.signals.api import reliable  # noqa: PLC0415

    assert reliable(0.9, {"coverage": 0.891, "by_year": {"2024": 0.86, "2025": 0.92}})
    assert not reliable(0.9, {"coverage": 0.889, "by_year": {"2024": 0.9}})
    assert not reliable(0.9, {"coverage": 0.95, "by_year": {"2024": 0.849, "2025": 0.99}})
    assert reliable(0.95, {"coverage": 0.96})  # bez podziału na lata: tylko całość
    assert reliable(0.9, {"coverage": 0.89, "by_year": {"2024": 0.85}})  # granice włącznie
    assert not reliable(0.95, {"coverage": 0.9399})
