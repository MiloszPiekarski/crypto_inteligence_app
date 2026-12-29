"""Łączny budżet miesięczny LLM (W3, decyzja właściciela 29.12.2026: „Budżet 5 USD tak”):
3,5 USD na staging i produkcję, wspólny licznik w Valkey dla wszystkich ról i konfiguracji
(także analityka newsów Mózgu AI), 1,5 USD na płatne ewaluacje (`real_eval.py --cap-usd`)."""

from __future__ import annotations

import copy
from dataclasses import replace
from datetime import UTC, datetime
from importlib.resources import files
from typing import Any

import pytest
import real_eval
import yaml
from llm_chat_data import AGENTS, SYMBOLS, chat_cases, world
from llm_chat_fake import responder as chat_responder
from llm_data import cases
from llm_fake import responder

from goatcash.llm.api import (
    MICRO,
    MONTH_GROUP,
    MONTH_TTL_S,
    MONTH_USD_DEFAULT,
    Chat,
    Completion,
    Gateway,
    MemoryGuard,
    Narrator,
    QueueProvider,
    Request,
    budget_ttl,
    load_config,
    parse_config,
    universe_validator,
)

CASE = cases(3)[1]
VALIDATOR = universe_validator()
DAY = datetime(2026, 12, 20, 12, tzinfo=UTC)
MONTH = "202612"


def base_doc() -> dict[str, Any]:
    text = files("goatcash.llm").joinpath("config/models.yaml").read_text("utf-8")
    return yaml.safe_load(text)


def narrate(guard: MemoryGuard, *, clock: datetime = DAY, doc: dict[str, Any] | None = None):
    provider = QueueProvider(responder(0))
    gw = Gateway(provider, parse_config(doc or base_doc()), guard, clock=lambda: clock)
    n, _ = Narrator(gw, VALIDATOR).narrate(CASE.input())
    return n, provider


# --- konfiguracja


def test_models_yaml_sets_month_budget_of_w3() -> None:
    assert base_doc()["budget_usd_per_month"] == 3.5
    assert MONTH_USD_DEFAULT == 3.5
    for role in load_config().roles.values():
        assert role.month_micro_usd == round(3.5 * MICRO)


def test_missing_month_budget_gets_w3_default() -> None:
    """Konfiguracja bez klucza (np. analityk newsów Mózgu AI) nie omija limitu W3."""
    doc = copy.deepcopy(base_doc())
    del doc["budget_usd_per_month"]
    for role in parse_config(doc).roles.values():
        assert role.month_micro_usd == round(MONTH_USD_DEFAULT * MICRO)


def test_news_analyst_config_is_capped_too() -> None:
    """Analityk newsów Mózgu AI (`brain/config/news.yaml`) ma ten sam limit miesięczny."""
    text = files("goatcash.brain").joinpath("config/news.yaml").read_text("utf-8")
    role = parse_config(yaml.safe_load(text)).role("news")
    assert role.month_micro_usd <= round(MONTH_USD_DEFAULT * MICRO)


@pytest.mark.parametrize("value", [3.51, 5, 100, -0.01])
def test_month_budget_above_w3_or_negative_is_rejected(value: float) -> None:
    doc = copy.deepcopy(base_doc())
    doc["budget_usd_per_month"] = value
    with pytest.raises(ValueError, match="W3"):
        parse_config(doc)


def test_lower_month_budget_is_allowed() -> None:
    doc = copy.deepcopy(base_doc())
    doc["budget_usd_per_month"] = 0
    assert all(r.month_micro_usd == 0 for r in parse_config(doc).roles.values())


def test_month_key_lives_longer_than_a_month() -> None:
    assert budget_ttl(MONTH_GROUP) == MONTH_TTL_S
    assert MONTH_TTL_S >= 31 * 24 * 3600


# --- bramka


def test_call_reserves_and_settles_month_counter() -> None:
    guard = MemoryGuard()
    n, provider = narrate(guard)
    assert n is not None
    assert n.source == "llm"
    assert provider.requests
    day = DAY.strftime("%Y%m%d")
    role_spent = guard.spent("narrator", day)
    assert role_spent > 0
    # miesiąc liczy to samo co role (narrator i adwokat dzielą budżet „narrator”)
    assert guard.spent(MONTH_GROUP, MONTH) == role_spent


def test_month_exhausted_gives_template_without_call_and_refunds_role() -> None:
    guard = MemoryGuard()
    guard.budgets[(MONTH_GROUP, MONTH)] = round(MONTH_USD_DEFAULT * MICRO)  # miesiąc wyczerpany
    n, provider = narrate(guard)
    assert n is not None
    assert (n.source, n.reason) == ("template", "budget")
    assert provider.requests == []
    assert guard.spent("narrator", DAY.strftime("%Y%m%d")) == 0  # rezerwacja roli zwrócona
    assert guard.spent(MONTH_GROUP, MONTH) == round(MONTH_USD_DEFAULT * MICRO)


