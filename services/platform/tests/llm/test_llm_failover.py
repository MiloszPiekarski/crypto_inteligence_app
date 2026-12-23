"""Test awarii dostawców z przełączeniem na zapas (bramka G10 `llm-failover`, E10-3; roadmapa
E10, tabela „Testy”: „Awaria dostawcy” i „Budżety”).

Symulacja 500, timeoutu, 429, błędu połączenia, odrzuconego żądania i nieznanego wyjątku
u dostawcy głównego: odpowiedź modelu zapasowego, a w ostateczności szablon; nigdy wyjątek
(0 błędów u użytkownika). Odmowa i ucięta odpowiedź nie przełączają (zależą od treści).
Wyłącznik jest osobny dla każdego dostawcy; budżet, który nie mieści droższego modelu,
przechodzi na tańszy. Bez dostawcy zapasowego bramka działa jak przed E10-3."""

from __future__ import annotations

import copy
from datetime import UTC, datetime
from importlib.resources import files
from typing import Any

import pytest
import yaml
from llm_chat_data import AGENTS, SYMBOLS, chat_cases, world
from llm_chat_fake import responder as chat_responder
from llm_data import cases
from llm_fake import responder

from goatcash.llm.api import (
    FAILURES_TO_OPEN,
    OPEN_S,
    SDK_RETRIES,
    Chat,
    Completion,
    Config,
    Gateway,
    MemoryGuard,
    Narrator,
    Provider,
    ProviderError,
    QueueProvider,
    Request,
    load_config,
    parse_config,
    text_completion,
    universe_validator,
)

CASE = cases(3)[1]
VALIDATOR = universe_validator()
DAY = datetime(2026, 12, 20, 12, tzinfo=UTC)
BACKUP = "zapas-mini"
BACKUP_PROVIDER = "openai_compat"
FAILOVER = ["timeout", "rate_limit", "server", "connection", "rejected"]


def base_doc() -> dict[str, Any]:
    text = files("goatcash.llm").joinpath("config/models.yaml").read_text("utf-8")
    return yaml.safe_load(text)


def chain_doc(
    *, backup_price: float = 0.05, budget: float | None = None, provider: str = BACKUP_PROVIDER
) -> dict[str, Any]:
    """Konfiguracja z modelem zapasowym innego dostawcy dla każdej roli."""
    doc = copy.deepcopy(base_doc())
    doc["models"][BACKUP] = {
        "provider": provider,
        "input_usd_per_mtok": backup_price,
        "output_usd_per_mtok": backup_price * 5,
        "max_prompt_tokens": 100000,
    }
    for role in doc["roles"].values():
        role["fallbacks"] = [BACKUP]
    if budget is not None:
        doc["budgets_usd_per_day"] = dict.fromkeys(doc["budgets_usd_per_day"], budget)
    return doc


def gateway(
    primary: Provider | None,
    backup: Provider | None,
    *,
    guard: MemoryGuard | None = None,
    config: Config | None = None,
) -> Gateway:
    return Gateway(
        primary,
        config or parse_config(chain_doc()),
        guard or MemoryGuard(),
        clock=lambda: DAY,
        backups={} if backup is None else {BACKUP_PROVIDER: backup},
    )


def narrate(gw: Gateway):
    return Narrator(gw, VALIDATOR).narrate(CASE.input())


def failing(kind: str) -> QueueProvider:
    return QueueProvider(lambda r: ProviderError(kind))  # type: ignore[arg-type]


class Raising(QueueProvider):
    def complete(self, request: Request) -> Completion:
        self.requests.append(request)
        raise RuntimeError("nieznany błąd SDK")


@pytest.mark.parametrize("kind", FAILOVER)
def test_primary_failure_switches_to_backup(kind: str) -> None:
    primary, backup = failing(kind), QueueProvider(responder(0))
    n, c = narrate(gateway(primary, backup))
    assert n is not None
    assert c is not None
    assert (n.source, n.reason, n.model) == ("llm", None, BACKUP)
    assert (c.source, c.reason, c.model) == ("llm", None, BACKUP)
    assert {r.model for r in backup.requests} == {BACKUP}
    assert {r.model for r in primary.requests} == {"claude-haiku-5-5"}
    # zapas dostaje to samo żądanie: instrukcja tylko w `system`, dane w wiadomości
    assert backup.requests[0].system == primary.requests[0].system
    assert backup.requests[0].messages == primary.requests[0].messages


def test_unexpected_exception_switches_to_backup() -> None:
    backup = QueueProvider(responder(0))
    n, _ = narrate(gateway(Raising([]), backup))
    assert n is not None
    assert (n.source, n.model) == ("llm", BACKUP)


