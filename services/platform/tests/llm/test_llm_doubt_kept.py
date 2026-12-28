"""Szkic z wątpliwością po nieudanej drugiej próbie (#295 N12): wynik zostaje (wątpliwość
nigdy nie kończy się komunikatem), ale telemetria i raport ewaluacji widzą powód drugiej
próby (`Outcome.kept_after`, `BacktestDraft.kept_after`, wynik `llm_doubt_kept_<powód>`).
"""

from __future__ import annotations

import json
import logging
from typing import Any

import pytest
import test_llm_generator_v4 as v4
from test_llm_generator_v4 import draft, run

from goatcash.llm.api import (
    Gateway,
    Generator,
    MemoryGuard,
    ProviderError,
    QueueProvider,
    load_config,
    text_completion,
)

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


# --- recenzja N12: brak `kept_after` bez wątpliwości, dobra druga próba, budżet i wyłącznik,
# licznik `guard.count`, raport ewaluacji

GOOD = draft("assessment_threshold", asset="ETH", asset_text="ETH", enter_above_pct=60.0)


class Guard(MemoryGuard):
    """Atrapa: `refuse` = co ma się nie udać przy drugim żądaniu („budget” albo „breaker”)."""

    def __init__(self, refuse: str = "") -> None:
        super().__init__()
        self.refuse = refuse
        self.calls = 0
        self.reserved: set[str] = set()  # grupy budżetu z rezerwacją pierwszego żądania

    def reserve(self, group: str, day: str, micro_usd: int, limit_micro_usd: int) -> bool:
        if self.refuse == "budget" and group in self.reserved:
            return False
        self.reserved.add(group)
        return super().reserve(group, day, micro_usd, limit_micro_usd)

    def allow(self, provider: str = "") -> bool:
        self.calls += 1
        if self.refuse == "breaker" and self.calls > 1:
            return False
        return super().allow(provider)


def run_with(guard: MemoryGuard, replies: list[Any]) -> Any:
    script = [
        r if isinstance(r, ProviderError) else text_completion(json.dumps(r)) for r in replies
    ]
    gateway = Gateway(QueueProvider(script), load_config(), guard)
    return Generator(gateway, v4.MATCHER, v4.NAMES).draft(SENTENCE, v4.ASSET_IDS, v4.END)


def counted(guard: MemoryGuard) -> set[str]:
    return {outcome for (_, _, outcome) in guard.stats}


@pytest.mark.parametrize(
    ("replies", "status", "outcome"),
    [
        ([ProviderError("timeout", "atrapa")], "unavailable", "fallback_timeout"),
        ([BAD, ProviderError("timeout", "atrapa")], "unavailable", "fallback_timeout"),
        ([DOUBT, GOOD], "ready", "llm"),  # wątpliwość, potem dobra odpowiedź
    ],
)
def test_no_kept_reason_without_a_kept_doubt(replies: list[Any], status: str, outcome: str) -> None:
    guard = Guard()
    result = run_with(guard, replies)
    assert (result.status, result.kept_after) == (status, None)
    assert counted(guard) == {outcome}


@pytest.mark.parametrize(("refuse", "reason"), [("budget", "budget"), ("breaker", "breaker")])
def test_budget_or_breaker_in_second_attempt_is_recorded(refuse: str, reason: str) -> None:
    """Druga próba nie wychodzi do dostawcy (budżet, wyłącznik): szkic z wątpliwością zostaje,
    licznik ma `llm_doubt_kept_<powód>`."""
    guard = Guard(refuse)
    result = run_with(guard, [DOUBT, GOOD])
    assert (result.status, result.kept_after) == ("ready", reason)
    assert result.attempts == 1  # druga próba nie wyszła do dostawcy
    assert counted(guard) == {f"llm_doubt_kept_{reason}"}


def test_kept_doubt_counter_matches_log() -> None:
    guard = Guard()
    result = run_with(guard, [DOUBT, ProviderError("timeout", "atrapa")])
    assert result.kept_after == "timeout"
    assert counted(guard) == {"llm_doubt_kept_timeout"}


def test_eval_report_shows_failed_second_attempt() -> None:
    """Raport `llm-eval` generatora ma osobną pozycję dla nieudanej drugiej próby."""
    import real_eval  # noqa: PLC0415
    from llm_generator_data import GenCase  # noqa: PLC0415

    script = [text_completion(json.dumps(DOUBT)), ProviderError("timeout", "atrapa")]
    gateway = real_eval.Gateway(
        QueueProvider(script), real_eval.eval_config(1.0), real_eval.MemoryGuard()
    )
    stats = real_eval.grade_generator(gateway, [GenCase(SENTENCE, "ready")], "zdanie")
    assert stats.reasons["druga próba nieudana (timeout), szkic z wątpliwością"] == 1
