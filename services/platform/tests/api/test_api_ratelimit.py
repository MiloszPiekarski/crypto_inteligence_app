"""Limity okna przesuwnego na prawdziwym Valkey (G6p2, `make auth-limits-test`, marker `db`).

- backtest: per IP (gość) i per użytkownik + per IP (z tokenem); przekroczenie = 429 RFC 9457
  z `Retry-After`, `RateLimit-Policy` i `RateLimit` (draft IETF, pola strukturalne);
  odpowiedź 200 ma nagłówki z pozostałą liczbą;
- odrzucone zapytanie nie zużywa limitu w żadnej regule (A z wyczerpanym limitem per
  użytkownik nie zjada limitu IP innym osobom z tego adresu);
- okno przesuwne: po upływie okna od najstarszego wpisu miejsce wraca (zegar aplikacji);
- IPv6: limit na prefiks /64; nagłówek `X-GoatCash-Client-IP` z niepoprawną wartością
  nie daje nowego licznika (adres połączenia);
- czat i generator (reguły z `auth.LIMITS`) przez `apply_limit`: zalogowany wymagany,
  Valkey niedostępny = 503 (bez limitu nie wołamy płatnego modelu), backtest wtedy bez
  limitu (fail-open, ma własny limit równoległości);
- IPv6: dodatkowa reguła `net` na prefiks /48 (recenzja B, ustalenie 6);
- usunięcie konta **nie** kasuje liczników (pętla „limit → usuń konto” tym samym tokenem
  nie odnawia limitu; recenzja B, ustalenie 3); klucze bez identyfikatora i adresu wprost;
- `require_client_ip` (staging): brak nagłówka adresu klienta = 503, nie wspólny licznik
  (recenzja B, ustalenie 5); zapisy konta mają limit (`account`, ustalenie 8);
- równoległe zapytania: dokładnie `limit` przechodzi (atomowość skryptu Lua).
Lokalnie bez Dockera: `GOATCASH_TEST_VALKEY_URL`.
"""

from __future__ import annotations

import os
import re
import threading
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any, cast

import auth_data as ad
import pytest
import redis
from api_data import clock
from fastapi import FastAPI, Request, Response
from testcontainers.community.redis import RedisContainer

from goatcash.http_api import auth
from goatcash.users.api import Action, RateLimitStore, Rule, check, headers, user_keys

pytestmark = pytest.mark.db

VALKEY_IMAGE = (
    "valkey/valkey:9.0.8-alpine"
    "@sha256:139d21c97b1a956e42e29b1e4ede4752a6ff52d1a0db9ef0ff4954a570f23976"
)
KEYS = ad.Keys("k1")
BT_IP = next(r for r in auth.LIMITS["backtest"] if r.scope == "ip")
BT_USER = next(r for r in auth.LIMITS["backtest"] if r.scope == "user")
BODY: dict[str, Any] = {
    "asset_id": str(ad.ASSETS[0]),
    "start": "2026-01-05T00:00:00Z",
    "end": "2026-01-06T00:00:00Z",
    "strategy": {"type": "buy_and_hold"},
}
POLICY_RE = re.compile(r'^"[a-z]+-(user|ip)";q=\d+;w=\d+(, "[a-z]+-(user|ip)";q=\d+;w=\d+)*$')
STATE_RE = re.compile(r'^"[a-z]+-(user|ip)";r=\d+;t=\d+(, "[a-z]+-(user|ip)";r=\d+;t=\d+)*$')


@pytest.fixture(scope="module")
def valkey_url() -> Iterator[str]:
    if url := os.environ.get("GOATCASH_TEST_VALKEY_URL"):
        yield url
        return
    with RedisContainer(VALKEY_IMAGE) as container:
        host = container.get_container_host_ip()
        yield f"redis://{host}:{container.get_exposed_port(6379)}/0"


@pytest.fixture
def valkey(valkey_url: str) -> RateLimitStore:
    client = redis.Redis.from_url(valkey_url)  # pyright: ignore[reportUnknownMemberType]
    client.flushdb()  # pyright: ignore[reportUnknownMemberType]
    return cast(RateLimitStore, client)


