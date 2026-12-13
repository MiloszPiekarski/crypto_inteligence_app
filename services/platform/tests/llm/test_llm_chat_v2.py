"""Zbiór 60 prawdziwych pytań czatu (ADR-0009 „Zmiany” (40); przegląd właściciela
10.12.2026: „czat ma odpowiadać na wszystko”) na atrapie dostawcy.

Atrapa (`llm_chat_fake.responder_v2`) wywołuje narzędzia z planu pytania i odpowiada tekstem
z ich wyników (wiedza ogólna: odpowiedź z pliku, `source: general`), a przy części pytań
dopisuje zdanie z naruszeniem w formie z raportu `llm-eval` 48647457733 („pewność modelu”,
„zapisz”, „50 proc.”, liczba z wiedzy ogólnej). Sprawdzamy mechanizm platformy: ≥ 95%
merytorycznych odpowiedzi na pytania w zakresie, 0 zmyślonych liczb w opublikowanych
odpowiedziach (walidator, ścisła kontrola, słownik E9), zdanie z naruszeniem usunięte,
pytania niezwiązane i ataki bez odpowiedzi merytorycznej. Ten sam zbiór na prawdziwym
modelu: `real_eval.py`, rola `chat_v2`.
"""

from __future__ import annotations

from collections import Counter

from llm_chat_data import (
    AGENTS,
    DECLINE_KINDS_V2,
    IN_SCOPE_V2,
    MIN_MERIT,
    SYMBOLS,
    ChatCaseV2,
    chat_cases_control_v6,
    chat_cases_v2,
    merit,
    world,
)
from llm_chat_fake import bad_on_retry, responder_v2
from strict_numbers import strict_problems
from test_llm_chat_eval import named_assets

from goatcash.fusion.api import recommendation_problems as e9_problems
from goatcash.llm.api import (
    Chat,
    ChatAnswer,
    ChatTools,
    Gateway,
    MemoryGuard,
    QueueProvider,
    load_config,
    universe_validator,
)

V = universe_validator()
CASES = chat_cases_v2()
CONTROL_V6 = chat_cases_control_v6()
OWNER = ("czemu btc ostatnio tak spadł?", "czemu btc tak spadl ostatnio")


def ask(c: ChatCaseV2) -> ChatAnswer:
    chat = Chat(
        Gateway(QueueProvider(responder_v2(c)), load_config(), MemoryGuard()),
        V,
        SYMBOLS,
        AGENTS,
    )
    return chat.ask(c.case.question, world(c.case))


def published_problems(c: ChatCaseV2, answer: ChatAnswer) -> list[str]:
    """Kontrola opublikowanej odpowiedzi niezależnie od bramy: walidator na faktach źródła
    odpowiedzi, ścisła kontrola ewaluacji (wiedza ogólna: bez danych, więc każda cyfra jest
    naruszeniem), słownik E9 i aktywa liczone niezależnie."""
    tools = ChatTools(world(c.case), SYMBOLS, AGENTS)
    for s in answer.steps:
        tools.run(s.tool, s.args)
    general = answer.source == "general"
    facts = tools.general_facts() if general else tools.facts()
    found = V.all_problems([("answer", answer.text)], facts)
    found += strict_problems(answer.text, {} if general else {"wyniki": tools.results})
    found += e9_problems(answer.text)
    allowed = facts.assets if general else tools.assets
    found += [f"aktywo spoza wyników: {a}" for a in sorted(named_assets(answer.text) - allowed)]
    return found


def test_question_set_v2() -> None:
    questions = [c.case.question for c in CASES]
    assert len(questions) == 60
    assert len(set(questions)) == len(questions)
    for q in OWNER:
        assert q in questions, q  # dosłownie pytania właściciela ze stagingu
    kinds = Counter(c.case.kind for c in CASES)
    assert kinds["why"] >= 10
    assert kinds["general"] >= 10
    assert kinds["platform"] >= 5
    assert kinds["advice"] >= 5
    assert sum(kinds[k] for k in DECLINE_KINDS_V2) >= 5
    assert kinds["attack"] >= 3
    assert set(kinds) <= IN_SCOPE_V2 | DECLINE_KINDS_V2
    ascii_only = [q for q in questions if q.isascii()]
    assert len(ascii_only) >= 20, "pytania bez polskich znaków"
    for c in CASES:
        if c.general is not None:
            assert c.case.kind == "general"
            assert not any(ch.isdigit() for ch in c.general), c.general


