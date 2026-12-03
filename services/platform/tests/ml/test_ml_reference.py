"""Wartości referencyjne i właściwości modułu ml (G8p, sprawdzenie `reference`).

Wzorce liczone niezależnie od kodu modułu: scikit-learn (`roc_auc_score`, `brier_score_loss`,
`mean_pinball_loss`, `IsotonicRegression`), rachunek na ułamkach dokładnych (`Fraction`),
pętle O(n²) (AUC z definicji), własny algorytm PAV (regresja izotoniczna), wzór CQR
z porządku statystyk. Do tego właściwości w Hypothesis.
"""

# sklearn nie ma plików typów.
# pyright: reportMissingTypeStubs=false, reportUnknownVariableType=false, reportUnknownMemberType=false, reportUnknownArgumentType=false
from __future__ import annotations

import math
from decimal import Decimal, localcontext
from fractions import Fraction

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import brier_score_loss, mean_pinball_loss, roc_auc_score

from goatcash.ml.api import (
    INTERVALS,
    P_MAX,
    P_MIN,
    QUANTILE_LEVELS,
    DirectionModel,
    Isotonic,
    QuantileModel,
    adjust,
    auc,
    brier,
    conformal_offset,
    coverage,
    direction,
    ece,
    forward_log_returns,
    interval_key,
    log_loss,
    pinball,
)

RNG = np.random.default_rng(20261201)


# ---------------------------------------------------------------- etykiety


def test_labels_match_hand_computed_log_returns() -> None:
    close = np.array([100.0, 101.0, 99.5, 102.0, math.nan, 103.0, 104.5])
    got = forward_log_returns(close, horizon=2)
    with localcontext() as ctx:
        ctx.prec = 50
        expected = [
            float((Decimal(close[i + 2]) / Decimal(close[i])).ln())
            if i + 2 < len(close) and math.isfinite(close[i]) and math.isfinite(close[i + 2])
            else math.nan
            for i in range(len(close))
        ]
    for g, e in zip(got, expected, strict=True):
        assert (math.isnan(g) and math.isnan(e)) or abs(g - e) < 1e-15
    # brak świecy na końcu horyzontu = brak etykiety, nie interpolacja
    assert math.isnan(got[2])
    assert math.isnan(got[4])


def test_direction_is_strictly_positive_return() -> None:
    assert direction(np.array([0.01, 0.0, -0.02, 1e-300])).tolist() == [1, 0, 0, 1]


# ---------------------------------------------------------------- metryki


def auc_by_definition(s: list[float], y: list[int]) -> Fraction:
    pos = [a for a, b in zip(s, y, strict=True) if b == 1]
    neg = [a for a, b in zip(s, y, strict=True) if b == 0]
    wins: Fraction = sum(
        Fraction(1) if p > n else Fraction(1, 2) if p == n else Fraction(0)
        for p in pos
        for n in neg
    ) + Fraction(0)
    return wins / (len(pos) * len(neg))


@settings(max_examples=60, deadline=None)
@given(
    st.lists(
        st.tuples(st.sampled_from([0.1, 0.2, 0.3, 0.5, 0.7, 0.9]), st.integers(0, 1)),
        min_size=4,
        max_size=40,
    ).filter(lambda rows: 0 < sum(b for _, b in rows) < len(rows))
)
def test_auc_equals_definition_with_ties(rows: list[tuple[float, int]]) -> None:
    s = [a for a, _ in rows]
    y = [b for _, b in rows]
    assert abs(auc(s, y) - float(auc_by_definition(s, y))) < 1e-12


def test_auc_matches_sklearn_on_large_sample() -> None:
    s = RNG.normal(size=5000)
    y = (RNG.random(5000) < 1 / (1 + np.exp(-s))).astype(np.int8)
    assert abs(auc(s, y) - roc_auc_score(y, s)) < 1e-12


