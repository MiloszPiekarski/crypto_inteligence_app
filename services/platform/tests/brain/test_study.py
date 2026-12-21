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
    StudyConfig,
    difference_lower_bound,
    study_family,
)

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
    assert out["candidates"] >= out["episodes"] > 0
    assert out["status"] == "ok", out  # cała ścieżka: zespół, ACI, dowód
    assert out["train"] >= 200
    assert 0.6 <= out["coverage_80"] <= 0.95  # ACI na małej próbie wokół 80%
    # błądzenie losowe: brak prawdziwej przewagi, więc dolne granice ≤ 0
    assert out["without_ml"]["lower_r"] <= 0
    diff = out["difference"]
    assert diff is None or diff["lower_r"] <= 0
    assert sum(v["n"] for v in out["years"].values()) == out["without_ml"]["n"]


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