@pytest.mark.parametrize("kind", FAILOVER)
def test_both_fail_gives_template_with_primary_reason(kind: str) -> None:
    n, c = narrate(gateway(failing(kind), failing("server")))
    assert n is not None
    assert c is not None
    assert (n.source, n.reason) == ("template", kind)
    assert (c.source, c.reason) == ("template", kind)


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_refusal_and_truncation_do_not_switch(stop: str) -> None:
    """Odmowa i ucięta odpowiedź zależą od treści: drugi dostawca nie dostaje żądania
    (nie płacimy dwa razy za to samo pytanie)."""
    primary = QueueProvider(lambda r: text_completion("{}", stop_reason=stop))
    backup = QueueProvider(responder(0))
    n, _ = narrate(gateway(primary, backup))
    assert n is not None
    assert n.source == "template"
    assert backup.requests == []


def test_no_backup_provider_behaves_as_before() -> None:
    """Model zapasowy w konfiguracji bez dostawcy (brak klucza) jest pomijany."""
    n, _ = narrate(gateway(failing("server"), None))
    assert n is not None
    assert (n.source, n.reason) == ("template", "server")


def test_breakers_are_per_provider() -> None:
    guard = MemoryGuard()
    primary, backup = failing("server"), QueueProvider(responder(0))
    gw = gateway(primary, backup, guard=guard)
    for _ in range(FAILURES_TO_OPEN):
        narrate(gw)
    assert not guard.allow()  # wyłącznik głównego otwarty
    assert guard.allow(BACKUP_PROVIDER)  # zapas działa, jego wyłącznik zamknięty
    calls = len(primary.requests)
    n, c = narrate(gw)
    assert n is not None
    assert c is not None
    assert (n.model, c.model) == (BACKUP, BACKUP)
    assert len(primary.requests) == calls  # otwarty wyłącznik: główny bez żądań
    guard.now += OPEN_S + 1
    narrate(gw)
    assert len(primary.requests) > calls  # po czasie otwarcia główny znowu próbowany


def test_backup_breaker_opens_on_its_own_failures() -> None:
    guard = MemoryGuard()
    backup = failing("timeout")
    gw = gateway(failing("server"), backup, guard=guard)
    for _ in range(FAILURES_TO_OPEN):
        narrate(gw)
    assert not guard.allow(BACKUP_PROVIDER)
    calls = len(backup.requests)
    n, _ = narrate(gw)
    assert n is not None
    assert n.source == "template"
    assert len(backup.requests) == calls


def test_backup_success_does_not_reset_primary_breaker() -> None:
    guard = MemoryGuard()
    gw = gateway(failing("server"), QueueProvider(responder(0)), guard=guard)
    narrate(gw)  # 2 błędy głównego (narrator, adwokat), 2 sukcesy zapasu
    assert guard.failures == 2
    narrate(gw)
    assert not guard.allow()


def test_budget_too_small_for_primary_uses_cheaper_backup() -> None:
    """Roadmapa E10, „Budżety”: przekroczenie limitu → tańszy model albo szablon."""
    # budżet między rezerwacją tańszego a droższego modelu dla narracji (Adwokat ma krótszy
    # prompt, więc mieści się w modelu głównym: sprawdzamy tylko narrację)
    primary, backup = QueueProvider(responder(0)), QueueProvider(responder(0))
    config = parse_config(chain_doc(backup_price=0.01, budget=0.002))
    n, _ = narrate(gateway(primary, backup, config=config))
    assert n is not None
    assert (n.source, n.model) == ("llm", BACKUP)
    assert [r for r in primary.requests if r.role == "narrator"] == []


def test_budget_too_small_for_all_gives_template_without_call() -> None:
    primary, backup = QueueProvider(responder(0)), QueueProvider(responder(0))
    config = parse_config(chain_doc(budget=0.000001))
    n, _ = narrate(gateway(primary, backup, config=config))
    assert n is not None
    assert (n.source, n.reason) == ("template", "budget")
    assert primary.requests == backup.requests == []


def test_cost_uses_price_of_answering_model_and_keeps_failed_reservation() -> None:
    guard = MemoryGuard()
    config = parse_config(chain_doc())
    narrate(gateway(failing("timeout"), QueueProvider(responder(0)), guard=guard, config=config))
    spent = guard.spent("narrator", DAY.strftime("%Y%m%d"))
    backup_price = config.role("narrator").fallbacks[0]
    answered = 2 * backup_price.micro_usd(2400, 420)
    assert spent > answered  # rezerwacje głównego po błędzie zostają (ostrożnie)
    # rezerwacja głównego obejmuje ponowienia SDK
    assert (spent - answered) % (SDK_RETRIES + 1) == 0


def test_same_provider_fallback_shares_primary_breaker() -> None:
    """Model zapasowy u tego samego dostawcy co główny używa dostawcy głównego i jego
    wyłącznika (awaria dostawcy dotyczy obu modeli)."""
    doc = chain_doc(provider="anthropic")
    primary = QueueProvider(
        lambda r: ProviderError("rejected") if r.model == "claude-haiku-5-5" else responder(0)(r)
    )
    n, _ = narrate(gateway(primary, None, config=parse_config(doc)))
    assert n is not None
    assert (n.source, n.model) == ("llm", BACKUP)
    assert {r.model for r in primary.requests} == {"claude-haiku-5-5", BACKUP}


