"""Event study (G10a `events-study`, E10a-5): nadwyżkowe stopy zwrotu zgodne z niezależnym
przeliczeniem do 1e-9 (20 zdarzeń; wzorzec: numpy `lstsq` na tych samych świecach),
przykład ręczny, okno estymacji bez świecy zdarzenia, brak zaglądania w przyszłość."""

from __future__ import annotations

import math

import numpy as np
import pytest

from goatcash.events.api import MIN_ESTIMATION, Bar, event_study, fit_market_model

H = 3_600_000
HORIZONS = (1, 4, 24, 168)  # 1 h, 4 h, 24 h, 7 dni w świecach 1 h
EST = 240  # 10 dni świec 1 h


def series(rng: np.random.Generator, n: int, beta: float, shock_at: int | None = None):
    """Rynek i aktywo: log-zwroty rynku N(0, 1%), aktywo = 0,0002 + β·rynek + szum."""
    rm = rng.normal(0, 0.01, n)
    ra = 0.0002 + beta * rm + rng.normal(0, 0.004, n)
    if shock_at is not None:
        ra[shock_at] += 0.05
    pm = 100 * np.exp(np.cumsum(np.concatenate([[0.0], rm])))
    pa = 50 * np.exp(np.cumsum(np.concatenate([[0.0], ra])))
    market = [Bar(i * H, float(p)) for i, p in enumerate(pm)]
    asset = [Bar(i * H, float(p)) for i, p in enumerate(pa)]
    return asset, market


def reference(asset: list[Bar], market: list[Bar], t0: int, h: int) -> float:
    """Niezależne przeliczenie: zwroty z cen numpy, MNK przez `lstsq` z kolumną jedynek."""
    pa = np.array([b.close for b in asset])
    pm = np.array([b.close for b in market])
    ra: np.ndarray = np.diff(np.log(pa))
    rm: np.ndarray = np.diff(np.log(pm))  # ra[k]: zwrot kończący się w świecy k+1
    i0 = t0 // H  # świeca zdarzenia; zwrot kończący się w niej to ra[i0 - 1]
    est = slice(i0 - 1 - 1 - EST, i0 - 1 - 1)  # luka 1 świecy przed zdarzeniem
    x = np.column_stack([np.ones(EST), rm[est]])
    coef = np.linalg.lstsq(x, ra[est], rcond=None)[0]
    alpha, beta = float(coef[0]), float(coef[1])
    win = slice(i0 - 1, i0 - 1 + h)
    return float(np.sum(ra[win] - (alpha + beta * rm[win])))


@pytest.mark.parametrize("seed", range(20))
def test_car_matches_independent_reference(seed: int) -> None:
    rng = np.random.default_rng(seed)
    n = EST + 400
    t0 = (EST + 50 + seed) * H
    asset, market = series(rng, n, beta=0.5 + seed / 10, shock_at=t0 // H - 1)
    s = event_study(asset, market, t0, step_ms=H, horizons_steps=HORIZONS, estimation_steps=EST)
    assert s is not None
    for h in HORIZONS:
        car = s.car[h]
        assert car is not None
        assert car == pytest.approx(reference(asset, market, t0, h), abs=1e-9)


def test_hand_example() -> None:
    """Aktywo = 0,001 + 2·rynek dokładnie, a w świecy zdarzenia +3% ponad model: α = 0,001,
    β = 2, CAR(1) = 0,03, CAR(2) = 0,03 (druga świeca znów zgodna z modelem)."""
    rm = [0.01 * math.sin(k) for k in range(80)]
    ra = [0.001 + 2 * x for x in rm]
    ra[60] += 0.03
    pm, pa = [100.0], [10.0]
    for a, m in zip(ra, rm, strict=True):
        pm.append(pm[-1] * math.exp(m))
        pa.append(pa[-1] * math.exp(a))
    asset = [Bar(i * H, p) for i, p in enumerate(pa)]
    market = [Bar(i * H, p) for i, p in enumerate(pm)]
    t0 = 61 * H  # zwrot kończący się w świecy 61 to ra[60]
    s = event_study(asset, market, t0, step_ms=H, horizons_steps=(1, 2), estimation_steps=50)
    assert s is not None
    assert s.model.alpha == pytest.approx(0.001, abs=1e-12)
    assert s.model.beta == pytest.approx(2.0, abs=1e-12)
    assert s.car[1] == pytest.approx(0.03, abs=1e-12)
    assert s.car[2] == pytest.approx(0.03, abs=1e-12)
    assert s.raw[1] == pytest.approx(ra[60], abs=1e-12)


def test_event_candle_does_not_move_the_model() -> None:
    rng = np.random.default_rng(7)
    asset, market = series(rng, EST + 100, beta=1.0)
    t0 = (EST + 20) * H
    base = event_study(asset, market, t0, step_ms=H, horizons_steps=(1,), estimation_steps=EST)
    shocked = [Bar(b.ts_ms, b.close * (1.5 if b.ts_ms >= t0 else 1.0)) for b in asset]
    after = event_study(shocked, market, t0, step_ms=H, horizons_steps=(1,), estimation_steps=EST)
    assert base is not None
    assert after is not None
    assert after.model == base.model
    assert after.car[1] == pytest.approx(base.car[1] + math.log(1.5), abs=1e-12)  # type: ignore[operator]


@pytest.mark.parametrize("h", HORIZONS)
def test_no_look_ahead(h: int) -> None:
    """CAR(h) zależy tylko od świec do `t0 + h`: zmiana późniejszych świec nic nie zmienia."""
    rng = np.random.default_rng(3)
    asset, market = series(rng, EST + 400, beta=0.8)
    t0 = (EST + 10) * H
    cut = t0 + h * H
    s1 = event_study(asset, market, t0, step_ms=H, horizons_steps=(h,), estimation_steps=EST)
    noisy = [Bar(b.ts_ms, b.close * (3.0 if b.ts_ms > cut - H else 1.0)) for b in asset]
    s2 = event_study(noisy, market, t0, step_ms=H, horizons_steps=(h,), estimation_steps=EST)
    assert s1 is not None
    assert s2 is not None
    assert s1.car[h] == s2.car[h]


def test_missing_candle_gives_none_not_neighbour() -> None:
    rng = np.random.default_rng(5)
    asset, market = series(rng, EST + 100, beta=1.0)
    t0 = (EST + 20) * H
    holed = [b for b in asset if b.ts_ms != t0 + 2 * H]
    s = event_study(holed, market, t0, step_ms=H, horizons_steps=(1, 4), estimation_steps=EST)
    assert s is not None
    assert s.car[1] is not None
    assert s.car[4] is None


def test_short_or_flat_estimation_gives_no_model() -> None:
    assert fit_market_model([0.01] * (MIN_ESTIMATION - 1), [0.02] * (MIN_ESTIMATION - 1)) is None
    assert fit_market_model([0.01] * 40, [0.0] * 40) is None  # stały rynek
