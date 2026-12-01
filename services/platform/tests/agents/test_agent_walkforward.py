"""Kalibracja walk-forward i raport Brier/ECE (bramka G7p; roadmapa E7, zakres 4 i 6).

Na prawdziwej cenie referencyjnej z kaset E4 (5 par × 2000 h; w CI nie ma historii od 2023,
pełny przebieg na danych staging w PR 2, `agents-report.yml`):

- raport kompletny: wszyscy agenci, Brier, log-loss, ECE, pinball, pokrycie, porównanie
  z `baseline_50` i `baseline_freq`, per reżim; 100% dowodów zwalidowanych schematem v1;
- odtwarzalność: dwa przebiegi dają ten sam raport (skrót) i te same parametry;
- brak zaglądania w przyszłość w kalibracji: parametry foldu = parametry dopasowane na danych
  obciętych do początku foldu (mutacja „dopasowanie na całej historii” wykryta);
- oznaczenie eksperymentalny: ECE > 0,05 z raportu.
"""

from __future__ import annotations

import json
from dataclasses import replace
from functools import cache

import pytest
from ag_helpers import BTC, ETH, SOL, H, real_series_source, source, spec, validate_contract

from goatcash.agents._impl import walkforward as wf
from goatcash.agents.api import (
    DAY_MS,
    AgentParams,
    Panel,
    WalkForwardConfig,
    WalkForwardResult,
    data_hash,
    fit_regime,
    fit_trend,
    load_registry,
    report,
    run_walk_forward,
)
from goatcash.features.api import MarketView, Pair, RefBar

PAIRS = (BTC, ETH, SOL, Pair("DOGE", "USDT"), Pair("APT", "USDT"))
CONFIG = WalkForwardConfig(warmup_days=45, refit_days=14, hmm_seeds=(0,), hmm_max_iter=100)


@cache
def _bars() -> dict[Pair, list[RefBar]]:
    src = real_series_source()
    return {p: list(src.ref_bars(p, close_until_ms=2**62, known_at_ms=None)) for p in PAIRS}


def _until() -> int:
    last = max(b.ts_ms for bars in _bars().values() for b in bars) + H
    return last - last % DAY_MS


@cache
def _run() -> WalkForwardResult:
    return run_walk_forward(
        source(_bars()),
        PAIRS,
        until_ms=_until(),
        specs=load_registry(),
        code_version="test",
        config=CONFIG,
        validate=validate_contract,
    )


def test_report_complete_and_all_evidence_validated() -> None:
    result = _run()
    md, doc = report(result)
    names = {row["agent"] for row in doc["agents"]}
    assert names == {"trend", "risk", "regime", "historical", "baseline_50", "baseline_freq"}
    assert doc["evidence"] > 0
    assert doc["validated"] == doc["evidence"]  # 100% dowodów zgodnych z Evidence v1
    assert doc["fit_failures"] == []
    for row in doc["agents"]:
        m = row["metrics"]
        assert m["n"] > 0
        if row["agent"] == "risk":
            assert m["brier"] is None
            assert m["pinball"] is not None
            assert 0 <= m["coverage_90"] <= 1
            assert 0 <= m["coverage_50"] <= 1
        else:
            assert m["brier"] is not None
            assert m["ece"] is not None
            assert row["brier_baseline_50"] == pytest.approx(0.25, abs=1e-12)
            assert row["brier_baseline_freq"] is not None
            assert row["experimental"] == (m["ece"] > 0.05)
    assert {r["regime"] for r in doc["by_regime"]} - {
        "trend_up",
        "trend_down",
        "range",
        "high_volatility",
        "crisis",
        "unknown",
    } == set()
    assert "| trend |" in md
    assert "Brier baseline_50" in md
    assert all(d % DAY_MS == 0 for d in result.days)  # chwile oceny o 00:00 UTC
    settled = result.settlements()
    assert all(s.forecast.recorded_at_ms < s.forecast.due_ms for s in settled)
    assert all(s.forecast.key.as_of_ms % DAY_MS == 0 for s in settled)


def test_experimental_flags_follow_report_ece() -> None:
    result = _run()
    _, doc = report(result)
    flags = {
        row["agent"]: row["experimental"]
        for row in doc["agents"]
        if row["experimental"] is not None
    }
    assert result.params.experimental == flags


def test_walk_forward_reproducible() -> None:
    first = _run()
    second = run_walk_forward(
        source(_bars()),
        PAIRS,
        until_ms=_until(),
        specs=load_registry(),
        code_version="test",
        config=CONFIG,
    )
    assert report(first)[1]["report_hash"] != ""
    a, b = report(first)[1], report(second)[1]
    for doc in (a, b):
        del doc["validated"], doc["report_hash"]  # walidacja tylko w pierwszym przebiegu
    assert a == b
    assert first.params.dumps() == second.params.dumps()


