"""Raport laboratorium na historii (krok M2, G20b): każdy przebieg w rejestrze, suma lat =
suma R, DSR z liczby prób rodziny, brak pary zgłaszany jawnie."""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

import polars as pl
import pytest

from goatcash.backtest.api import (
    CRASH_WINDOWS,
    TrialRegistry,
    lab_from_args,
    lab_markdown,
    lab_report,
)

T0 = 1_704_067_200_000  # 2024-01-01


def write_history(root: Path, symbol: str, days: int, seed: int) -> None:
    rng = random.Random(seed)
    price = 100.0
    rows: list[tuple[float, ...]] = []
    for i in range(days * 1440):
        o = price
        c = o * math.exp(rng.gauss(0, 0.0012) + (0.004 if rng.random() < 0.001 else 0))
        h = max(o, c) * (1 + abs(rng.gauss(0, 0.0006)))
        low = min(o, c) * (1 - abs(rng.gauss(0, 0.0006)))
        price = c
        v = rng.uniform(1_000, 10_000)
        rows.append((T0 + i * 60_000, o, h, low, c, v, v * c))
    frame = pl.DataFrame(
        rows,
        schema=["ts_ms", "open", "high", "low", "close", "volume_base", "volume_quote"],
        orient="row",
    )
    directory = root / "okx" / "perp" / symbol
    directory.mkdir(parents=True)
    frame.write_parquet(directory / "2024-01.parquet")


def test_lab_report_records_trials_and_years_add_up(tmp_path: Path) -> None:
    write_history(tmp_path, "AAA-USDT", 6, 1)
    write_history(tmp_path, "BBB-USDT", 6, 2)
    registry = TrialRegistry(tmp_path / "trials.jsonl")
    report = lab_report(tmp_path, registry, ["AAA-USDT", "BBB-USDT", "BRAK-USDT"])
    assert registry.verify() == 4
    for data in report["families"].values():
        assert data["n_trials"] == 2
        assert "BRAK-USDT" in data["missing"]
        total = sum(s["sum_r"] for s in data["pairs"].values())
        years = sum(y["sum_r"] for y in data["years"].values())
        assert abs(total - years) < 1e-6
        for s in data["pairs"].values():
            assert s["trades"] == sum(y["trades"] for y in s["years"].values())
            if s["avg_loss_r"] is not None:
                # duży obrót: strata ograniczona stopem (luka i koszty, bez poślizgu rzędu R)
                assert s["avg_loss_r"] > -1.6
    md = lab_markdown(report)
    assert "wybicie-z-trendem" in md
    assert "powrot-do-sredniej" in md
    # drugi przebieg to kolejne próby: DSR liczy już 4 próby rodziny
    again = lab_report(tmp_path, registry, ["AAA-USDT", "BBB-USDT"])
    assert again["families"]["wybicie-z-trendem"]["n_trials"] == 4


def test_lab_cli_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_history(tmp_path, "AAA-USDT", 3, 3)
    code = lab_from_args(
        [
            "--history-root",
            str(tmp_path),
            "--registry",
            str(tmp_path / "r.jsonl"),
            "--symbols",
            "AAA-USDT",
            "--json",
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert set(data["families"]) == {"wybicie-z-trendem", "powrot-do-sredniej"}
    assert data["seconds"] >= 0


def test_crash_windows_cover_specification_dates() -> None:
    days = {(start // 86_400_000, end // 86_400_000) for start, end in CRASH_WINDOWS}
    assert len(days) == 5
    starts = sorted(
        pl.from_epoch(pl.Series([s for s, _ in CRASH_WINDOWS]), time_unit="ms").dt.year()
    )
    assert starts == [2020, 2021, 2022, 2022, 2024]


def test_funding_events_use_close_of_settlement_minute(tmp_path: Path) -> None:
    from decimal import Decimal  # noqa: PLC0415

    from goatcash.backtest._impl.lab import funding_events, load_history  # noqa: PLC0415
    from goatcash.bot_core.api import Instrument  # noqa: PLC0415

    write_history(tmp_path, "AAA-USDT", 1, 4)
    settle = T0 + 8 * 3_600_000
    missing = T0 + 16 * 3_600_000
    frame = load_history(tmp_path, "okx", "perp", "AAA-USDT").filter(pl.col("ts_ms") != missing)
    path = tmp_path / "derivs" / "okx" / "funding"
    path.mkdir(parents=True)
    rates = {
        "ts_ms": [settle + 123, missing + 50, T0 + 10 * 86_400_000],
        "value": [0.0001, 0.0003, 0.0002],
    }
    pl.DataFrame(rates).write_parquet(path / "AAA-USDT.parquet")
    events, skipped = funding_events(tmp_path, Instrument("okx", "AAA-USDT", "perp"), frame)
    # trzecia stawka poza okresem historii: nie należy do przebiegu; druga bez świecy: pominięta
    assert len(events) == 1
    assert skipped == 1
    close = frame.filter(pl.col("ts_ms") == settle)["close"].item()
    assert events[0].mark == Decimal(repr(close))
    assert events[0].rate == Decimal("0.0001")
    assert funding_events(tmp_path, Instrument("okx", "AAA-USDT", "spot"), frame) == ([], 0)


def test_cli_fails_on_missing_or_empty_history(tmp_path: Path) -> None:
    write_history(tmp_path, "AAA-USDT", 2, 5)
    args = ["--history-root", str(tmp_path), "--registry", str(tmp_path / "r.jsonl")]
    assert lab_from_args([*args, "--symbols", "AAA-USDT", "BRAK-USDT"]) == 1
    (tmp_path / "bybit" / "perp").mkdir(parents=True)
    assert lab_from_args([*args, "--exchange", "bybit"]) == 1  # pusta historia giełdy
    assert lab_from_args([*args, "--symbols", "AAA-USDT"]) == 0


def test_markdown_shows_missing_pairs_and_dsr_trial(tmp_path: Path) -> None:
    write_history(tmp_path, "AAA-USDT", 3, 6)
    report = lab_report(tmp_path, TrialRegistry(tmp_path / "r.jsonl"), ["AAA-USDT", "BRAK-USDT"])
    md = lab_markdown(report)
    assert "Brak historii" in md
    assert "BRAK-USDT" in md
    assert "nie „pewność przewagi”" in md


def test_dsr_in_report_equals_independent_recompute_from_registry(tmp_path: Path) -> None:
    from statistics import variance  # noqa: PLC0415

    from goatcash.backtest.api import dsr  # noqa: PLC0415

    write_history(tmp_path, "AAA-USDT", 6, 7)
    write_history(tmp_path, "BBB-USDT", 6, 8)
    registry = TrialRegistry(tmp_path / "r.jsonl")
    lab_report(tmp_path, registry, ["AAA-USDT"])  # starsza próba rodziny
    report = lab_report(tmp_path, registry, ["AAA-USDT", "BBB-USDT"])
    for family, data in report["families"].items():
        entries = [e for e in registry.entries() if e["family"] == family]
        sharpes = [e["metrics"]["sharpe"] for e in entries if e["metrics"]["sharpe"] is not None]
        assert data["n_trials"] == len(entries) == 3
        assert data["var_sharpe"] == pytest.approx(variance(sharpes), abs=1e-8)
        if data["dsr"] is None:
            continue
        pairs = data["pairs"]
        best = max(pairs, key=lambda k: pairs[k]["sharpe"])
        assert data["dsr_trial"] == best
        top = pairs[best]
        want = dsr(top["sharpe"], top["trades"], top["skew"], top["kurt"], 3, variance(sharpes))
        assert data["dsr"] == pytest.approx(round(want, 4))
