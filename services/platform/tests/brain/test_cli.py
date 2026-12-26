"""Polecenie `python -m goatcash.brain study` (M54, M55; recenzja G20c P1, P3): zamrożony okres
stały i nieczytany bez `--frozen`, jedna próba, odmowa bez walk-forward, kod 1 bez wyniku,
wynik zapisany po każdej parze, jeden Holm na podzbiory przebiegu."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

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


def write_history(  # noqa: PLR0913, PLR0917
    root: Path,
    symbol: str,
    days: int,
    seed: int,
    bump_after: int | None = None,
    start_day: int = 0,
) -> None:
    rng = np.random.default_rng(seed)
    n = (days - start_day) * 1440
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.0015, n)))
    ts = T0 + start_day * DAY + np.arange(n, dtype=np.int64) * M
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


def run(tmp: Path, *extra: str) -> tuple[int, dict[str, Any]]:
    out = tmp / "out"
    args = ["--history-root", str(tmp), "--registry", str(tmp / "r.jsonl"), "--out-dir", str(out)]
    code = study_from_args([*args, *extra])
    files = sorted(out.glob("*.json"), key=lambda f: f.stat().st_mtime_ns)  # najnowszy raport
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


@pytest.mark.parametrize("pooled", [False, True])
def test_other_exits_do_not_give_a_second_frozen_trial(tmp_path: Path, pooled: bool) -> None:
    """BA-18: zamrożony okres użyty z jednym planem jest zamknięty także dla drugiego."""
    write_history(tmp_path, "AAA-USDT", 120, 3)
    reg = TrialRegistry(tmp_path / "r.jsonl")
    name = "okx-perp-pooled" if pooled else "okx-perp-AAA-USDT"
    for fam in ("m3-breakout", "m3-breakout-scaled"):
        reg.record(Trial(fam, name, {}, (0, 1), "c", "d"), "ok", {"episodes": 300})
    args = ("--frozen", "--families", "breakout", *(("--pooled",) if pooled else ()))
    run(tmp_path, *args, "--exits", "scaled")
    assert len(reg.family("m3-frozen-breakout-scaled")) == 1
    _, rep = run(tmp_path, *args)
    group = rep["pooled"] if pooled else rep["pairs"]["AAA-USDT"]
    assert group["families"]["breakout"]["status"].startswith("odrzucone")
    assert reg.family("m3-frozen-breakout") == []


def _subsets(rep: dict[str, Any]) -> int:
    groups = [*rep["pairs"].values(), rep.get("pooled", {})]
    return sum(len(f.get("subsets", [])) for g in groups for f in g.get("families", {}).values())


def test_pooled_study_uses_common_calendar_and_never_reads_frozen_period(tmp_path: Path) -> None:
    """Badanie łączne (M59): jeden zespół na rodzinę z epizodów wszystkich par, okna od
    najwcześniejszej świecy par (para B zaczyna się później), zamrożony okres nieczytany,
    jedyne próby w rejestrze to `okx-perp-pooled` (pary bez własnych prób), Holm na
    podzbiorach łącznych."""
    a, b, c = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    for root, bump in ((a, None), (b, 80), (c, None)):
        write_history(root, "AAA-USDT", 120, 1, bump_after=bump)
        write_history(root, "BBB-USDT", 120, 2, bump_after=bump, start_day=20)
    code_a, rep_a = run(a, "--families", "mean_reversion", "--pooled")
    code_b, rep_b = run(b, "--families", "mean_reversion", "--pooled")
    assert code_a == code_b == 0
    pa, pb = rep_a["pooled"], rep_b["pooled"]
    assert pa["families"] == pb["families"]
    assert pa["data_hash"] == pb["data_hash"]
    assert pa["symbols"] == ["AAA-USDT", "BBB-USDT"]
    assert pa["first_ms"] == T0
    assert pa["t_calib"] == T0 + int(0.6 * (cli.FROZEN_FROM_MS - T0))
    assert pa["t_proof"] == T0 + int(0.8 * (cli.FROZEN_FROM_MS - T0))
    assert all(p["families"] == {} for p in rep_a["pairs"].values())
    fam = pa["families"]["mean_reversion"]
    _, rep_c = run(c, "--families", "mean_reversion")  # badanie par na tych samych danych
    per_pair = [rep_c["pairs"][s]["families"]["mean_reversion"] for s in pa["symbols"]]
    assert fam["pairs"] == 2
    assert fam["episodes"] == sum(p["episodes"] for p in per_pair)
    assert fam["candidates_raw"] == sum(p["candidates_raw"] for p in per_pair)
    entries = TrialRegistry(a / "r.jsonl").entries()
    assert [(e["family"], e["name"]) for e in entries] == [("m3-mean_reversion", "okx-perp-pooled")]
    assert entries[0]["period"] == [T0, cli.FROZEN_FROM_MS]
    assert rep_a["subsets"] == _subsets(rep_a) == len(fam.get("subsets", []))
    assert "badanie łączne" in cli.render(rep_a)
    assert "| mean_reversion |" in "\n".join(cli.cost_floor_lines(rep_a))


def test_hourly_horizon_is_a_separate_trial_family(tmp_path: Path) -> None:
    """M60: `--bar-minutes 60` to osobne rodziny prób `…-1h` (walk-forward minutowy nie
    otwiera zamrożonego okresu godzinowego) i oznaczony raport."""
    write_history(tmp_path, "AAA-USDT", 120, 5)
    write_history(tmp_path, "BBB-USDT", 120, 6)
    code, rep = run(tmp_path, "--families", "breakout", "--pooled", "--bar-minutes", "60")
    assert code == 0
    assert rep["bar_minutes"] == 60
    entries = TrialRegistry(tmp_path / "r.jsonl").entries()
    assert [(e["family"], e["name"]) for e in entries] == [("m3-breakout-1h", "okx-perp-pooled")]
    assert "świecach 1 h" in cli.render(rep)
    reg = TrialRegistry(tmp_path / "r.jsonl")
    reg.record(
        Trial("m3-breakout", "okx-perp-pooled", {}, (0, 1), "c", "d"), "ok", {"episodes": 300}
    )
    code, rep = run(
        tmp_path, "--frozen", "--pooled", "--bar-minutes", "60", "--families", "breakout"
    )
    assert code == 1
    assert rep["pooled"]["families"]["breakout"]["status"].startswith("odmowa")
    assert reg.family("m3-frozen-breakout-1h") == []


def test_pooled_frozen_requires_pooled_walk_forward_and_is_single_trial(tmp_path: Path) -> None:
    write_history(tmp_path, "AAA-USDT", 120, 3)
    write_history(tmp_path, "BBB-USDT", 120, 4)
    reg = TrialRegistry(tmp_path / "r.jsonl")
    # walk-forward pary nie otwiera próby łącznej: potrzebny wpis łączny z ≥ 300 epizodami
    reg.record(
        Trial("m3-breakout", "okx-perp-AAA-USDT", {}, (0, 1), "c", "d"), "ok", {"episodes": 300}
    )
    code, rep = run(tmp_path, "--frozen", "--pooled", "--families", "breakout")
    assert code == 1
    assert rep["pooled"]["families"]["breakout"]["status"].startswith("odmowa")
    assert [e for e in reg.family("m3-frozen-breakout") if e["name"] == "okx-perp-pooled"] == []
    reg.record(
        Trial("m3-breakout", "okx-perp-pooled", {}, (0, 1), "c", "d"), "ok", {"episodes": 300}
    )
    run(tmp_path, "--frozen", "--pooled", "--families", "breakout")
    used = [e for e in reg.family("m3-frozen-breakout") if e["name"] == "okx-perp-pooled"]
    assert len(used) == 1
    assert used[0]["period"] == [T0, cli.FROZEN_TO_MS]
    code, rep = run(tmp_path, "--frozen", "--pooled", "--families", "breakout")
    assert code == 1
    assert rep["pooled"]["families"]["breakout"]["status"].startswith("odrzucone")
    used = [e for e in reg.family("m3-frozen-breakout") if e["name"] == "okx-perp-pooled"]
    assert len(used) == 1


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
                                    "df": 0,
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
                                    "df": 0,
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


def test_limit_entry_is_a_separate_trial_family_with_maker_cost_floor(tmp_path: Path) -> None:
    """M61: `--entry limit` to osobne rodziny prób `…-limit` (także z `-1h`), próg kosztu M57
    z kosztem maker + taker + poślizg wyjścia (0,10%), raport oznaczony."""
    params, entry = cli.setup(60, "limit")
    assert entry == "limit"
    assert params.bar_minutes == 60
    assert params.round_trip_cost == pytest.approx(0.0010)
    assert cli.setup(1, "market")[0].round_trip_cost == pytest.approx(0.0016)
    write_history(tmp_path, "AAA-USDT", 120, 5)
    write_history(tmp_path, "BBB-USDT", 120, 6)
    code, rep = run(tmp_path, "--families", "breakout", "--pooled", "--entry", "limit")
    assert code == 0
    assert rep["entry"] == "limit"
    assert "zleceniem z limitem" in cli.render(rep)
    run(tmp_path, "--families", "breakout", "--pooled", "--entry", "limit", "--bar-minutes", "60")
    entries = TrialRegistry(tmp_path / "r.jsonl").entries()
    assert [e["family"] for e in entries] == ["m3-breakout-limit", "m3-breakout-1h-limit"]


def test_scaled_exits_are_a_separate_trial_family_with_other_results(tmp_path: Path) -> None:
    """BA-18: te same dane, osobna rodzina prób, inne etykiety i podpis w raporcie."""
    write_history(tmp_path, "AAA-USDT", 120, 5)
    write_history(tmp_path, "BBB-USDT", 120, 6)
    common = ("--families", "breakout", "--pooled", "--entry", "limit")
    _, single = run(tmp_path, *common)
    code, scaled = run(tmp_path, *common, "--exits", "scaled")
    assert code == 0
    assert (single["exits"], scaled["exits"]) == ("single", "scaled")
    assert "wyjście na raty" in cli.render(scaled)
    assert "wyjście na raty" not in cli.render(single)
    entries = TrialRegistry(tmp_path / "r.jsonl").entries()
    assert [e["family"] for e in entries] == ["m3-breakout-limit", "m3-breakout-limit-scaled"]
    assert entries[0]["metrics"] != entries[1]["metrics"]


def test_double_cost_lines_mark_profit_that_disappears() -> None:
    subsets = [{"stat": {"key": "bez ML", "mean": 0.05}}, {"stat": {"key": "z ML", "mean": 0.3}}]
    good = {"subsets": subsets, "costs_x2": {"bez ML": -0.05, "z ML": 0.1}}
    lost = {
        "subsets": [{"stat": {"key": "bez ML", "mean": -0.1}}],
        "costs_x2": {"bez ML": -0.2},
    }
    report = {
        "pairs": {"okx BTC": {"families": {"breakout": good}}, "okx X": {"error": "brak świec"}},
        "pooled": {"families": {"squeeze": lost, "carry": {"status": "brak epizodów"}}},
    }
    rows = [x for x in cli.double_cost_lines(report) if x.startswith(("| okx", "| wszystkie"))]
    assert rows == [
        "| okx BTC | breakout | bez ML | 0.0500 | -0.0500 | nie wytrzymuje kosztów ×2 |",
        "| okx BTC | breakout | z ML | 0.3000 | 0.1000 |  |",
        "| wszystkie | squeeze | bez ML | -0.1000 | -0.2000 |  |",
    ]
    assert cli.double_cost_lines({"pairs": {}}) == []


def test_dependence_lines_render_pooled_families() -> None:
    report = {
        "pooled": {
            "families": {
                "breakout": {"dependence": {"vr_21": 1.234, "vr_63": None}},
                "squeeze": {
                    "dependence": {
                        "vr_21": 4.0,
                        "vr_63": 6.0,
                        "vr_126": 3.5,
                        "df": 10,
                        "deff": 4.0,
                    }
                },
                "carry": {"status": "za mało epizodów w oknach"},
            }
        }
    }
    text = "\n".join(cli.dependence_lines(report))
    assert "| breakout | 1.23 | — | — | — | — |" in text
    assert "| squeeze | 4.00 | 6.00 | 3.50 | 10 | 2.00 |" in text
    assert "carry" not in text
    assert cli.dependence_lines({"pairs": {}}) == []
