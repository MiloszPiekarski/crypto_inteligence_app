"""Prognoza fundingu w kolejnym rozliczeniu (krok S10b, decyzja S27): wartości referencyjne
z konfiguracji liczone niezależnie, reguła „tylko sprawdzone”, świeżość, koszyki, interwał,
skrypt eksperymentu bez zaglądania w przyszłość."""

from __future__ import annotations

import importlib.util
import json
import sys
from importlib.resources import files
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import pytest

from goatcash.signals.api import (
    InMemoryFundingReader,
    funding_forecast,
    load_funding,
    reliable,
)

H = 3_600_000
T = 1_797_321_600_000  # rozliczenie 00:00 UTC
ROOT = Path(__file__).resolve().parents[4]


def _doc() -> dict[str, Any]:
    text = files("goatcash.signals").joinpath("config/funding.json").read_text("utf-8")
    return json.loads(text)


def _rule(level: float, e: dict[str, Any]) -> bool:
    # reguła S27 niezależnie od `reliable`
    return (
        round(level - e["coverage"], 9) <= 0.01
        and round(level - min(e["by_year"].values()), 9) <= 0.05
        and round(level - e["ci_low"], 9) <= 0.02
    )


@pytest.mark.parametrize(("last", "regime"), [(-2e-5, "ujemny"), (5e-5, "niski"), (1e-4, "bazowy")])
def test_forecast_reference_and_rule(last: float, regime: str) -> None:
    doc = _doc()
    per = doc["by_bucket"][regime]
    v = funding_forecast(load_funding(), [(T - 8 * H, 1e-4), (T, last)], T + H)
    assert v is not None
    assert v.regime == regime
    assert v.next_ms == T + 8 * H
    q = per["quantiles_change"]
    shown = {b.level: b for b in v.bands}
    for a in (0.9, 0.95):
        e = per["walk_forward"][f"przedzial_{a}"]
        assert (a in shown) == _rule(a, e)
        if a in shown:
            b = shown[a]
            assert b.low == pytest.approx(last + q[str(round((1 - a) / 2, 4))], abs=1e-15)
            assert b.high == pytest.approx(last + q[str(round(1 - (1 - a) / 2, 4))], abs=1e-15)
            assert b.low <= last <= b.high or b.high == pytest.approx(last)
            assert b.measured == e["coverage"]
            assert b.worst_year == min(e["by_year"].values())
    level = per["sign_level"]
    e = per["walk_forward"]["znak"]["by_level"].get(str(level))
    want_sign = level >= 0.6 and e is not None and _rule(level, e)
    assert (v.sign is not None) == want_sign
    if v.sign is not None:
        assert v.sign.level == level
        assert v.sign.measured == e["coverage"]  # type: ignore[index]
        assert v.sign.positive == (per["p_positive"] >= 0.5)
    assert v.omitted == 3 - len(v.bands) - (v.sign is not None)


def test_sign_shown_only_at_or_above_60_percent() -> None:
    """Warunek właściciela: żadnej „pewności” znaku w okolicy 50% (stan ujemny: ~55%)."""
    v = funding_forecast(load_funding(), [(T - 8 * H, 1e-4), (T, -2e-5)], T + H)
    assert v is not None
    assert v.sign is None
    for per in _doc()["by_bucket"].values():
        if per["sign_level"] < 0.6:
            assert per["sign_level"] >= 0.5


def test_no_forecast_when_stale_unknown_or_unmeasured() -> None:
    cfg = load_funding()
    rows = [(T - 8 * H, 1e-4), (T, 1e-4)]
    assert funding_forecast(cfg, rows, T + 8 * H + 2 * H) is not None  # na granicy zapasu
    assert funding_forecast(cfg, rows, T + 8 * H + 2 * H + 1) is None  # nieświeże
    assert funding_forecast(cfg, rows, T - 1) is None  # zegar przed rozliczeniem
    assert funding_forecast(cfg, [], T) is None
    assert funding_forecast(cfg, [(T - 8 * H, 1e-4), (T, float("nan"))], T) is None
    # stan „wysoki” bez pomiaru w konfiguracji (za mało przypadków w oknie): nic nie obiecujemy
    assert "wysoki" not in _doc()["by_bucket"]
    assert funding_forecast(cfg, [(T - 8 * H, 1e-4), (T, 5e-4)], T + H) is None


def test_interval_from_last_two_settlements() -> None:
    cfg = load_funding()
    v = funding_forecast(cfg, [(T - 4 * H, 1e-4), (T, 1e-4)], T + H)
    assert v is not None
    assert v.interval_h == 4
    assert v.next_ms == T + 4 * H
    v = funding_forecast(cfg, [(T - 3 * H, 1e-4), (T, 1e-4)], T + H)  # spoza listy Bybit
    assert v is not None
    assert v.interval_h == 8
    v = funding_forecast(cfg, [(T, 1e-4)], T + H)
    assert v is not None
    assert v.interval_h == 8


def test_in_memory_reader_returns_last_n_ascending() -> None:
    r = InMemoryFundingReader({("BTC", "USDT", "bybit"): [(3, 0.3), (1, 0.1), (2, 0.2)]})
    assert r.last("BTC", "USDT", "bybit", 2) == [(2, 0.2), (3, 0.3)]
    assert r.last("ETH", "USDT", "bybit", 2) == []


def test_config_reliable_matches_independent_rule() -> None:
    for per in _doc()["by_bucket"].values():
        for k, e in per["walk_forward"].items():
            if k.startswith("przedzial_"):
                a = float(k.rsplit("_", 1)[1])
                assert reliable(a, e) == _rule(a, e)


def _script() -> Any:
    path = ROOT / "ml" / "sygnaly" / "funding_prognoza.py"
    spec = importlib.util.spec_from_file_location("funding_prognoza", path)
    assert spec
    assert spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["funding_prognoza"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_script_cases_and_calibration_without_lookahead() -> None:
    fp = _script()
    f = pl.DataFrame({"base": ["X"] * 4 + ["Y"] * 2, "ts": [0, 8 * H, 16 * H, 24 * H, 0, 8 * H],
                      "funding": [1e-4, -1e-5, 5e-5, 2e-4, 1e-4, 1e-4]})  # fmt: skip
    c = fp.cases(f).sort("base", "t")
    # następna stawka i chwila jej rozliczenia z tej samej pary; ostatnie rozliczenie bez wyniku
    assert c.filter(pl.col("base") == "X")["next"].to_list() == [-1e-5, 5e-5, 2e-4]
    assert c.filter(pl.col("base") == "X")["known"].to_list() == [8 * H, 16 * H, 24 * H]
    assert c.filter(pl.col("base") == "Y").height == 1
    assert c["bucket"].to_list() == [2, 0, 1, 2]
    t = np.array([0, 8 * H, 16 * H])
    known = t + 8 * H
    m = fp.calibration_mask(t, known, 16 * H)
    assert m.tolist() == [True, True, False]  # wynik z 24 h nieznany w chwili 16 h
    assert fp.sign_level(0.93) == pytest.approx(0.9)
    assert fp.sign_level(0.07) == pytest.approx(0.9)
    assert fp.sign_level(0.5) == pytest.approx(0.5)