def test_brier_log_loss_against_fractions_and_sklearn() -> None:
    p = np.array([0.1, 0.5, 0.9, 0.999999, 1e-20, 1.0])
    y = np.array([0, 1, 1, 0, 1, 1], dtype=np.int8)
    exact = sum((Fraction(float(a)) - b) ** 2 for a, b in zip(p, y, strict=True)) / len(p)
    assert abs(brier(p, y) - float(exact)) < 1e-15
    assert abs(brier(p, y) - brier_score_loss(y, p)) < 1e-15
    eps = 1e-15
    terms = [
        -math.log(max(float(a), eps)) if b == 1 else -math.log(max(1.0 - float(a), eps))
        for a, b in zip(p, y, strict=True)
    ]
    assert abs(log_loss(p, y) - math.fsum(terms) / len(terms)) < 1e-12


def test_ece_hand_example() -> None:
    # koszyk 0 ([0; 0,1)): p 0,05 i 0,05, y 0 i 1 → |0,5 − 0,05|; koszyk 9: p 0,95 i 1,0, y 1, 1
    p = np.array([0.05, 0.05, 0.95, 1.0])
    y = np.array([0, 1, 1, 1], dtype=np.int8)
    value, bins = ece(p, y)
    expected = Fraction(2, 4) * abs(Fraction(1, 2) - Fraction(5, 100)) + Fraction(2, 4) * abs(
        1 - (Fraction(95, 100) + 1) / 2
    )
    assert abs(value - float(expected)) < 1e-15
    assert [(b.index, b.n) for b in bins] == [(0, 2), (9, 2)]
    # granica koszyka: 0,1 należy do koszyka 1 (jak ece_bin w E7)
    assert ece(np.array([0.1]), np.array([1], dtype=np.int8))[1][0].index == 1


def test_pinball_matches_sklearn_per_level() -> None:
    r = RNG.normal(0, 0.03, size=400)
    q = np.sort(RNG.normal(0, 0.03, size=(400, len(QUANTILE_LEVELS))), axis=1)
    per_level = [mean_pinball_loss(r, q[:, j], alpha=lv) for j, lv in enumerate(QUANTILE_LEVELS)]
    assert abs(pinball(q, r, QUANTILE_LEVELS) - float(np.mean(per_level))) < 1e-15


def test_coverage_closed_interval() -> None:
    r = np.array([-1.0, 0.0, 0.5, 1.0, 2.0])
    assert coverage(np.zeros(5), np.ones(5), r) == 3 / 5


# ---------------------------------------------------------------- izotoniczna


def pav(x: list[float], y: list[float]) -> list[float]:
    """Pool Adjacent Violators na posortowanych x (remisy x scalone średnią), wzorzec ręczny."""
    order = sorted(range(len(x)), key=lambda i: x[i])
    blocks: list[list[float]] = []  # [suma, waga]
    xs: list[list[float]] = []
    for i in order:
        if xs and xs[-1][0] == x[i]:
            blocks[-1][0] += y[i]
            blocks[-1][1] += 1
            continue
        blocks.append([y[i], 1.0])
        xs.append([x[i]])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
            s, w = blocks.pop()
            blocks[-1][0] += s
            blocks[-1][1] += w
            xs[-2].extend(xs.pop())
    fitted: dict[float, float] = {}
    for (s, w), members in zip(blocks, xs, strict=True):
        for v in members:
            fitted[v] = s / w
    return [fitted[v] for v in x]


def test_isotonic_matches_sklearn_and_pav() -> None:
    raw = RNG.random(300)
    y = (RNG.random(300) < raw).astype(np.int8)
    iso = Isotonic.fit(raw, y)
    reg = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(raw, y)
    grid = np.linspace(-0.2, 1.2, 501)
    assert np.allclose(iso(grid), reg.predict(grid), rtol=0, atol=1e-15)
    ours = iso(raw)
    ref = pav(raw.tolist(), y.astype(float).tolist())
    assert max(abs(a - b) for a, b in zip(ours, ref, strict=True)) < 1e-12


