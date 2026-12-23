"""M63: zależność w czasie z okna treningu (korelacja wewnątrz okresów, efekt schematu, t)."""

from __future__ import annotations

import math
from typing import Any, cast

import numpy as np
import pytest
from scipy import stats as sps  # pyright: ignore[reportMissingTypeStubs]

from goatcash.brain.api import (
    Dependence,
    SubsetStat,
    dependence_floors,
    holm_decisions,
    intra_correlation,
    measure_dependence,
    with_dependence,
)

DAY = 86_400_000
STUDENT = cast(Any, sps.t)  # wzorzec niezależny od `scipy.special` w kodzie
T0 = 1_704_067_200_000


def _pairwise_rho(decided: np.ndarray, y: np.ndarray, days: int) -> float:
    """Niezależny wzór: średni iloczyn reszt par różnych epizodów z tego samego okresu."""
    m = y.mean()
    e = y - m
    period = (decided - decided.min()) // (days * DAY)
    cross = 0.0
    pairs = 0
    for k in np.unique(period):
        ek = e[period == k]
        cross += float(ek.sum() ** 2 - (ek**2).sum())
        pairs += ek.size * (ek.size - 1)
    return cross / pairs / float((e**2).mean())


def _regime(rng: np.random.Generator, days: int, per_day: int, w: float, delta: float = 0.0):
    """Epizody z dryfem reżimu: średnia dnia = delta + √w · a_t, a_t = AR(1) o czasie 21 dni."""
    phi = math.exp(-1 / 21)
    a = np.empty(days)
    a[0] = rng.normal()
    for t in range(1, days):
        a[t] = phi * a[t - 1] + math.sqrt(1 - phi * phi) * rng.normal()
    counts = rng.poisson(per_day, size=days)
    day = np.repeat(np.arange(days), counts)
    decided = T0 + day * DAY + rng.integers(0, DAY, size=day.size)
    y = delta + math.sqrt(w) * a[day] + math.sqrt(1 - w) * rng.normal(size=day.size)
    return decided.astype(np.int64), y


