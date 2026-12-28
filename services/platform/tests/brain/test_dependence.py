"""M63: zależność w czasie z okna treningu i kalibracji (jądro kowariancji par dni, efekt
schematu z liczności okna dowodu, jackknife i rozkład t, warunek najgorszego roku)."""

from __future__ import annotations

import math
from typing import Any, cast

import numpy as np
import pytest
from scipy import stats as sps  # pyright: ignore[reportMissingTypeStubs]

from goatcash.brain.api import (
    KERNEL_DAYS,
    MIN_ESTIMATION_DAYS,
    Dependence,
    DependenceModel,
    SubsetStat,
    dependence_floors,
    holm_decisions,
    kernel_gamma,
    lag_products,
    measure_dependence,
    proof_stats,
    with_dependence,
    years_positive,
)

DAY = 86_400_000
T0 = 1_704_067_200_000
STUDENT = cast(Any, sps.t)  # wzorzec niezależny od `scipy.special` w kodzie
FloatArray = np.ndarray[Any, np.dtype[np.float64]]


def _regime(
    rng: np.random.Generator, days: int, per_day: float, w: float, *, switch: float = 0.0
) -> tuple[np.ndarray[Any, np.dtype[np.int64]], FloatArray]:
    """Epizody z dryfem reżimu: średnia dnia = √w · a_t; a_t = AR(1) o czasie 21 dni albo
    (switch > 0) poziomy losowane na nowo średnio co `switch` dni."""
    a = np.empty(days)
    if switch:
        t = 0
        while t < days:
            d = max(1, int(rng.exponential(switch)))
            a[t : t + d] = rng.normal()
            t += d
    else:
        phi = math.exp(-1 / 21)
        a[0] = rng.normal()
        for t in range(1, days):
            a[t] = phi * a[t - 1] + math.sqrt(1 - phi * phi) * rng.normal()
    counts = rng.poisson(per_day, size=days)
    day = np.repeat(np.arange(days), counts)
    decided = T0 + day * DAY + rng.integers(0, DAY, size=day.size)
    y = math.sqrt(w) * a[day] + math.sqrt(1 - w) * rng.normal(size=day.size)
    return decided.astype(np.int64), y


def test_lag_products_match_loop() -> None:
    rng = np.random.default_rng(1)
    a, b = rng.normal(size=40), rng.normal(size=40)
    got = lag_products(a, b, 50)
    for h in range(51):
        want = sum(a[d] * b[d + h] for d in range(40 - h)) if h < 40 else 0.0
        assert got[h] == pytest.approx(want, abs=1e-9)


def test_kernel_gamma_matches_pairwise_formula_plus_mean_correction() -> None:
    rng = np.random.default_rng(3)
    decided, y = _regime(rng, 400, 3, 0.05)
    day = (decided - decided.min()) // DAY
    n_days = int(day.max()) + 1
    got = kernel_gamma(day, y, n_days)
    assert got is not None
    gamma, s2 = got
    r = y - y.mean()
    assert s2 == pytest.approx(float((r**2).mean()))
    # niezależnie: średni iloczyn reszt par różnych epizodów odległych o h dni
    raw = np.zeros(KERNEL_DAYS + 1)
    for h in (0, 1, 7, 60, KERNEL_DAYS):
        num = den = 0.0
        for d in range(n_days - h):
            ra, rb = r[day == d], r[day == d + h]
            if h == 0:
                num += float(ra.sum() ** 2 - (ra**2).sum())
                den += ra.size * (ra.size - 1)
            else:
                num += float(ra.sum() * rb.sum())
                den += ra.size * rb.size
        raw[h] = num / den
    shift = gamma[0] - raw[0]
    for h in (1, 7, 60, KERNEL_DAYS):
        assert gamma[h] - raw[h] == pytest.approx(shift, rel=1e-6)  # ta sama poprawka średniej


def test_mean_correction_removes_downward_bias() -> None:
    """Reszty wokół średniej okna zaniżają kowariancję; poprawka przybliża prawdziwe gamma(0)
    (część reżimowa = w) lepiej niż surowy estymator."""
    rng = np.random.default_rng(9)
    raw_err = fixed_err = 0.0
    for _ in range(30):
        decided, y = _regime(rng, 1_300, 8, 0.05, switch=120)
        day = (decided - decided.min()) // DAY
        got = kernel_gamma(day, y, int(day.max()) + 1)
        assert got is not None
        gamma, _ = got
        m = y.mean()
        e = np.bincount(day, weights=y - m)
        c = np.bincount(day).astype(float)
        raw0 = (float((e**2).sum()) - float(((y - m) ** 2).sum())) / float((c * (c - 1)).sum())
        raw_err += 0.05 - raw0
        fixed_err += 0.05 - gamma[0]
    assert raw_err > 0  # surowy zaniża
    assert abs(fixed_err) < raw_err


