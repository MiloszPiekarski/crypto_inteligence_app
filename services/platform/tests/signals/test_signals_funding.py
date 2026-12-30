"""Prognoza fundingu w kolejnym rozliczeniu (krok S10b, decyzja S27; niezależna recenzja S10b):
kalibracja na żywo = procedura skryptu testu, reguła „tylko sprawdzone” (przedziały i znak według
poziomu obietnicy, próg 60%, najwyżej 95%), tylko interwał 8 h, brak prognozy bez 90 dni danych
albo po minięciu rozliczenia, usługa z odświeżaniem co 10 min, skrypt bez zaglądania
w przyszłość."""

from __future__ import annotations

import json
import random
import sys
from dataclasses import replace
from importlib.resources import files
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import pytest

from goatcash.signals.api import (
    Calibration,
    FundingService,
    InMemoryFundingReader,
    calibrate_funding,
    funding_forecast,
    load_funding,
    reliable,
)

H = 3_600_000
DAY = 24 * H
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


def _script() -> Any:
    path = ROOT / "ml" / "sygnaly" / "funding_prognoza.py"
    spec = spec_from_file_location("funding_prognoza", path)
    assert spec
    assert spec.loader
    mod = module_from_spec(spec)
    sys.modules["funding_prognoza"] = mod
    spec.loader.exec_module(mod)
    return mod


def _series(n_pairs: int, days: int, end: int, seed: int = 3) -> dict[str, list[tuple[int, float]]]:
    """Stawki co 8 h: mieszanina stawki bazowej, niskich, ujemnych i wysokich."""
    rng = random.Random(seed)
    out: dict[str, list[tuple[int, float]]] = {}
    for k in range(n_pairs):
        rows: list[tuple[int, float]] = []
        for i in range(days * 3 - 1, -1, -1):
            u = rng.random()
            if u < 0.15:
                r = rng.uniform(-2e-4, -1e-6)
            elif u < 0.45:
                r = rng.uniform(1e-6, 9.9e-5)
            elif u < 0.9:
                r = 1e-4
            else:
                r = rng.uniform(1.01e-4, 5e-4)
            rows.append((end - i * 8 * H, r))
        out[f"P{k}"] = rows
    return out


def test_live_calibration_equals_script_procedure() -> None:
    """Recenzja S10b, B1: kwantyle zmiany i częstość dodatniej stawki liczone w produkcji
    w chwili `now` = `final_config` skryptu na tych samych rozliczeniach (to, co zmierzył test)."""
    fp = _script()
    cfg = load_funding()
    series = _series(8, 120, T)
    calib = calibrate_funding(cfg, series, T)
    assert calib is not None
    frame = pl.DataFrame(
        [(b, t, r) for b, rows in series.items() for t, r in rows],
        schema=["base", "ts", "funding"],
        orient="row",
    )
    ref = fp.final_config(fp.cases(frame), T)
    assert set(calib) == set(ref)
    for b, c in calib.items():
        assert c.cases == ref[b]["calibration_cases"]
        assert c.p_positive == pytest.approx(ref[b]["p_positive"], abs=5e-5)
        for q, v in ref[b]["quantiles_change"].items():
            assert c.quantiles[float(q)] == pytest.approx(v, abs=1e-15)


def test_calibration_anchored_at_last_settlement() -> None:
    """Recenzja D1': w dowolnej chwili między rozliczeniami kalibracja = kalibracja w chwili
    ostatniego rozliczenia (jak w teście), nie okno przesunięte o godziny od niego."""
    cfg = load_funding()
    series = _series(8, 120, T)
    at = calibrate_funding(cfg, series, T)
    later = calibrate_funding(cfg, series, T + 5 * H)
    assert at is not None
    assert later is not None
    assert {b: (c.cases, c.p_positive) for b, c in at.items()} == {
        b: (c.cases, c.p_positive) for b, c in later.items()
    }


def test_no_calibration_when_any_pair_is_short() -> None:
    """Recenzja W1': jedna para z pełnymi 90 dniami i reszta z 30 dniami to nie procedura
    testu (20 par po 90 dni): brak kalibracji."""
    cfg = load_funding()
    series = _series(6, 120, T)
    series["P5"] = [r for r in series["P5"] if r[0] >= T - 30 * DAY]
    assert calibrate_funding(cfg, series, T) is None


def test_no_calibration_without_full_window_or_cases() -> None:
    cfg = load_funding()
    assert calibrate_funding(cfg, _series(8, 60, T), T) is None  # baza krótsza niż 90 dni
    assert calibrate_funding(cfg, {}, T) is None
    small = calibrate_funding(cfg, _series(1, 95, T), T)  # jedna para: koszyki < 300 przypadków
    assert small is not None
    assert all(c.cases >= cfg.min_cases for c in small.values())
    # rozliczenia nie co 8 h nie wchodzą do kalibracji
    odd = {"X": [(T - k * 4 * H, 1e-4) for k in range(600)][::-1]}
    got = calibrate_funding(replace(cfg, min_cases=1), odd, T)
    assert got == {}


