"""Badanie rodziny na historii (M3 c) na danych syntetycznych: wbudowana przewaga zależna
od cechy daje dodatnią różnicę „z ML − bez ML”; różnica średnich z bootstrapu par."""

from __future__ import annotations

import math
import random

import numpy as np
import polars as pl
import pytest

from goatcash.brain.api import (
    EnsembleConfig,
    FamilyEpisodes,
    ScanParams,
    StudyConfig,
    bootstrap_block,
    chosen_periods,
    difference_lower_bound,
    evaluate_episodes,
    family_episodes,
    pool_episodes,
    regime_labels,
    study_family,
    variance_ratio,
)
from goatcash.features.api import MINUTE_FEATURES

M = 60_000
T0 = 1_704_067_200_000


def test_difference_lower_bound_detects_selection_edge_and_not_random_mask() -> None:
    rng = np.random.default_rng(3)
    x = rng.normal(0, 1, 2_000)
    good = rng.uniform(0, 1, 2_000) < 0.3
    x[good] += 0.5
    diff, sd, lower = difference_lower_bound(x.tolist(), good.tolist(), reps=1_000)
    assert diff == pytest.approx(float(x[good].mean() - x.mean()), abs=1e-12)
    assert lower > 0
    assert sd > 0
    random_mask = rng.uniform(0, 1, 2_000) < 0.3
    _, _, lower_rand = difference_lower_bound(x.tolist(), random_mask.tolist(), reps=1_000)
    assert lower_rand < 0
    with pytest.raises(ValueError, match="brak wybranych"):
        difference_lower_bound([1.0, 2.0], [False, False])


def candles(days: int, seed: int) -> pl.DataFrame:
    rng = random.Random(seed)
    price = 100.0
    rows: list[tuple[float, ...]] = []
    for i in range(days * 1440):
        o = price
        c = o * math.exp(rng.gauss(0, 0.0015))
        h, low = max(o, c) * 1.0004, min(o, c) * 0.9996
        price = c
        ts = T0 + i * M
        rows.append((ts, o, h, low, c, rng.uniform(1, 10), ts + 65_000))
    schema = ["ts_ms", "open", "high", "low", "close", "volume", "known_at_ms"]
    return pl.DataFrame(rows, schema=schema, orient="row").with_columns(
        pl.col("ts_ms").cast(pl.Int64), pl.col("known_at_ms").cast(pl.Int64)
    )


def test_study_runs_end_to_end_on_random_walk_without_inventing_edge() -> None:
    df = candles(80, 1)
    cfg = StudyConfig(
        family="mean_reversion",
        t_calib=T0 + 40 * 1440 * M,
        t_proof=T0 + 60 * 1440 * M,
        embargo_ms=12 * 3_600_000,
        ensemble=EnsembleConfig(n_models=5, rounds=40, min_data_in_leaf=20),
    )
    out = study_family(df, cfg)
    assert out["candidates_raw"] >= out["candidates"] >= out["episodes"] > 0
    assert out["status"] == "ok", out  # cała ścieżka: zespół, ACI, dowód
    assert out["train"] >= 200
    assert 0.6 <= out["coverage_80"] <= 0.95  # ACI na małej próbie wokół 80%
    subsets = {s["stat"]["key"]: s for s in out["subsets"]}
    # błądzenie losowe: brak prawdziwej przewagi, więc nic nie jest odrzucone i brak
    # dodatniej dolnej granicy
    for s in subsets.values():
        assert not s["decision"]["rejected"]
        assert s["decision"]["lower_r"] is None or s["decision"]["lower_r"] <= 0
    assert sum(v["n"] for v in out["years"].values()) == subsets["bez ML"]["stat"]["n"]
    assert set(out["regimes"]) <= {"niska", "średnia", "wysoka", "brak"}


def test_features_at_chunked_equals_full_computation() -> None:
    from goatcash.brain._impl.study import ARCHIVAL, features_at  # noqa: PLC0415
    from goatcash.features.api import compute_minute_features  # noqa: PLC0415

    df = candles(5, 2)  # 7200 minut
    times = [int(t) + 65_000 for t in df["ts_ms"].to_list()[1500::97]]
    chunked = features_at(df, times, chunk=1_000)
    full = compute_minute_features(df)
    for row in chunked.iter_rows(named=True):
        ref = full.filter(pl.col("known_at_ms") <= row["decided_ms"]).tail(1).row(0, named=True)
        for name in ARCHIVAL:
            a, b = row[name], ref[name]
            assert (a is None and b is None) or a == pytest.approx(b, rel=1e-9, abs=1e-12), name


