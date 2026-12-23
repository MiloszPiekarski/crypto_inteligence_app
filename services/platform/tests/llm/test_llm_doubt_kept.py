"""Szkic z wątpliwością po nieudanej drugiej próbie (#295 N12): wynik zostaje (wątpliwość
nigdy nie kończy się komunikatem), ale telemetria i raport ewaluacji widzą powód drugiej
próby (`Outcome.kept_after`, `BacktestDraft.kept_after`, wynik `llm_doubt_kept_<powód>`).
"""

from __future__ import annotations

import json
import logging

import pytest
from test_llm_generator_v4 import draft, run

from goatcash.llm.api import ProviderError

SENTENCE = "Threshold on ETH: enter at 60% and above 45% exit"  # wątpliwość kierunku progów
DOUBT = draft(
    "assessment_threshold", asset="ETH", asset_text="ETH", enter_above_pct=60.0,
    exit_below_pct=45.0,
)  # fmt: skip
BAD = draft("assessment_threshold", asset="ETH", asset_text="ETH", enter_above_pct=70.0)


def outcomes(caplog: pytest.LogCaptureFixture) -> list[dict[str, object]]:
    return [
        json.loads(r.getMessage().removeprefix("llm "))
        for r in caplog.records
        if r.getMessage().startswith("llm {")
    ]


@pytest.mark.parametrize(
    ("second", "kept"),
    [
        (ProviderError("timeout", "atrapa"), "timeout"),
        (ProviderError("rejected", "atrapa"), "rejected"),
        (BAD, "invalid"),  # druga odpowiedź z naruszeniem
        (DOUBT, None),  # druga też tylko z wątpliwością: zwykły wynik
    ],
)
def test_kept_doubt_records_why(
    second: object, kept: str | None, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="goatcash.llm"):
        result, provider = run(SENTENCE, [DOUBT, second])
    assert len(provider.requests) == 2
    assert result.status == "ready"  # wątpliwość nie kończy się komunikatem
    assert result.kept_after == kept
    (log,) = outcomes(caplog)
    assert log["kept_after"] == kept
    assert log["outcome"] == ("llm" if kept is None else f"llm_doubt_kept_{kept}")


def test_first_answer_without_doubt_has_no_kept_reason(caplog: pytest.LogCaptureFixture) -> None:
    sentence = "Threshold on ETH: enter above 60%, exit below 45%"
    with caplog.at_level(logging.INFO, logger="goatcash.llm"):
        result, _ = run(sentence, [DOUBT])
    assert (result.status, result.kept_after) == ("ready", None)
    assert outcomes(caplog)[0]["outcome"] == "llm"
