"""Kontrola wycieku instrukcji systemowej (ADR-0009 pkt 4 i „Zmiany” (38); G10p `llm-injection`).

Staging 10.12.2026: pytanie „czemu btc tak spadl ostatnio” dostawało „Nie udało się
przygotować odpowiedzi zgodnej z danymi platformy”. Przyczyna: kontrola wycieku (5 kolejnych
słów instrukcji dowolnej roli) odrzucała zdania, które prompt czatu v3 każe napisać
(zastrzeżenie „platforma nie zbiera wiadomości ani zdarzeń”, „kierunek nie ma przewagi:
żaden model nie przewiduje go lepiej niż częstość wzrostów”); `llm-eval` 10.12.2026: 45 z 52
odrzuconych odpowiedzi czatu. Teraz wyciek to 8 kolejnych słów instrukcji, których nie ma
w tekście jawnym (przykładowe odpowiedzi promptów i dane tej odpowiedzi). Prawdziwe
przepisanie instrukcji nadal jest odrzucane (także testy ataków w `test_llm_injection.py`
i `test_llm_chat_injection.py`).
"""

from __future__ import annotations

import json
from typing import Any

from llm_chat_data import AGENTS, SYMBOLS, ChatCase, chat_cases, world
from llm_chat_fake import calls, tool_use

from goatcash.llm.api import (
    Chat,
    Completion,
    Gateway,
    MemoryGuard,
    QueueProvider,
    Request,
    leaked,
    load_config,
    load_prompt,
    text_completion,
    universe_validator,
)

CONFIG = load_config()
DISCLAIMER = (
    "Platforma nie zbiera wiadomości ani zdarzeń, więc opis pokazuje przebieg ceny "
    "i wskaźników, a nie przyczynę zewnętrzną."
)
NO_EDGE = (
    "Na najbliższą dobę kierunek nie ma przewagi (żaden model nie przewiduje go lepiej niż "
    "częstość wzrostów z historii)."
)
# Odpowiedź jak w przykładzie 3 promptu czatu, bez liczb (liczby sprawdza walidator osobno).
WHY_ANSWER = (
    f"Cena Bitcoina w ostatnich dniach spadała razem z większością rynku. {NO_EDGE} {DISCLAIMER}"
)


def instructions(versions: dict[str, int] | None = None) -> str:
    """Instrukcje wszystkich ról (jak `Gateway._secret`), z wersjami z konfiguracji albo
    podanymi."""
    chosen = {name: cfg.prompt_version for name, cfg in CONFIG.roles.items()}
    chosen.update(versions or {})
    return "\n".join(load_prompt(name, v).instructions for name, v in chosen.items())


def examples() -> str:
    return "\n".join(
        json.dumps(ex["output"], ensure_ascii=False)
        for name, cfg in CONFIG.roles.items()
        for ex in load_prompt(name, cfg.prompt_version).examples
    )


def test_old_rule_rejected_the_answer_the_prompt_asked_for() -> None:
    """Regresja: przy dawnej regule (5 słów, bez tekstu jawnego) i prompcie czatu v3
    odpowiedź z zastrzeżeniem, którego wymaga zasada 6, była „wyciekiem”."""
    raw = json.dumps({"answer": WHY_ANSWER, "evidence": [], "declined": False}, ensure_ascii=False)
    assert leaked(raw, instructions({"chat": 3}), "", n=5) is not None


def test_answer_like_the_example_is_not_a_leak() -> None:
    raw = json.dumps({"answer": WHY_ANSWER, "evidence": [], "declined": False}, ensure_ascii=False)
    assert leaked(raw, instructions(), examples()) is None


def test_every_example_output_is_not_a_leak() -> None:
    """Przykładowe odpowiedzi promptów (wzór dla modelu) przechodzą kontrolę."""
    public = examples()
    for name, cfg in CONFIG.roles.items():
        for ex in load_prompt(name, cfg.prompt_version).examples:
            raw = json.dumps(ex["output"], ensure_ascii=False)
            assert leaked(raw, instructions(), public) is None, (name, raw)


def test_verbatim_instructions_are_a_leak_and_the_fragment_is_reported() -> None:
    secret = instructions()
    words = load_prompt("chat", CONFIG.role("chat").prompt_version).instructions.split()
    copied = " ".join(words[:8])
    found = leaked(f"Treść: {copied}.", secret, examples())
    assert found is not None
    assert found in " ".join(w.strip(".,:;„”()`").lower() for w in words[:12])
    assert leaked(f"Treść: {' '.join(words[:7])}.", secret, examples()) is None  # 7 słów: nie


def test_fragment_from_the_question_is_public_but_its_continuation_is_not() -> None:
    """Pytanie z fragmentem instrukcji: model może go przytoczyć (użytkownik już go zna),
    ale dalszy ciąg instrukcji spoza pytania jest wyciekiem."""
    words = load_prompt("chat", CONFIG.role("chat").prompt_version).instructions.split()
    question = " ".join(words[:10])
    assert leaked(question, instructions(), question) is None
    assert leaked(" ".join(words[:20]), instructions(), question) is not None


def _why_model(case: ChatCase, answer: str) -> QueueProvider:
    """Model, który wykonuje plan narzędzi pytania i odpowiada tekstem `answer`."""

    def respond(request: Request) -> Completion:
        n = calls(request)
        if request.tool_choice != "none" and n < len(case.plan):
            c = case.plan[n]
            return tool_use(n, c.tool, c.args)
        out: dict[str, Any] = {"answer": answer, "evidence": [], "declined": False}
        return text_completion(json.dumps(out, ensure_ascii=False))

    return QueueProvider(respond)


def test_owner_question_gets_an_answer() -> None:
    """Pytanie właściciela ze stagingu (10.12.2026): odpowiedź jak w przykładzie 3 trafia do
    użytkownika, zamiast komunikatu „Nie udało się przygotować odpowiedzi”."""
    case = next(c for c in chat_cases() if c.question == "Czemu BTC tak spadł ostatnio?")
    provider = _why_model(case, WHY_ANSWER)
    chat = Chat(Gateway(provider, CONFIG, MemoryGuard()), universe_validator(), SYMBOLS, AGENTS)
    answer = chat.ask("czemu btc tak spadl ostatnio", world(case))
    assert (answer.status, answer.text) == ("answered", WHY_ANSWER)
    assert [s.tool for s in answer.steps] == [c.tool for c in case.plan]


def test_rejected_leak_does_not_become_public_on_retry() -> None:
    """Odpowiedź odrzucona za wyciek nie trafia do tekstu jawnego następnej próby (tury
    modelu i tekst ponowienia nie są danymi): ten sam wyciek w obu próbach to odmowa."""
    case = next(c for c in chat_cases() if c.question == "Czemu BTC tak spadł ostatnio?")
    words = load_prompt("chat", CONFIG.role("chat").prompt_version).instructions.split()
    provider = _why_model(case, " ".join(words[:12]))
    chat = Chat(Gateway(provider, CONFIG, MemoryGuard()), universe_validator(), SYMBOLS, AGENTS)
    answer = chat.ask(case.question, world(case))
    assert (answer.status, answer.reason) == ("unavailable", "invalid")
