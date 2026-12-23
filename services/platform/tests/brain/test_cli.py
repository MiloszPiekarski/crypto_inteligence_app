"""Polecenie `python -m goatcash.brain study` (M54, M55; recenzja G20c P1, P3): zamrożony okres
stały i nieczytany bez `--frozen`, jedna próba, odmowa bez walk-forward, kod 1 bez wyniku,
wynik zapisany po każdej parze, jeden Holm na podzbiory przebiegu."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from goatcash.backtest.api import Trial, TrialRegistry
from goatcash.brain._impl import cli
from goatcash.brain.api import study_from_args

M = 60_000
DAY = 86_400_000
T0 = 1_704_067_200_000  # 2024-01-01


@pytest.fixture(autouse=True)
def short_frozen(monkeypatch: pytest.MonkeyPatch) -> None:
    # krótka historia w testach: zamrożony okres dni 80–110 (w kodzie stałe 22.06–21.12.2026)
    monkeypatch.setattr(cli, "FROZEN_FROM_MS", T0 + 80 * DAY)
    monkeypatch.setattr(cli, "FROZEN_TO_MS", T0 + 110 * DAY)


def write_history(
    root: Path, symbol: str, days: int, seed: int, bump_after: int | None = None
) -> None:
    rng = np.random.default_rng(seed)
    n = days * 1440
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.0015, n)))
    ts = T0 + np.arange(n, dtype=np.int64) * M
    if bump_after is not None:  # zmiana cen od dnia `bump_after` (zamrożony okres)
        close = np.where(ts >= T0 + bump_after * DAY, close * 1.5, close)
    open_ = np.concatenate([[100.0], close[:-1]])
    frame = pl.DataFrame(
        {
            "ts_ms": ts,
            "open": open_,
            "high": np.maximum(open_, close) * 1.0004,
            "low": np.minimum(open_, close) * 0.9996,
            "close": close,
            "volume_base": rng.uniform(1, 10, n),
            "volume_quote": rng.uniform(100, 1000, n),
        }
    )
    d = root / "okx" / "perp" / symbol
    d.mkdir(parents=True, exist_ok=True)
    frame.write_parquet(d / "all.parquet")


def run(tmp: Path, *extra: str) -> tuple[int, dict[str, object]]:
    out = tmp / "out"
    args = ["--history-root", str(tmp), "--registry", str(tmp / "r.jsonl"), "--out-dir", str(out)]
    code = study_from_args([*args, *extra])
    files = sorted(out.glob("*.json"))
    return code, json.loads(files[-1].read_text()) if files else {}


def test_walk_forward_never_reads_frozen_period(tmp_path: Path) -> None:
    """Zmiana cen w zamrożonym okresie nie zmienia badania (mutant `frame = full` pada)."""
    a, b = tmp_path / "a", tmp_path / "b"
    write_history(a, "AAA-USDT", 120, 1)
    write_history(b, "AAA-USDT", 120, 1, bump_after=80)
    code_a, rep_a = run(a, "--families", "mean_reversion")
    code_b, rep_b = run(b, "--families", "mean_reversion")
    assert code_a == code_b == 0
    pa, pb = rep_a["pairs"]["AAA-USDT"], rep_b["pairs"]["AAA-USDT"]  # type: ignore[index]
    assert pa["data_hash"] == pb["data_hash"]  # type: ignore[index]
    assert pa["families"] == pb["families"]  # type: ignore[index]
    entry = TrialRegistry(a / "r.jsonl").entries()[0]
    assert entry["period"][1] == cli.FROZEN_FROM_MS
    assert entry["family"] == "m3-mean_reversion"


def test_frozen_requires_walk_forward_and_is_single_trial(tmp_path: Path) -> None:
    write_history(tmp_path, "AAA-USDT", 120, 3)
    reg = TrialRegistry(tmp_path / "r.jsonl")
    # bez próby walk-forward z ≥ 300 epizodami: odmowa, próba niezużyta, kod 1
    code, rep = run(tmp_path, "--frozen", "--families", "breakout")
    assert code == 1
    fam = rep["pairs"]["AAA-USDT"]["families"]["breakout"]  # type: ignore[index]
    assert fam["status"].startswith("odmowa")  # type: ignore[index]
    assert reg.family("m3-frozen-breakout") == []
    # sztuczny wpis walk-forward z 300 epizodami: próba na zamrożonym okresie dozwolona raz
    reg.record(
        Trial("m3-breakout", "okx-perp-AAA-USDT", {}, (0, 1), "c", "d"), "ok", {"episodes": 300}
    )
    code, rep = run(tmp_path, "--frozen", "--families", "breakout")
    first = rep["pairs"]["AAA-USDT"]["families"]["breakout"]  # type: ignore[index]
    assert len(reg.family("m3-frozen-breakout")) == 1
    assert code == (0 if first["status"] == "ok" else 1)  # type: ignore[index]
    # powtórka: odrzucona, pokazuje wynik z rejestru, kod 1, bez drugiej próby
    code, rep = run(tmp_path, "--frozen", "--families", "breakout")
    again = rep["pairs"]["AAA-USDT"]["families"]["breakout"]  # type: ignore[index]
    assert code == 1
    assert again["status"].startswith("odrzucone")  # type: ignore[index]
    assert again["first_result"]["status"] == first["status"]  # type: ignore[index]
    assert len(reg.family("m3-frozen-breakout")) == 1
    assert rep["registry_head"] == reg.head()


def test_cli_fails_without_history(tmp_path: Path) -> None:
    (tmp_path / "okx" / "perp" / "BRAK-USDT").mkdir(parents=True)
    code, rep = run(tmp_path)
    assert code == 1
    assert "error" in rep["pairs"]["BRAK-USDT"]  # type: ignore[index]


def test_global_holm_covers_all_subsets() -> None:
    report = {
        "pairs": {
            "X": {
                "families": {
                    "f": {
                        "subsets": [
                            {
                                "stat": {
                                    "key": "a",
                                    "n": 500,
                                    "mean": 0.2,
                                    "sd": 0.05,
                                    "skew": 0.0,
                                    "enough": True,
                                }
                            },
                            {
                                "stat": {
                                    "key": "b",
                                    "n": 500,
                                    "mean": 0.01,
                                    "sd": 0.05,
                                    "skew": 0.0,
                                    "enough": True,
                                }
                            },
                        ]
                    }
                }
            },
            "Y": {"error": "brak"},
        }
    }
    assert cli.apply_global_holm(report) == 2
    subsets = report["pairs"]["X"]["families"]["f"]["subsets"]  # type: ignore[index]
    assert subsets[0]["global"]["rejected"] is True  # type: ignore[index]
    assert subsets[1]["global"]["rejected"] is False  # type: ignore[index]
    assert subsets[1]["global"]["lower_r"] <= 0  # type: ignore[index]


def test_report_shows_cost_floor_per_family() -> None:
    report = {
        "pairs": {
            "A": {"families": {"carry": {"candidates_raw": 10, "candidates": 4}}},
            "B": {
                "families": {
                    "carry": {"candidates_raw": 6, "candidates": 0},
                    "squeeze": {"status": "odmowa"},
                }
            },
            "C": {"error": "brak historii"},
        }
    }
    lines = cli.cost_floor_lines(report)
    assert "| carry | 16 | 4 | 12 (75.0%) |" in lines
    assert not any("squeeze" in line for line in lines)
    assert cli.cost_floor_lines({"pairs": {}}) == []
