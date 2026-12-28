"""Dowód historyczny, ACI i detektor nowości (krok M3; tabela wartości referencyjnych G20c:
shrinkage = wzór zamknięty do 1e-9, bootstrap stacjonarny = `arch` (5. percentyl ± 0,01 R),
ACI: pokrycie 80% i brak użycia nierozliczonych wyników, nowość: ≥ 95% spoza rozkładu
(przesunięcie 5σ) przy ≤ 5% fałszywych)."""

from __future__ import annotations

import math

import numpy as np
import pytest
from arch.bootstrap import StationaryBootstrap  # pyright: ignore[reportMissingTypeStubs]

from goatcash.brain.api import (
    AdaptiveConformal,
    NoveltyDetector,
    bootstrap_p_value,
    difference_stat,
    holm_levels,
    holm_reject,
    lower_bound,
    selected_stat,
    shrunk_mean,
    stationary_bootstrap_means,
)


def test_shrunk_mean_closed_form() -> None:
    values = [1.0, -0.5, 2.0, 0.25]
    # normalny prior N(0, σ²/k): Σx / (n + k)
    assert shrunk_mean(values, prior_n=6) == pytest.approx(2.75 / 10, abs=1e-12)
    assert shrunk_mean(values, prior_n=0) == pytest.approx(sum(values) / 4, abs=1e-12)
    assert shrunk_mean([], prior_n=5) == 0.0
    big = [0.3] * 10_000
    assert shrunk_mean(big, prior_n=30) == pytest.approx(0.3 * 10_000 / 10_030, rel=1e-12)


def test_stationary_bootstrap_matches_arch_fifth_percentile() -> None:
    rng = np.random.default_rng(3)
    # seria z autokorelacją (AR(1)) i średnią 0,1 R
    x = np.empty(600)
    x[0] = 0.0
    for t in range(1, 600):
        x[t] = 0.4 * x[t - 1] + rng.normal(0, 1)
    x = x + 0.1
    ours = lower_bound(x.tolist(), alpha=0.05, block=10, reps=20_000, seed=1)
    bs = StationaryBootstrap(10, x, seed=7)
    ref_means = np.array(
        [float(np.mean(data[0][0])) for data in bs.bootstrap(20_000)]  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType, reportUnknownVariableType]
    )
    ref = float(np.quantile(ref_means, 0.05))
    assert ours == pytest.approx(ref, abs=0.01)
    means = stationary_bootstrap_means(x.tolist(), block=10, reps=2_000, seed=1)
    assert float(means.mean()) == pytest.approx(float(x.mean()), abs=0.02)
    assert 0.0 <= bootstrap_p_value(means) <= 1.0


def test_holm_hand_example() -> None:
    p = [0.01, 0.04, 0.03, 0.005]
    # posortowane: 0,005 (4), 0,01 (3), 0,03 (2), 0,04 (1) → poziomy 0,0125, 0,0167, 0,025, 0,05
    assert holm_levels(p) == pytest.approx([0.05 / 3, 0.05, 0.05 / 2, 0.05 / 4])
    assert holm_reject(p) == [True, False, False, True]  # 0,03 > 0,025 zatrzymuje procedurę
    assert holm_reject([0.001, 0.2]) == [True, False]


def test_aci_reaches_target_coverage_on_exchangeable_and_drifting_data() -> None:
    rng = np.random.default_rng(5)
    for drift in (0.0, 0.002):
        aci = AdaptiveConformal(alpha=0.2, gamma=0.005)
        # model kwantylowy celowo za wąski (q10–q90 dla σ = 0,6), dane σ = 1 z dryfem
        aci.calibrate([-0.77] * 200, [0.77] * 200, rng.normal(0, 1, 200).tolist())
        hits: list[bool] = []
        for t in range(6_000):
            y = rng.normal(drift * t, 1.0)
            hits.append(aci.settle(-0.77, 0.77, y))
        coverage = float(np.mean(hits[1_000:]))
        assert 0.77 <= coverage <= 0.83, (drift, coverage)


def test_aci_does_not_use_unsettled_outcomes() -> None:
    aci = AdaptiveConformal(alpha=0.2, gamma=0.01)
    aci.calibrate([0.0] * 50, [1.0] * 50, np.linspace(-1, 2, 50).tolist())
    before = (aci.alpha_t, aci.interval(0.0, 1.0), len(aci.scores))
    for _ in range(100):  # same zapytania o przedział (wyniki nierozliczone): bez zmian
        aci.interval(0.0, 1.0)
    assert (aci.alpha_t, aci.interval(0.0, 1.0), len(aci.scores)) == before
    aci.settle(0.0, 1.0, 5.0)  # rozliczony, poza przedziałem → α_t maleje, przedział szerszy
    assert aci.alpha_t == pytest.approx(0.2 + 0.01 * (0.2 - 1.0))
    lo, hi = aci.interval(0.0, 1.0)
    assert hi - lo > before[1][1] - before[1][0]