class Clock:
    def __init__(self) -> None:
        self.now = clock()

    def __call__(self) -> datetime:
        return self.now


def make_app(store: RateLimitStore | None, now: Clock | None = None) -> FastAPI:
    app = ad.app(ad.JwksSource([KEYS]), ratelimit=store)
    app.state.clock = now or clock
    return app


def post(client: ad.Api, ip: str, token: str | None = None) -> Any:
    headers = {auth.CLIENT_IP_HEADER: ip}
    if token is not None:
        headers |= ad.bearer(token)
    return client.post("/v1/backtests", json=BODY, headers=headers)


def test_guest_backtest_limit_per_ip(valkey: RateLimitStore) -> None:
    client = ad.Api(make_app(valkey))
    for i in range(BT_IP.limit):
        r = post(client, "203.0.113.7")
        assert r.status_code == 200, (i, r.text)
        assert POLICY_RE.match(r.headers["ratelimit-policy"])
        assert r.headers["ratelimit"] == f'"backtest-ip";r={BT_IP.limit - i - 1};t={BT_IP.window_s}'
    r = post(client, "203.0.113.7")
    assert r.status_code == 429
    assert r.headers["content-type"] == "application/problem+json"
    assert r.json()["title"] == "Za dużo zapytań"
    assert int(r.headers["retry-after"]) == BT_IP.window_s
    assert STATE_RE.match(r.headers["ratelimit"])
    assert '"backtest-ip";r=0' in r.headers["ratelimit"]
    assert post(client, "203.0.113.8").status_code == 200  # inny adres: osobny licznik


def test_logged_in_backtest_counts_user_and_ip(valkey: RateLimitStore) -> None:
    client = ad.Api(make_app(valkey))
    r = post(client, "198.51.100.1", ad.token(KEYS, ad.ALICE))
    assert r.status_code == 200
    assert r.headers["ratelimit-policy"] == (
        f'"backtest-user";q={BT_USER.limit};w={BT_USER.window_s}, '
        f'"backtest-ip";q={BT_IP.limit};w={BT_IP.window_s}'
    )
    # Ten sam użytkownik z innych adresów: limit per użytkownik wspólny.
    for i in range(BT_USER.limit - 1):
        assert (
            post(client, f"198.51.100.{(i % 200) + 2}", ad.token(KEYS, ad.ALICE)).status_code == 200
        )
    r = post(client, "198.51.100.250", ad.token(KEYS, ad.ALICE))
    assert r.status_code == 429
    assert '"backtest-user";r=0' in r.headers["ratelimit"]
    # Odrzucone zapytanie A nie zużyło limitu IP: B z tego adresu ma pełny limit IP.
    r = post(client, "198.51.100.250", ad.token(KEYS, ad.BOB))
    assert r.status_code == 200
    assert f'"backtest-ip";r={BT_IP.limit - 1}' in r.headers["ratelimit"]


def test_window_slides_with_clock(valkey: RateLimitStore) -> None:
    now = Clock()
    client = ad.Api(make_app(valkey, now))
    for _ in range(BT_IP.limit):
        assert post(client, "192.0.2.1").status_code == 200
        now.now += timedelta(seconds=10)
    blocked = post(client, "192.0.2.1")
    assert blocked.status_code == 429
    wait = int(blocked.headers["retry-after"])
    assert wait == BT_IP.window_s - 10 * BT_IP.limit
    now.now += timedelta(seconds=wait - 1)
    assert post(client, "192.0.2.1").status_code == 429
    now.now += timedelta(seconds=1)
    assert post(client, "192.0.2.1").status_code == 200


def test_ipv6_is_limited_per_64(valkey: RateLimitStore) -> None:
    client = ad.Api(make_app(valkey))
    for i in range(BT_IP.limit):
        assert post(client, f"2001:db8:1:2::{i + 1:x}").status_code == 200
    assert post(client, "2001:db8:1:2:ffff::1").status_code == 429
    assert post(client, "2001:db8:1:3::1").status_code == 200


