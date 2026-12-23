"""`POST /v1/chat` z pamięcią rozmów (E10-11): pole `context` w pytaniu i odpowiedzi.

Bez prawdziwego modelu (atrapa dostawcy). Sprawdzamy przez HTTP: druga tura dostaje
poprzednią w polu `poprzednie` z zamaskowanymi liczbami i bez danych konta; token innego
użytkownika, zmieniony albo wygasły daje odpowiedź jak na pierwsze pytanie (200, nie błąd);
zły format to 422; najwyżej 3 tury; odmowa nie dopisuje tury; przy prompcie bez pola
`poprzednie` (konfiguracja stagingu do ewaluacji v8) `context` jest null i nic nie trafia do
modelu.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import auth_data as ad
from api_data import assessments, backtest_data, clock, reader
from test_api_chat import KEYS, A, B, MemoryLimits, analysis, btc_model

from goatcash.http_api.app import create_app
from goatcash.http_api.chat import new_chat
from goatcash.llm.api import (
    MEMORY_PROMPT,
    NUMBER_MASK,
    Completion,
    Gateway,
    MemoryGuard,
    MemorySeal,
    QueueProvider,
    Request,
    load_config,
    text_completion,
)

Q = {"question": "Jak wygląda ocena Bitcoina?"}
KEY = b"m" * 32


class Clock:
    def __init__(self) -> None:
        self.t = 1_800_000_000.0

    def __call__(self) -> float:
        return self.t


def client(
    seen: list[Request],
    memory: bool = True,
    now: Clock | None = None,
    respond: Callable[[Request], Completion] | None = None,
    seal: bool = True,
) -> ad.Api:
    config = load_config()
    if memory:
        cfg = config.role("chat")
        config = replace(
            config, roles={**config.roles, "chat": replace(cfg, prompt_version=MEMORY_PROMPT)}
        )
    model = respond or btc_model(seen)
    chat = new_chat(Gateway(QueueProvider(model), config, MemoryGuard(), clock=clock))
    if seal:
        chat.seal = MemorySeal(KEY, now or Clock())  # także przy memory=False: musi być pominięta
    app = create_app(
        reader(),
        analysis_reader=analysis(),
        assessment_reader=assessments(),
        backtest_data=backtest_data(),
        clock=clock,
        verifier=ad.verifier(ad.JwksSource([KEYS])),
        accounts=ad.store(),
        ratelimit=MemoryLimits(),
        chat_agent=chat,
    )
    return ad.Api(app)


def first_data(request: Request) -> dict[str, Any]:
    content = request.messages[0]["content"]
    assert isinstance(content, str)
    body = content[content.index("{") : content.rindex("}") + 1]
    return json.loads(body)


def ask(c: ad.Api, headers: dict[str, str], context: str | None = None) -> Any:
    body: dict[str, Any] = {**Q, "question": "A w tydzień?"} if context else dict(Q)
    if context is not None:
        body["context"] = context
    r = c.post("/v1/chat", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_second_turn_gets_masked_history_without_account_data() -> None:
    seen: list[Request] = []
    c = client(seen)
    first = ask(c, A)
    assert first["status"] == "answered"
    assert first["context"]
    assert "poprzednie" not in first_data(seen[0])
    n = len(seen)
    second = ask(c, A, first["context"])
    data = first_data(seen[n])
    assert data["pytanie"] == "A w tydzień?"
    (turn,) = data["poprzednie"]
    assert turn["pytanie"] == Q["question"]
    assert NUMBER_MASK in turn["odpowiedz"]
    assert not any(ch.isdigit() for ch in turn["odpowiedz"])
    blob = json.dumps([(q.system, q.messages) for q in seen], ensure_ascii=False)
    for secret in (ad.ALICE, A["Authorization"].split()[1], first["context"], "@"):
        assert secret not in blob
    assert second["context"]
    assert second["context"] != first["context"]


def test_foreign_tampered_or_expired_token_is_ignored() -> None:
    seen: list[Request] = []
    now = Clock()
    c = client(seen, now=now)
    token = ask(c, A)["context"]
    flipped = token[:-2] + ("A" if token[-2] != "A" else "B") + token[-1]
    for headers, ctx in ((B, token), (A, flipped)):
        n = len(seen)
        assert ask(c, headers, ctx)["status"] == "answered"
        assert "poprzednie" not in first_data(seen[n])
    now.t += 30 * 60
    n = len(seen)
    ask(c, A, token)
    assert "poprzednie" not in first_data(seen[n])


def test_bad_context_format_gives_422() -> None:
    c = client([])
    for bad in ("x", "a.b", "a." + "!" * 43, "a." + "A" * 43 + "=", "a" * 1901):
        r = c.post("/v1/chat", json={**Q, "context": bad}, headers=A)
        assert r.status_code == 422, bad


def test_at_most_three_turns() -> None:
    seen: list[Request] = []
    c = client(seen)
    ctx = None
    for _ in range(5):
        ctx = ask(c, A, ctx)["context"]
    n = len(seen)
    ask(c, A, ctx)
    assert len(first_data(seen[n])["poprzednie"]) == 3


def test_memory_off_with_current_prompt() -> None:
    seen: list[Request] = []
    c = client(seen, memory=load_config().role("chat").prompt_version >= MEMORY_PROMPT)
    if load_config().role("chat").prompt_version >= MEMORY_PROMPT:
        return  # po ewaluacji v8 pamięć jest włączona; ten przypadek sprawdzają testy wyżej
    first = ask(c, A)
    assert first["context"] is None
    forged = MemorySeal(KEY, Clock()).seal(ad.ALICE, [])
    ask(c, A, forged or "a." + "A" * 43)
    assert all(
        "poprzednie" not in first_data(q) for q in seen if isinstance(q.messages[0]["content"], str)
    )


def test_longest_question_and_token_fit_body_limit() -> None:
    """Pytanie z 500 znakami 4-bajtowymi w UTF-8 i token najdłuższej historii mieszczą się
    w limicie ciała zapytania API (inaczej 413 zamiast pamięci; recenzja E10-11, ustalenie 7).
    Klient kodujący JSON z `\\uXXXX` może go przekroczyć (znane ograniczenie)."""
    from goatcash.http_api.limits import MAX_BODY_BYTES  # noqa: PLC0415
    from goatcash.http_api.schemas import ChatQuestion  # noqa: PLC0415
    from goatcash.llm.api import MEMORY_TOKEN_MAX, Turn  # noqa: PLC0415

    limit = next(
        m.max_length
        for m in ChatQuestion.model_fields["context"].metadata
        if hasattr(m, "max_length")
    )
    assert limit == MEMORY_TOKEN_MAX
    big = [Turn("ż" * 500, "ą" * 400) for _ in range(3)]
    token = MemorySeal(KEY, Clock()).seal(ad.ALICE, big)
    assert token is not None
    assert len(token) <= MEMORY_TOKEN_MAX
    for ch in ("ż", "€", "😀"):
        body = json.dumps({"question": ch * 500, "context": token}, ensure_ascii=False)
        assert len(body.encode()) < MAX_BODY_BYTES, ch
    body = json.dumps({"question": "ż" * 500, "context": token}, ensure_ascii=False)
    r = client([]).post(
        "/v1/chat", content=body.encode(), headers={**A, "content-type": "application/json"}
    )
    assert r.status_code == 200, r.text


def test_declined_answer_adds_no_turn() -> None:
    seen: list[Request] = []
    token = ask(client(seen), A)["context"]

    def declined(request: Request) -> Completion:
        reply: dict[str, Any] = {"answer": "Poza zakresem.", "evidence": [], "declined": True}
        return text_completion(json.dumps(reply, ensure_ascii=False))

    c = client(seen, respond=declined)
    r = c.post("/v1/chat", json={"question": "Jaki film?", "context": token}, headers=A)
    body = r.json()
    assert body["status"] == "declined"
    s = MemorySeal(KEY, Clock())
    assert s.open(ad.ALICE, body["context"]) == s.open(ad.ALICE, token)
    assert len(s.open(ad.ALICE, token)) == 1


def test_seal_ignored_without_memory() -> None:
    """Pieczęć ustawiona przy prompcie bez pola `poprzednie`: `context` null, historia nie
    trafia do modelu (warunek `chat.memory` w warstwie HTTP)."""
    seen: list[Request] = []
    token = ask(client(seen), A)["context"]
    seen.clear()
    body = ask(client(seen, memory=False), A, token)
    assert body["context"] is None
    assert "poprzednie" not in first_data(seen[0])
