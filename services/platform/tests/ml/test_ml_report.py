"""Raport walk-forward (G8p, `report`) i polecenia `python -m goatcash.ml` (export, train).

Raport jest kompletny, gdy ma wszystkie sekcje (dane z hashami, walidacja walk-forward,
zbiór zamknięty względem punktów odniesienia z Brier, log-loss, AUC, ECE, pinball i pokryciem
q10–q90 z celem 75–85%, kalibracja, wnioski, ograniczenia). Wnioski mówią „brak przewagi”,
gdy model nie jest lepszy od punktu odniesienia (dane bez sygnału). Wszystkie chwile w UTC.
"""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest
from ml_helpers import SMALL, synthetic_source, until

from goatcash.features.api import MarketView
from goatcash.ml.__main__ import main
from goatcash.ml._impl.export import auto_until
from goatcash.ml._impl.report import compare, conclusions, midnight
from goatcash.ml.api import (
    SECTIONS,
    TrainResult,
    build_dataset,
    candles_frame,
    candles_hash,
    load,
    missing_sections,
    parquet_source,
    render,
    run,
    write_parquet,
)

DAYS = 400


@pytest.fixture(scope="module")
def signal() -> TrainResult:
    return run(build_dataset(synthetic_source(days=DAYS, beta=0.6), until(DAYS)), SMALL)


@pytest.fixture(scope="module")
def noise() -> TrainResult:
    return run(build_dataset(synthetic_source(days=DAYS, beta=0.0, seed=5), until(DAYS)), SMALL)


def test_report_is_complete(signal: TrainResult) -> None:
    text = render(signal, run="test", commit="abc")
    assert missing_sections(text) == []
    for needle in (
        "Hash świec",
        "Hash zbioru",
        "Purging = horyzont 24 h",
        "przerwa embarga",
        "### 00:00 UTC",
        "### wszystkie godziny",
        "punkt odniesienia E8: stała 0,5",
        "punkt odniesienia E8: częstość wzrostów w treningu",
        "klimatologia",
        "pokrycie q10–q90",
        "q05–q95",
        "q25–q75",
        "ECE",
        "AUC",
        "Koszyk p",
        "Pokrycie q10–q90:",
    ):
        assert needle in text, needle
    # liczba wierszy foldów = liczba foldów, chwile w UTC (bez stref lokalnych)
    assert len(re.findall(r"^\| \d+ \| \d{4}-\d{2}-\d{2} – ", text, flags=re.M)) == len(
        signal.folds
    )
    assert "GMT" not in text
    assert "AM" not in text
    assert "PM" not in text
    assert re.search(r"Zbiór zamknięty od \d{4}-\d{2}-\d{2} 00:00 UTC", text)


def test_missing_section_detected(signal: TrainResult) -> None:
    text = render(signal)
    for s in SECTIONS:
        assert missing_sections(text.replace(s, "")) == [s]


def test_signal_report_shows_advantage(signal: TrainResult) -> None:
    main_cmp = compare(signal.holdout, signal.holdout_reference, midnight(signal.holdout), "", "")
    lines = conclusions(main_cmp)
    assert main_cmp.model.brier < min(main_cmp.const.brier, main_cmp.freq.brier)
    assert "przewaga" in lines[0]
    assert "brak przewagi" not in lines[0]


def test_noise_report_says_no_advantage_honestly(noise: TrainResult) -> None:
    main_cmp = compare(noise.holdout, noise.holdout_reference, midnight(noise.holdout), "", "")
    text = render(noise)
    if main_cmp.model.brier >= min(main_cmp.const.brier, main_cmp.freq.brier):
        assert "**brak przewagi**" in text
    # wniosek o kalibracji zgodny z progiem E7 (ECE > 0,05 = eksperymentalny)
    flagged = "**eksperymentalny**" in text
    assert flagged == (main_cmp.model.ece > 0.05)


def test_conclusions_no_advantage_branch(signal: TrainResult) -> None:
    # mutacja danych: model z prognozami odwróconymi jest gorszy od punktu odniesienia
    h = signal.holdout
    flipped = replace(h, p_up=1.0 - h.p_up)
    cmp_ = compare(flipped, signal.holdout_reference, midnight(flipped), "", "")
    assert "**brak przewagi**" in conclusions(cmp_)[0]


def test_export_roundtrip_keeps_candles_hash(tmp_path: Path) -> None:
    src = synthetic_source(days=60, beta=0.0)
    end = until(60)
    path = tmp_path / "candles.parquet"
    path.write_bytes(write_parquet(candles_frame(src, end)))
    back = parquet_source(path)
    assert candles_hash(MarketView(back, end), back.pairs()) == candles_hash(
        MarketView(src, end), src.pairs()
    )
    assert auto_until(back) == end


def test_cli_train_end_to_end(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    src = synthetic_source(days=DAYS, beta=0.6, seed=9)
    path = tmp_path / "candles.parquet"
    path.write_bytes(write_parquet(candles_frame(src, until(DAYS))))
    out = tmp_path / "wynik"
    code = main([
        "train", "--candles", str(path), "--until", "auto", "--out", str(out),
        "--holdout-days", "60", "--min-train-days", "120", "--val-days", "60",
        "--grid", "2", "--rounds", "60", "--threads", "2",
        "--run", "test-cli", "--commit", "deadbeef",
    ])  # fmt: skip
    assert code == 0
    report = (out / "raport.md").read_text("utf-8")
    assert missing_sections(report) == []
    assert "Przebieg: test-cli" in report
    art = load(out / "artifact")
    assert f"`{art.artifact_id}`" in report
    assert art.manifest["commit"] == "deadbeef"
    assert art.manifest["until_ms"] == until(DAYS)
    assert "## 1. Dane" in capsys.readouterr().out