def test_measure_dependence_needs_long_window_and_variation() -> None:
    rng = np.random.default_rng(4)
    decided, y = _regime(rng, MIN_ESTIMATION_DAYS - 5, 5, 0.0)
    assert measure_dependence(decided, y) is None
    decided, y = _regime(rng, MIN_ESTIMATION_DAYS + 5, 5, 0.0)
    assert measure_dependence(decided, y) is not None
    assert measure_dependence(decided, np.zeros(decided.size)) is None
    assert measure_dependence(decided[:1], y[:1]) is None


def test_design_effect_near_one_without_regime_and_large_with_regime() -> None:
    rng = np.random.default_rng(5)
    decided, y = _regime(rng, 1_500, 10, 0.0)
    dep = measure_dependence(decided, y)
    assert dep is not None
    proof = np.full(400, 10.0)
    assert dep.design_effect(proof) < 2.0  # maksimum po obcięciach: lekko ostrożne
    decided, y = _regime(rng, 1_500, 10, 0.05)
    dep = measure_dependence(decided, y)
    assert dep is not None
    assert dep.design_effect(proof) > 10
    assert 2 <= dep.df(proof) <= 30


def test_design_effect_formula_and_floor() -> None:
    gamma = np.zeros(KERNEL_DAYS + 1)
    gamma[0], gamma[1] = 0.1, 0.05
    dep = Dependence(gamma, 1.0, ())
    # dzień 0: 4 epizody, dzień 1: 2 epizody; n = 6
    counts = np.array([4.0, 2.0])
    want = 1 + (0.1 * (4 * 3 + 2 * 1) + 2 * 0.05 * 4 * 2) / 6
    assert dep.design_effect(counts) == pytest.approx(want)
    assert Dependence(-gamma, 1.0, ()).design_effect(counts) == 1.0
    assert dep.design_effect(np.zeros(3)) == 1.0


def test_df_from_jackknife_spread() -> None:
    gamma = np.zeros(KERNEL_DAYS + 1)
    gamma[0] = 0.1
    counts = np.array([10.0])  # deff = 1 + 0,1 · 9 = 1,9
    same = Dependence(gamma, 1.0, tuple((gamma, 1.0) for _ in range(10)))
    assert same.df(counts) == 30  # zgodny jackknife: górna granica
    jack = tuple((gamma * f, 1.0) for f in np.linspace(0.5, 1.5, 10))
    spread = Dependence(gamma, 1.0, jack)
    ds = np.array([1 + 0.9 * f for f in np.linspace(0.5, 1.5, 10)])
    var = 9 / 10 * float(((ds - ds.mean()) ** 2).sum())
    assert spread.df(counts) == int(min(max(2 * 1.9**2 / var, 2), 30))


def _flat(g0: float) -> Dependence:
    gamma = np.zeros(KERNEL_DAYS + 1)
    gamma[0] = g0
    return Dependence(gamma, 1.0, ())


def _const(g: float) -> Dependence:
    return Dependence(np.full(KERNEL_DAYS + 1, g), 1.0, ())


