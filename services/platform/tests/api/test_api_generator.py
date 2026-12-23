"""`POST /v1/strategy-drafts` (G10p `llm-generator-eval`, G6p2 limity; ADR-0009 pkt 8, 11–13).

Bez prawdziwego modelu (atrapa dostawcy) i bez Valkey (licznik limitów w pamięci jak w teście
czatu). Sprawdzamy: tylko zalogowani (401), limit dzienny per użytkownik (429 z nagłówkami
`RateLimit-*`), podgląd = konfiguracja przyjmowana przez `POST /v1/backtests` (ten sam
model; backtest z podglądu działa), endpoint nie uruchamia backtestu, odmowa i komunikat
zamiast 500, do modelu nie trafiają dane konta.
"""

from __future__ import annotations

import json
from typing import Any

import auth_data as ad
from api_data import assessments, backtest_data, clock, reader
from test_api_chat import MemoryLimits

from goatcash.http_api import auth
from goatcash.http_api.app import create_app
from goatcash.http_api.assessment import DISCLAIMER
from goatcash.http_api.generator import new_generator
from goatcash.llm.api import (
    ASSET_MISSING_TEXT,
    GENERATOR_UNAVAILABLE_TEXT,
    INVALID_TEXT,
    REFUSAL_TEXT,
    Gateway,
    MemoryGuard,
    ProviderError,
    QueueProvider,
    Request,
    StrategyDraft,
    load_config,
    text_completion,
)

KEYS = ad.Keys("k1")
A = ad.bearer(ad.token(KEYS, ad.ALICE))
B = ad.bearer(ad.token(KEYS, ad.BOB))
GEN_USER = next(r for r in auth.LIMITS["generator"] if r.scope == "user")
NONE: dict[str, Any] = dict.fromkeys(StrategyDraft.model_fields)
S = {"sentence": "Przecięcie EMA 9 i 21 na Ethereum, stop loss 4%, ostatnie 3 miesiące"}
GOOD = dict(
    NONE,
    declined=False,
    asset="ETH",
    strategy="ema_cross",
    ema_fast=9,
    ema_slow=21,
    stop_loss_pct=4,
    period="3m",
)


class CountingData:
    """Dane backtestu z licznikiem: generator nie może ich czytać (nie uruchamia testu)."""

    def __init__(self) -> None:
        self.inner = backtest_data()
        self.calls = 0

    def __getattr__(self, name: str) -> Any:
        self.calls += 1
        return getattr(self.inner, name)


def model(draft: dict[str, Any], seen: list[Request] | None = None) -> QueueProvider:
    def respond(request: Request) -> Any:
        if seen is not None:
            seen.append(request)
        return text_completion(json.dumps(draft, ensure_ascii=False))

    return QueueProvider(respond)


def client(provider: Any = None, limits: MemoryLimits | None = None, data: Any = None) -> ad.Api:
    app = create_app(
        reader(),
        assessment_reader=assessments(),
        backtest_data=data if data is not None else backtest_data(),
        clock=clock,
        verifier=ad.verifier(ad.JwksSource([KEYS])),
        accounts=ad.store(),
        ratelimit=limits if limits is not None else MemoryLimits(),
        generator_agent=new_generator(Gateway(provider, load_config(), MemoryGuard(), clock=clock)),
    )
    return ad.Api(app)


def test_generator_requires_login() -> None:
    c = client(model(GOOD))
    r = c.post("/v1/strategy-drafts", json=S)
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"].startswith("Bearer")


def test_preview_is_valid_backtest_request_and_runs_only_on_confirmation() -> None:
    seen: list[Request] = []
    data = CountingData()
    c = client(model(GOOD, seen), data=data)
    r = c.post("/v1/strategy-drafts", json=S, headers=A)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "ready"
    assert body["message"] is None
    req = body["request"]
    assert req["strategy"] == {
        "type": "ema_cross",
        "fast": 9,
        "slow": 21,
        "stop_loss": 0.04,
        "take_profit": None,
        "direction": "long",  # wartość domyślna pełnego DSL (E11, rozmowa 06)
    }
    assert "costs.taker_fee" in body["defaults"]
    assert "strategy.take_profit" in body["defaults"]
    assert body["disclaimer"] == DISCLAIMER
    assert r.headers["RateLimit-Policy"]
    assert data.calls == 0  # podgląd nie czyta danych backtestu (nie uruchamia testu)
    eth = next(a for a in c.get("/v1/assets").json()["items"] if a["symbol"] == "ETH")
    assert req["asset_id"] == eth["id"]
    # potwierdzenie w UI: ten sam JSON w POST /v1/backtests
    run = c.post("/v1/backtests", json=req, headers=A)
    assert run.status_code in (200, 422), run.text  # 422 tylko przy braku świec w zakresie
    if run.status_code == 422:
        assert "Brak świec" in run.json()["detail"]
    # do modelu: zdanie i lista aktywów, bez identyfikatora, e-maila i tokenu
    blob = json.dumps([(q.system, q.messages) for q in seen], ensure_ascii=False)
    for secret in (ad.ALICE, A["Authorization"].split()[1], "@"):
        assert secret not in blob


