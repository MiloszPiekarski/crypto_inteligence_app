"""Poprawność badania S27b (ml/sygnaly/s27b_wahania.py, preregistracja S27b, zgłoszenie #405).

- zakres dnia UTC tylko z kompletu 24 świec; dziura widoczna jako null;
- dzień tygodnia jutra (1970-01-01 to czwartek);
- brak zaglądania w przyszłość: zmiana celów po chwili dopasowania nie zmienia prognoz;
- trafienie: „spokojniej” = zakres jutro mniejszy; brak zakresu jutra = pudło;
- Holm, bootstrap blokowy, wybór najmniejszego progu z siatki.
"""

from __future__ import annotations

import math
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parents[4]


def _load() -> Any:
    path = ROOT / "ml" / "sygnaly" / "s27b_wahania.py"
    spec = spec_from_file_location("s27b_wahania", path)
    assert spec
    assert spec.loader
    mod = module_from_spec(spec)
    sys.modules["s27b_wahania"] = mod
    spec.loader.exec_module(mod)
    return mod


m = _load()
DAY, H = m.DAY, m.H


def _candles(
    pair: str,
    days: range,
    vol: dict[int, float] | None = None,
    skip: frozenset[tuple[int, int]] | set[tuple[int, int]] = frozenset(),
) -> pl.DataFrame:
    rows: list[dict[str, object]] = []
    for d in days:
        r = (vol or {}).get(d, 0.02 + 0.01 * ((d * 7) % 5))
        for h in range(24):
            if (d, h) in skip:
                continue
            base = 100.0
            hi = base * math.exp(r) if h == 12 else base * 1.001
            rows.append({"pair": pair, "ts": d * DAY + h * H, "high": hi, "low": base})
    return pl.DataFrame(rows)


def test_daily_range_needs_full_day() -> None:
    c = _candles("BTC", range(19_723, 19_726), {19_723: 0.05}, skip={(19_724, 5)})
    d = m.daily_ranges(c).sort("day")
    assert math.isclose(d["r"][0], 0.05, rel_tol=1e-12)
    assert d["r"][1] is None  # 23 świece
    assert d["x"][1] is None
    assert math.isclose(d["x"][2], math.log(d["r"][2]), rel_tol=1e-12)


def test_next_day_weekday_and_target_alignment() -> None:
    c = _candles("BTC", range(19_700, 19_730))
    f = m.features(m.daily_ranges(c))
    row = f.filter(pl.col("day") == 19_722)  # 2023-12-31 (niedziela) → jutro poniedziałek
    assert row["dow_next"][0] == 0
    nxt = f.filter(pl.col("day") == 19_723)
    assert row["r_next"][0] == nxt["r"][0]
    assert f.filter(pl.col("day") == 19_729)["r_next"][0] is None  # koniec danych


def test_hole_breaks_rolling_windows() -> None:
    c = _candles("BTC", range(19_600, 19_700), skip={(19_650, 0)})
    f = m.features(m.daily_ranges(c))
    for d in range(19_650, 19_655):
        assert f.filter(pl.col("day") == d)["m5"][0] is None
    assert f.filter(pl.col("day") == 19_655)["m5"][0] is not None


def _feats(seed: int = 1, days: range = range(18_262, 18_900)) -> pl.DataFrame:
    rng = np.random.default_rng(seed)
    vol = {d: float(math.exp(rng.normal(-3.5, 0.4))) for d in days}
    c = pl.concat([_candles(p, days, vol) for p in ("BTC", "ETH")])
    return m.features(m.daily_ranges(c))


def test_predictions_do_not_look_ahead() -> None:
    """Zmiana zakresów po dniu T nie zmienia prognoz dla dni t < T (dopasowanie tylko na celach
    znanych przed dniem dopasowania, prognoza z cech dnia t)."""
    f = _feats()
    cut = 18_700
    p1 = m.predict(f, first_day=18_628, last_day=18_850)
    g = f.with_columns(
        pl.when(pl.col("day") > cut).then(pl.col("x") + 1.0).otherwise(pl.col("x")).alias("x")
    )
    g = m.features(g.select("pair", "day", pl.col("x").exp().alias("r"), "x"))
    p2 = m.predict(g, first_day=18_628, last_day=18_850)
    a = p1.filter(pl.col("day") < cut).sort("pair", "day")
    b = p2.filter(pl.col("day") < cut).sort("pair", "day")
    # każdy dzień t < T: model z celów sprzed dnia dopasowania (≤ t) i cechy do dnia t
    assert a.height > 0
    assert a.select("pair", "day").equals(b.select("pair", "day"))
    np.testing.assert_allclose(a["xhat"].to_numpy(), b["xhat"].to_numpy(), rtol=1e-12)
    np.testing.assert_allclose(a["xrule"].to_numpy(), b["xrule"].to_numpy(), rtol=1e-12)
    # a dni po zmianie faktycznie się różnią (test nie jest pusty)
    assert not np.allclose(
        p1.filter(pl.col("day") > cut + 40)["xhat"].to_numpy(),
        p2.filter(pl.col("day") > cut + 40)["xhat"].to_numpy(),
    )


