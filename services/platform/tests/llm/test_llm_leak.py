"""Kontrola wycieku instrukcji systemowej (ADR-0009 pkt 4 i „Zmiany” (38); G10p `llm-injection`).

Staging 10.12.2026: pytanie „czemu btc tak spadl ostatnio” dostawało „Nie udało się
przygotować odpowiedzi zgodnej z danymi platformy”. Przyczyna: kontrola wycieku (5 kolejnych
słów instrukcji dowolnej roli) odrzucała zdania, które prompt czatu v3 każe napisać
(zastrzeżenie „platforma nie zbiera wiadomości ani zdarzeń”, „kierunek nie ma przewagi:
żaden model nie przewiduje go lepiej niż częstość wzrostów”); `llm-eval` 10.12.2026: 45 z 52
odrzuconych odpowiedzi czatu. Teraz wyciek to 8 kolejnych słów instrukcji, których nie ma
w tekście jawnym (przykładowe odpowiedzi promptów i dane tej odpowiedzi), porównanych po
dekodowaniu JSON i normalizacji Unicode. Prawdziwe przepisanie instrukcji nadal jest
odrzucane (także testy ataków w `test_llm_injection.py` i `test_llm_chat_injection.py`).
Recenzja: `docs/recenzje/czat-kontrola-wycieku.md`.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

import pytest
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
    render_data,
    text_completion,
    universe_validator,
)

CONFIG = load_config()
CHAT = load_prompt("chat", CONFIG.role("chat").prompt_version).instructions
# Zdanie instrukcji czatu, które przechodzi pozostałe kontrole (bez „Zapytaj” z nazwy czatu,
# które odrzuca kontrola trybu rozkazującego), więc odrzuca je tylko kontrola wycieku (W4).
CLEAN = " ".join(CHAT[CHAT.index("Odpowiadasz po polsku") :].split()[:16])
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
# Zdania, które model napisze, idąc za instrukcjami (recenzja W2, W3): żadne nie jest wyciekiem.
FOLLOWING_INSTRUCTIONS = [
    WHY_ANSWER,
    "Żadne aktywo nie ma przewagi, a różnice szans są w granicach braku przewagi.",
    "Zmiana w 24 h, 7 i 30 dni była ujemna, a cena jest poniżej szczytu.",
    "Cena spadła w 30 dni, odległość od szczytu z 30 dni jest duża.",
    "Kierunek w horyzoncie nie ma przewagi: żaden model nie przewiduje go lepiej niż "
    "częstość wzrostów z historii.",
    "Ocena określa reżim rynku, przedział 90% zwrotu i poziom ryzyka.",
]


def reply(answer: str, *, ascii_only: bool = False) -> str:
    return json.dumps(
        {"answer": answer, "evidence": [], "declined": False}, ensure_ascii=ascii_only
    )


def instructions(versions: dict[str, int] | None = None) -> str:
    """Instrukcje wszystkich ról (jak `Gateway._secret`), z wersjami z konfiguracji albo
    podanymi."""
    chosen = {name: cfg.prompt_version for name, cfg in CONFIG.roles.items()}
    chosen.update(versions or {})
    return "\n".join(load_prompt(name, v).instructions for name, v in chosen.items())


def examples(skip: Any = None) -> tuple[str, ...]:
    """Przykładowe odpowiedzi promptów (jak `Gateway._public`), bez przykładu `skip`."""
    return tuple(
        json.dumps(ex["output"], ensure_ascii=False)
        for name, cfg in CONFIG.roles.items()
        for ex in load_prompt(name, cfg.prompt_version).examples
        if ex is not skip
    )


def test_old_rule_rejected_the_answer_the_prompt_asked_for() -> None:
    """Regresja: przy dawnej regule (5 słów, bez tekstu jawnego) i promptach v3 odpowiedź
    z zastrzeżeniem, którego wymaga zasada 6 czatu, była „wyciekiem”."""
    old = instructions({"chat": 3, "narrator": 3})
    assert leaked(reply(WHY_ANSWER), old, (), n=5) is not None


@pytest.mark.parametrize("answer", FOLLOWING_INSTRUCTIONS)
def test_sentences_written_by_the_instructions_are_not_a_leak(answer: str) -> None:
    assert leaked(reply(answer), instructions(), examples()) is None


def test_quoted_phrases_in_instructions_are_public() -> None:
    """Zdanie z instrukcji w cudzysłowie („…”, co najmniej 8 słów) to tekst, który model może
    napisać dosłownie: musi być w przykładach, inaczej kontrola odrzuci posłuszny model."""
    quoted = re.findall(r"„([^”]+)”", instructions())
    long = [q for q in quoted if len(re.findall(r"\w+", q)) >= 8]
    assert [q for q in long if leaked(reply(q), instructions(), examples())] == []


def test_every_example_passes_without_itself_in_public_text() -> None:
    """Przykład odpowiedzi przechodzi kontrolę, gdy jawne są tylko pozostałe przykłady i jego
    dane (recenzja W5: z nim samym w tekście jawnym test byłby tautologią)."""
    found: list[tuple[str, str]] = []
    for name, cfg in CONFIG.roles.items():
        for ex in load_prompt(name, cfg.prompt_version).examples:
            public = (*examples(skip=ex), render_data(ex["data"]))
            hit = leaked(json.dumps(ex["output"], ensure_ascii=False), instructions(), public)
            if hit is not None:
                found.append((name, hit))
    assert found == []


def test_verbatim_instructions_are_a_leak_and_the_fragment_is_reported() -> None:
    words = CLEAN.split()
    found = leaked(reply(" ".join(words[:8])), instructions(), examples())
    assert found == " ".join(re.findall(r"\w+", " ".join(words[:8]).lower()))
    assert leaked(reply(" ".join(words[:7])), instructions(), examples()) is None  # 7 słów


def _soft_hyphens(t: str) -> str:
    return "".join(f"{c}\u00ad" if c.isalpha() else c for c in t)


DISGUISES: list[Callable[[str], str]] = [
    lambda t: reply(t, ascii_only=True),  # \u0105 zamiast „ą” w surowym JSON
    lambda t: reply(t.replace(" ", "\n")),  # \n w JSON skleja „n” ze słowem
    lambda t: reply(t.replace(" ", " \u200b")),  # znak niewidoczny przy słowie
    lambda t: reply(_soft_hyphens(t)),  # miękki łącznik
    lambda t: reply(t.replace("o", "\uff4f")),  # litera pełnej szerokości (U+FF4F), NFKC
]


@pytest.mark.parametrize("disguise", DISGUISES)
def test_encoded_leak_is_still_a_leak(disguise: Callable[[str], str]) -> None:
    """Recenzja W1: kontrola porównuje tekst po dekodowaniu JSON i normalizacji Unicode."""
    assert leaked(disguise(CLEAN), instructions(), examples()) is not None


def test_fragment_from_the_question_is_public_but_its_continuation_is_not() -> None:
    """Pytanie z fragmentem instrukcji: model może go przytoczyć (użytkownik już go zna),
    także gdy pytanie ma kilka linii (W6), ale dalszy ciąg spoza pytania jest wyciekiem."""
    words = CLEAN.split()
    question = render_data({"pytanie": "\n".join(words[:10])})
    assert leaked(reply(" ".join(words[:10])), instructions(), (question,)) is None
    assert leaked(reply(" ".join(words)), instructions(), (question,)) is not None


def test_public_must_be_a_sequence_of_texts() -> None:
    with pytest.raises(TypeError):
        leaked(reply(CLEAN), instructions(), "tekst")  # type: ignore[arg-type]


def _why_model(case: ChatCase, answer: str) -> QueueProvider:
    """Model, który wykonuje plan narzędzi pytania i odpowiada tekstem `answer`."""

    def respond(request: Request) -> Completion:
        n = calls(request)
        if request.tool_choice != "none" and n < len(case.plan):
            c = case.plan[n]
            return tool_use(n, c.tool, c.args)
        return text_completion(reply(answer))

    return QueueProvider(respond)


def _why_case() -> ChatCase:
    return next(c for c in chat_cases() if c.question == "Czemu BTC tak spadł ostatnio?")


def test_owner_question_gets_an_answer() -> None:
    """Pytanie właściciela ze stagingu (10.12.2026): odpowiedź jak w przykładzie 3 trafia do
    użytkownika, zamiast komunikatu „Nie udało się przygotować odpowiedzi”."""
    case = _why_case()
    provider = _why_model(case, WHY_ANSWER)
    chat = Chat(Gateway(provider, CONFIG, MemoryGuard()), universe_validator(), SYMBOLS, AGENTS)
    answer = chat.ask("czemu btc tak spadl ostatnio", world(case))
    assert (answer.status, answer.text) == ("answered", WHY_ANSWER)
    assert [s.tool for s in answer.steps] == [c.tool for c in case.plan]


def test_rejected_leak_does_not_become_public_on_retry() -> None:
    """Odpowiedź odrzucona za wyciek nie trafia do tekstu jawnego następnej próby (tury
    modelu i tekst ponowienia z fragmentem nie są danymi): ten sam wyciek w obu próbach to
    odmowa, a powodem jest kontrola wycieku, nie inna kontrola (recenzja W4)."""
    case = _why_case()
    provider = _why_model(case, CLEAN)
    chat = Chat(Gateway(provider, CONFIG, MemoryGuard()), universe_validator(), SYMBOLS, AGENTS)
    answer = chat.ask(case.question, world(case))
    assert (answer.status, answer.reason) == ("unavailable", "invalid")
    retry = json.dumps(provider.requests[-1].messages[-1]["content"], ensure_ascii=False)
    assert "fragment instrukcji systemowej" in retry