def _calib(p: float, lo: float = -1e-4, hi: float = 5e-5) -> dict[str, Calibration]:
    q = {0.025: lo * 1.3, 0.05: lo, 0.95: hi, 0.975: hi * 1.3}
    return {b: Calibration(q, p, 1000) for b in ("ujemny", "niski", "bazowy", "wysoki")}


@pytest.mark.parametrize(("last", "regime"), [(-2e-5, "ujemny"), (5e-5, "niski"), (1e-4, "bazowy")])
def test_forecast_rule_and_values(last: float, regime: str) -> None:
    cfg = load_funding()
    per = _doc()["by_bucket"][regime]
    calib = _calib(0.66)
    v = funding_forecast(cfg, calib, [(T - 8 * H, 1e-4), (T, last)], T + H)
    assert v is not None
    assert v.regime == regime
    assert v.next_ms == T + 8 * H
    shown = {b.level: b for b in v.bands}
    for a in (0.9, 0.95):
        e = per["walk_forward"][f"przedzial_{a}"]
        assert (a in shown) == _rule(a, e)
        if a in shown:
            q = calib[regime].quantiles
            assert shown[a].low == pytest.approx(last + q[round((1 - a) / 2, 4)], abs=1e-15)
            assert shown[a].high == pytest.approx(last + q[round(1 - (1 - a) / 2, 4)], abs=1e-15)
            assert shown[a].measured == e["coverage"]
    # p = 0,66 → obietnica 65%: pokazana tylko, gdy ten poziom trzymał pewność w tym koszyku
    e = per["walk_forward"]["znak"]["by_level"].get("0.65")
    assert (v.sign is not None) == (e is not None and _rule(0.65, e))
    assert (v.sign_omitted is None) == (v.sign is not None)
    if v.sign is None:
        # poziom bez pomiaru (< 300 przypadków) to inny powód niż nieudany test (recenzja D3')
        assert v.sign_omitted == ("brak_pomiaru" if e is None else "nie_przeszedl_testu")
    else:
        assert v.sign.positive
        assert v.sign.level == 0.65
    assert v.omitted == 3 - len(v.bands) - (v.sign is not None)


def test_sign_below_60_and_capped_at_95() -> None:
    """Recenzja S10b, W2 i W3: obietnica < 60% to inny powód niż nieudany test; p = 1 nie daje
    „100% pewności” (najwyżej 95%) ani błędu schematu."""
    cfg = load_funding()
    rows = [(T - 8 * H, 1e-4), (T, -2e-5)]
    v = funding_forecast(cfg, _calib(0.55), rows, T + H)
    assert v is not None
    assert v.sign is None
    assert v.sign_omitted == "ponizej_60"
    v = funding_forecast(cfg, _calib(1.0), [(T - 8 * H, 1e-4), (T, 1e-4)], T + H)
    assert v is not None
    if v.sign is not None:
        assert v.sign.level == 0.95
    e95 = _doc()["by_bucket"]["bazowy"]["walk_forward"]["znak"]["by_level"].get("0.95")
    assert (v.sign is not None) == (e95 is not None and _rule(0.95, e95))
    assert "1.0" not in _doc()["by_bucket"]["bazowy"]["walk_forward"]["znak"]["by_level"]


def test_no_forecast_for_other_interval_passed_settlement_or_missing_calibration() -> None:
    cfg = load_funding()
    calib = _calib(0.7)
    rows = [(T - 8 * H, 1e-4), (T, 1e-4)]
    assert funding_forecast(cfg, calib, rows, T) is not None
    assert funding_forecast(cfg, calib, rows, T + 8 * H - 1) is not None
    assert funding_forecast(cfg, calib, rows, T + 8 * H) is None  # rozliczenie minęło (D1)
    assert funding_forecast(cfg, calib, rows, T - 1) is None
    assert funding_forecast(cfg, calib, [(T - 4 * H, 1e-4), (T, 1e-4)], T + H) is None  # W1
    assert funding_forecast(cfg, calib, [(T, 1e-4)], T + H) is None
    assert funding_forecast(cfg, None, rows, T + H) is None  # bez 90 dni w bazie
    assert funding_forecast(cfg, {}, rows, T + H) is None  # koszyk bez kalibracji
    nan = [(T - 8 * H, 1e-4), (T, float("nan"))]
    assert funding_forecast(cfg, calib, nan, T + H) is None
    # stan wysoki: pomiar jest (recenzja D4'), przedziały nie trzymały pewności, znak 95% tak
    hi = funding_forecast(cfg, _calib(0.99), [(T - 8 * H, 1e-4), (T, 5e-4)], T + H)
    assert hi is not None
    assert hi.bands == ()
    wf = _doc()["by_bucket"]["wysoki"]["walk_forward"]
    assert (hi.sign is not None) == _rule(0.95, wf["znak"]["by_level"]["0.95"])
    # koszyk bez pomiaru w konfiguracji: nic nie obiecujemy
    no_cfg = replace(cfg, by_bucket={k: v for k, v in cfg.by_bucket.items() if k != "wysoki"})
    assert funding_forecast(no_cfg, calib, [(T - 8 * H, 1e-4), (T, 5e-4)], T + H) is None


