"""Polecenie `python -m goatcash.brain study` na syntetycznej historii: zamrożony okres
nietknięty, próba w rejestrze dla każdej pary i rodziny, kod 1 bez historii."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from goatcash.backtest.api import TrialRegistry
from goatcash.brain.api import FROZEN_DAYS, study_from_args

M = 60_000
T0 = 1_704_067_200_000


def write_history(root: Path, symbol: str, days: int, seed: int) -> None:
    rng = np.random.default_rng(seed)
    n = days * 1440
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.0015, n)))
    open_ = np.concatenate([[100.0], close[:-1]])
    frame = pl.DataFrame(
        {
            "ts_ms": T0 + np.arange(n, dtype=np.int64) * M,
            "open": open_,
            "high": np.maximum(open_, close) * 1.0004,
            "low": np.minimum(open_, close) * 0.9996,
            "close": close,
            "volume_base": rng.uniform(1, 10, n),
            "volume_quote": rng.uniform(100, 1000, n),
        }
    )
    d = root / "okx" / "perp" / symbol
    d.mkdir(parents=True)
    frame.write_parquet(d / "all.parquet")


def test_cli_study_records_trials_and_never_touches_frozen_period(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_history(tmp_path, "AAA-USDT", FROZEN_DAYS + 80, 1)
    reg = tmp_path / "trials.jsonl"
    args = ["--history-root", str(tmp_path), "--registry", str(reg), "--json"]
    code = study_from_args([*args, "--families", "mean_reversion", "breakout"])
    assert code == 0
    report = json.loads(capsys.readouterr().out)
    pair = report["pairs"]["AAA-USDT"]
    frozen_from = pair["frozen_from_ms"]
    assert frozen_from == T0 + (FROZEN_DAYS + 80) * 1440 * M - M - FROZEN_DAYS * 86_400_000
    entries = TrialRegistry(reg).entries()
    assert {e["family"] for e in entries} == {"m3-mean_reversion", "m3-breakout"}
    for e in entries:
        assert e["period"][1] == frozen_from  # dane kończą się przed zamrożonym okresem
    assert set(pair["families"]) == {"mean_reversion", "breakout"}


def test_cli_study_fails_without_history(tmp_path: Path) -> None:
    (tmp_path / "okx" / "perp" / "BRAK-USDT").mkdir(parents=True)
    args = ["--history-root", str(tmp_path), "--registry", str(tmp_path / "r.jsonl")]
    assert study_from_args(args) == 1


def test_frozen_period_is_a_single_trial(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_history(tmp_path, "AAA-USDT", FROZEN_DAYS + 80, 3)
    reg = tmp_path / "trials.jsonl"
    args = ["--history-root", str(tmp_path), "--registry", str(reg), "--json", "--frozen"]
    assert study_from_args([*args, "--families", "breakout"]) == 0
    first = json.loads(capsys.readouterr().out)["pairs"]["AAA-USDT"]["families"]["breakout"]
    assert not str(first.get("status", "")).startswith("odrzucone")
    entries = TrialRegistry(reg).family("m3-frozen-breakout")
    assert len(entries) == 1
    assert study_from_args([*args, "--families", "breakout"]) == 0
    again = json.loads(capsys.readouterr().out)["pairs"]["AAA-USDT"]["families"]["breakout"]
    assert again["status"].startswith("odrzucone")
    assert len(TrialRegistry(reg).family("m3-frozen-breakout")) == 1  # bez drugiej próby