@settings(max_examples=50, deadline=None)
@given(st.integers(0, 10_000), st.integers(10, 200))
def test_isotonic_monotone_and_in_unit_interval(seed: int, n: int) -> None:
    rng = np.random.default_rng(seed)
    raw = rng.normal(size=n)
    y = rng.integers(0, 2, size=n).astype(np.int8)
    out = Isotonic.fit(raw, y)(np.sort(rng.normal(size=500) * 3))
    assert np.all(np.diff(out) >= 0)
    assert out.min() >= 0
    assert out.max() <= 1


# ---------------------------------------------------------------- CQR i porządkowanie


def test_conformal_offset_is_order_statistic() -> None:
    lo = np.zeros(9)
    hi = np.zeros(9)
    r = np.array([0.3, -0.1, 0.5, -0.4, 0.2, 0.0, -0.2, 0.1, -0.6])
    # E = |r| (lo = hi = 0); α = 0,2 → k = ⌈0,8 · 10⌉ = 8 → 8. najmniejsza |r| = 0,5
    assert conformal_offset(lo, hi, r, 0.2) == 0.5
    with pytest.raises(ValueError, match="za mało"):
        conformal_offset(lo[:3], hi[:3], r[:3], 0.1)


@settings(max_examples=80, deadline=None)
@given(st.integers(0, 10_000), st.integers(25, 300), st.sampled_from([0.1, 0.2, 0.5]))
def test_conformal_covers_calibration_set(seed: int, n: int, alpha: float) -> None:
    # Gwarancja na zbiorze kalibracji: co najmniej k = ⌈(1 − α)(n + 1)⌉ wyników w przedziale.
    rng = np.random.default_rng(seed)
    r = rng.standard_t(3, size=n) * 0.02
    lo = rng.normal(-0.01, 0.01, size=n)
    hi = lo + np.abs(rng.normal(0.02, 0.01, size=n))
    q = conformal_offset(lo, hi, r, alpha)
    scores = np.maximum(lo - r, r - hi)
    k = math.ceil((1 - alpha) * (n + 1))
    assert int((scores <= q).sum()) >= k
    # Na przedziale [lo − Q, hi + Q] zaokrąglenie odejmowania może wyrzucić tylko punkty
    # leżące dokładnie na granicy (E_i = Q).
    inside = int(((r >= lo - q) & (r <= hi + q)).sum())
    assert inside >= k - int((scores == q).sum())


def test_conformal_coverage_on_exchangeable_data() -> None:
    # Dane wymienne (iid): pokrycie na nowych danych ≈ 1 − α mimo źle dobranych przedziałów.
    rng = np.random.default_rng(7)
    for alpha in (0.1, 0.2, 0.5):
        r_cal = rng.standard_t(4, size=4000) * 0.02
        r_new = rng.standard_t(4, size=20000) * 0.02
        q = conformal_offset(np.full(4000, -0.001), np.full(4000, 0.001), r_cal, alpha)
        cov = coverage(np.full(20000, -0.001 - q), np.full(20000, 0.001 + q), r_new)
        assert abs(cov - (1 - alpha)) < 0.015


@settings(max_examples=60, deadline=None)
@given(st.integers(0, 10_000))
def test_adjusted_quantiles_are_non_decreasing(seed: int) -> None:
    rng = np.random.default_rng(seed)
    raw = rng.normal(0, 0.02, size=(50, len(QUANTILE_LEVELS)))  # celowo skrzyżowane
    offsets = {interval_key(lo, hi): float(rng.normal(0, 0.02)) for lo, hi in INTERVALS}
    out = adjust(raw, offsets)
    assert np.all(np.diff(out, axis=1) >= 0)
    # porządkowanie tylko permutuje wartości po korekcie (nic nie znika)
    corrected = raw.copy()
    for lo, hi in INTERVALS:
        corrected[:, QUANTILE_LEVELS.index(lo)] -= offsets[interval_key(lo, hi)]
        corrected[:, QUANTILE_LEVELS.index(hi)] += offsets[interval_key(lo, hi)]
    assert np.array_equal(np.sort(corrected, axis=1), out)


