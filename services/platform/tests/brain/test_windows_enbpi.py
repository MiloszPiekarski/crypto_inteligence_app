"""Trzy okna z embargiem (zasada 4) i ACI wobec EnbPI z MAPIE (tabela G20c: pokrycie 80%
według zasady 7, szerokość ± 5% referencji przy danych wymienialnych)."""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.brain.api import AdaptiveConformal, three_windows

H = 3_600_000


@settings(max_examples=200, deadline=None)
@given(
    starts=st.lists(st.integers(0, 1_000), min_size=1, max_size=80),
    lengths=st.lists(st.integers(1, 48), min_size=80, max_size=80),
    t_calib=st.integers(200, 500),
    gap=st.integers(100, 400),
    embargo=st.integers(0, 48),
)
def test_windows_disjoint_and_no_label_crosses_into_next_window(
    starts: list[int], lengths: list[int], t_calib: int, gap: int, embargo: int
) -> None:
    decided = np.array([s * H for s in starts], dtype=np.int64)
    known = decided + np.array(lengths[: len(starts)], dtype=np.int64) * H
    tc, tp = t_calib * H, (t_calib + embargo + gap) * H
    w = three_windows(decided, known, tc, tp, embargo * H)
    parts = [set(w.train.tolist()), set(w.calib.tolist()), set(w.proof.tolist())]
    assert not parts[0] & parts[1]
    assert not parts[1] & parts[2]
    assert not parts[0] & parts[2]
    assert all(known[i] <= tc for i in parts[0])  # trening: etykiety znane przed kalibracją
    assert all(known[i] <= tp for i in parts[1])  # kalibracja: znane przed dowodem
    assert all(decided[i] >= tc + embargo * H for i in parts[1])
    assert all(decided[i] >= tp + embargo * H for i in parts[2])


def test_late_label_trap_is_rejected_from_training() -> None:
    decided = np.array([0, 10 * H, 95 * H], dtype=np.int64)
    known = np.array([5 * H, 12 * H, 130 * H], dtype=np.int64)  # trzecia rozliczona po granicy
    w = three_windows(decided, known, 100 * H, 200 * H, 24 * H)
    assert w.train.tolist() == [0, 1]
    assert w.calib.tolist() == []  # decyzja 95 h jest przed t_calib + embargo
    with pytest.raises(ValueError, match="przed decyzją"):
        three_windows(np.array([5], dtype=np.int64), np.array([1], dtype=np.int64), 10, 20, 1)
    with pytest.raises(ValueError, match="embargo"):
        three_windows(decided, known, 100, 110, 50)


def test_aci_coverage_close_to_mapie_enbpi_on_exchangeable_data() -> None:
    """Dane wymienialne (y = 2x + szum): ACI na reszcie modelu liniowego i EnbPI z MAPIE
    dają pokrycie 80% w przedziale zasady 7 i szerokość w granicach ± 5% (tabela G20c)."""
    from mapie.regression import TimeSeriesRegressor  # noqa: PLC0415  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]
    from mapie.subsample import BlockBootstrap  # noqa: PLC0415  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]
    from sklearn.linear_model import LinearRegression  # noqa: PLC0415  # pyright: ignore[reportMissingTypeStubs]

    rng = np.random.default_rng(4)
    n_train, n_test = 1_500, 2_000
    x = rng.normal(0, 1, size=(n_train + n_test, 1))
    y = 2 * x[:, 0] + rng.normal(0, 1, size=n_train + n_test)
    xtr, ytr, xte, yte = x[:n_train], y[:n_train], x[n_train:], y[n_train:]
    # ACI: przedział punktowy (dół = góra = prognoza), skalibrowany resztami
    pred_tr, pred_te = 2 * xtr[:, 0], 2 * xte[:, 0]
    aci = AdaptiveConformal(alpha=0.2, gamma=0.005)
    aci.calibrate(pred_tr.tolist(), pred_tr.tolist(), ytr.tolist())
    widths: list[float] = []
    hits: list[bool] = []
    for p, yy in zip(pred_te, yte, strict=True):
        lo, hi = aci.interval(float(p), float(p))
        widths.append(hi - lo)
        hits.append(aci.settle(float(p), float(p), float(yy)))
    aci_cov, aci_width = float(np.mean(hits)), float(np.mean(widths))
    # EnbPI (MAPIE)
    cv = BlockBootstrap(n_resamplings=20, length=20, overlapping=True, random_state=1)
    enbpi = TimeSeriesRegressor(LinearRegression(), method="enbpi", cv=cv, agg_function="mean")
    enbpi.fit(xtr, ytr)  # pyright: ignore[reportUnknownMemberType]
    _, bounds = enbpi.predict(xte, confidence_level=0.8)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    arr: npt.NDArray[np.float64] = np.asarray(bounds, dtype=float)  # pyright: ignore[reportUnknownArgumentType]
    lo, hi = arr[:, 0, 0], arr[:, 1, 0]
    ref_cov = float(np.mean((yte >= lo) & (yte <= hi)))
    ref_width = float(np.mean(hi - lo))
    assert 0.77 <= aci_cov <= 0.83
    assert 0.77 <= ref_cov <= 0.83
    assert aci_width == pytest.approx(ref_width, rel=0.05)


def test_aci_without_adaptation_equals_crepes_split_conformal() -> None:
    """Tabela G20c (crepes): ACI z gamma = 0 to klasyczny przedział konformalny; przy prognozie
    punktowej (dół = góra) daje te same przedziały co `crepes.ConformalRegressor`."""
    from crepes import ConformalRegressor  # noqa: PLC0415  # pyright: ignore[reportMissingTypeStubs]

    rng = np.random.default_rng(8)
    pred = rng.normal(0, 1, 300)
    y = pred + rng.standard_t(4, 300)
    aci = AdaptiveConformal(alpha=0.2, gamma=0.0)
    aci.calibrate(pred.tolist(), pred.tolist(), y.tolist())
    ref = ConformalRegressor()
    ref.fit(np.abs(y - pred))  # pyright: ignore[reportUnknownMemberType]
    test = np.array([-1.0, 0.0, 0.7, 2.5])
    want: npt.NDArray[np.float64] = np.asarray(ref.predict_int(test, confidence=0.8), dtype=float)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    for i, t in enumerate(test):
        assert aci.interval(float(t), float(t)) == pytest.approx(tuple(want[i]), abs=1e-12)