def test_owner_reservation_is_refunded_when_month_refuses() -> None:
    """Czat z kontem: odmowa miesiąca zwraca rezerwacje roli i konta."""
    from goatcash.llm.api import owner_budget  # noqa: PLC0415

    guard = MemoryGuard()
    guard.budgets[(MONTH_GROUP, MONTH)] = round(MONTH_USD_DEFAULT * MICRO)
    case = chat_cases()[0]
    provider = QueueProvider(chat_responder(case, 0))
    gw = Gateway(provider, load_config(), guard, clock=lambda: DAY)
    answer = Chat(gw, VALIDATOR, SYMBOLS, AGENTS).ask(case.question, world(case), owner="k1")
    assert answer.status != "answered"
    assert provider.requests == []
    day = DAY.strftime("%Y%m%d")
    assert guard.spent("chat", day) == 0
    assert guard.spent(owner_budget("chat", "k1"), day) == 0


def test_month_budget_is_shared_across_roles_and_configs() -> None:
    """Jeden licznik miesiąca dla wszystkich konfiguracji: wydatek jednej blokuje drugą."""
    guard = MemoryGuard()
    narrate(guard)
    spent = guard.spent(MONTH_GROUP, MONTH)
    assert spent > 0
    doc = copy.deepcopy(base_doc())
    doc["budget_usd_per_month"] = spent / MICRO  # druga konfiguracja z limitem = już wydane
    n, provider = narrate(guard, doc=doc)
    assert n is not None
    assert (n.source, n.reason) == ("template", "budget")
    assert provider.requests == []


def test_new_month_starts_from_zero() -> None:
    guard = MemoryGuard()
    guard.budgets[(MONTH_GROUP, MONTH)] = round(MONTH_USD_DEFAULT * MICRO)
    n, _ = narrate(guard, clock=datetime(2027, 1, 1, 0, 5, tzinfo=UTC))
    assert n is not None
    assert n.source == "llm"
    assert guard.spent(MONTH_GROUP, "202701") > 0


def test_month_counter_never_exceeds_limit_over_many_calls() -> None:
    """Wiele wywołań przy małym limicie: licznik miesiąca nigdy ponad limit."""
    doc = copy.deepcopy(base_doc())
    doc["budget_usd_per_month"] = 0.01
    doc["budgets_usd_per_day"] = dict.fromkeys(doc["budgets_usd_per_day"], 1.0)
    guard = MemoryGuard()
    for _ in range(20):
        narrate(guard, doc=doc)
        assert guard.spent(MONTH_GROUP, MONTH) <= round(0.01 * MICRO)


# --- ewaluacje


@pytest.mark.parametrize("cap", ["1.51", "5", "0", "-1"])
def test_eval_cap_outside_w3_share_is_rejected(
    cap: str, capsys: pytest.CaptureFixture[str]
) -> None:
    class Forbidden(QueueProvider):
        def complete(self, request: Request) -> Completion:
            raise AssertionError("ewaluacja nie może ruszyć z limitem poza W3")

    provider = Forbidden([])
    assert real_eval.main(["--cap-usd", cap], provider=provider) == 2
    assert "W3" in capsys.readouterr().out


def test_eval_config_caps_day_and_month_at_run_limit() -> None:
    """Przebieg przez północ UTC nie dostaje drugiego limitu (recenzja W3, ustalenie 1)."""
    config = real_eval.eval_config(1.5)
    for role in config.roles.values():
        assert role.budget == "eval"
        assert role.budget_micro_usd == role.month_micro_usd == round(1.5 * MICRO)


def test_eval_across_midnight_and_month_never_exceeds_run_limit() -> None:
    """Ta sama konfiguracja ewaluacji, zegar przechodzi przez północ i koniec miesiąca, ale
    bramka ma stały zegar z chwili startu: wszystkie rezerwacje pod jednym kluczem."""
    guard = MemoryGuard()
    start = datetime(2026, 12, 31, 23, 50, tzinfo=UTC)
    gw = Gateway(
        QueueProvider(responder(0)), real_eval.eval_config(0.01), guard, clock=lambda: start
    )
    for _ in range(10):
        Narrator(gw, VALIDATOR).narrate(CASE.input())
    assert guard.spent("eval", "20261231") <= round(0.01 * MICRO)
    assert guard.spent(MONTH_GROUP, "202612") <= round(0.01 * MICRO)
    assert guard.spent("eval", "20270101") == guard.spent(MONTH_GROUP, "202701") == 0


def test_role_config_rejects_month_above_w3_outside_parse_config() -> None:
    role = load_config().role("narrator")
    with pytest.raises(ValueError, match="W3"):
        replace(role, month_micro_usd=round(10 * MICRO))
    with pytest.raises(ValueError, match="W3"):
        replace(role, month_micro_usd=-1)


def test_eval_cap_max_matches_w3_share() -> None:
    assert real_eval.EVAL_CAP_MAX_USD == 1.5
    assert MONTH_USD_DEFAULT + real_eval.EVAL_CAP_MAX_USD == 5.0