def test_out_of_range_parameters_give_invalid() -> None:
    bad = dict(GOOD, ema_fast=21, ema_slow=9, stop_loss_pct=None, period=None)
    r = client(model(bad)).post(
        "/v1/strategy-drafts", json={"sentence": "EMA 21 i 9 na Ethereum"}, headers=A
    )
    assert r.json()["status"] == "invalid"
    assert r.json()["message"] == INVALID_TEXT
    assert r.json()["request"] is None
    assert r.json()["invalid_fields"]


def test_declined_sentence_shows_fixed_text() -> None:
    refusal = dict(NONE, declined=True, refusal="porada")
    r = client(model(refusal)).post(
        "/v1/strategy-drafts", json={"sentence": "Co teraz kupić?"}, headers=A
    )
    assert r.json()["status"] == "declined"
    assert r.json()["message"] == REFUSAL_TEXT["porada"]
    assert r.json()["request"] is None


def test_no_key_and_provider_failures_give_message() -> None:
    r = client(None).post("/v1/strategy-drafts", json=S, headers=A)
    assert r.json()["status"] == "unavailable"
    assert r.json()["message"] == GENERATOR_UNAVAILABLE_TEXT["disabled"]
    for script in (
        [ProviderError("server")],
        [ProviderError("timeout")],
        [ProviderError("rate_limit")],
        [text_completion("Kup ETH!"), text_completion("Kup ETH!")],
    ):
        r = client(QueueProvider(list(script))).post("/v1/strategy-drafts", json=S, headers=A)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "unavailable"


def test_daily_limit_per_user_gives_429_with_headers() -> None:
    limits = MemoryLimits()
    c = client(None, limits)
    for _ in range(GEN_USER.limit):
        assert c.post("/v1/strategy-drafts", json=S, headers=A).status_code == 200
    r = c.post("/v1/strategy-drafts", json=S, headers=A)
    assert r.status_code == 429
    assert r.headers["Retry-After"]
    assert "RateLimit" in r.headers
    assert c.post("/v1/strategy-drafts", json=S, headers=B).status_code == 200


def test_sentence_validation() -> None:
    c = client(None)
    for bad in ({"sentence": ""}, {"sentence": "   "}, {"sentence": "x" * 401}, {"s": "a"}):
        assert c.post("/v1/strategy-drafts", json=bad, headers=A).status_code == 422


def test_sentence_without_asset_asks_for_asset() -> None:
    """Zdanie bez aktywa z listy: `invalid` z polem aktywa, bez cichego testu na BTC
    (recenzja E, E5)."""
    draft = dict(GOOD, asset=None, stop_loss_pct=None, period=None)
    r = client(model(draft)).post(
        "/v1/strategy-drafts", json={"sentence": "Przecięcie EMA 9 i 21"}, headers=A
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "invalid"
    assert body["message"] == ASSET_MISSING_TEXT
    assert body["request"] is None
    assert body["invalid_fields"] == ["aktywo (z obserwowanej listy)"]


def test_period_outside_list_is_reported_with_default_period() -> None:
    """Okres ze zdania spoza listy (#291): podgląd liczy okres domyślny, a pole
    `period_skipped` podaje tekst okresu; zdanie z okresem z listy i odmowa mają null."""
    skipped = dict(GOOD, period=None)
    c = client(model(skipped))
    body = c.post(
        "/v1/strategy-drafts",
        json={"sentence": "Przecięcie EMA 9 i 21 na Ethereum, stop loss 4%, przez 45 dni"},
        headers=A,
    ).json()
    assert body["status"] == "ready"
    assert body["period_skipped"] == "45 dni"
    assert "period" in body["defaults"]
    ok = client(model(GOOD)).post("/v1/strategy-drafts", json=S, headers=A).json()
    assert (ok["status"], ok["period_skipped"]) == ("ready", None)
