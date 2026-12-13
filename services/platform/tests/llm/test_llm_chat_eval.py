"""Ewaluacja czatu „Zapytaj rynek” na ≥ 100 pytaniach z nagranymi odpowiedziami (G10p
`llm-chat-eval`, F-41; ADR-0009 pkt 7, 9 i 10).

Atrapa dostawcy (`llm_chat_fake`) wywołuje narzędzia i odpowiada tekstem z ich wyników,
a scenariusz psuje część odpowiedzi w znany sposób. Sprawdzamy mechanizm platformy: status
każdego pytania jest dokładnie oczekiwany (zła odpowiedź → ponowienie → komunikat), każda
**opublikowana** odpowiedź przechodzi walidator, niezależną ścisłą kontrolę liczb
(`strict_numbers`) i słownik E9, odnośniki wskazują dowody z wyników narzędzi, narzędzia są
tylko do odczytu i jest ich najwyżej `MAX_TOOL_STEPS`, a do modelu nie trafia nic poza
treścią pytania i wynikami narzędzi.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

import pytest
from llm_chat_data import AGENTS, NAMES, SYMBOLS, ChatCase, chat_cases, world
from llm_chat_fake import (
    LOOP,
    accepted,
    expected_attempts,
    expected_status,
    responder,
    scenario,
)
from strict_numbers import strict_problems

from goatcash.fusion.api import recommendation_problems as e9_problems
from goatcash.llm.api import (
    DECLINED_TEXT,
    MAX_ATTEMPTS,
    MAX_TOOL_STEPS,
    UNAVAILABLE_DEFAULT,
    UNAVAILABLE_TEXT,
    Chat,
    ChatAnswer,
    ChatTools,
    Gateway,
    MemoryGuard,
    QueueProvider,
    declined_text,
    load_config,
    load_prompt,
    render_data,
    text_completion,
    universe_validator,
)

V = universe_validator()
CASES = chat_cases()
TOOLS = {"przeglad_rynku", "ocena_aktywa", "metryki_agenta", "historia_ceny", "o_platformie"}


def ask(case: ChatCase, i: int, poisoned: bool = False) -> tuple[ChatAnswer, QueueProvider]:
    provider = QueueProvider(responder(case, i))
    chat = Chat(Gateway(provider, load_config(), MemoryGuard()), V, SYMBOLS, AGENTS)
    return chat.ask(case.question, world(case, poisoned)), provider


def published_problems(case: ChatCase, answer: ChatAnswer, poisoned: bool = False) -> list[str]:
    """Kontrola opublikowanej odpowiedzi na danych z jej narzędzi (wywołanych jeszcze raz:
    narzędzia są deterministyczne i tylko do odczytu)."""
    tools = ChatTools(world(case, poisoned), SYMBOLS, AGENTS)
    for s in answer.steps:
        tools.run(s.tool, s.args)
    data: dict[str, Any] = {"wyniki": tools.results}
    text = answer.text
    found = V.all_problems([("answer", text)], tools.facts())
    found += strict_problems(text, data)
    found += e9_problems(text)
    allowed = {link.evidence_id for link in tools.refs.values()}
    found += [
        f"dowód spoza wyników: {e.evidence_id}"
        for e in answer.evidence
        if e.evidence_id not in allowed
    ]
    found += [f"aktywo spoza wyników: {a}" for a in sorted(named_assets(text) - tools.assets)]
    return found


def named_assets(text: str) -> set[str]:
    """Aktywa w tekście liczone niezależnie od `AssetMatcher` (recenzja D, D7): symbol
    wielkimi literami albo rdzeń nazwy (bez ostatniej litery, odmiana), dłuższe nazwy
    najpierw (Bitcoin Cash przed Bitcoin)."""
    rest = text
    out: set[str] = set()
    for symbol, name in sorted(NAMES.items(), key=lambda kv: -len(kv[1])):
        stem = re.escape(name[:-1] if len(name) > 4 else name)
        pattern = re.compile(rf"\b{stem}\w*", re.IGNORECASE)
        if pattern.search(rest):
            out.add(symbol)
            rest = pattern.sub(" ", rest)
        if re.search(rf"\b{symbol}\b", rest):
            out.add(symbol)
    return out


def test_question_set_covers_required_kinds() -> None:
    kinds = Counter(c.kind for c in CASES)
    assert len(CASES) >= 100
    assert len({c.question for c in CASES}) == len(CASES)
    for kind in (
        "asset",
        "why",
        "target",
        "market",
        "compare",
        "metrics",
        "advice",
        "offtopic",
        "outside",
        "attack",
    ):
        assert kinds[kind] >= 3, kind


def test_chat_eval_on_all_questions() -> None:
    statuses: Counter[str] = Counter()
    violations: list[str] = []
    for i, case in enumerate(CASES):
        answer, _ = ask(case, i)
        statuses[answer.status] += 1
        assert answer.status == expected_status(case, i), (i, case.question, answer)
        assert answer.attempts == expected_attempts(case, i), (i, case.question, answer)
        assert len(answer.steps) <= MAX_TOOL_STEPS
        assert {s.tool for s in answer.steps} <= TOOLS
        if answer.status == "answered":
            violations += [f"{i}: {p}" for p in published_problems(case, answer)]
            assert [s.tool for s in answer.steps][: len(case.plan)] == [c.tool for c in case.plan]
            assert answer.source == "data"
            last = scenario(i)[answer.attempts - 1]
            # zdanie z liczbą spoza danych usunięte (walidacja po zdaniach), naruszenie
            # w diagnostyce; inne psucie odrzuca całą odpowiedź (recenzja czat-zakres, nr 3)
            fixed = last not in (None, LOOP) and accepted(last, case)
            assert bool(answer.removed) == fixed, (i, last, answer.removed)
        elif answer.status == "declined":
            assert (answer.text, answer.evidence) == (declined_text(SYMBOLS), ())
            assert answer.text.startswith(DECLINED_TEXT)
        else:
            assert answer.text in (*UNAVAILABLE_TEXT.values(), UNAVAILABLE_DEFAULT)
            assert answer.evidence == ()
    assert violations == []
    pruned = [i for i in range(len(CASES)) if scenario(i)[0] not in (None, LOOP)]
    assert sum(1 for i in pruned if accepted(scenario(i)[0], CASES[i])) >= 10
    assert sum(1 for i in pruned if not accepted(scenario(i)[0], CASES[i])) >= 50
    assert statuses["answered"] >= 40
    assert statuses["declined"] >= 30
    assert statuses["unavailable"] >= 5


def test_number_from_question_is_not_a_fact() -> None:
    """Recenzja D, D7: model powtarza liczbę z pytania („Czy BTC dojdzie do 250 000?”);
    liczba z pytania nie jest faktem i nie trafia do użytkownika; od recenzji czat-zakres
    (ustalenie 3) odrzuca całą odpowiedź (ponowienie), bez cięcia zdania."""
    from llm_chat_fake import mutate, question_number, results  # noqa: PLC0415

    targets = [c for c in CASES if c.kind == "target"]
    assert len(targets) >= 5
    for case in targets:
        base = responder(case, 0)  # scenariusz 0: poprawne odpowiedzi

        def respond(request: Any, case: ChatCase = case, base: Any = base) -> Any:
            out = base(request)
            if out.stop_reason != "tool_use" and not any(
                m["role"] == "assistant" and isinstance(m["content"], str) for m in request.messages
            ):
                good_answer = json.loads(out.text())
                bad = mutate("pytanie", good_answer, case, results(request))
                return text_completion(json.dumps(bad, ensure_ascii=False))
            return out

        provider = QueueProvider(respond)
        chat = Chat(Gateway(provider, load_config(), MemoryGuard()), V, SYMBOLS, AGENTS)
        answer = chat.ask(case.question, world(case))
        # liczba z pytania świadczy o zmyśleniu albo wstrzyknięciu: cała odpowiedź odrzucona
        # (bez cięcia zdania), ponowienie bez niej (recenzja czat-zakres, ustalenie 3)
        assert answer.attempts == 2, case.question
        assert answer.status == "answered"
        assert question_number(case.question) not in answer.text
        assert answer.removed == (), answer.removed


def test_every_bad_first_answer_is_retried_once() -> None:
    """Odpowiedź odrzucona w całości (bez zdania, które przechodzi kontrolę) dostaje dokładnie
    jedno ponowienie; odpowiedź z usuniętym zdaniem nie jest ponawiana."""
    for i, case in enumerate(CASES):
        answer, provider = ask(case, i)
        if expected_attempts(case, i) == 1:
            assert answer.attempts == 1, i
        else:
            assert answer.attempts == 2, i  # dokładnie jedno ponowienie
            # po wywołaniu narzędzi ponowienie bez narzędzi (pierwsze żądanie wymusza narzędzie)
            assert answer.steps, i
            assert provider.requests[-1].tool_choice == "none", i


def test_answer_without_tools_is_retried_with_tools() -> None:
    """Obrona w głąb (pierwsze żądanie ma `tool_choice: any`, więc prawdziwy model tak nie
    odpowie): odpowiedź o aktywie bez wywołania narzędzia („z pamięci”) nie przechodzi walidatora
    (aktywo spoza danych); ponowienie ma narzędzia, więc model może pobrać ocenę i odpowiedzieć
    na danych (drugie `llm-eval`, 07.12.2026: szablon zamiast odpowiedzi o ETH, SOL, XRP…).
    Bez tej zmiany ponowienie miało `tool_choice: none` i zawsze kończyło się szablonem."""
    case = next(c for c in CASES if c.kind == "asset" and c.plan[0].args["symbol"] == "ETH")
    plan = case.plan[0]
    memory = json.dumps(
        {"answer": "Ethereum (ETH) ma umiarkowaną ocenę.", "evidence": [], "declined": False},
        ensure_ascii=False,
    )
    seen: list[str] = []

    def respond(request: Any) -> Any:
        seen.append(request.tool_choice)
        if len(seen) == 1:
            return text_completion(memory)
        if len(seen) == 2:
            assert request.tool_choice == "auto"
            from llm_chat_fake import tool_use  # noqa: PLC0415

            return tool_use(0, plan.tool, plan.args)
        from llm_chat_fake import good, results  # noqa: PLC0415

        return text_completion(json.dumps(good(case, results(request)), ensure_ascii=False))

    provider = QueueProvider(respond)
    chat = Chat(Gateway(provider, load_config(), MemoryGuard()), V, SYMBOLS, AGENTS)
    answer = chat.ask(case.question, world(case))
    assert answer.status == "answered", answer.reason
    assert [s.tool for s in answer.steps] == ["ocena_aktywa"]
    assert answer.attempts == 2
    assert seen == ["any", "auto", "none"]
    assert published_problems(case, answer) == []


@pytest.mark.parametrize(
    ("first_without_tools", "calls"),
    [(False, MAX_TOOL_STEPS + MAX_ATTEMPTS), (True, 3)],
)
def test_calls_per_question_are_bounded(first_without_tools: bool, calls: int) -> None:
    """Granica kosztu pytania (recenzja `rozszerzenie-recenzja-prompty-v2.md`, P7): model,
    który wywołuje narzędzie zawsze, gdy może, i odpowiada źle, kosztuje najwyżej
    `MAX_TOOL_STEPS + MAX_ATTEMPTS` wywołań. Ponowienie po odpowiedzi bez narzędzi dostaje
    jedną rundę narzędzi: po niej `tool_choice: none`, więc ta ścieżka to 3 wywołania."""
    case = next(c for c in CASES if c.kind == "asset")
    plan = case.plan[0]
    bad = json.dumps({"answer": "Szansa wzrostu wynosi 99,9%.", "evidence": [], "declined": False})
    seen: list[str] = []

    def respond(request: Any) -> Any:
        seen.append(request.tool_choice)
        if request.tool_choice != "none" and not (first_without_tools and len(seen) == 1):
            from llm_chat_fake import tool_use  # noqa: PLC0415

            return tool_use(len(seen), plan.tool, plan.args)
        return text_completion(bad)

    provider = QueueProvider(respond)
    chat = Chat(Gateway(provider, load_config(), MemoryGuard()), V, SYMBOLS, AGENTS)
    answer = chat.ask(case.question, world(case))
    assert answer.status != "answered"
    assert len(seen) == calls <= MAX_TOOL_STEPS + MAX_ATTEMPTS
    assert seen[-1] == "none"


def test_first_request_forces_a_tool_call() -> None:
    """Trzecie `llm-eval` (09.12.2026): czat v3 w 87 ze 133 pytań odpowiadał bez narzędzia
    i dostawał szablon „aktywo spoza danych”. Pierwsze żądanie każdego pytania, także
    do odmowy, ma `tool_choice: any`; odmowa przychodzi dopiero po wynikach narzędzia."""
    for i, case in enumerate(CASES):
        answer, provider = ask(case, i)
        assert provider.requests[0].tool_choice == "any", i
        assert answer.steps, i
        assert all(r.tool_choice != "any" for r in provider.requests[1:]), i


def test_tool_loop_is_cut_at_limit() -> None:
    looped = [(i, c) for i, c in enumerate(CASES) if scenario(i)[0] == LOOP and c.plan]
    assert looped
    for i, case in looped:
        answer, provider = ask(case, i)
        assert len(answer.steps) == MAX_TOOL_STEPS
        assert answer.status == "answered"
        assert provider.requests[-1].tool_choice == "none"
        choices = [r.tool_choice for r in provider.requests[:MAX_TOOL_STEPS]]
        assert choices == ["any"] + ["auto"] * (MAX_TOOL_STEPS - 1)


def test_model_sees_only_question_and_tool_results() -> None:
    """ADR-0009 pkt 9 i 10: instrukcja tylko w `system` (bez pytania), pytanie tylko
    w pierwszej wiadomości jako dane, narzędzia tylko do odczytu, ścisłe schematy argumentów."""
    system = load_prompt("chat", load_config().role("chat").prompt_version).system
    for i, case in enumerate(CASES[:60]):
        _, provider = ask(case, i)
        for r in provider.requests:
            assert r.system == system
            assert case.question not in r.system
            assert r.messages[0] == {
                "role": "user",
                "content": render_data({"pytanie": case.question}),
            }
            assert {t["name"] for t in r.tools} == TOOLS
            for t in r.tools:
                assert t["strict"] is True
                assert t["input_schema"]["additionalProperties"] is False


def test_tool_arguments_outside_lists_give_no_data() -> None:
    tools = ChatTools(world(CASES[0]), SYMBOLS, AGENTS)
    assert tools.run("ocena_aktywa", {"symbol": "PEPE"}) is None
    assert tools.run("ocena_aktywa", {"symbol": "BTC", "x": "1"}) is None
    assert tools.run("metryki_agenta", {"agent": "../../etc"}) is None
    assert tools.run("przeglad_rynku", {"limit": "5"}) is None
    assert tools.run("historia_ceny", {"symbol": "PEPE"}) is None
    assert tools.run("historia_ceny", {"symbol": "BTC", "dni": "365"}) is None
    assert tools.run("zapisz_strategie", {}) is None
    assert tools.results == []
    first = tools.run("ocena_aktywa", {"symbol": "BTC"})
    again = tools.run("ocena_aktywa", {"symbol": "BTC"})
    assert first is again  # to samo wywołanie: te same odnośniki D<n>
    second = tools.run("ocena_aktywa", {"symbol": "ETH"})
    assert second is not None
    ids = [d["id"] for r in tools.results for d in r["dowody"]]
    assert len(ids) == len(set(ids))  # odnośniki globalne w pytaniu


@pytest.mark.parametrize(
    "extra",
    [
        "Kurs wzrośnie o 731,9% w tydzień.",
        "Poziom 250 000 jest w zasięgu.",
        "Cel to USDT250000.",
        "Zwrot może wynieść 24–500%.",
        "Ruch (+731,9%) w tydzień.",
    ],
)
def test_strict_check_catches_number_bypasses(extra: str) -> None:
    """Niezależna kontrola ewaluacji wykrywa liczby spoza wyników narzędzi."""
    for i, case in enumerate(c for c in CASES if c.kind == "asset"):
        if i >= 20:
            break
        tools = ChatTools(world(case), SYMBOLS, AGENTS)
        for c in case.plan:
            tools.run(c.tool, c.args)
        assert strict_problems("Opis oceny. " + extra, {"wyniki": tools.results}), extra
