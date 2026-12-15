"""Krok S8 (decyzja S25): sprawdzenie pasm conformal (ml/sygnaly/pasma_conformal.py) nie
zagląda w przyszłość: kalibracja doby d używa tylko przypadków znanych przed d."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import pytest

ROOT = Path(__file__).resolve().parents[4]
DAY = 86_400_000


def _load() -> Any:
    path = ROOT / "ml" / "sygnaly" / "pasma_conformal.py"
    spec = importlib.util.spec_from_file_location("pasma_conformal", path)
    assert spec
    assert spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["pasma_conformal"] = mod
    spec.loader.exec_module(mod)
    return mod


pc = _load()


def _frame(z: np.ndarray, t: np.ndarray, known: np.ndarray) -> pl.DataFrame:
    n = z.shape[0]
    return pl.DataFrame({
        "base": ["X"] * n, "t": t, "known": known, "sigma": np.ones(n), "z": z,
        "zmin": np.minimum(z, 0.0) - 0.5, "zmax": np.maximum(z, 0.0) + 0.5,
        "vol_median_30d": np.ones(n), "vol_next_24h": np.ones(n),
    })  # fmt: skip


def test_calibration_uses_only_outcomes_known_before_the_day() -> None:
    day = pc.START
    t = np.array([day - 800 * DAY, day - 10 * DAY, day - 2 * DAY, day - DAY, day])
    known = np.array([day - 700 * DAY, day - 3 * DAY, day + DAY, day, day + 7 * DAY])
    z = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    cal = pc.calibration_set(z, t, known, day)
    # 1: poza oknem 730 dni; 3: wynik znany po decyzji; 5: decyzja tej doby, wynik nieznany
    assert cal.tolist() == [2.0, 4.0]


def test_coverage_close_to_level_for_iid_data() -> None:
    rng = np.random.default_rng(5)
    start = pc.START - 800 * DAY
    t = np.repeat(start + np.arange(1300) * DAY, 20)
    z = rng.standard_t(4, t.shape[0])  # grube ogony
    out = pc.walk_forward(_frame(z, t, t + DAY))
    for level in (0.8, 0.9, 0.95):
        assert abs(out[f"dwustronne_{level}"]["coverage"] - level) < 0.02
    assert abs(out["nie_ponizej_0.95"]["coverage"] - 0.95) < 0.02
    # S10: granice dotknięcia na danych niezależnych też trzymają poziom
    for level in (0.9, 0.95):
        assert abs(out[f"nie_dotknie_ponizej_{level}"]["coverage"] - level) < 0.02
        assert abs(out[f"nie_dotknie_powyzej_{level}"]["coverage"] - level) < 0.02
        assert set(out[f"nie_dotknie_ponizej_{level}"]["by_year"]) >= {"2024", "2025"}


def test_path_min_and_max_from_candle_wicks_after_decision() -> None:
    """S10: z_min i z_max z dołków i szczytów świec w (t, t + H], liczone ręcznie; świeca
    zamknięta w chwili decyzji (z niskim dołkiem) nie wchodzi."""
    h = 3_600_000
    n = 24 * 70
    rng = np.random.default_rng(3)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    ts = pc.START - 65 * DAY + np.arange(n) * h
    low = close * 0.995
    high = close * 1.004
    df = pl.DataFrame({"base": "X", "ts": ts, "close": close, "low": low, "high": high})
    t = int(ts[0]) + 60 * DAY
    last = int(np.where(ts == t - h)[0][0])
    low[last] = close[last] * 0.5  # dołek świecy decyzji: przed chwilą decyzji
    df = df.with_columns(pl.Series("low", low))
    out = pc.cases(df, 24).filter(pl.col("t") == t)
    assert out.height == 1
    row = out.row(0, named=True)
    scale = row["sigma"] * np.sqrt(24)
    want_min = np.log(low[last + 1 : last + 25].min() / close[last]) / scale
    want_max = np.log(high[last + 1 : last + 25].max() / close[last]) / scale
    assert row["zmin"] == pytest.approx(want_min, rel=1e-12)
    assert row["zmax"] == pytest.approx(want_max, rel=1e-12)
    assert row["zmin"] <= row["z"] <= row["zmax"]