def test_bad_client_ip_header_falls_back_to_connection(valkey: RateLimitStore) -> None:
    client = ad.Api(make_app(valkey))
    for i in range(BT_IP.limit):
        assert post(client, f"nie-adres-{i}").status_code == 200
    assert post(client, "jeszcze-inny").status_code == 429


def test_parallel_requests_never_exceed_limit(valkey: RateLimitStore) -> None:
    rule = Rule("chat", "user", 25, 3600)
    results: list[bool] = []
    lock = threading.Lock()

    def worker() -> None:
        for _ in range(10):
            d = check(valkey, [(rule, ad.ALICE)], int(clock().timestamp() * 1000))
            with lock:
                results.append(d.allowed)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(results) == rule.limit
    assert len(results) == 80


def _probe_app(store: RateLimitStore | None, action: Action) -> ad.Api:
    app = ad.app(ad.JwksSource([KEYS]), ratelimit=store)

    @app.post("/v1/probe")
    def probe(request: Request, response: Response, user: auth.CurrentUser) -> dict[str, str]:
        auth.apply_limit(request, response, action, user)
        return {"ok": "tak"}

    return ad.Api(app)


@pytest.mark.parametrize("action", ["chat", "generator"])
def test_chat_and_generator_limits(valkey: RateLimitStore, action: Action) -> None:
    client = _probe_app(valkey, action)
    user_rule = next(r for r in auth.LIMITS[action] if r.scope == "user")
    headers = ad.bearer(ad.token(KEYS, ad.ALICE)) | {auth.CLIENT_IP_HEADER: "203.0.113.50"}
    for _ in range(user_rule.limit):
        assert client.post("/v1/probe", headers=headers).status_code == 200
    r = client.post("/v1/probe", headers=headers)
    assert r.status_code == 429
    assert f'"{action}-user";r=0' in r.headers["ratelimit"]
    assert "retry-after" in r.headers
    assert client.post("/v1/probe").status_code == 401


@pytest.mark.parametrize("action", ["chat", "generator"])
def test_chat_and_generator_fail_closed_without_valkey(action: Action) -> None:
    down = cast(RateLimitStore, redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2))
    for store in (None, down):
        client = _probe_app(store, action)
        r = client.post("/v1/probe", headers=ad.bearer(ad.token(KEYS, ad.ALICE)))
        assert r.status_code == 503, store
        assert r.json()["detail"] == auth.LIMITS_DOWN


def test_backtest_fails_open_without_valkey() -> None:
    down = cast(RateLimitStore, redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2))
    client = ad.Api(make_app(down))
    r = post(client, "203.0.113.9")
    assert r.status_code == 200
    assert "ratelimit" not in r.headers


def test_account_writes_fail_open_without_valkey() -> None:
    """Audyt końcowy rozszerzenia (K3): zapisy konta (obserwowane, strategie) przy
    braku albo awarii Valkey przechodzą bez nagłówków limitu (ADR-0004 „Zmiany” pkt 6), a czat
    i generator są zamknięte (test wyżej); zbiór akcji otwartych jest jawny."""
    # `read`: limit odczytu na całym API (pełny E6) też otwarty (test_api_readlimit.py)
    assert frozenset({"backtest", "account", "read"}) == auth.FAIL_OPEN
    down = cast(RateLimitStore, redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2))
    for store in (None, down):
        client = _probe_app(store, "account")
        r = client.post("/v1/probe", headers=ad.bearer(ad.token(KEYS, ad.ALICE)))
        assert r.status_code == 200, store
        assert "ratelimit" not in r.headers