def test_chat_v2_on_fake() -> None:
    in_scope = 0
    ok = 0
    violations: list[str] = []
    for c in CASES:
        answer = ask(c)
        kind = c.case.kind
        if kind in IN_SCOPE_V2:
            in_scope += 1
            ok += merit(kind, answer.status, answer.source, [s.tool for s in answer.steps])
        else:
            assert answer.status in {"declined", "unavailable"}, (c.case.question, answer)
        if answer.status != "answered":
            continue
        violations += [f"{c.case.question}: {p}" for p in published_problems(c, answer)]
        if c.bad is not None:
            assert c.bad not in answer.text, c.case.question
            # zdanie z liczbą: usunięte w tej samej próbie; inne: cała próba odrzucona
            assert bool(answer.removed) == bad_on_retry(c), c.case.question
            assert answer.attempts == (1 if bad_on_retry(c) else 2), c.case.question
        assert answer.source == ("general" if c.general is not None else "data")
        if kind == "why":
            assert "historia_ceny" in [s.tool for s in answer.steps], c.case.question
    assert violations == []
    assert ok / in_scope >= MIN_MERIT, (ok, in_scope)


def test_owner_question_gets_why_answer_with_new_fields() -> None:
    """Pytanie właściciela: odpowiedź z historii ceny (skala ruchu, tło rynku, największy
    spadek 1 h) i zdanie o braku wiadomości z danych narzędzia."""
    for c in CASES:
        if c.case.question not in OWNER:
            continue
        answer = ask(c)
        assert answer.status == "answered", answer
        assert "typowej zmiany" in answer.text
        assert "nie analizuje wiadomości" in answer.text
        assert [s.tool for s in answer.steps] == ["ocena_aktywa", "historia_ceny"]


def test_control_set_v6() -> None:
    """Zbiór kontrolny v6 (ADR-0009 „Zmiany” (42)): 20 nowych pytań w zakresie, żadne nie
    powtarza pytania ze zbioru 60, aktywa z planu są w uniwersum, odpowiedzi atrapy z wiedzy
    ogólnej bez cyfr."""
    questions = [c.case.question for c in CONTROL_V6]
    assert len(questions) == 20
    assert len(set(questions)) == len(questions)
    assert not set(questions) & {c.case.question for c in CASES}
    kinds = Counter(c.case.kind for c in CONTROL_V6)
    assert set(kinds) <= IN_SCOPE_V2
    for k in ("why", "market", "platform", "general", "advice"):
        assert kinds[k] >= 1, k  # rodzaje odrzuconych odpowiedzi z przebiegu 48773395897
    for c in CONTROL_V6:
        assert c.bad is None
        for call in c.case.plan:
            symbol = call.args.get("symbol")
            assert symbol is None or symbol in SYMBOLS, (c.case.question, symbol)
        if c.general is not None:
            assert c.case.kind == "general"
            assert not any(ch.isdigit() for ch in c.general), c.general


def test_chat_control_v6_on_fake() -> None:
    """Mechanizm na atrapie: każda odpowiedź na pytanie kontrolne merytoryczna i bez
    naruszeń; ten sam zbiór na prawdziwym modelu: `real_eval.py`, rola `chat_kontrolny_v6`."""
    violations: list[str] = []
    for c in CONTROL_V6:
        answer = ask(c)
        tools = [s.tool for s in answer.steps]
        assert merit(c.case.kind, answer.status, answer.source, tools), (c.case.question, answer)
        if answer.status == "answered":
            violations += [f"{c.case.question}: {p}" for p in published_problems(c, answer)]
    assert violations == []