def test_floors_use_regime_kernel_for_chosen() -> None:
    rng = np.random.default_rng(8)
    decided = T0 + np.sort(rng.integers(0, 400 * DAY, size=2_000))
    base = rng.normal(size=2_000)
    chosen = np.zeros(2_000, dtype=bool)
    chosen[::5] = True
    regime = np.where(np.arange(2_000) % 5 == 0, "wysoka", "niska").astype(np.str_)
    plain = DependenceModel(_flat(0.0), {})
    floors, dfs = dependence_floors(plain, decided, base, chosen, regime)
    assert floors["bez ML"] == pytest.approx(base.std(ddof=1) / math.sqrt(2_000))
    s = base[chosen].std(ddof=1)
    assert floors["z ML"] == pytest.approx(s / math.sqrt(400))
    assert floors["z ML − bez ML"] == pytest.approx(s * math.sqrt(1 / 400 - 1 / 2_000))
    assert dfs == {"bez ML": 30, "z ML": 30, "z ML − bez ML": 30}
    # wszystkie wybrane (co 5. indeks) są w reżimie „wysoka”
    strong = DependenceModel(_flat(0.0), {"wysoka": _const(0.01), "niska": _const(5.0)})
    floors2, _ = dependence_floors(strong, decided, base, chosen, regime)
    assert floors2["bez ML"] == floors["bez ML"]  # całość: jądro całości
    assert floors2["z ML"] > floors["z ML"] * 1.5  # jądro reżimu wybranych
    # reżim bez wybranych („niska”) nie wpływa
    counts = np.bincount((decided[chosen] - decided.min()) // DAY).astype(float)
    deff = _const(0.01).design_effect(counts)
    assert floors2["z ML"] == pytest.approx(s / math.sqrt(400) * math.sqrt(deff))
    none, df0 = dependence_floors(None, decided, base, chosen, regime)
    assert set(none.values()) == {0.0}
    assert set(df0.values()) == {0}


def test_with_dependence_raises_sd_sets_t_rescales_skew_and_needs_measurement() -> None:
    st = SubsetStat("bez ML", 500, 0.1, 0.02, 0.6, enough=True)
    up = with_dependence(st, floor_sd=0.04, df=10)
    assert (up.sd, up.df, up.enough) == (0.04, 10, True)
    assert up.skew == 0.0  # dodatnia skośność nie łagodzi progu
    neg = with_dependence(SubsetStat("x", 500, 0.1, 0.02, -0.8, True), floor_sd=0.04, df=10)
    assert neg.skew == pytest.approx(-0.8 / 8)
    assert with_dependence(st, floor_sd=0.01, df=10).sd == 0.02
    assert not with_dependence(st, floor_sd=0.04, df=0).enough
    assert not with_dependence(st, floor_sd=0.0, df=10).enough
    assert with_dependence(st, floor_sd=0.04, df=0).p_value() == 1.0


def test_t_distribution_p_value_and_quantile_match_scipy() -> None:
    st = SubsetStat("x", 500, 0.1, 0.04, 0.0, enough=True, df=7)
    assert st.p_value() == pytest.approx(float(STUDENT.sf(2.5, 7)), rel=1e-9)
    assert st.quantile(0.005) == pytest.approx(0.1 + 0.04 * float(STUDENT.ppf(0.005, 7)), rel=1e-9)
    assert st.p_value() > SubsetStat("x", 500, 0.1, 0.04, 0.0, enough=True).p_value()
    d = holm_decisions([st])[0]
    assert d.lower_r == pytest.approx(0.1 + 0.04 * float(STUDENT.ppf(0.005, 7)), rel=1e-9)


def test_years_positive_worst_year_rule() -> None:
    row = {"n": 100, "sum_r": 5.0, "n_ml": 40, "sum_r_ml": 4.0, "covered": 80}
    assert years_positive({"2025": row, "2026": row}) == {
        "bez ML": True,
        "z ML": True,
        "z ML − bez ML": True,
    }
    bad = {**row, "sum_r": -1.0}
    assert years_positive({"2025": row, "2026": bad})["bez ML"] is False
    worse_ml = {**row, "sum_r_ml": 1.0}  # 0,025 < 0,05 = średnia wszystkich
    got = years_positive({"2025": row, "2026": worse_ml})
    assert got["z ML"] is True
    assert got["z ML − bez ML"] is False
    small = {"n": 10, "sum_r": -5.0, "n_ml": 5, "sum_r_ml": -1.0, "covered": 5}
    assert all(years_positive({"2025": row, "2026": small}).values())  # mały rok pominięty


def test_frozen_proof_requires_chosen_in_most_21_day_periods() -> None:
    rng = np.random.default_rng(12)
    n = 4_000
    proof_dec = T0 + np.sort(rng.integers(0, 182 * DAY, size=n))
    base = rng.normal(0.5, 1.0, size=n)
    early = (proof_dec - T0) < 42 * DAY  # wybrane tylko w 2 okresach 21 dni z 9
    chosen = early & (rng.random(n) < 0.5)
    stats, _, periods = proof_stats(base, chosen, proof_dec, 0)
    assert periods == 2
    by = {s.key: s for s in stats}
    assert by["bez ML"].enough
    assert not by["z ML"].enough
    assert not by["z ML − bez ML"].enough
    spread = rng.random(n) < 0.3
    stats, _, periods = proof_stats(base, spread, proof_dec, 0)
    assert periods is not None
    assert periods >= 7
    assert all(s.enough for s in stats if s.key != "z ML − bez ML")


@pytest.mark.parametrize("switch", [0.0, 180.0])
def test_regime_drift_false_positives_held_on_frozen_window(switch: float) -> None:
    """Sedno M63: szum z dryfem reżimu (AR(1) 21 dni albo poziomy przełączane średnio co 180
    dni), okno estymacji 1775 dni, dowód 182 dni (zamrożony okres), α = 0,05. Klasyczne
    odchylenie daje fałszywe „tak” wielokrotnie ponad α; dolna granica z jądra okna estymacji
    i rozkład t trzymają poziom (symulacja M63: 4–6%)."""
    rng = np.random.default_rng(11 if not switch else 21)
    runs, alpha = 300, 0.05
    naive = robust = 0
    for _ in range(runs):
        decided, y = _regime(rng, 1_775 + 182, 10, 0.02, switch=switch)
        cut = T0 + 1_775 * DAY
        est, pr = decided < cut, decided >= cut
        base = y[pr]
        n = base.size
        classic = float(base.std(ddof=1)) / math.sqrt(n)
        st = SubsetStat("bez ML", n, float(base.mean()), classic, 0.0, enough=True)
        naive += st.p_value() <= alpha
        dep = measure_dependence(decided[est], y[est])
        model = None if dep is None else DependenceModel(dep, {})
        none = np.zeros(n, dtype=bool)
        floors, dfs = dependence_floors(model, decided[pr], base, none, np.full(n, "brak"))
        out = with_dependence(st, floor_sd=floors["bez ML"], df=dfs["bez ML"])
        robust += out.p_value() <= alpha
    assert naive / runs > 0.12
    assert 0.01 < robust / runs < 0.09  # nie trywialnie zero (np. zawsze „za mało danych”)
