"""Raport Brier fuzji vs najlepszy agent z regułą awaryjną (G9p, check `report`; F-15).

- raport ma wszystkie sekcje, decyzję o regule awaryjnej zgodną z liczbami i chwile w UTC;
- metryki raportu = Forecast Ledger E7 (te same funkcje), format bloku ML = `walkforward.json`;
- CLI `python -m goatcash.fusion report` od świec do raportu: do fuzji trafiają wyłącznie
  prognozy ML poza próbą (walidacja foldów i zbiór zamknięty modelu rozwojowego, nigdy model
  produkcyjny) i agenci E7 z walk-forward (warstwa ochrony z osobnym testem).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from fu_helpers import RULES, synthetic_settlements

from goatcash.fusion.__main__ import Computed, compute, main, parse_args
from goatcash.fusion.api import (
    SECTIONS,
    FusionConfig,
    FusionParams,
    FusionResult,
    metrics_json,
    missing_sections,
    ml_walk_forward_block,
    production_params,
    render,
    run_fusion,
)
from goatcash.ledger.api import DAY_MS, compute_metrics
from goatcash.ml.api import candles_frame, midnight, write_parquet

ROOT = Path(__file__).resolve().parents[4]
WALKFORWARD = ROOT / "services/platform/src/goatcash/agents/config/walkforward.json"
CFG = FusionConfig(warmup_days=120, refit_days=30)


@pytest.fixture(scope="module")
def synthetic() -> tuple[FusionResult, FusionParams, dict[str, Any], str]:
    data = synthetic_settlements(days=360, seed=2)
    until = data[-1].forecast.key.as_of_ms + DAY_MS
    result = run_fusion(data, until_ms=until, rules=RULES, config=CFG)
    params = production_params(
        result,
        data_hash="a" * 64,
        cutoff="2023-12-27T00:00:00Z",
        code_version="test",
        run="test",
        threshold_period="okres",
    )
    ml = [s for s in data if s.forecast.key.agent == "ml_forecaster"]
    others = [s for s in data if s.forecast.key.agent != "ml_forecaster"]
    block = ml_walk_forward_block(ml, others, run="test", data_hash="a" * 64)
    text = render(result, params, block, run="test", commit="c0ffee", data_hash="a" * 64, setup="")
    return result, params, block, text


def test_report_complete_and_decision_consistent(
    synthetic: tuple[FusionResult, FusionParams, dict[str, Any], str],
) -> None:
    result, params, _, text = synthetic
    assert missing_sections(text) == []
    fallback = "**Reguła awaryjna: TAK.**" in text
    assert fallback == (result.method == "best_agent")
    assert ("**Reguła awaryjna: NIE.**" in text) == (result.method == "fusion")
    assert f"Wersja fuzji `{params.version}`, metoda `{params.method}`" in text
    m = compute_metrics(result.settlements("fusion"))
    assert f"Brier {m.brier:.4f}".replace(".", ",") in text
    found = re.search(r"```json\n(\{.*?\n\})\n```", text, re.S)
    assert found is not None
    assert FusionParams.loads(found.group(1)) == params


def test_report_times_are_utc(
    synthetic: tuple[FusionResult, FusionParams, dict[str, Any], str],
) -> None:
    text = synthetic[3]
    assert not re.search(r"\b(AM|PM|GMT|CET|CEST)\b", text)
    stamps = re.findall(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?(Z| UTC)?", text)
    assert stamps
    assert all(s in ("Z", " UTC") for s in stamps)


def test_report_states_p4_and_p10_caveats(
    synthetic: tuple[FusionResult, FusionParams, dict[str, Any], str],
) -> None:
    """Audyt E9 (D4): zastrzeżenie P4 (hiperparametry ML wybrane na tych samych foldach)
    w sekcji 1 i 9 raportu i zdanie P10 o różnicy względem raportu G8p w sekcji 9."""
    text = synthetic[3]
    data = text[text.index(SECTIONS[0]) : text.index(SECTIONS[1])]
    ml = text[text.index(SECTIONS[8]) :]
    for part in (data, ml):
        assert "hiperparametry modelu ML wybrano na tych samych foldach" in part
        assert "lekko zawyża" in part
    assert "różnić się od raportu G8p" in ml


def test_missing_section_detected() -> None:
    assert missing_sections("\n".join(SECTIONS[:-1])) == [SECTIONS[-1]]


def test_ml_block_matches_ledger_and_e7_format(
    synthetic: tuple[FusionResult, FusionParams, dict[str, Any], str],
) -> None:
    _, _, block, _ = synthetic
    data = synthetic_settlements(days=360, seed=2)
    ml = [s for s in data if s.forecast.key.agent == "ml_forecaster"]
    assert block["metrics"] == metrics_json(compute_metrics(ml))
    keys = {(s.forecast.key.asset, s.forecast.key.as_of_ms) for s in ml}
    freq = [
        s.brier
        for s in data
        if s.forecast.key.agent == "baseline_freq"
        and (s.forecast.key.asset, s.forecast.key.as_of_ms) in keys
        and s.brier is not None
    ]
    assert block["brier_baseline_freq"] == pytest.approx(sum(freq) / len(freq), abs=1e-12)
    assert block["brier_baseline_freq_n"] == len(ml)
    committed = json.loads(WALKFORWARD.read_text("utf-8"))["agents"][0]
    assert set(committed) <= set(block)
    assert set(committed["metrics"]) == set(block["metrics"])
    assert block["period"].endswith("UTC")


# ---------------------------------------------------------------- CLI od świec do raportu

ARGS = [
    "--holdout-days", "60", "--min-train-days", "120", "--val-days", "60", "--grid", "2",
    "--rounds", "60", "--threads", "2", "--e7-warmup-days", "45", "--e7-refit-days", "28",
    "--warmup-days", "120", "--refit-days", "30", "--run", "test-cli", "--commit", "deadbeef",
]  # fmt: skip
DAYS = 400


@pytest.fixture(scope="module")
def candles(tmp_path_factory: pytest.TempPathFactory) -> Path:
    import sys  # noqa: PLC0415

    sys.path.insert(0, str(ROOT / "services/platform/tests/ml"))
    from ml_helpers import synthetic_source, until  # noqa: PLC0415 # pyright: ignore[reportMissingImports, reportUnknownVariableType]

    path = tmp_path_factory.mktemp("fusion") / "candles.parquet"
    src = synthetic_source(days=DAYS, beta=0.6, seed=9)  # pyright: ignore[reportUnknownVariableType]
    path.write_bytes(write_parquet(candles_frame(src, until(DAYS))))  # pyright: ignore[reportUnknownArgumentType]
    return path


@pytest.fixture(scope="module")
def computed(candles: Path) -> Computed:
    return compute(
        parse_args(["report", "--candles", str(candles), "--until", "auto", "--out", "-", *ARGS])
    )


def test_ml_input_only_out_of_sample(computed: Computed) -> None:
    """Prognozy ML w fuzji: tylko dni walidacji foldów i zbioru zamkniętego (00:00 UTC)."""
    t = computed.trained
    allowed: set[tuple[int, int]] = set()
    for f in t.folds:
        assert f.chosen is not None
        m = midnight(f.chosen)
        assert all(f.val_start_ms <= int(a) < f.val_end_ms for a in f.chosen.as_of[m])
        allowed |= {
            (int(p), int(a)) for p, a in zip(f.chosen.pair_idx[m], f.chosen.as_of[m], strict=True)
        }
    h = midnight(t.holdout)
    allowed |= {
        (int(p), int(a)) for p, a in zip(t.holdout.pair_idx[h], t.holdout.as_of[h], strict=True)
    }
    assert all(int(a) >= t.plan.holdout_start_ms for a in t.holdout.as_of)
    bases = [p.base for p in t.data.pairs]
    used = {(bases.index(s.forecast.key.asset), s.forecast.key.as_of_ms) for s in computed.ml_oos}
    assert used == allowed
    # wartości = prognozy walidacji foldów i zbioru zamkniętego (nie model produkcyjny, który
    # na tych samych dniach dałby inne p_up, bo uczył się także na nich)
    expected: dict[tuple[int, int], float] = {}
    for pred in [*(f.chosen for f in t.folds if f.chosen is not None), t.holdout]:
        m = midnight(pred)
        for p, a, v in zip(pred.pair_idx[m], pred.as_of[m], pred.p_up[m], strict=True):
            expected[(int(p), int(a))] = float(v)
    for s in computed.ml_oos:
        key = (bases.index(s.forecast.key.asset), s.forecast.key.as_of_ms)
        assert s.forecast.p_up == expected[key]
    in_rows = {
        (bases.index(r.asset), r.day) for r in computed.result.rows if "ml_forecaster" in r.p
    }
    assert in_rows == used
    # dni uczenia pierwszego foldu (przed walidacją) nie mają prognozy ML w fuzji
    first_val = min(f.val_start_ms for f in t.folds)
    assert all(day >= first_val for _, day in in_rows)


def test_e7_input_from_walk_forward_only(computed: Computed) -> None:
    assert computed.agents
    assert all(s.forecast.source == "walk_forward" for s in computed.agents)
    assert "ml_forecaster" not in {s.forecast.key.agent for s in computed.agents}
    assert computed.params.data_hash == computed.trained.data.candles_hash


def test_cli_writes_report_params_and_ml_block(
    candles: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "wynik"
    code = main(["report", "--candles", str(candles), "--until", "auto", "--out", str(out), *ARGS])
    assert code == 0
    report = (out / "raport.md").read_text("utf-8")
    assert missing_sections(report) == []
    assert "Przebieg: test-cli. Commit: `deadbeef`." in report
    params = FusionParams.loads((out / "params.json").read_text("utf-8"))
    assert f"`{params.version}`" in report
    block = json.loads((out / "ml_walkforward.json").read_text("utf-8"))
    assert block["agent"] == "ml_forecaster"
    assert block["source"] == "test-cli"
    assert "## 3. Brier: fuzja i najlepszy agent" in capsys.readouterr().out


def test_risk_level_table_values_by_hand(
    synthetic: tuple[FusionResult, FusionParams, dict[str, Any], str],
) -> None:
    """Drugi audyt E9 (D4): wiersze tabeli poziomów ryzyka (N, udział, średnie |r24|,
    najniższy r24) = wartości policzone w teście z ocen walk-forward."""
    result, _, _, text = synthetic

    def p(x: float, digits: int) -> str:
        return f"{100 * x:.{digits}f}%".replace(".", ",")

    total = len(result.scored)
    for level in ("niskie", "podwyższone", "wysokie"):
        rets = [s.row.ret for s in result.scored if s.risk_level == level]
        if not rets:
            continue
        mean_abs = sum(abs(r) for r in rets) / len(rets)
        row = f"| {level} | {len(rets)} | {p(len(rets) / total, 1)} | {p(mean_abs, 2)} |"
        assert row + f" {p(min(rets), 2)} |" in text, row


def test_walk_forward_risk_has_no_dq_reasons(
    synthetic: tuple[FusionResult, FusionParams, dict[str, Any], str],
) -> None:
    """Mutacja B01: status DQ historycznych chwil nie jest zapisany, więc walk-forward ocenia
    ryzyko z wejściem DQ „ok” (zapis w `walkforward.py` i w sekcji 6 raportu): żadna ocena
    walk-forward nie ma powodu DQ (`dq_*`, w tym `dq_nieznana`), a lista powodów w raporcie
    też nie. Kontrola: inne powody (VaR, niezgoda, reżim) są liczone."""
    result, _, _, text = synthetic
    codes = [c for s in result.scored for c in s.risk_codes]
    assert codes  # kontrola: oceny z powodami istnieją
    assert [c for c in codes if c.startswith("dq_")] == []
    line = next(x for x in text.splitlines() if x.startswith("Powody (liczba ocen):"))
    assert "dq_" not in line
    assert "bez reguł DQ (wejście „ok”)" in text
