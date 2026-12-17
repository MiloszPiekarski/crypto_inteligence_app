"""Limit odczytu na całym API (pełny E6, punkt 5 karty; rozmowa 02; `make auth-limits-test`).

- każdy `GET /v1/*` poza `/v1/health` (lista z OpenAPI) z adresem klienta od Caddy ma nagłówki
  `RateLimit-Policy` i `RateLimit`, także odpowiedź z cache odpowiedzi;
- po wyczerpaniu: 429 RFC 9457 z `Retry-After`, na każdej ścieżce (licznik wspólny per IP),
  z nagłówkami bezpieczeństwa; inny adres nie jest blokowany; IPv6 liczony per /64 i /48;
- bez nagłówka adresu (sieć wewnętrzna: panel z serwera, sprawdzenia zdrowia) i bez Valkey:
  bez limitu i bez nagłówków (strona nie może się zepsuć);
- `/v1/health` i zapisy (własne limity akcji) nie są liczone;
- OpenAPI dokumentuje 429 każdej objętej operacji `GET`.
"""

from __future__ import annotations

import re
from typing import Any

import auth_data as ad
import pytest
import redis
from test_api_chat import MemoryLimits

from goatcash.http_api import auth, readlimit

KEYS = ad.Keys("k1")
READ_IP = next(r for r in auth.LIMITS["read"] if r.scope == "ip")
IP = {auth.CLIENT_IP_HEADER: "203.0.113.7"}


def client(store: MemoryLimits | None) -> ad.Api:
    return ad.Api(ad.app(ad.JwksSource([KEYS]), ratelimit=store))


def get_paths(c: ad.Api) -> list[str]:
    spec: dict[str, Any] = c.app.openapi()
    out: list[str] = []
    for path, ops in spec["paths"].items():
        if "get" in ops and path not in readlimit.EXEMPT:
            out.append(
                re.sub(r"\{asset_id\}", str(ad.ASSETS[0]), re.sub(r"\{[a-z_]+\}", "x", path))
                if "{asset_id}" in path
                else re.sub(r"\{[a-z_]+\}", "x", path)
            )
    return out


def test_every_get_has_ratelimit_headers() -> None:
    c = client(MemoryLimits())
    paths = get_paths(c)
    assert len(paths) > 15
    for i, path in enumerate(paths):
        r = c.get(path, headers=IP)
        assert r.status_code != 429, path
        assert (
            r.headers["RateLimit-Policy"] == f'"read-ip";q={READ_IP.limit};w={READ_IP.window_s}'
        ), path
        assert r.headers["RateLimit"].startswith(f'"read-ip";r={READ_IP.limit - i - 1};'), path


def test_exhausted_limit_is_429_everywhere_for_that_ip_only() -> None:
    store = MemoryLimits()
    c = client(store)
    for _ in range(READ_IP.limit):
        assert c.get("/v1/assets", headers=IP).status_code == 200
    for path in get_paths(c):
        r = c.get(path, headers=IP)
        assert r.status_code == 429, path
        assert r.headers["content-type"] == "application/problem+json"
        assert int(r.headers["Retry-After"]) >= 1
        assert r.headers["RateLimit"].startswith('"read-ip";r=0;')
        assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert c.get("/v1/assets", headers={auth.CLIENT_IP_HEADER: "203.0.113.8"}).status_code == 200
    assert c.get("/v1/health", headers=IP).status_code == 200
    assert c.get("/v1/assets").status_code == 200  # sieć wewnętrzna bez nagłówka adresu
    body = {"asset_id": str(ad.ASSETS[0]), "strategy": {"type": "buy_and_hold"}}
    assert c.post("/v1/backtests", json=body, headers=IP).status_code != 429


def test_ipv6_counts_per_64_and_48() -> None:
    store = MemoryLimits()
    c = client(store)
    for i in range(READ_IP.limit):
        assert (
            c.get(
                "/v1/assets", headers={auth.CLIENT_IP_HEADER: f"2001:db8:1:1::{i + 1:x}"}
            ).status_code
            == 200
        )
    r = c.get("/v1/assets", headers={auth.CLIENT_IP_HEADER: "2001:db8:1:1::ffff"})
    assert r.status_code == 429
    r = c.get("/v1/assets", headers={auth.CLIENT_IP_HEADER: "2001:db8:1:2::1"})
    assert r.status_code == 200
    assert '"read-net"' in r.headers["RateLimit-Policy"]


@pytest.mark.parametrize("headers", [{}, {auth.CLIENT_IP_HEADER: "nie-adres"}])
def test_internal_requests_are_not_limited(headers: dict[str, str]) -> None:
    c = client(MemoryLimits())
    for _ in range(READ_IP.limit + 5):
        r = c.get("/v1/assets", headers=headers)
        assert r.status_code == 200
        assert "RateLimit" not in r.headers


def test_without_valkey_reads_work_without_headers() -> None:
    c = client(None)
    r = c.get("/v1/assets", headers=IP)
    assert r.status_code == 200
    assert "RateLimit" not in r.headers


class Broken:
    def eval(self, *_args: Any) -> object:
        raise redis.ConnectionError("valkey down")

    def delete(self, *_names: str) -> object:
        return 0


def test_valkey_error_fails_open() -> None:
    c = ad.Api(ad.app(ad.JwksSource([KEYS]), ratelimit=Broken()))  # type: ignore[arg-type]
    assert c.get("/v1/assets", headers=IP).status_code == 200


def test_action_limit_headers_take_precedence() -> None:
    """Endpoint z własnym limitem (zapis konta) zostawia swoje nagłówki."""
    c = client(MemoryLimits())
    a = ad.bearer(ad.token(KEYS, ad.ALICE))
    created = c.post("/v1/me/strategies", json=ad.strategy_body(), headers={**IP, **a}).json()
    r = c.get(f"/v1/me/strategies/{created['id']}", headers={**IP, **a})
    assert r.status_code == 200
    assert r.headers["RateLimit-Policy"].startswith('"account-user"')


def test_openapi_documents_429_on_limited_gets() -> None:
    spec: dict[str, Any] = client(None).app.openapi()
    for path, ops in spec["paths"].items():
        if "get" not in ops:
            continue
        documented = "429" in ops["get"]["responses"]
        assert documented == (path not in readlimit.EXEMPT), path
