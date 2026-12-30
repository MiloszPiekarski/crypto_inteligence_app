"""Poprawność eksperymentu S7 (ml/sygnaly/eksperyment_s7.py): brak zaglądania w przyszłość
w cechach, etykieta carry liczona niezależnie, kalibracja z dolną granicą Wilsona i polityka
sygnałów z produkcji (jedna transakcja na parę, najwyżej 3 naraz)."""

from __future__ import annotations

import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np
import polars as pl
import pytest

ROOT = Path(__file__).resolve().parents[4]
HOUR = 3_600_000
T0 = 1_672_531_200_000 - 60 * 24 * HOUR  # 60 dni przed 2023-01-01


def _load():
    path = ROOT / "ml" / "sygnaly" / "eksperyment_s7.py"
    spec = spec_from_file_location("eksperyment_s7", path)
    assert spec
    assert spec.loader
    mod = module_from_spec(spec)
    sys.modules["eksperyment_s7"] = mod
    spec.loader.exec_module(mod)
    return mod


s7 = _load()


def _write(dir_: Path, hours: int, seed: int = 7) -> None:
    rng = np.random.default_rng(seed)
    kl: list[pl.DataFrame] = []
    pr: list[pl.DataFrame] = []
    fu: list[pl.DataFrame] = []
    me: list[pl.DataFrame] = []
    for base in ("BTC", "ETH", "SOL"):
        ts = T0 + np.arange(hours) * HOUR
        if base == "SOL":  # luka w świecach
            ts = np.delete(ts, np.arange(500, 510))
        close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, ts.shape[0])))
        open_ = np.concatenate([[100.0], close[:-1]])
        high = np.maximum(open_, close) * 1.003
        low = np.minimum(open_, close) * 0.997
        vol = rng.uniform(10, 20, ts.shape[0])
        kl.append(
            pl.DataFrame({
                "base": base, "ts": ts, "open": open_, "high": high, "low": low, "close": close,
                "volume": vol, "quote_volume": vol * close,
                "count": rng.uniform(50, 100, ts.shape[0]),
                "taker_buy_volume": vol * rng.uniform(0.3, 0.7, ts.shape[0]),
                "taker_buy_quote_volume": vol * close * 0.5,
            })
        )  # fmt: skip
        pr.append(
            pl.DataFrame({"base": base, "ts": ts, "open": 0.0, "high": 0.0, "low": 0.0,
                          "close": rng.normal(0, 3e-4, ts.shape[0])})
        )  # fmt: skip
        ft = T0 + np.arange(0, hours, 8) * HOUR
        fu.append(
            pl.DataFrame({"base": base, "ts": ft, "funding": rng.normal(1e-4, 1e-4, ft.shape[0])})
        )
        mt = T0 + np.arange(0, hours * 12) * 300_000
        me.append(
            pl.DataFrame({
                "base": base, "ts": mt,
                "sum_open_interest_value": 1e9
                * np.exp(np.cumsum(rng.normal(0, 1e-3, mt.shape[0]))),
                "count_toptrader_long_short_ratio": rng.uniform(0.8, 1.5, mt.shape[0]),
                "sum_toptrader_long_short_ratio": rng.uniform(0.8, 1.5, mt.shape[0]),
                "count_long_short_ratio": rng.uniform(0.8, 2.5, mt.shape[0]),
                "sum_taker_long_short_vol_ratio": rng.uniform(0.7, 1.3, mt.shape[0]),
            })
        )  # fmt: skip
    dt = T0 + np.arange(hours) * HOUR
    dv = pl.concat(
        [
            pl.DataFrame({"currency": c, "ts": dt, "dvol": rng.uniform(40, 80, hours)})
            for c in ("BTC", "ETH")
        ]
    )
    dir_.mkdir(parents=True, exist_ok=True)
    pl.concat(kl).write_parquet(dir_ / "klines.parquet")
    pl.concat(pr).write_parquet(dir_ / "premium.parquet")
    pl.concat(fu).write_parquet(dir_ / "funding.parquet")
    pl.concat(me).write_parquet(dir_ / "metrics.parquet")
    dv.write_parquet(dir_ / "dvol.parquet")


def _truncate(src: Path, dst: Path, cut: int) -> None:
    """Dane dostępne w chwili `cut`: świece zamknięte do cut, pomiary sprzed cut."""
    dst.mkdir(parents=True, exist_ok=True)
    for name in ("klines", "premium", "dvol"):
        pl.read_parquet(src / f"{name}.parquet").filter(pl.col("ts") + HOUR <= cut).write_parquet(
            dst / f"{name}.parquet"
        )
    pl.read_parquet(src / "funding.parquet").filter(pl.col("ts") <= cut).write_parquet(
        dst / "funding.parquet"
    )
    pl.read_parquet(src / "metrics.parquet").filter(pl.col("ts") + 300_000 <= cut).write_parquet(
        dst / "metrics.parquet"
    )


@pytest.fixture(scope="module")
def data(tmp_path_factory: pytest.TempPathFactory) -> Path:
    d = tmp_path_factory.mktemp("s7") / "full"
    _write(d, 2400)
    return d


@pytest.mark.parametrize("cut_hours", [900, 1500, 2399])
def test_features_point_in_time(data: Path, tmp_path: Path, cut_hours: int) -> None:
    """Cechy dla decyzji do chwili `cut` są takie same, gdy danych z przyszłości nie ma."""
    cut = T0 + cut_hours * HOUR
    _truncate(data, tmp_path / "cut", cut)
    full = s7.build_panel(data).filter(pl.col("as_of") <= cut).sort("base", "ts")
    part = s7.build_panel(tmp_path / "cut").filter(pl.col("as_of") <= cut).sort("base", "ts")
    assert full.height == part.height > 0
    for c in s7.FEATURES:
        a = full[c].to_numpy().astype(float)
        b = part[c].to_numpy().astype(float)
        np.testing.assert_allclose(a, b, rtol=1e-9, atol=1e-12, equal_nan=True, err_msg=c)