def test_intra_correlation_matches_pairwise_formula() -> None:
    rng = np.random.default_rng(3)
    decided, y = _regime(rng, 1_400, 6, 0.05)
    got = intra_correlation(decided, y, 63)
    assert got is not None
    rho, k = got
    assert k == np.unique((decided - decided.min()) // (63 * DAY)).size
    assert rho == pytest.approx(_pairwise_rho(decided, y, 63), rel=1e-9)


def test_intra_correlation_needs_ten_periods_and_variation() -> None:
    rng = np.random.default_rng(4)
    decided, y = _regime(rng, 9 * 126, 5, 0.0)
    assert intra_correlation(decided, y, 126) is None  # 9 okresów
    decided, y = _regime(rng, 10 * 126, 5, 0.0)
    assert intra_correlation(decided, y, 126) is not None
    assert intra_correlation(decided, np.zeros(decided.size), 126) is None
    assert measure_dependence(decided[:5], y[:5]) is None


def test_correlation_near_zero_without_regime_and_positive_with_regime() -> None:
    rng = np.random.default_rng(5)
    decided, y = _regime(rng, 1_500, 20, 0.0)
    dep = measure_dependence(decided, y)
    assert dep is not None
    assert all(abs(r) < 0.003 for r in dep.rho.values())
    decided, y = _regime(rng, 1_500, 20, 0.05)
    dep = measure_dependence(decided, y)
    assert dep is not None
    assert all(r > 0.005 for r in dep.rho.values())
    assert dep.df == dep.periods - 1 >= 10
    assert dep.design_effect(decided) > 5


def test_design_effect_uses_counts_of_the_given_episodes() -> None:
    dep = Dependence({63: 0.1, 126: 0.02}, periods=12)
    # 10 epizodów w jednym okresie 63 dni i 10 w drugim: Σ C² / n = 10
    decided = T0 + np.array([0] * 10 + [70] * 10, dtype=np.int64) * DAY
    assert dep.design_effect(decided) == pytest.approx(1 + 0.1 * (10 - 1))
    # rzadkie, rozłożone epizody: po jednym na okres → efekt 1
    sparse = T0 + np.arange(0, 20 * 130, 130, dtype=np.int64) * DAY
    assert dep.design_effect(sparse) == pytest.approx(1.0)
    assert Dependence({63: -0.5}, periods=12).design_effect(decided) == 1.0
    assert dep.design_effect(np.array([], dtype=np.int64)) == 1.0


def test_with_dependence_raises_sd_sets_t_and_needs_measurement() -> None:
    st = SubsetStat("bez ML", 500, 0.1, 0.02, 0.0, enough=True)
    up = with_dependence(st, floor_sd=0.05, df=10)
    assert (up.sd, up.df, up.enough) == (0.05, 10, True)
    assert with_dependence(st, floor_sd=0.01, df=10).sd == 0.02
    assert not with_dependence(st, floor_sd=0.05, df=0).enough
    assert not with_dependence(st, floor_sd=0.0, df=10).enough
    assert with_dependence(st, floor_sd=0.05, df=0).p_value() == 1.0


def test_t_distribution_p_value_and_quantile_match_scipy() -> None:
    st = SubsetStat("x", 500, 0.1, 0.04, 0.0, enough=True, df=7)
    assert st.p_value() == pytest.approx(float(STUDENT.sf(2.5, 7)), rel=1e-9)
    assert st.quantile(0.005) == pytest.approx(0.1 + 0.04 * float(STUDENT.ppf(0.005, 7)), rel=1e-9)
    # t ostrzejsze niż normalny przy tej samej średniej i odchyleniu
    assert st.p_value() > SubsetStat("x", 500, 0.1, 0.04, 0.0, enough=True).p_value()
    d = holm_decisions([st])[0]
    assert d.lower_r == pytest.approx(0.1 + 0.04 * float(STUDENT.ppf(0.005, 7)), rel=1e-9)


def test_floors_for_difference_and_selected() -> None:
    dep = Dependence({63: 0.0}, periods=11)
    rng = np.random.default_rng(8)
    decided = T0 + np.sort(rng.integers(0, 400 * DAY, size=1_000))
    base = rng.normal(size=1_000)
    chosen = np.zeros(1_000, dtype=bool)
    chosen[::5] = True
    floors, df = dependence_floors(dep, decided, base, chosen)
    assert df == 10
    assert floors["bez ML"] == pytest.approx(base.std(ddof=1) / math.sqrt(1_000))
    s = base[chosen].std(ddof=1)
    assert floors["z ML"] == pytest.approx(s / math.sqrt(200))
    assert floors["z ML − bez ML"] == pytest.approx(s * math.sqrt(1 / 200 - 1 / 1_000))
    none, df0 = dependence_floors(None, decided, base, chosen)
    assert df0 == 0
    assert set(none.values()) == {0.0}


def test_regime_drift_false_positives_held_by_training_dependence() -> None:
    """Sedno M63: szum z dryfem reżimu (w = 0,02, korelacja 21 dni), trening 1400 dni, dowód
    182 dni (zamrożony okres). Klasyczne odchylenie daje fałszywe „tak” wielokrotnie ponad α;
    dolna granica z zależności treningu i rozkład t trzymają poziom (symulacja M63: 5–6%)."""
    rng = np.random.default_rng(11)
    runs, alpha = 300, 0.05
    naive = robust = 0
    for _ in range(runs):
        decided, y = _regime(rng, 1_400 + 182, 10, 0.02)
        cut = T0 + 1_400 * DAY
        tr, pr = decided < cut, decided >= cut
        base = y[pr]
        n = base.size
        classic = float(base.std(ddof=1)) / math.sqrt(n)
        st = SubsetStat("bez ML", n, float(base.mean()), classic, 0.0, enough=True)
        naive += st.p_value() <= alpha
        dep = measure_dependence(decided[tr], y[tr])
        floors, df = dependence_floors(dep, decided[pr], base, np.zeros(n, dtype=bool))
        robust += with_dependence(st, floor_sd=floors["bez ML"], df=df).p_value() <= alpha
    assert naive / runs > 0.12
    assert 0.015 < robust / runs < 0.09  # nie trywialnie zero (np. zawsze „za mało danych”)