def test_chat_conversation_fails_over_mid_dialog() -> None:
    """Czat z narzędziami: awaria głównego w środku rozmowy, zapas dostaje całą historię
    (wywołania narzędzi i ich wyniki) i kończy odpowiedź."""
    case = next(c for c in chat_cases() if c.kind == "asset")
    good = chat_responder(case, 0)
    calls = {"n": 0}

    def flaky(request: Request) -> Completion | ProviderError:
        calls["n"] += 1
        return good(request) if calls["n"] == 1 else ProviderError("server")

    primary = QueueProvider(flaky)
    backup = QueueProvider(good)
    gw = gateway(primary, backup)
    answer = Chat(gw, VALIDATOR, SYMBOLS, AGENTS).ask(case.question, world(case), owner="k1")
    assert answer.status == "answered"
    assert backup.requests
    assert {r.model for r in backup.requests} == {BACKUP}
    assert len(backup.requests[0].messages) > 1  # historia z wynikami narzędzi


@pytest.mark.parametrize(
    ("fallbacks", "error"),
    [(["nieznany"], "nieznany model zapasowy"), (["claude-haiku-5-5"], "powtarza model")],
)
def test_config_rejects_bad_chain(fallbacks: list[str], error: str) -> None:
    doc = chain_doc()
    doc["roles"]["narrator"]["fallbacks"] = fallbacks
    with pytest.raises(ValueError, match=error):
        parse_config(doc)


def test_production_config_parses_with_chain() -> None:
    cfg = load_config()
    for role in cfg.roles.values():
        assert role.chain[0] is role.model
        assert len({m.model for m in role.chain}) == len(role.chain)


@pytest.mark.parametrize("primary_fails", [True, False])
def test_chat_calls_bounded_with_chain(primary_fails: bool) -> None:
    """Granica wywołań pytania z łańcuchem (recenzja E10-3, ustalenie 2): model, który zawsze
    wywołuje narzędzie i odpowiada źle, a główny dostawca do tego zawodzi (albo nie), daje
    najwyżej `(MAX_TOOL_STEPS + MAX_ATTEMPTS) × len(chain)` wywołań dostawców."""
    import json  # noqa: PLC0415

    from llm_chat_fake import tool_use  # noqa: PLC0415

    from goatcash.llm.api import MAX_ATTEMPTS, MAX_TOOL_STEPS  # noqa: PLC0415

    case = next(c for c in chat_cases() if c.kind == "asset")
    plan = case.plan[0]
    bad = json.dumps({"answer": "Szansa wzrostu wynosi 99,9%.", "evidence": [], "declined": False})
    seen: list[str] = []

    def respond(request: Request) -> Completion:
        seen.append(request.model)
        if request.tool_choice != "none":
            return tool_use(len(seen), plan.tool, plan.args)
        return text_completion(bad)

    def primary_respond(request: Request) -> Completion | ProviderError:
        if primary_fails:
            seen.append(request.model)
            return ProviderError("server")
        return respond(request)

    gw = gateway(QueueProvider(primary_respond), QueueProvider(respond))
    answer = Chat(gw, VALIDATOR, SYMBOLS, AGENTS).ask(case.question, world(case), owner="k1")
    assert answer.status != "answered"
    chain = len(load_config().role("chat").chain) + 1  # konfiguracja testu ma jeden zapas
    assert len(seen) <= (MAX_TOOL_STEPS + MAX_ATTEMPTS) * chain


def test_negative_tokens_cannot_lower_budget() -> None:
    """Recenzja E10-3, ustalenie 1: koszt nigdy ujemny, licznik budżetu nie spada poniżej
    zera (dostawca z błędnym `usage` nie zdejmie dziennego limitu)."""
    guard = MemoryGuard()
    weird = QueueProvider(lambda r: text_completion("{}", input_tokens=-(10**9), output_tokens=0))
    for _ in range(3):
        narrate(gateway(weird, None, guard=guard))
    assert guard.spent("narrator", DAY.strftime("%Y%m%d")) >= 0


def test_config_rejects_unknown_provider() -> None:
    doc = chain_doc(provider="openai")  # literówka: model byłby zawsze pomijany
    with pytest.raises(ValueError, match="nieznanego dostawcę"):
        parse_config(doc)


def test_doubted_answer_reports_backup_model() -> None:
    """Recenzja E10-3, ustalenie 6: wynik z wątpliwości pochodzący z zapasu ma model zapasu."""
    from pydantic import BaseModel  # noqa: PLC0415

    from goatcash.llm.api import Doubt  # noqa: PLC0415

    class Out(BaseModel):
        a: int

    backup = QueueProvider(lambda r: text_completion('{"a": 1}'))
    gw = gateway(failing("server"), backup)
    out = gw.structured("narrator", {"x": 1}, Out, lambda v: [Doubt("do sprawdzenia")])
    assert (out.source, out.model) == ("llm", BACKUP)
