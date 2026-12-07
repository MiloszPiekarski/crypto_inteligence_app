"""Skrypt ewaluacji na prawdziwym modelu (`real_eval.py`, workflow `llm-eval.yml`) z atrapą
dostawcy: w CI nie ma klucza ani prawdziwego API (ADR-0009 pkt 14), więc sprawdzamy sam
skrypt: raport, liczenie kosztu, kody wyjścia."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import real_eval
from llm_fake import good_counterpoint, good_narrative, request_data

from goatcash.llm.api import Completion, QueueProvider, Request, text_completion


def _good(request: Request) -> Completion:
    data = request_data(request)
    body = good_narrative(data) if request.role == "narrator" else good_counterpoint(data)
    return text_completion(json.dumps(body, ensure_ascii=False), input_tokens=2400)


def _wrong(request: Request) -> Completion:
    body = good_narrative(request_data(request)) if request.role == "narrator" else {}
    return text_completion(json.dumps(body, ensure_ascii=False) + " 87,3%")


def test_good_model_has_no_violations_but_missing_parts_fail(tmp_path: Path) -> None:
    out, summary = tmp_path / "r.json", tmp_path / "summary.md"
    code = real_eval.main(
        ["--n", "20", "--out", str(out), "--summary", str(summary)], QueueProvider(_good)
    )
    data = json.loads(out.read_text("utf-8"))
    assert code == 1  # czat i generator: NIE ZROBIONE (PR D i E)
    assert data["missing"] == ["chat", "generator"]
    for role in ("narrator", "advocate"):
        r = data["roles"][role]
        assert r["cases"] == 20
        assert r["sources"] == {"llm": 20}
        assert r["violations"] == []
    assert 0 < data["cost_usd"] < 0.05
    assert "NIE ZROBIONE" in summary.read_text("utf-8")


def test_model_rejected_by_validator_is_reported() -> None:
    """Model, którego teksty walidator odrzuca: szablony (0 naruszeń w opublikowanych), ale
    udział modelu < 50%, więc ewaluacja nie przechodzi."""
    _, data, failures = real_eval.report(
        real_eval.run_narrator(
            real_eval.Gateway(
                QueueProvider(_wrong), real_eval.eval_config(1.0), real_eval.MemoryGuard()
            ),
            10,
        ),
        [],
        1.0,
        1.0,
    )
    assert all(r["violations"] == [] for r in data["roles"].values())
    assert any("< 50%" in f for f in failures)


def test_cost_cap_stops_calls() -> None:
    """Limit kosztu ewaluacji: po wyczerpaniu budżetu szablony, koszt ≤ limit."""
    stats = real_eval.run_narrator(
        real_eval.Gateway(
            QueueProvider(_good), real_eval.eval_config(0.002), real_eval.MemoryGuard()
        ),
        20,
    )
    cost = sum(s.cost_micro_usd for s in stats.values())
    assert cost <= 2000
    assert any(r == "budget" for s in stats.values() for r in s.reasons)


def test_no_key_exits_2(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert real_eval.main(["--n", "1"]) == 2