def test_features_cover_new_sources(data: Path) -> None:
    panel = s7.build_panel(data)
    late = panel.filter(pl.col("ts") > T0 + 1500 * HOUR)
    for c in ("ofi_24h", "prem_z_30d", "fr_7d", "oi_chg_24h", "oi_z_30d", "ls_acc_z_30d",
              "dvol_BTC", "btc_vrp", "xs_ofi_24h"):  # fmt: skip
        assert late[c].is_not_null().mean() > 0.9, c


def test_carry_label_matches_manual(data: Path) -> None:
    panel = s7.build_panel(data)
    lab = s7.carry_labels(panel, data)
    f = pl.read_parquet(data / "funding.parquet").filter(pl.col("base") == "BTC")
    g = panel.filter(pl.col("base") == "BTC").sort("ts")
    row = 1000
    ts = int(g["ts"][row])
    entry, exit_ = ts + HOUR, ts + HOUR + s7.CARRY_H * HOUR
    fsum = f.filter((pl.col("ts") > entry) & (pl.col("ts") <= exit_))["funding"].sum()
    p_in = g["prem"][row]
    p_out = g.filter(pl.col("ts") == exit_ - HOUR)["prem"][0]
    expected = fsum + (p_in - p_out) - 4 * s7.COST_SIDE
    got = lab.filter((pl.col("base") == "BTC") & (pl.col("ts") == ts))
    assert got["net"][0] == pytest.approx(expected, abs=1e-12)
    assert got["known"][0] == exit_
    assert got["outcome"][0] == int(expected > 0)


def test_carry_label_unknown_without_future(data: Path) -> None:
    panel = s7.build_panel(data)
    lab = s7.carry_labels(panel, data)
    last = int(panel["ts"].max())
    tail = lab.filter(pl.col("ts") > last - s7.CARRY_H * HOUR)
    assert (tail["outcome"] == -1).all()


def test_rank_label_relative_and_costed(data: Path) -> None:
    panel = s7.build_panel(data)
    lo = s7.rank_labels(panel, "long").filter(pl.col("outcome") >= 0)
    sh = s7.rank_labels(panel, "short").filter(pl.col("outcome") >= 0)
    j = lo.join(sh, on=["base", "ts"], suffix="_s")
    # long i short tej samej pary różnią się znakiem zwrotu względnego, oba płacą koszt
    np.testing.assert_allclose((j["net"] + j["net_s"]).to_numpy(), -8 * s7.COST_SIDE, atol=1e-12)
    assert not ((j["outcome"] == 1) & (j["outcome_s"] == 1)).any()


def test_wilson_lower_bound_is_conservative() -> None:
    rng = np.random.default_rng(1)
    s = rng.uniform(0, 1, 5000)
    y = (rng.uniform(0, 1, 5000) < s).astype(float)
    cal = s7.calibrate(s, y)
    grid = np.linspace(0, 1, 201)
    p, lo = cal(grid)
    assert np.all(lo <= p + 1e-12)
    assert np.all(np.diff(lo) >= -1e-12)
    # mała próba: dolna granica jest wyraźnie niższa niż sama częstość
    small = s7.calibrate(np.array([0.1, 0.2, 0.9, 0.95]), np.array([0.0, 0.0, 1.0, 1.0]))
    assert small(np.array([0.95]))[1][0] < 0.7


def test_simulate_production_policy() -> None:
    base = np.array(["A", "A", "B", "C", "D", "E", "A"])
    as_of = np.array([0, 1, 2, 3, 4, 20, 20]) * HOUR
    known = as_of + 10 * HOUR
    p = np.array([0.7, 0.9, 0.65, 0.61, 0.8, 0.7, 0.59])
    taken = s7.simulate(base, as_of, p, known, 0.6)
    # A zajęta do 10 h (druga A odrzucona), D odrzucona (3 otwarte), E po wygaśnięciu,
    # ostatnia A poniżej progu
    assert taken.tolist() == [True, False, True, True, False, True, False]


def test_simulate_prefers_higher_confidence_at_same_time() -> None:
    """Audyt W4: przy kandydatach z tej samej chwili wygrywa wyższa pewność, nie alfabet."""
    base = np.array(["A", "B", "C", "D"])
    as_of = np.zeros(4, dtype=np.int64)
    p = np.array([0.61, 0.62, 0.63, 0.95])
    taken = s7.simulate(base, as_of, p, as_of + 10 * HOUR, 0.6)
    assert taken.tolist() == [False, True, True, True]


def test_gate_requires_all_conditions() -> None:
    n = 60
    as_of = np.repeat(np.arange(8) * 30 * 86_400_000, n // 8 + 1)[:n]
    hit = np.array([1, 1, 0] * 20)
    net = np.where(hit == 1, 0.02, -0.01)
    sel = np.ones(n, dtype=bool)
    ok = s7.gate_stats(sel, np.full(n, 0.65), hit, net, as_of)
    assert ok["pass"] is True
    # pewność 0,75 przy trafności 0,67: kalibracja nie trzyma → nie przechodzi
    assert s7.gate_stats(sel, np.full(n, 0.75), hit, net, as_of)["pass"] is False
    # za mało sygnałów
    few = np.zeros(n, dtype=bool)
    few[:20] = True
    assert s7.gate_stats(few, np.full(n, 0.65), hit, net, as_of)["pass"] is False