def test_features_at_between_known_times_uses_last_known_row() -> None:
    """Recenzja G20c (Ś7): decyzje między chwilami poznania; mutant `strategy="forward"`
    wziąłby następny (jeszcze nieznany) wiersz."""
    from goatcash.brain._impl.study import ARCHIVAL, features_at  # noqa: PLC0415
    from goatcash.features.api import compute_minute_features  # noqa: PLC0415

    df = candles(4, 3)
    times = [int(t) + 65_000 + 30_000 for t in df["ts_ms"].to_list()[1500::211]]
    chunked = features_at(df, times, chunk=1_000)
    assert chunked.height == len(times)
    full = compute_minute_features(df)
    for row in chunked.iter_rows(named=True):
        ref = full.filter(pl.col("known_at_ms") <= row["decided_ms"]).tail(1).row(0, named=True)
        assert ref["known_at_ms"] < row["decided_ms"]
        for name in ARCHIVAL[:10]:
            a, b = row[name], ref[name]
            assert (a is None and b is None) or a == pytest.approx(b, rel=1e-9, abs=1e-12)


def test_regime_bounds_come_only_from_training() -> None:
    rng = np.random.default_rng(5)
    train = rng.uniform(0, 1, 3_000)
    proof = np.array([0.1, 0.5, 0.9, np.nan])
    labels = regime_labels(train, proof).tolist()
    assert labels == ["niska", "średnia", "wysoka", "brak"]
    # okno dowodu przesunięte w górę nie zmienia granic (wszystko „wysoka”)
    assert set(regime_labels(train, proof[:3] + 10).tolist()) == {"wysoka"}


def test_study_applies_cost_floor_and_reports_rejected() -> None:
    """M57 w badaniu: kandydaci przed progiem są liczeni, a próg 0 R odrzuca wszystkich."""
    df = candles(3, 2)
    cfg = StudyConfig(
        family="mean_reversion",
        t_calib=T0 + 1 * 1440 * M,
        t_proof=T0 + 2 * 1440 * M,
        embargo_ms=3_600_000,
        scan_params=ScanParams(max_cost_r=0.0),
    )
    out = study_family(df, cfg)
    assert out["candidates_raw"] > 0
    assert out["candidates"] == 0
    assert out["status"] == "brak epizodów"


def test_pooled_single_pair_equals_study_family() -> None:
    """Rozdzielenie na epizody i ocenę nie zmienia wyniku pary (M59)."""
    df = candles(80, 1)
    cfg = StudyConfig(
        family="mean_reversion",
        t_calib=T0 + 40 * 1440 * M,
        t_proof=T0 + 60 * 1440 * M,
        embargo_ms=12 * 3_600_000,
        ensemble=EnsembleConfig(n_models=5, rounds=40, min_data_in_leaf=20),
    )
    ep = family_episodes(df, cfg)
    assert evaluate_episodes(pool_episodes([ep]), cfg) == study_family(df, cfg)


def _ep(decided: list[int], y: list[float], raw: int) -> FamilyEpisodes:
    d = np.array(decided, dtype=np.int64)
    return FamilyEpisodes(
        np.array([[float(v)] for v in y]), np.array(y), np.array(y) / 10, d, d + 65_000, raw, len(y)
    )


def test_pool_episodes_orders_by_decision_time_and_sums_counts() -> None:
    a = _ep([10, 30, 50], [1.0, 3.0, 5.0], 7)
    b = _ep([20, 30, 40], [2.0, 3.5, 4.0], 5)
    pooled = pool_episodes([a, b])
    assert pooled.decided.tolist() == [10, 20, 30, 30, 40, 50]
    assert pooled.y.tolist() == [1.0, 2.0, 3.0, 3.5, 4.0, 5.0]  # remis: kolejność par
    assert pooled.x[:, 0].tolist() == pooled.y.tolist()  # cechy idą z wynikiem
    assert pooled.cost.tolist() == [v / 10 for v in pooled.y.tolist()]
    assert pooled.known.tolist() == [t + 65_000 for t in pooled.decided.tolist()]
    assert (pooled.candidates_raw, pooled.candidates, pooled.pairs) == (12, 6, 2)
    with pytest.raises(ValueError, match="brak par"):
        pool_episodes([])


def test_bootstrap_block_is_episodes_per_21_days() -> None:
    """Zasada 12: blok = epizody z 21 dni okna; liczba bloków n / blok = dni / 21."""
    for n in (1, 37, 256, 23_169):
        for days in (30.0, 182.0, 500.0):
            block = bootstrap_block(n, days)
            assert block >= 1.0
            if n * 21 / days >= 1.0:
                assert math.isclose(n / block, days / 21)
    assert bootstrap_block(5, 0.0) == 5 * 21  # okno krótsze niż dzień liczone jako 1 dzień


