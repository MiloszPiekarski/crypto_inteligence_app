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


def test_deribit_config_equals_s24_report() -> None:
    """S25 (decyzja S45): typ Deribit z wynikiem testu S24 tylko dla kontraktów miesięcznych
    i kwartalnych (te pobiera ingest), próg i okno dni bez zmian z S12a."""
    from goatcash.signals.api import load_quarterlies  # noqa: PLC0415

    bn, der = load_quarterlies()
    assert (bn.exchange, bn.contract_type) == ("binance", "linear")
    assert (der.exchange, der.contract_type) == ("deribit", "inverse")
    assert (der.threshold_annual, der.min_days, der.max_days) == (
        bn.threshold_annual,
        bn.min_days,
        bn.max_days,
    )
    assert der.cost == pytest.approx(0.0024)  # spot 0,1% × 2, kontrakt 0,015%, rozliczenie 0,025%
    rep = json.loads((ROOT / "docs/praca/raport-sygnaly-s24/wynik.json").read_text())
    # wyjście aplikacji (niezależna recenzja S25, B1/B2): 95% w oknie, 5% po rozliczeniu
    m = rep["D1_month_product"]
    assert m["passes"] is True
    assert der.exit_in_window == rep["D3"]["product_in_window"] == 0.95
    assert bn.exit_in_window is None
    assert der.test_entries == m["entries"]
    assert der.test_contracts == m["contracts"]
    assert der.test_positive == m["positive"] == 1.0
    assert der.test_mean == m["mean"]
    assert der.test_min == m["min"]
    assert der.test_min > 0
    assert der.test_worst_short == m["worst_short_max"]
    assert der.test_exit_gap == rep["D3"]["product_gap_abs_max"]
    # sprzedaż całości po rozliczeniu nie przechodzi (dlatego wyjście 95/5)
    assert rep["D1_month_after"]["passes"] is False


def test_deribit_view_same_rule() -> None:
    """Ta sama reguła na kontrakcie Deribit: zysk zamknięty F / S − 1 − 0,24% (S24)."""
    cfg = load_quarterly("kwartalne-deribit.json")
    row = QuarterlyRow("BTC", "BTC-26MAR27", int(TS + H + 90 * DAY), TS, 100_000.0, 102_000.0)
    (v,) = quarterly_views(cfg, [row], NOW)
    assert v.locked == pytest.approx(0.02 - 0.0024)
    assert v.annual == pytest.approx((0.02 - 0.0024) * 365 / 90)
    assert v.signal


def test_unknown_contract_type_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import goatcash.signals._impl.quarterly as q  # noqa: PLC0415

    doc = json.loads(
        (ROOT / "services/platform/src/goatcash/signals/config/kwartalne.json").read_text()
    )
    doc["contract_type"] = "opcja"
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "zly.json").write_text(json.dumps(doc))

    def fake_files(_pkg: str) -> Path:
        return tmp_path

    monkeypatch.setattr(q, "files", fake_files)
    with pytest.raises(ValueError, match="contract_type"):
        q.load_quarterly("zly.json")
