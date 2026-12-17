"""Plan „kup spot, sprzedaj kontrakt kwartalny” (krok S12a, decyzja S28): wyliczenie premii,
zysku po kosztach i skali roku liczone niezależnie, powody braku sygnału, świeżość, najnowsza
obserwacja kontraktu, konfiguracja zgodna z raportem eksperymentu."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from goatcash.signals.api import QuarterlyRow, load_quarterly, quarterly_views

H = 3_600_000
DAY = 24 * H
NOW = 1_797_336_000_000 + 10 * 60_000  # 10:10 UTC
TS = NOW // H * H - H  # świeca 09:00–10:00
ROOT = Path(__file__).resolve().parents[4]


def _row(
    future: float, days: float, contract: str = "BTCUSDT_270326", ts: int = TS
) -> QuarterlyRow:
    return QuarterlyRow("BTC", contract, int(ts + H + days * DAY), ts, 100_000.0, future)


def test_values_reference_and_signal_threshold() -> None:
    cfg = load_quarterly()
    days = 90.0
    # premia, przy której zysk po kosztach w skali roku to dokładnie próg, i tuż pod nim
    at = cfg.cost + cfg.threshold_annual * days / 365
    for prem, want in ((at + 1e-6, True), (at - 1e-6, False)):
        (v,) = quarterly_views(cfg, [_row(100_000.0 * (1 + prem), days)], NOW)
        assert v.days == pytest.approx(days)
        assert v.premium == pytest.approx(prem, rel=1e-9)
        assert v.locked == pytest.approx(prem - 0.0027, rel=1e-9)
        assert v.annual == pytest.approx((prem - 0.0027) * 365 / days, rel=1e-9)
        assert v.signal is want
        assert v.no_signal == (None if want else "ponizej_progu")
        assert v.as_of_ms == TS + H


def test_days_window_and_reasons() -> None:
    cfg = load_quarterly()
    high = 100_000.0 * 1.05  # premia 5%: zawsze ponad progiem
    (short,) = quarterly_views(cfg, [_row(high, cfg.min_days - 0.5)], NOW)
    (long,) = quarterly_views(cfg, [_row(high, cfg.max_days + 0.5)], NOW)
    (ok,) = quarterly_views(cfg, [_row(high, cfg.min_days + 0.5)], NOW)
    assert (short.signal, short.no_signal) == (False, "za_krotko")
    assert (long.signal, long.no_signal) == (False, "za_dlugo")
    assert ok.signal


def test_latest_fresh_observation_only() -> None:
    cfg = load_quarterly()
    old = _row(101_000.0, 90, ts=TS - 5 * H)
    new = _row(102_000.0, 90)
    (v,) = quarterly_views(cfg, [old, new], NOW)
    assert v.future == 102_000.0
    # tylko stara obserwacja (zamknięta 4 h przed teraz): nieświeża, brak planu
    assert quarterly_views(cfg, [old], NOW) == []
    # świeca jeszcze niezamknięta: nie liczy się jako obserwacja
    assert quarterly_views(cfg, [_row(102_000.0, 90, ts=NOW // H * H)], NOW) == []
    # wygasły albo zła cena: pominięty
    assert quarterly_views(cfg, [_row(102_000.0, -1)], NOW) == []
    assert quarterly_views(cfg, [_row(0.0, 90)], NOW) == []


def test_config_equals_experiment_report() -> None:
    cfg = load_quarterly()
    rep = json.loads((ROOT / "docs/praca/raport-sygnaly-s12/kwartalne-wynik.json").read_text())
    t = rep["razem"]["by_threshold"][str(cfg.threshold_annual)]
    assert cfg.test_entries == t["entries"]
    assert cfg.test_positive == t["realized_positive"]
    assert cfg.test_min == t["realized_min"]
    assert cfg.test_mean == t["realized_mean"]
    assert cfg.test_positive == 1.0
    assert cfg.test_min > 0
    assert cfg.cost == pytest.approx(0.0027)  # z opłatą za rozliczenie (recenzja S12a, B2)
    # najgorszy ruch krótkiej nogi i różnica wyjścia: dokładnie wartości z raportu (recenzja D10)
    assert cfg.test_worst_short == t["worst_short_max"]
    assert cfg.test_exit_gap == rep["razem"]["conv_gap_abs_max"]
    assert cfg.test_exit_gap < 0.001