def test_ml_subset_spread_over_time_can_be_tested() -> None:
    """M62: rzadki, ale rozłożony w czasie podzbiór „z ML” (ok. 3% epizodów) jest liczony
    z prób pełnej serii (bloki w czasie kalendarza) i z prawdziwą przewagą zostaje odrzucony;
    dawniej podzbiór dostawał blok całości liczony w swoich epizodach i zawsze p = 1. Trening
    ≥ 10 okresów 126 dni, żeby zależność w czasie dała się zmierzyć (M63)."""
    rng = np.random.default_rng(7)
    days, per_day = 1_900, 20
    n = days * per_day
    decided = np.sort(rng.integers(0, days * 1440, size=n)).astype(np.int64) * M + T0
    archival = [f for f in MINUTE_FEATURES if f.origin == "archival"]
    x = rng.normal(size=(n, len(archival)))
    signal = x[:, 0] > 1.9
    y = np.where(signal, 1.0, -0.2) + rng.normal(scale=0.3, size=n)
    ep = FamilyEpisodes(x, y, np.where(signal, 0.4, 0.1), decided, decided + 65_000, n, n)
    cfg = StudyConfig(
        family="breakout",
        t_calib=T0 + 1_300 * 1440 * M,
        t_proof=T0 + 1_450 * 1440 * M,
        embargo_ms=12 * 3_600_000,
        ensemble=EnsembleConfig(n_models=20, rounds=40, min_data_in_leaf=20),
    )
    out = evaluate_episodes(ep, cfg)
    assert out["status"] == "ok"
    assert out["dependence"]["df"] >= 9
    subsets = {s["stat"]["key"]: s for s in out["subsets"]}
    # BA-14: z tych samych transakcji odchodzi jeszcze raz koszt: 0,1 R i 0,4 R przy sygnale
    share = float(np.mean(signal[decided >= cfg.t_proof]))
    mean = {k: s["stat"]["mean"] for k, s in subsets.items()}
    assert out["costs_x2"]["bez ML"] == pytest.approx(mean["bez ML"] - 0.1 - 0.3 * share, abs=2e-3)
    assert mean["z ML"] - 0.41 < out["costs_x2"]["z ML"] < mean["z ML"] - 0.35
    ml = subsets["z ML"]
    assert ml["stat"]["df"] == out["dependence"]["df"]
    assert ml["stat"]["n"] >= 200
    assert out["ml_periods"] >= 20
    assert ml["stat"]["enough"]
    assert ml["decision"]["p"] < 1e-6
    assert ml["decision"]["rejected"]
    assert ml["decision"]["lower_r"] > 0.5


def test_chosen_periods_counts_distinct_21_day_periods() -> None:
    day = 86_400_000
    decided = np.array([0, 1, 20, 21, 22, 41, 42, 100], dtype=np.int64) * day + T0
    chosen = np.array([True, True, True, True, False, False, True, False])
    # okresy od pierwszej decyzji: [0, 21) → 0, 1, 20; [21, 42) → 21; [42, 63) → 42
    assert chosen_periods(decided, chosen) == 3
    assert chosen_periods(decided, np.zeros(8, dtype=bool)) == 0
    assert chosen_periods(decided[:0], chosen[:0]) == 0


def test_variance_ratio_matches_hand_example_and_detects_regime() -> None:
    day = 86_400_000
    # dwa okresy 21 dni: [1, 3] i [2, 2, 5]; m = 13/5 = 2,6
    decided = np.array([0, 5, 21, 30, 40], dtype=np.int64) * day + T0
    y = np.array([1.0, 3.0, 2.0, 2.0, 5.0])
    num = (4.0 - 2.6 * 2) ** 2 + (9.0 - 2.6 * 3) ** 2
    den = float(((y - 2.6) ** 2).sum())
    assert variance_ratio(decided[:5], y, 21) is None  # < 10 okresów: brak oceny
    many = np.concatenate([decided + k * 42 * day for k in range(5)])
    ys = np.tile(y, 5)
    assert variance_ratio(many, ys, 21) == pytest.approx(5 * num / (5 * den), rel=1e-12)
    rng = np.random.default_rng(1)
    days = np.sort(rng.integers(0, 600, size=20_000)).astype(np.int64)
    iid = rng.normal(size=days.size)
    vr_iid = variance_ratio(days * day + T0, iid, 21)
    assert vr_iid is not None
    assert 0.6 < vr_iid < 1.5
    regime = np.repeat(rng.normal(size=600 // 21 + 1), 21)[days] * 0.3 + iid
    vr_regime = variance_ratio(days * day + T0, regime, 21)
    assert vr_regime is not None
    assert vr_regime > 5
    assert variance_ratio(days * day + T0, np.ones(days.size), 21) is None
