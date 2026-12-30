"""Odporność warstwy LLM (G10p `llm-resilience`, F-20, ADR-0009 pkt 11–13).

Awaria dostawcy (500, timeout, 429, połączenie, odmowa, ucięta odpowiedź, nieznany wyjątek),
przekroczenie budżetu, otwarty wyłącznik i brak klucza → szablon, nigdy wyjątek (u
użytkownika 0 błędów 500)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import pytest
from llm_data import cases
from llm_fake import responder

from goatcash.llm.api import (
    FAILURES_TO_OPEN,
    MONTH_GROUP,
    SDK_RETRIES,
    Completion,
    Config,
    Gateway,
    MemoryGuard,
    Narrator,
    ProviderError,
    QueueProvider,
    Request,
    load_config,
    parse_config,
    provider_from_env,
    text_completion,
    universe_validator,
)

CASE = cases(3)[1]
VALIDATOR = universe_validator()
DAY = datetime(2026, 12, 7, 12, tzinfo=UTC)


def narrate(provider: Any, guard: MemoryGuard | None = None, config: Config | None = None):
    gateway = Gateway(provider, config or load_config(), guard or MemoryGuard(), clock=lambda: DAY)
    return Narrator(gateway, VALIDATOR).narrate(CASE.input())


@pytest.mark.parametrize(
    "error",
    ["timeout", "rate_limit", "server", "connection", "refusal", "truncated", "rejected"],
)
def test_provider_error_gives_template(error: str) -> None:
    provider = QueueProvider(lambda r: ProviderError(error))  # type: ignore[arg-type]
    n, c = narrate(provider)
    assert n is not None
    assert c is not None
    assert (n.source, n.reason) == ("template", error)
    assert (c.source, c.reason) == ("template", error)


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_stop_reason_is_an_error(stop: str) -> None:
    provider = QueueProvider(lambda r: text_completion("{}", stop_reason=stop))
    n, _ = narrate(provider)
    assert n is not None
    assert n.source == "template"
    assert n.reason == ("refusal" if stop == "refusal" else "truncated")


def test_unexpected_exception_gives_template() -> None:
    def boom(request: Request) -> Completion:
        raise RuntimeError("nieznany błąd SDK")

    class Raising(QueueProvider):
        def complete(self, request: Request) -> Completion:
            return boom(request)

    n, c = narrate(Raising([]))
    assert n is not None
    assert n.reason == "server"
    assert c is not None
    assert c.reason == "server"


def test_no_key_disables_layer() -> None:
    assert provider_from_env({}) is None
    assert provider_from_env({"ANTHROPIC_API_KEY": "  "}) is None
    n, c = narrate(None)
    assert n is not None
    assert n.reason == "disabled"
    assert c is not None
    assert c.reason == "disabled"


def test_breaker_opens_after_failures_and_skips_provider() -> None:
    guard = MemoryGuard()
    provider = QueueProvider(lambda r: ProviderError("server"))  # type: ignore[arg-type]
    narrate(provider, guard)  # 2 błędy (narrator, adwokat)
    narrate(provider, guard)  # 3. błąd otwiera wyłącznik, 4. wywołanie już go nie robi
    assert len(provider.requests) == FAILURES_TO_OPEN
    calls = len(provider.requests)
    n, c = narrate(provider, guard)
    assert n is not None
    assert n.reason == "breaker"
    assert c is not None
    assert c.reason == "breaker"
    assert len(provider.requests) == calls
    guard.now += 301  # po OPEN_S wyłącznik przepuszcza
    narrate(QueueProvider(responder(0)), guard)


def test_budget_exceeded_gives_template_without_call() -> None:
    doc: dict[str, Any] = {
        "models": {
            "claude-haiku-5-5": {
                "provider": "anthropic",
                "input_usd_per_mtok": 0.1,
                "output_usd_per_mtok": 0.5,
                "max_prompt_tokens": 1000,
            }
        },
        "budgets_usd_per_day": {"narrator": 0.0001},
        "roles": {
            r: {
                "model": "claude-haiku-5-5",
                "prompt": 1,
                "budget": "narrator",
                "max_tokens": 1200,
                "timeout_s": 30,
                "effort": "low",
            }
            for r in ("narrator", "advocate")
        },
    }
    provider = QueueProvider(responder(0))
    n, c = narrate(provider, config=parse_config(doc))
    assert n is not None
    assert n.reason == "budget"
    assert c is not None
    assert c.reason == "budget"
    assert provider.requests == []


def test_budget_is_settled_to_actual_cost() -> None:
    guard = MemoryGuard()
    narrate(QueueProvider(responder(0)), guard)
    spent = guard.spent("narrator", DAY.strftime("%Y%m%d"))
    price = load_config().role("narrator").model
    assert spent == 2 * price.micro_usd(2400, 420)  # nie rezerwacja najgorszego przypadku


class SpyGuard(MemoryGuard):
    def __init__(self) -> None:
        super().__init__()
        self.reserved: list[int] = []

    def reserve(self, group: str, day: str, micro_usd: int, limit_micro_usd: int) -> bool:
        if group != MONTH_GROUP:  # rezerwacje ról; miesięczna (W3) ma osobne testy
            self.reserved.append(micro_usd)
        return super().reserve(group, day, micro_usd, limit_micro_usd)


def test_reservation_covers_sdk_retries_and_schema() -> None:
    """Rezerwacja = (ponowienia SDK + 1) × najgorszy przypadek wywołania, z długością schematu
    wyjścia (recenzja C, C9); błąd dostawcy zostawia całą rezerwację jako koszt."""
    guard = SpyGuard()
    provider = QueueProvider([ProviderError("timeout"), ProviderError("timeout")])
    n, _ = narrate(provider, guard)
    cfg = load_config().role("narrator")
    req = provider.requests[0]
    schema = json.dumps(req.schema, ensure_ascii=False)
    chars = len(req.system) + len(schema) + sum(len(str(m["content"])) for m in req.messages)
    assert guard.reserved[0] == (SDK_RETRIES + 1) * cfg.worst_case_micro_usd(chars)
    assert n is not None
    assert n.cost_micro_usd == guard.reserved[0]
    assert guard.spent("narrator", DAY.strftime("%Y%m%d")) == sum(guard.reserved)


def test_daily_budgets_fit_owner_limit() -> None:
    """Budżety dzienne razem ≤ 0,15 USD, narrator między 0,02 a 0,05 USD: limit 10 USD
    rozszerzenia jest prawie wyczerpany, a narrator na stagingu wyczerpał budżet 0,20 USD
    (ADR-0009 (45)); dolna granica, żeby zbyt niski budżet po cichu nie wyłączył narratora
    (najgorszy przypadek pary narrator i adwokat to ok. 0,008 USD rezerwacji)."""
    from importlib.resources import files  # noqa: PLC0415

    import yaml  # noqa: PLC0415

    doc = yaml.safe_load(files("goatcash.llm").joinpath("config/models.yaml").read_text("utf-8"))
    assert sum(doc["budgets_usd_per_day"].values()) <= 0.15 + 1e-9
    assert 0.02 <= doc["budgets_usd_per_day"]["narrator"] <= 0.05 + 1e-9


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_refusal_and_truncation_do_not_open_breaker(stop: str) -> None:
    """Recenzja D, D4: odmowa i ucięta odpowiedź zależą od treści (np. pytania w czacie),
    więc nie otwierają wyłącznika wspólnego dla wszystkich ról."""
    guard = MemoryGuard()
    provider = QueueProvider(lambda r: text_completion("{}", stop_reason=stop))
    for _ in range(FAILURES_TO_OPEN + 2):
        n, _ = narrate(provider, guard)
        assert n is not None
        assert n.reason != "breaker"
    assert guard.allow()