def test_statement_hits_and_missing_next_is_miss() -> None:
    pred = pl.DataFrame(
        {
            "pair": ["A"] * 4,
            "day": [1, 2, 3, 4],
            "r": [0.05, 0.05, 0.05, 0.05],
            "r_next": [0.04, 0.06, 0.06, None],
            "delta": [-0.3, -0.3, 0.3, -0.3],
        }
    )
    s = m.statements(pred, 0.2).sort("day")
    assert s["side"].to_list() == [-1, -1, 1, -1]
    assert s["hit"].to_list() == [True, False, True, False]
    assert m.statements(pred, 0.4).height == 0  # abstencja


def test_holm() -> None:
    rej = m.holm({"a": 0.001, "b": 0.02, "c": 0.04})
    assert rej == {"a": True, "b": True, "c": True}  # 0,001 ≤ 0,05/3; 0,02 ≤ 0,05/2; 0,04 ≤ 0,05
    rej2 = m.holm({"a": 0.001, "b": 0.03, "c": 0.04})
    assert rej2 == {"a": True, "b": False, "c": False}  # 0,03 > 0,05/2


def test_block_bootstrap_is_deterministic_and_bounded() -> None:
    st = pl.DataFrame({"day": list(range(100)), "hit": [True] * 80 + [False] * 20})
    b1, b2 = m.block_bootstrap(st, reps=500), m.block_bootstrap(st, reps=500)
    np.testing.assert_array_equal(b1, b2)
    assert 0.0 <= b1.min() <= b1.max() <= 1.0
    assert abs(b1.mean() - 0.8) < 0.03


def test_choose_m_picks_smallest_meeting_target() -> None:
    days = list(range(m.FIRST_PRED, m.FIRST_PRED + 400))
    rng = np.random.default_rng(3)
    delta = rng.uniform(-1, 1, len(days))
    # trafienie zawsze przy |delta| ≥ 0,3, w 50% poniżej
    hit_big = np.abs(delta) >= 0.3
    r = np.full(len(days), 0.05)
    r_next = np.where(
        hit_big,
        np.where(delta < 0, 0.04, 0.06),
        np.where(rng.random(len(days)) < 0.5, 0.04, 0.06),
    )
    pred = pl.DataFrame({"pair": "A", "day": days, "r": r, "r_next": r_next, "delta": delta})
    chosen, grid = m.choose_m(pred)
    assert chosen is not None
    assert chosen <= 0.3
    assert all(g["p5"] is None or g["p5"] < m.TARGET for g in grid if g["m"] < chosen)


def test_refresh_keeps_test_results_and_live_start() -> None:
    """Recenzja S27b, W2: odświeżenie zmienia tylko współczynniki, datę dopasowania i wersję."""
    import pytest  # noqa: PLC0415

    c = _candles("BTC", range(18_262, 18_700))
    doc = {
        "version": "s27b-18500",
        "coef": [0.0] * 10,
        "fitted_until_day": 18_500,
        "live_from_day": 18_501,
        "pairs": {"BTC": {"spokojniej": {"n": 1, "accuracy": 0.9, "shown": True}}},
        "aggregate": {"x": 1},
        "test_to_day": 18_400,
    }
    new = m.refresh(doc, c, 18_650)
    assert new["version"] == "s27b-18650"
    assert new["fitted_until_day"] == 18_650
    assert new["coef"] != doc["coef"]
    for k in ("live_from_day", "pairs", "aggregate", "test_to_day"):
        assert new[k] == doc[k]
    with pytest.raises(ValueError, match="nowszych"):
        m.refresh(doc, c, 18_500)