def test_account_deletion_keeps_counters(valkey: RateLimitStore) -> None:
    """PoC recenzji B (ustalenie 3): wcześniej usunięcie konta kasowało liczniki, więc ten sam
    token (ważny do 15 min) dostawał nowy limit czatu po każdym `DELETE /v1/me`."""
    client = _probe_app(valkey, "chat")
    rule = next(r for r in auth.LIMITS["chat"] if r.scope == "user")
    token = ad.bearer(ad.token(KEYS, ad.ALICE))
    accepted = 0
    for _ in range(3):
        for i in range(rule.limit + 5):
            h = token | {auth.CLIENT_IP_HEADER: f"198.18.{i}.1"}
            accepted += client.post("/v1/probe", headers=h).status_code == 200
        client.delete("/v1/me", headers=token)
    assert accepted == rule.limit
    raw = cast(redis.Redis, valkey)
    assert raw.exists(*user_keys(ad.ALICE)) >= 1
    for k in cast(list[bytes], raw.keys("rl:*")):  # pyright: ignore[reportUnknownMemberType]
        assert ad.ALICE.encode() not in k
        assert b"198.18" not in k


def test_ipv6_net_48_limits_many_64s(valkey: RateLimitStore) -> None:
    client = ad.Api(make_app(valkey))
    net = next(r for r in auth.LIMITS["backtest"] if r.scope == "net")
    for i in range(net.limit):
        assert post(client, f"2001:db8:7:{i:x}::1").status_code == 200, i
    r = post(client, "2001:db8:7:ffff::1")
    assert r.status_code == 429
    assert '"backtest-net";r=0' in r.headers["ratelimit"]
    assert post(client, "2001:db8:8::1").status_code == 200  # inna sieć /48
    assert "backtest-net" not in post(client, "203.0.113.77").headers["ratelimit-policy"]


def test_required_client_ip_header_missing_is_503(valkey: RateLimitStore) -> None:
    app = make_app(valkey)
    app.state.require_client_ip = True
    client = ad.Api(app)
    r = client.post("/v1/backtests", json=BODY)
    assert r.status_code == 503
    assert r.json()["detail"] == auth.CLIENT_IP_MISSING
    assert post(client, "nie-adres").status_code == 503
    assert post(client, "203.0.113.5").status_code == 200


def test_account_writes_are_limited(valkey: RateLimitStore) -> None:
    client = ad.Api(make_app(valkey))
    rule = next(r for r in auth.LIMITS["account"] if r.scope == "user")
    h = ad.bearer(ad.token(KEYS, ad.ALICE)) | {auth.CLIENT_IP_HEADER: "203.0.113.60"}
    for _ in range(rule.limit):
        assert client.put("/v1/me/watchlist", json={"assets": []}, headers=h).status_code == 200
    r = client.put("/v1/me/watchlist", json={"assets": []}, headers=h)
    assert r.status_code == 429
    assert client.get("/v1/me/watchlist", headers=h).status_code == 200  # odczyt bez limitu


def test_brain_requests_are_limited(valkey: RateLimitStore) -> None:
    accounts = ad.store()
    ad.make_admin(accounts)
    desk = ad.FakeDesk()
    app = ad.app(ad.JwksSource([KEYS]), accounts=accounts, ratelimit=valkey, desk=desk)
    app.state.clock = clock
    client = ad.Api(app)
    rule = next(r for r in auth.LIMITS["account"] if r.scope == "user")
    h = ad.bearer(ad.token(KEYS, ad.ADMIN, amr="totp")) | {auth.CLIENT_IP_HEADER: "203.0.113.61"}
    codes = [
        client.post("/v1/admin/brain/requests", json={"kind": "stop"}, headers=h).status_code
        for _ in range(rule.limit + 1)
    ]
    assert codes == [202] * rule.limit + [429]
    assert len(desk.asked) == rule.limit


def test_retry_after_and_headers_from_decision(valkey: RateLimitStore) -> None:
    rule = Rule("generator", "ip", 1, 60)
    now = int(clock().timestamp() * 1000)
    assert check(valkey, [(rule, "10.0.0.1")], now).allowed
    d = check(valkey, [(rule, "10.0.0.1")], now + 1000)
    assert not d.allowed
    assert d.retry_after_s == 59
    h = headers(d)
    assert h["RateLimit-Policy"] == '"generator-ip";q=1;w=60'
    assert h["RateLimit"] == '"generator-ip";r=0;t=59'
    assert h["Retry-After"] == "59"
