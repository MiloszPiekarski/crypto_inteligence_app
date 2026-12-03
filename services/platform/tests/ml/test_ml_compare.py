"""Model ML względem Ledgera i agentów E7 (G8p, `report`; lista „Po G7p”, punkty 3 i 4).

- Metryki raportu E8 = metryki Forecast Ledger E7 (`compute_metrics`) na tych samych
  prognozach: Brier, log-loss, ECE (te same funkcje), pinball 5 kwantyli kontraktu i pokrycie
  q05–q95 i q25–q75 (definicje niezależne, zgodne do 1e-12).
- Hash świec zbioru ML = `data_hash` walk-forward E7 (te same dane w porównaniu).
- Porównanie z agentami E7 na wspólnych (aktyw, dzień) w zbiorze zamkniętym, z 00:00 UTC;
  CLI `train --compare-e7` dokłada sekcję do raportu.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from ml_helpers import SMALL, synthetic_source, until

from goatcash.agents.api import data_hash, load_registry, run_walk_forward
from goatcash.features.api import InMemoryRefSource, MarketView
from goatcash.ledger.api import Settlement, compute_metrics
from goatcash.ml.__main__ import main
from goatcash.ml._impl.compare import SECTION, compare, ml_settlements, render
from goatcash.ml._impl.report import midnight, prob_score, quant_score
from goatcash.ml.api import (
    AGENT_NAME,
    CONTRACT_LEVELS,
    TrainResult,
    build_dataset,
    candles_frame,
    run,
    write_parquet,
)

DAYS = 400


@pytest.fixture(scope="module")
def source() -> InMemoryRefSource:
    return synthetic_source(days=DAYS, beta=0.4)


@pytest.fixture(scope="module")
def result(source: InMemoryRefSource) -> TrainResult:
    return run(build_dataset(source, until(DAYS)), SMALL)


@pytest.fixture(scope="module")
def agents(source: InMemoryRefSource, result: TrainResult) -> list[Settlement]:
    wf = run_walk_forward(
        source,
        result.data.pairs,
        until_ms=until(DAYS),
        specs=load_registry(),
        code_version="test",
    )
    assert wf.data_hash == result.data.candles_hash
    return wf.settlements()


def test_report_metrics_equal_ledger(result: TrainResult) -> None:
    h = result.holdout
    m = midnight(h)
    settled = ml_settlements(h, result.data.pairs)
    assert len(settled) == int(m.sum())
    led = compute_metrics(settled)
    ps = prob_score(h.p_up[m], h.y[m])
    qs = quant_score(h.quantiles[m], h.ret[m])
    assert led.brier == ps.brier
    assert led.log_loss == ps.log_loss
    assert led.ece == ps.ece
    assert led.pinball is not None
    assert abs(led.pinball - qs.pinball5) < 1e-12
    assert led.coverage_90 == qs.cov_90
    assert led.coverage_50 == qs.cov_50
    # rozliczenie Ledgera używa tego samego zwrotu co etykieta zbioru
    assert [s.realized_return for s in settled] == h.ret[m].tolist()


def test_candles_hash_is_e7_data_hash(source: InMemoryRefSource, result: TrainResult) -> None:
    view = MarketView(source, until(DAYS))
    assert data_hash(view, result.data.pairs) == result.data.candles_hash


def test_compare_on_common_days(result: TrainResult, agents: list[Settlement]) -> None:
    start, end = result.plan.holdout_start_ms, until(DAYS)
    # Model bez co trzeciej prognozy: agenci mają dni, których model nie ma (porównanie tylko
    # na wspólnych (aktyw, dzień), bez tego testu przecięcie byłoby niewidoczne).
    model = ml_settlements(result.holdout, result.data.pairs)[::3]
    rows = compare(model, agents, start_ms=start, end_ms=end)
    names = {r.agent for r in rows}
    assert {"trend", "risk", "regime", "historical", "baseline_50", "baseline_freq"} <= names
    assert AGENT_NAME not in names
    by_key = {(s.forecast.key.asset, s.forecast.key.as_of_ms) for s in model}
    for r in rows:
        theirs = {
            (s.forecast.key.asset, s.forecast.key.as_of_ms)
            for s in agents
            if s.forecast.key.agent == r.agent and start <= s.forecast.key.as_of_ms < end
        }
        assert r.n == len(theirs & by_key) > 0
        assert len(theirs) > r.n  # agent ma też dni spoza modelu
        assert r.agent_metrics.n == r.model_metrics.n == r.n
    risk = next(r for r in rows if r.agent == "risk")
    assert risk.agent_metrics.brier is None  # agent Ryzyko ma tylko kwantyle
    assert risk.agent_metrics.pinball is not None
    b50 = next(r for r in rows if r.agent == "baseline_50")
    assert b50.agent_metrics.brier == 0.25  # stałe 0,5
    text = render(rows, data_hash=result.data.candles_hash, window="test")
    assert text.startswith(SECTION)
    for r in rows:
        assert f"`{r.agent}`" in text


def test_compare_window_excludes_days_outside(
    result: TrainResult, agents: list[Settlement]
) -> None:
    model = ml_settlements(result.holdout, result.data.pairs)
    start = result.plan.holdout_start_ms
    days = sorted({s.forecast.key.as_of_ms for s in model})
    half = days[len(days) // 2]
    full = {r.agent: r.n for r in compare(model, agents, start_ms=start, end_ms=until(DAYS))}
    part = {r.agent: r.n for r in compare(model, agents, start_ms=half, end_ms=until(DAYS))}
    assert all(part[a] < full[a] for a in part)


def test_no_advantage_reported(result: TrainResult, agents: list[Settlement]) -> None:
    # Model z odwróconymi prognozami jest gorszy od stałej 0,5: wniosek „brak przewagi”.
    h = result.holdout
    flipped = replace(h, p_up=1.0 - h.p_up)
    rows = compare(
        ml_settlements(flipped, result.data.pairs),
        agents,
        start_ms=result.plan.holdout_start_ms,
        end_ms=until(DAYS),
    )
    text = render(rows, data_hash="x", window="test")
    line = next(ln for ln in text.splitlines() if ln.startswith("- `baseline_50`"))
    assert "**brak przewagi modelu**" in line


def test_contract_quantiles_in_ledger_order(result: TrainResult) -> None:
    s = ml_settlements(result.holdout, result.data.pairs)[0]
    assert s.forecast.quantiles is not None
    assert list(s.forecast.quantiles) == sorted(s.forecast.quantiles)
    assert len(s.forecast.quantiles) == len(CONTRACT_LEVELS)
    assert np.isfinite(s.forecast.quantiles).all()


def test_cli_train_with_e7_comparison(tmp_path: Path) -> None:
    src = synthetic_source(days=DAYS, beta=0.4, seed=11)
    path = tmp_path / "candles.parquet"
    path.write_bytes(write_parquet(candles_frame(src, until(DAYS))))
    out = tmp_path / "wynik"
    code = main([
        "train", "--candles", str(path), "--until", "auto", "--out", str(out),
        "--holdout-days", "60", "--min-train-days", "120", "--val-days", "60",
        "--grid", "1", "--rounds", "40", "--threads", "2", "--compare-e7",
    ])  # fmt: skip
    assert code == 0
    report = (out / "raport.md").read_text("utf-8")
    assert SECTION in report
    assert report.index(SECTION) < report.index("## 4. Kalibracja")
    assert "`trend`" in report


def test_compare_advantage_requires_margin(result: TrainResult, agents: list[Settlement]) -> None:
    # Audyt E8, D4: „model lepszy o 0,0002” to nie przewaga (próg 0,001, bez testu istotności).
    rows = compare(
        ml_settlements(result.holdout, result.data.pairs),
        agents,
        start_ms=result.plan.holdout_start_ms,
        end_ms=until(DAYS),
    )
    row = next(r for r in rows if r.agent == "baseline_50")
    a = row.agent_metrics.brier
    assert a is not None
    tiny = replace(row, model_metrics=replace(row.model_metrics, brier=a - 2e-4))
    line = next(
        ln
        for ln in render([tiny], data_hash="x", window="t").splitlines()
        if ln.startswith("- `baseline_50`")
    )
    assert "**brak przewagi modelu**" in line
    assert "poniżej progu" in line
    clear = replace(row, model_metrics=replace(row.model_metrics, brier=a - 0.002))
    text = render([clear], data_hash="x", window="t")
    assert "- `baseline_50`: model lepszy o 0,0020" in text