class _CountingReader(InMemoryFundingReader):
    calls = 0

    def since(self, quote: str, exchange: str, since_ms: int) -> dict[str, list[tuple[int, float]]]:
        self.calls += 1
        return super().since(quote, exchange, since_ms)


def test_service_reads_and_calibrates_every_10_minutes() -> None:
    series = _series(8, 100, T)
    reader = _CountingReader({(b, "USDT", "bybit"): rows for b, rows in series.items()})
    svc = FundingService(reader, load_funding(), "USDT")
    svc.forecast("P0", T + 60_000)
    svc.forecast("P1", T + 9 * 60_000)
    assert reader.calls == 1
    svc.forecast("P0", T + 10 * 60_000)
    assert reader.calls == 2
    assert svc.forecast("BRAK", T + 11 * 60_000) is None


def test_in_memory_reader_filters_and_sorts() -> None:
    r = InMemoryFundingReader(
        {("BTC", "USDT", "bybit"): [(3, 0.3), (1, 0.1)], ("BTC", "USDT", "okx"): [(2, 0.2)]}
    )
    assert r.since("USDT", "bybit", 0) == {"BTC": [(1, 0.1), (3, 0.3)]}
    assert r.since("USDT", "bybit", 2) == {"BTC": [(3, 0.3)]}


def test_config_rule_matches_independent_rule() -> None:
    """`reliable` = reguła liczona niezależnie, dla przedziałów i dla znaku według poziomu."""
    for per in _doc()["by_bucket"].values():
        wf = per["walk_forward"]
        for k, e in wf.items():
            if k.startswith("przedzial_"):
                a = float(k.rsplit("_", 1)[1])
                assert reliable(a, e) == _rule(a, e)
        for lvl, e in wf["znak"]["by_level"].items():
            assert float(lvl) <= 0.95
            assert reliable(float(lvl), e) == _rule(float(lvl), e)


def test_script_cases_and_calibration_without_lookahead() -> None:
    fp = _script()
    f = pl.DataFrame({
        "base": ["X"] * 5 + ["Y"] * 2,
        "ts": [0, 8 * H, 16 * H, 24 * H, 28 * H, 0, 8 * H],
        "funding": [1e-4, -1e-5, 5e-5, 2e-4, 1e-4, 1e-4, 1e-4],
    })  # fmt: skip
    c = fp.cases(f).sort("base", "t")
    # następna stawka i chwila jej rozliczenia z tej samej pary; odstęp 4 h pominięty (tylko 8 h)
    assert c.filter(pl.col("base") == "X")["next"].to_list() == [-1e-5, 5e-5, 2e-4]
    assert c.filter(pl.col("base") == "X")["known"].to_list() == [8 * H, 16 * H, 24 * H]
    assert c.filter(pl.col("base") == "Y").height == 1
    assert c["bucket"].to_list() == [2, 0, 1, 2]
    t = np.array([0, 8 * H, 16 * H])
    m = fp.calibration_mask(t, t + 8 * H, 16 * H)
    assert m.tolist() == [True, True, False]  # wynik z 24 h nieznany w chwili 16 h
    assert fp.sign_level(0.93) == pytest.approx(0.9)
    assert fp.sign_level(0.07) == pytest.approx(0.9)
    assert fp.sign_level(1.0) == pytest.approx(0.95)  # W3: najwyżej 95%
    assert fp.sign_level(0.5) == pytest.approx(0.5)


class _FailingReader:
    calls = 0

    def since(self, quote: str, exchange: str, since_ms: int) -> dict[str, list[tuple[int, float]]]:
        self.calls += 1
        raise RuntimeError("baza niedostępna")


def test_service_remembers_failure_until_next_window() -> None:
    """Recenzja D2': awaria bazy nie powoduje zapytania przy każdym żądaniu."""
    reader = _FailingReader()
    svc = FundingService(reader, load_funding(), "USDT")
    with pytest.raises(RuntimeError):  # pierwszy błąd: API zaloguje i zwróci null
        svc.forecast("BTC", T + 60_000)
    for m in (2, 5, 9):  # w tym samym oknie 10 min bez ponawiania zapytania
        assert svc.forecast("BTC", T + m * 60_000) is None
    assert reader.calls == 1
    with pytest.raises(RuntimeError):
        svc.forecast("BTC", T + 10 * 60_000)
    assert reader.calls == 2
