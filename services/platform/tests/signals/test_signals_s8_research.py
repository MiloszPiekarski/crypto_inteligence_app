"""Krok S8 (decyzja S25): sprawdzenie pasm conformal (ml/sygnaly/pasma_conformal.py) nie
zagląda w przyszłość: kalibracja doby d używa tylko przypadków znanych przed d."""

from __future__ import annotations

import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import pytest

ROOT = Path(__file__).resolve().parents[4]
DAY = 86_400_000


def _load() -> Any:
    path = ROOT / "ml" / "sygnaly" / "pasma_conformal.py"
    spec = spec_from_file_location("pasma_conformal", path)
    assert spec
    assert spec.loader
    mod = module_from_spec(spec)
    sys.modules["pasma_conformal"] = mod
    spec.loader.exec_module(mod)
    return mod


pc = _load()


def _frame(
    z: np.ndarray, t: np.ndarray, known: np.ndarray, bucket: np.ndarray | None = None
) -> pl.DataFrame:
    n = z.shape[0]
    return pl.DataFrame({
        "base": ["X"] * n, "t": t, "known": known, "sigma": np.ones(n), "z": z,
        "zmin": np.minimum(z, 0.0) - 0.5, "zmax": np.maximum(z, 0.0) + 0.5,
        "vol_median_30d": np.ones(n), "vol_next_24h": np.ones(n),
        "bucket": np.zeros(n, dtype=np.int64) if bucket is None else bucket,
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
    out = pc.walk_forward(_frame(z, t, t + DAY))["wszystkie"]
    for level in (0.8, 0.9, 0.95):
        assert abs(out[f"dwustronne_{level}"]["coverage"] - level) < 0.02
    assert abs(out["nie_ponizej_0.95"]["coverage"] - 0.95) < 0.02
    # S10: granice dotknięcia na danych niezależnych też trzymają poziom
    for level in (0.9, 0.95):
        e = out[f"nie_dotknie_ponizej_{level}"]
        assert abs(e["coverage"] - level) < 0.02
        assert abs(out[f"nie_dotknie_powyzej_{level}"]["coverage"] - level) < 0.02
        assert set(e["by_year"]) >= {"2024", "2025"}
        assert e["ci_low"] <= e["coverage"]
        assert e["months"] == len({(y, m) for y, m in _months(t[t >= pc.START])})


def _months(t: np.ndarray) -> list[tuple[int, int]]:
    d = t.astype("datetime64[ms]").astype("datetime64[M]").astype(int)
    return [(int(x) // 12, int(x) % 12) for x in d]


def test_buckets_calibrate_separately() -> None:
    """Recenzja S10a, B2: koszyk niskich wahań ma węższe z niż koszyk wysokich; wspólna
    kalibracja dałaby za wąskie pasma w jednym i za szerokie w drugim, osobna trzyma poziom
    w obu."""
    rng = np.random.default_rng(7)
    start = pc.START - 800 * DAY
    t = np.repeat(start + np.arange(1300) * DAY, 20)
    bucket = np.tile(np.array([1, 3] * 10), 1300)
    z = rng.standard_normal(t.shape[0]) * np.where(bucket == 1, 0.6, 1.6)
    out = pc.walk_forward(_frame(z, t, t + DAY, bucket))
    for name in ("niskie", "wysokie"):
        assert abs(out[name]["dwustronne_0.9"]["coverage"] - 0.9) < 0.02
    assert "zwykle" not in out
    assert "bardzo_niskie" not in out


def test_final_quantiles_equal_walk_forward_procedure_at_end() -> None:
    """Recenzja S10a, B1: kwantyle w konfiguracji = kwantyle z `calibration_mask` w chwili
    końca danych (wszystkie pary, ten sam koszyk), nie ogon ramki ułożonej według par."""
    rng = np.random.default_rng(11)
    start = pc.START - 1500 * DAY
    days = start + np.arange(1500) * DAY
    t = np.concatenate([days, days])  # dwie pary, ramka ułożona para po parze
    z = np.concatenate([rng.normal(0, 1, 1500), rng.normal(0, 3, 1500)])
    df = _frame(z, t, t + DAY)
    now = int(days[-1]) + DAY
    got = pc.final_quantiles(df, now)["bardzo_niskie"]["quantiles_z"]
    m = pc.calibration_mask(t, t + DAY, now)
    assert m.sum() == 2 * 730
    for q, v in got.items():
        assert v == pytest.approx(round(float(np.quantile(z[m], float(q))), 4))
    # ogon ramki (sposób sprzed recenzji) to głównie druga para: inne kwantyle
    tail = z[-730 * 2 :]
    assert abs(float(np.quantile(tail, 0.95)) - got["0.95"]) > 0.3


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