def test_novelty_detects_5_sigma_shift_with_few_false_alarms() -> None:
    rng = np.random.default_rng(9)
    train = rng.normal(0, 1, size=(4_000, 8))
    det = NoveltyDetector(false_rate=0.02, seed=1).fit(train)
    same = rng.normal(0, 1, size=(4_000, 8))
    shifted = rng.normal(0, 1, size=(2_000, 8))
    shifted[:, 0] += 5.0
    false_rate = float(det.is_novel(same).mean())
    detected = float(det.is_novel(shifted).mean())
    assert false_rate <= 0.05, false_rate
    assert detected >= 0.95, detected
    with pytest.raises(RuntimeError):
        NoveltyDetector().is_novel(same)
    assert not math.isnan(det.threshold)


def test_novelty_detects_joint_shift_of_all_features() -> None:
    """Przesunięcie całego wektora o 5σ (norma) też jest wykrywane (składnik Isolation Forest
    i z-score razem)."""
    rng = np.random.default_rng(10)
    train = rng.normal(0, 1, size=(4_000, 8))
    det = NoveltyDetector(false_rate=0.02, seed=2).fit(train)
    shifted = rng.normal(0, 1, size=(2_000, 8)) + 5.0 / math.sqrt(8)
    assert float(det.is_novel(shifted).mean()) >= 0.5


def test_holm_is_stepwise_and_lower_bound_never_positive_without_rejection() -> None:
    """Recenzja G20c (P2): p = 0,00264 i 0,00477 przy α = 0,005 dla m = 2: pierwszy krok
    (poziom 0,0025) nie odrzuca, więc drugi też nie, a jego dolna granica liczona na poziomie
    0,0025 (nie 0,005) nie jest dodatnia."""
    from statistics import NormalDist  # noqa: PLC0415

    from goatcash.brain.api import SubsetStat, holm_decisions  # noqa: PLC0415

    n = NormalDist()
    stats = [
        SubsetStat("a", 500, n.inv_cdf(1 - p), 1.0, 0.0, enough=True) for p in (0.00264, 0.00477)
    ]
    ds = holm_decisions(stats, alpha=0.005)
    assert [d.p_value for d in ds] == pytest.approx([0.00264, 0.00477], abs=1e-9)
    assert [d.rejected for d in ds] == [False, False]
    assert [d.level for d in ds] == pytest.approx([0.0025, 0.0025])
    assert all(d.lower_r <= 0 for d in ds)
    # gdy pierwszy przechodzi: drugi na poziomie α
    stats = [SubsetStat("a", 500, n.inv_cdf(1 - p), 1.0, 0.0, enough=True) for p in (0.001, 0.004)]
    ds = holm_decisions(stats, alpha=0.005)
    assert [d.rejected for d in ds] == [True, True]
    assert [d.level for d in ds] == pytest.approx([0.0025, 0.005])
    assert all(d.lower_r > 0 for d in ds)


def test_cornish_fisher_quantile_and_p_value_are_consistent() -> None:
    from goatcash.brain.api import SubsetStat  # noqa: PLC0415

    for skew in (-0.8, 0.0, 0.5):
        st = SubsetStat("x", 500, 0.12, 0.04, skew, enough=True)
        p = st.p_value()
        assert st.quantile(p) == pytest.approx(0.0, abs=1e-9)  # granica = 0 dokładnie przy p
    # ujemna skośność przesuwa lewy ogon w dół: dolna granica niższa niż ze wzoru normalnego
    neg = SubsetStat("x", 500, 0.12, 0.04, -0.8, enough=True)
    flat = SubsetStat("x", 500, 0.12, 0.04, 0.0, enough=True)
    assert neg.quantile(0.005) < flat.quantile(0.005)
    assert SubsetStat("x", 50, 1.0, 0.1, 0.0, enough=False).p_value() == 1.0


def test_small_or_degenerate_samples_give_no_bound() -> None:
    from goatcash.brain.api import MIN_N, families_evidence  # noqa: PLC0415

    ev = families_evidence([[2.0, 2.0], [0.5] * (MIN_N + 50)])
    assert all(math.isnan(e.lower_r) for e in ev)  # za mało albo sd = 0: brak granicy


def test_families_evidence_matches_arch_sd_and_holm() -> None:
    from goatcash.brain.api import families_evidence  # noqa: PLC0415

    rng = np.random.default_rng(12)
    series: list[list[float]] = [rng.normal(mu, 1.0, 400).tolist() for mu in (0.3, 0.0, -0.1)]
    ev = families_evidence(series, alpha=0.05, reps=3_000, seed=4, block=10)
    for e, s in zip(ev, series, strict=True):
        assert e.mean_r == pytest.approx(float(np.mean(s)), abs=1e-12)
        boot = StationaryBootstrap(10, np.asarray(s), seed=2)
        ref = [float(np.mean(d[0][0])) for d in boot.bootstrap(3_000)]  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType, reportUnknownVariableType]
        iid = float(np.std(s, ddof=1)) / math.sqrt(len(s))
        assert e.sd_boot == pytest.approx(max(float(np.std(ref, ddof=1)), iid), rel=0.05)
    assert ev[0].lower_r > 0
    assert ev[2].lower_r < 0