def test_params_roundtrip_and_model_version() -> None:
    params = _run().params
    again = AgentParams.loads(params.dumps())
    assert again.dumps() == params.dumps()
    assert params.trend is not None
    assert params.regime is not None
    assert params.risk is not None
    version = params.section_version("trend")
    assert version is not None
    assert version.startswith("p-")
    assert params.data_hash[:12] in version
    assert json.loads(params.dumps())["cutoff"].endswith("T00:00:00Z")


def test_data_hash_detects_changed_bar() -> None:
    until = _until()
    bars = _bars()
    changed = dict(bars)
    changed[ETH] = [
        replace(b, close=b.close * 1.000001) if i == 100 else b for i, b in enumerate(bars[ETH])
    ]
    a = data_hash(MarketView(source(bars), until), PAIRS)
    b = data_hash(MarketView(source(changed), until), PAIRS)
    assert a != b


def _truncated_fit(t: int) -> tuple[str, str]:
    trunc = source({p: [b for b in bs if b.ts_ms + H <= t] for p, bs in _bars().items()})
    panel = Panel.from_view(MarketView(trunc, t), PAIRS)
    trend = fit_trend(panel, spec("trend"))
    regime = fit_regime(panel, spec("regime"), seeds=CONFIG.hmm_seeds, max_iter=CONFIG.hmm_max_iter)
    p = AgentParams(data_hash="x", cutoff="x", code_version="x", trend=trend, regime=regime)
    return json.dumps(p.section_json("trend")), json.dumps(p.section_json("regime"))


def test_fold_parameters_use_only_data_known_at_fold_start() -> None:
    result = _run()
    assert len(result.folds) >= 2
    for fold in result.folds[:2]:
        expected = _truncated_fit(fold.start_ms)
        got = (
            json.dumps(fold.params.section_json("trend")),
            json.dumps(fold.params.section_json("regime")),
        )
        assert got == expected


def test_mutation_fit_on_full_history_detected(monkeypatch: pytest.MonkeyPatch) -> None:
    # Mutacja: kalibrator dopasowuje Trend na całej historii zamiast na danych do początku foldu.
    original = wf._Calibrator.fit  # pyright: ignore[reportPrivateUsage]

    def leaky(
        self: wf._Calibrator,  # pyright: ignore[reportPrivateUsage]
        t_ms: int,
        *,
        data_hash_value: str,
        code_version: str,
    ) -> AgentParams:
        params = original(self, t_ms, data_hash_value=data_hash_value, code_version=code_version)
        return replace(params, trend=fit_trend(self.panel, spec("trend")))

    monkeypatch.setattr(wf._Calibrator, "fit", leaky)  # pyright: ignore[reportPrivateUsage]
    result = run_walk_forward(
        source(_bars()),
        PAIRS,
        until_ms=_until(),
        specs=load_registry(),
        code_version="test",
        config=CONFIG,
    )
    fold = result.folds[0]
    assert json.dumps(fold.params.section_json("trend")) != _truncated_fit(fold.start_ms)[0]


def test_committed_calibration_is_consistent() -> None:
    """Parametry i raport z kalibracji na staging (`agents/config/params.json`
    i `walkforward.json`, przebieg `agents-report.yml`) pochodzą z jednego przebiegu: ten sam
    skrót danych i granica danych, skrót parametrów w raporcie = skrót parametrów z pliku,
    skrót raportu = przeliczony z treści, flagi eksperymentalne = ECE > 0,05 z raportu,
    każdy dowód zwalidowany, komplet agentów, bez nieudanych dopasowań."""
    import hashlib  # noqa: PLC0415
    import json  # noqa: PLC0415

    from goatcash.agents.api import load_params, load_walkforward_report  # noqa: PLC0415

    params = load_params()
    doc = load_walkforward_report()
    assert params is not None
    assert doc is not None
    assert params.data_hash == doc["data_hash"]
    assert params.cutoff == doc["until"]
    assert hashlib.sha256(params.dumps().encode()).hexdigest() == doc["params_hash"]
    body = {k: v for k, v in doc.items() if k != "report_hash"}
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(raw).hexdigest() == doc["report_hash"]
    rows = {r["agent"]: r for r in doc["agents"]}
    assert set(rows) == {"trend", "risk", "regime", "historical", "baseline_50", "baseline_freq"}
    assert doc["validated"] == doc["evidence"] > 0
    assert doc["fit_failures"] == []
    for name, flag in params.experimental.items():
        ece = rows[name]["metrics"]["ece"]
        assert flag == (ece is not None and ece > 0.05), name
    for name in ("trend", "risk", "regime"):
        assert params.section_json(name) is not None, name