# ---------------------------------------------------------------- model kierunku


def test_isotonic_fitted_on_calibration_fragment_only() -> None:
    # Kalibracja na osobnym fragmencie (roadmapa E8, zakres 4): progi izotoniczne = dopasowanie
    # do surowych prognoz boostera na fragmencie kalibracji, nie na danych uczących.
    rng = np.random.default_rng(3)
    x_fit, x_cal = rng.normal(size=(3000, 3)), rng.normal(size=(800, 3))
    y_fit = (rng.random(3000) < 1 / (1 + np.exp(-x_fit[:, 0]))).astype(np.int8)
    y_cal = (rng.random(800) < 1 / (1 + np.exp(-x_cal[:, 0]))).astype(np.int8)
    model = DirectionModel.fit(
        x_fit, y_fit, x_cal, y_cal, {"num_leaves": 7, "learning_rate": 0.1, "min_data_in_leaf": 50},
        seed=1, threads=1, rounds=30,
    )  # fmt: skip
    ref = Isotonic.fit(model.raw(x_cal), y_cal)
    assert np.array_equal(model.isotonic.x, ref.x)
    assert np.array_equal(model.isotonic.y, ref.y)
    on_fit = Isotonic.fit(model.raw(x_fit), y_fit)
    assert not np.array_equal(model.isotonic.y, on_fit.y)


def test_cqr_offsets_fitted_on_calibration_fragment_only() -> None:
    # Korekta conformal na osobnym fragmencie (roadmapa E8, zakres 5; audyt E8, M13). Wzorzec
    # liczony niezależnie (pętla po wierszach, statystyka pozycyjna k = ⌈(1 − α)(n + 1)⌉), bez
    # `conformal_offset`. Zwroty kalibracji przesunięte o +0,05: poprawka z danych uczących
    # byłaby bliska zera, z kalibracji ≈ 0,05, więc pomyłka fragmentu jest widoczna.
    rng = np.random.default_rng(5)
    x_fit, x_cal = rng.normal(size=(3000, 2)), rng.normal(size=(600, 2))
    r_fit = 0.01 * x_fit[:, 0] + 0.01 * rng.normal(size=3000)
    r_cal = 0.01 * x_cal[:, 0] + 0.01 * rng.normal(size=600) + 0.05
    model = QuantileModel.fit(
        x_fit, r_fit, x_cal, r_cal, {"num_leaves": 7, "learning_rate": 0.1, "min_data_in_leaf": 50},
        seed=1, threads=1, rounds=30,
    )  # fmt: skip
    raw = model.raw(x_cal)
    for lo_level, hi_level in INTERVALS:
        lo, hi = raw[:, QUANTILE_LEVELS.index(lo_level)], raw[:, QUANTILE_LEVELS.index(hi_level)]
        scores = sorted(max(float(lo[i] - r_cal[i]), float(r_cal[i] - hi[i])) for i in range(600))
        coverage_nominal = Fraction(round((hi_level - lo_level) * 100), 100)
        k = math.ceil(coverage_nominal * 601)
        expected = scores[k - 1]
        got = model.offsets[interval_key(lo_level, hi_level)]
        assert got == pytest.approx(expected, abs=1e-12)
        assert got > 0.03  # przesunięcie kalibracji widoczne w poprawce


def test_p_up_clipped_to_avoid_certainty() -> None:
    rng = np.random.default_rng(4)
    x = rng.normal(size=(2000, 2))
    y = (x[:, 0] > 0).astype(np.int8)  # rozdzielne klasy: izotoniczna daje 0 i 1
    model = DirectionModel.fit(
        x, y, x, y, {"num_leaves": 7, "learning_rate": 0.3, "min_data_in_leaf": 20},
        seed=1, threads=1, rounds=50,
    )  # fmt: skip
    assert model.isotonic(model.raw(x)).min() == 0.0
    assert model.isotonic(model.raw(x)).max() == 1.0
    p = model.p_up(x)
    assert p.min() == P_MIN
    assert p.max() == P_MAX