def _regime_series(
    rng: np.random.Generator, days: int = 500, per_day: int = 24
) -> tuple[np.ndarray, np.ndarray]:
    """Wyniki bez przewagi ze wspólnym dryfem reżimu w dniu (OU, korelacja ok. 21 dni)."""
    a = np.empty(days)
    a[0] = rng.normal()
    phi = math.exp(-1 / 21)
    for t in range(1, days):
        a[t] = phi * a[t - 1] + math.sqrt(1 - phi * phi) * rng.normal()
    day = np.repeat(np.arange(days), per_day)
    y = 0.4 * a[day] + rng.normal(size=day.size)
    return y, day


def test_selected_stat_equals_mean_and_paired_with_difference() -> None:
    """„z ML” = średnia wybranych; ta sama losowość co różnica (wspólne próby pełnej serii)."""
    rng = np.random.default_rng(11)
    y, _ = _regime_series(rng, days=120)
    chosen = rng.random(y.size) < 0.1
    st = selected_stat("z ML", y.tolist(), chosen.tolist(), periods=25, block=500.0, seed=3)
    assert st.mean == pytest.approx(float(y[chosen].mean()), abs=1e-12)
    assert st.n == int(chosen.sum())
    # odchylenie nie mniejsze niż klasyczne s/√n wybranych
    assert st.sd >= float(y[chosen].std(ddof=1)) / math.sqrt(st.n) - 1e-12
    d = difference_stat("d", y.tolist(), chosen.tolist(), block=500.0, seed=3)
    assert d.mean == pytest.approx(st.mean - float(y.mean()), abs=1e-12)
    with pytest.raises(ValueError, match="brak wybranych"):
        selected_stat("z ML", [1.0, 2.0], [False, False], periods=25)


def test_selected_stat_needs_choices_spread_over_periods() -> None:
    """Recenzja M62 P1: wybrane skupione w kilku okresach 21 dni to za mało danych, choćby
    okno było długie i wybranych dużo; od MIN_BLOCKS okresów statystyka jest liczona."""
    rng = np.random.default_rng(5)
    y, day = _regime_series(rng)
    chosen = (day // 21) % 3 == 0
    block = y.size * 21 / 500
    few = selected_stat("z ML", y.tolist(), chosen.tolist(), periods=19, block=block)
    many = selected_stat("z ML", y.tolist(), chosen.tolist(), periods=20, block=block)
    assert few.n >= 200
    assert not few.enough
    assert few.p_value() == 1.0
    assert many.enough


def test_difference_stat_needs_choices_spread_over_periods() -> None:
    """Recenzja M63 P1-d: różnica „z ML − bez ML” ma ten sam warunek rozłożenia wybranych
    w czasie co „z ML”; bez `periods` (stare wywołania) warunek nie obowiązuje."""
    rng = np.random.default_rng(5)
    y, day = _regime_series(rng)
    chosen = (day // 21) % 3 == 0
    block = y.size * 21 / 500
    few = difference_stat("d", y.tolist(), chosen.tolist(), block=block, periods=19)
    many = difference_stat("d", y.tolist(), chosen.tolist(), block=block, periods=20)
    free = difference_stat("d", y.tolist(), chosen.tolist(), block=block)
    assert not few.enough
    assert many.enough
    assert free.enough
    low = difference_stat("d", y.tolist(), chosen.tolist(), block=block, periods=7, min_periods=7)
    assert low.enough


def test_selected_stat_keeps_clustered_choice_together_in_calendar_blocks() -> None:
    """Wybór skupiony w reżimach: bloki w czasie kalendarza (pełna seria) dają odchylenie
    średniej co najmniej takie jak blok z gęstości samych wybranych, który tnie reżim."""
    rng = np.random.default_rng(9)
    y, day = _regime_series(rng)
    hot = np.isin(day // 7, rng.choice(500 // 7, size=12, replace=False))
    chosen = hot & (rng.random(y.size) < 0.5)
    full_block = y.size * 21 / 500
    calendar = selected_stat("z ML", y.tolist(), chosen.tolist(), periods=20, block=full_block)
    own_block = max(1.0, int(chosen.sum()) * 21 / 500)
    from goatcash.brain.api import subset_stat  # noqa: PLC0415

    naive = subset_stat("z ML", y[chosen].tolist(), block=own_block)
    assert calendar.sd > 1.3 * naive.sd
