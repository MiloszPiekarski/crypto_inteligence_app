"""`POST /v1/chat` (G10p `llm-chat-eval`, G6p2 limity; ADR-0009 pkt 7, 10–13).

Bez prawdziwego modelu (atrapa dostawcy) i bez Valkey (licznik limitów w pamięci z tą samą
semantyką odpowiedzi co skrypt Lua: dla każdej reguły `ok`, `count`, `oldest`). Sprawdzamy:
tylko zalogowani (401 bez tokenu), limit dzienny per użytkownik (429 z nagłówkami
`RateLimit-*`), odpowiedź z krokami, dowodami i informacją o braku porady, brak danych konta
w żądaniach do modelu, komunikat zamiast 500 przy awarii modelu, narzędzia i braku klucza.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import auth_data as ad
from api_data import (
    NAMES,
    QUOTE,
    START_MS,
    assessment_cases,
    assessments,
    backtest_data,
    clock,
    reader,
)

from goatcash.agents.api import InMemoryAnalysisReader
from goatcash.http_api import auth
from goatcash.http_api.app import create_app
from goatcash.http_api.assessment import DISCLAIMER
from goatcash.http_api.chat import ApiSources, new_chat
from goatcash.llm.api import (
    DECLINED_TEXT,
    UNAVAILABLE_TEXT,
    Completion,
    Gateway,
    MemoryGuard,
    ProviderError,
    QueueProvider,
    Request,
    declined_text,
    load_config,
    text_completion,
)
from goatcash.marketdata.api import load_universe

KEYS = ad.Keys("k1")
A = ad.bearer(ad.token(KEYS, ad.ALICE))
B = ad.bearer(ad.token(KEYS, ad.BOB))
CHAT_USER = next(r for r in auth.LIMITS["chat"] if r.scope == "user")


class MemoryLimits:
    """Licznik okna przesuwnego w pamięci (odpowiedź jak skrypt `users._impl.ratelimit`)."""

    def __init__(self) -> None:
        self.entries: dict[str, list[int]] = {}

    def eval(self, script: str, numkeys: int, *keys_and_args: str | int) -> object:
        keys = [str(k) for k in keys_and_args[:numkeys]]
        args = keys_and_args[numkeys:]
        now = int(args[0])
        rules = [(int(args[2 + 2 * i]), int(args[3 + 2 * i])) for i in range(numkeys)]
        live = [
            [t for t in self.entries.get(k, []) if t > now - window]
            for k, (window, _) in zip(keys, rules, strict=True)
        ]
        allowed = all(len(e) < limit for e, (_, limit) in zip(live, rules, strict=True))
        out: list[str] = []
        for k, e in zip(keys, live, strict=True):
            if allowed:
                e.append(now)
            self.entries[k] = e
            out += ["1" if allowed else "0", str(len(e)), str(min(e) if e else now)]
        return out

    def delete(self, *names: str) -> object:
        return 0


def analysis() -> InMemoryAnalysisReader:
    """Dowody, z których powstały oceny `api_data.assessments()` (odnośniki odpowiedzi)."""
    return InMemoryAnalysisReader([e for _, ev in assessment_cases() for e in ev], [], {})


def btc_model(seen: list[Request]) -> Callable[[Request], Completion]:
    """Model: ocena BTC narzędziem, potem odpowiedź z wyników (liczba i dowód z danych)."""

    def respond(request: Request) -> Completion:
        seen.append(request)
        last = request.messages[-1]["content"]
        if isinstance(last, str):  # pierwsze żądanie: tylko pytanie
            return Completion(
                (
                    {
                        "type": "tool_use",
                        "id": "t1",
                        "name": "ocena_aktywa",
                        "input": {"symbol": "BTC"},
                    },
                ),
                "tool_use",
                1500,
                40,
                "claude-haiku-5-5",
            )
        if last[0].get("is_error"):  # bez danych: liczba „z pamięci” modelu
            bad: dict[str, Any] = {
                "answer": "Bitcoin: szansa wzrostu 55%.",
                "evidence": [],
                "declined": False,
            }
            return text_completion(json.dumps(bad, ensure_ascii=False))
        result = json.loads(
            str(last[0]["content"]).removeprefix("<dane>\n").removesuffix("\n</dane>")
        )
        o = result["ocena"]
        p = str(o["szansa_wzrostu_proc"]).replace(".", ",")
        answer = {
            "answer": f"Bitcoin: szansa wzrostu {p}%, poziom ryzyka {o['poziom_ryzyka']}.",
            "evidence": [result["dowody"][0]["id"]],
            "declined": False,
        }
        return text_completion(json.dumps(answer, ensure_ascii=False))

    return respond


def client(provider: Any = None, limits: MemoryLimits | None = None) -> ad.Api:
    app = create_app(
        reader(),
        analysis_reader=analysis(),
        assessment_reader=assessments(),
        backtest_data=backtest_data(),
        clock=clock,
        verifier=ad.verifier(ad.JwksSource([KEYS])),
        accounts=ad.store(),
        ratelimit=limits if limits is not None else MemoryLimits(),
        chat_agent=new_chat(Gateway(provider, load_config(), MemoryGuard(), clock=clock)),
    )
    return ad.Api(app)


Q = {"question": "Jak wygląda ocena Bitcoina?"}


def test_chat_requires_login() -> None:
    c = client(QueueProvider(btc_model([])))
    r = c.post("/v1/chat", json=Q)
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"].startswith("Bearer")
    assert c.post("/v1/chat", json=Q, headers={"Authorization": "Bearer zly"}).status_code == 401


def test_answer_has_steps_evidence_and_disclaimer() -> None:
    seen: list[Request] = []
    r = client(QueueProvider(btc_model(seen))).post("/v1/chat", json=Q, headers=A)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "answered"
    assert body["source"] == "data"
    assert body["answer"].startswith("Bitcoin: szansa wzrostu")
    assert [(s["tool"], s["label"], s["args"], s["ok"]) for s in body["steps"]] == [
        ("ocena_aktywa", "Ocena aktywa", {"symbol": "BTC"}, True)
    ]
    btc = assessment_cases()[1][0].body
    assert [e["asset"] for e in body["evidence"]] == ["BTC"]
    assert {e["evidence_id"] for e in body["evidence"]} <= {str(x) for x in btc["evidence_ids"]}
    assert body["disclaimer"] == DISCLAIMER
    assert r.headers["RateLimit-Policy"]
    # do modelu: tylko pytanie i wyniki narzędzi, bez identyfikatora, e-maila i tokenu
    blob = json.dumps([(q.system, q.messages) for q in seen], ensure_ascii=False)
    for secret in (ad.ALICE, A["Authorization"].split()[1], "@"):
        assert secret not in blob


def test_daily_limit_per_user_gives_429_with_headers() -> None:
    limits = MemoryLimits()
    c = client(None, limits)
    for _ in range(CHAT_USER.limit):
        assert c.post("/v1/chat", json=Q, headers=A).status_code == 200
    r = c.post("/v1/chat", json=Q, headers=A)
    assert r.status_code == 429
    assert r.headers["Retry-After"]
    assert "RateLimit" in r.headers
    assert r.json()["status"] == 429  # RFC 9457
    # limit drugiego użytkownika z tego samego adresu jest osobny (do limitu IP)
    assert c.post("/v1/chat", json=Q, headers=B).status_code == 200


def test_no_key_gives_message_not_error() -> None:
    r = client(None).post("/v1/chat", json=Q, headers=A)
    assert r.status_code == 200
    assert r.json()["status"] == "unavailable"
    assert r.json()["answer"] == UNAVAILABLE_TEXT["disabled"]
    assert r.json()["disclaimer"] == DISCLAIMER


def test_provider_failure_and_bad_answers_give_message() -> None:
    for script in (
        [ProviderError("server")],
        [ProviderError("timeout")],
        [ProviderError("rate_limit")],
        [text_completion("Kup BTC!"), text_completion("Kup BTC!")],
    ):
        r = client(QueueProvider(list(script))).post("/v1/chat", json=Q, headers=A)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "unavailable"


def test_declined_question_shows_fixed_text() -> None:
    reply: dict[str, Any] = {"answer": "Nie doradzam.", "evidence": [], "declined": True}
    provider = QueueProvider([text_completion(json.dumps(reply))])
    r = client(provider).post("/v1/chat", json={"question": "Czy kupić BTC?"}, headers=A)
    assert r.json()["status"] == "declined"
    bases = [a.symbol for a in load_universe().bases]
    assert r.json()["answer"] == declined_text(bases)
    assert r.json()["answer"].startswith(DECLINED_TEXT)
    assert "Aktywa z danymi platformy: BTC, ETH" in r.json()["answer"]
    assert r.json()["source"] is None  # źródło tylko przy odpowiedzi (ADR-0009 (40))


def test_tool_error_does_not_give_500() -> None:
    class Broken(InMemoryAnalysisReader):
        def latest_evidence(self, asset: str, horizon: str | None) -> list[Any]:
            raise RuntimeError("baza niedostępna")

    seen: list[Request] = []
    app = client(QueueProvider(btc_model(seen))).app
    app.state.analysis = Broken([], [], {})
    r = ad.Api(app).post("/v1/chat", json=Q, headers=A)
    assert r.status_code == 200
    assert r.json()["steps"][0]["ok"] is False
    assert r.json()["status"] == "unavailable"  # odpowiedź bez danych narzędzia odrzucona
    assert r.json()["answer"] == UNAVAILABLE_TEXT["invalid"]


def test_question_validation() -> None:
    c = client(None)
    assert c.post("/v1/chat", json={"question": ""}, headers=A).status_code == 422
    assert c.post("/v1/chat", json={"question": "   "}, headers=A).status_code == 422
    assert c.post("/v1/chat", json={"question": "x" * 501}, headers=A).status_code == 422
    assert c.post("/v1/chat", json={"question": "a", "user": "x"}, headers=A).status_code == 422


def test_one_user_cannot_spend_whole_daily_budget() -> None:
    """Recenzja D, D5: konto ma dzienny limit kosztu (1/USER_SHARE budżetu roli czatu);
    po jego wyczerpaniu komunikat, a inny użytkownik nadal dostaje odpowiedzi."""
    from dataclasses import replace  # noqa: PLC0415

    from goatcash.llm.api import USER_SHARE  # noqa: PLC0415

    seen: list[Request] = []
    base = btc_model(seen)

    def expensive(request: Request) -> Completion:
        return replace(base(request), input_tokens=60_000)  # 6000 µUSD na żądanie

    c = client(QueueProvider(expensive))
    statuses: list[str] = []
    for _ in range(USER_SHARE + 1):
        r = c.post("/v1/chat", json=Q, headers=A)
        assert r.status_code == 200, r.text
        statuses.append(r.json()["status"])
        if statuses[-1] == "unavailable":
            assert r.json()["answer"] == UNAVAILABLE_TEXT["user_budget"]
            break
    assert statuses[0] == "answered"
    assert statuses[-1] == "unavailable"
    r = c.post("/v1/chat", json=Q, headers=B)
    assert r.json()["status"] == "answered"


def test_hourly_reads_only_candles_closed_before_now() -> None:
    """`historia_ceny` (R8): świece zamknięte do chwili zapytania, rosnąco, pełny limit także
    przy zegarze w środku danych (świece „z przyszłości” nie zjadają limitu)."""
    hour = 3_600_000
    now_ms = START_MS + 3 * 24 * hour + 30 * 60_000  # 30 min po początku świecy dnia 3
    now = datetime.fromtimestamp(now_ms / 1000, tz=UTC)
    src = ApiSources(reader(), None, None, now, NAMES, QUOTE)
    bars = src.hourly("BTC", 24)
    assert len(bars) == 25  # 24 h zmiany: 25 punktów
    assert [b.ts_ms for b in bars] == sorted(b.ts_ms for b in bars)
    assert bars[-1].ts_ms == START_MS + 3 * 24 * hour - hour  # ostatnia zamknięta
    assert all(b.ts_ms + hour <= now_ms for b in bars)


def test_general_knowledge_answer_has_source_general() -> None:
    """Wiedza ogólna (ADR-0009 „Zmiany” (40)): `source: general` w API, bez dowodów;
    odpowiedź z cyfrą odrzucona w całości (ponowna recenzja czat-zakres, N2: bez cięcia),
    pokazane jest ponowienie bez cyfr."""
    general: dict[str, Any] = {
        "answer": "Halving zmniejsza nagrodę dla górników Bitcoina. Zdarza się co 4 lata.",
        "evidence": [],
        "declined": False,
        "source": "general",
    }
    clean = {**general, "answer": "Halving zmniejsza nagrodę dla górników Bitcoina."}
    seen: list[str] = []

    def respond(request: Request) -> Any:
        seen.append(request.tool_choice)
        if len(seen) == 1:
            return Completion(
                blocks=({"type": "tool_use", "id": "t1", "name": "o_platformie", "input": {}},),
                stop_reason="tool_use",
                input_tokens=100,
                output_tokens=10,
                model="claude-haiku-5-5",
            )
        out = general if len(seen) == 2 else clean  # druga prośba: odpowiedź z cyfrą
        return text_completion(json.dumps(out, ensure_ascii=False))

    r = client(QueueProvider(respond)).post(
        "/v1/chat", json={"question": "Co to halving?"}, headers=A
    )
    body = r.json()
    assert (body["status"], body["source"]) == ("answered", "general"), body
    assert len(seen) == 3, seen  # narzędzie, odpowiedź z cyfrą, ponowienie
    assert body["answer"] == "Halving zmniejsza nagrodę dla górników Bitcoina."
    assert body["evidence"] == []
    assert [s["label"] for s in body["steps"]] == ["O platformie"]
