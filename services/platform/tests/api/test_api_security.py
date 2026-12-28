"""Nagłówki bezpieczeństwa i CORS API v1 (E6, bramka G6p, `api-security`).

Nagłówki na każdej odpowiedzi: 200, błędy RFC 9457 (400, 404, 405, 422, 501, 503), 500
z nieobsłużonego wyjątku, odpowiedzi CORS (także odrzucone zapytanie wstępne). CORS
wyłącznie dla `https://app.goatcash.app`, GET i od E11 POST (jedyny endpoint POST:
`/v1/backtests`, obliczenie bez zapisu; testy w `test_api_backtests.py`), bez ciasteczek;
obce origin, podobne nazwy domen i `null` nie dostają `Access-Control-Allow-Origin`.
"""

from __future__ import annotations

from typing import Any, cast

import pytest
from api_data import Failing, reader
from fastapi.testclient import TestClient
from httpx import Response
from starlette.websockets import WebSocketDisconnect

from goatcash.http_api.app import create_app
from goatcash.http_api.security import (
    APP_ORIGIN,
    ENV_APP_ORIGIN,
    SECURITY_HEADERS,
    app_origin,
)
from goatcash.marketdata.api import asset_public_id

client = TestClient(create_app(reader()), raise_server_exceptions=False)
BTC = asset_public_id("BTC")
EXPECTED = {
    "strict-transport-security": "max-age=31536000; includeSubDomains",
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
    "content-security-policy": "default-src 'none'; frame-ancestors 'none'",
    "cross-origin-resource-policy": "same-site",
    "permissions-policy": "camera=(), microphone=(), geolocation=()",
}


def request(method: str, url: str, **kwargs: Any) -> Any:
    response = cast(Response, client.request(method, url, **kwargs))  # pyright: ignore[reportUnknownMemberType]
    return response


def assert_security_headers(response: Any) -> None:
    for name, value in EXPECTED.items():
        assert response.headers.get(name) == value, (name, response.status_code)
        assert len(response.headers.get_list(name)) == 1, name  # bez dublowania


def test_expected_headers_match_module() -> None:
    assert {k.lower(): v for k, v in SECURITY_HEADERS.items()} == EXPECTED


@pytest.mark.parametrize(
    ("method", "url", "status"),
    [
        ("GET", "/v1/health", 200),
        ("GET", "/v1/assets", 200),
        ("GET", f"/v1/assets/{BTC}/candles?timeframe=1d", 200),
        ("GET", "/v1/market/overview", 200),
        ("HEAD", "/v1/health", 405),
        ("GET", "/openapi.json", 200),
        ("GET", "/v1/assets?cursor=zzz", 400),
        ("GET", "/v1/nie-ma", 404),
        ("GET", "/docs", 404),
        ("GET", "/redoc", 404),
        ("POST", "/v1/assets", 405),
        ("DELETE", f"/v1/assets/{BTC}", 405),
        ("GET", f"/v1/assets/{BTC}/candles?timeframe=5m", 422),
        ("GET", f"/v1/assets/{BTC}/assessment?horizon=1d", 503),
        ("GET", "/v1/agents", 200),
        ("GET", "/v1/agents/trend/metrics", 503),
        ("GET", f"/v1/assets/{BTC}/evidence", 503),
    ],
)
def test_security_headers_on_every_response(method: str, url: str, status: int) -> None:
    response = request(method, url)
    assert response.status_code == status
    assert_security_headers(response)


def test_security_headers_on_503_and_unhandled_500() -> None:
    bare = TestClient(create_app(Failing(RuntimeError("x"))), raise_server_exceptions=False)
    response = cast(Response, bare.get("/v1/assets"))  # pyright: ignore[reportUnknownMemberType]
    assert response.status_code == 500
    assert response.headers["content-type"] == "application/problem+json"
    assert_security_headers(response)
    from psycopg import OperationalError  # noqa: PLC0415

    down = TestClient(create_app(Failing(OperationalError("x"))))
    response = cast(Response, down.get("/v1/market/overview"))  # pyright: ignore[reportUnknownMemberType]
    assert response.status_code == 503
    assert_security_headers(response)


def test_cors_allows_only_app_origin_for_reads() -> None:
    response = request("GET", "/v1/assets", headers={"Origin": APP_ORIGIN})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == APP_ORIGIN
    assert "access-control-allow-credentials" not in response.headers
    assert_security_headers(response)


def test_cors_preflight_allowed() -> None:
    response = request(
        "OPTIONS",
        "/v1/market/overview",
        headers={"Origin": APP_ORIGIN, "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == APP_ORIGIN
    methods = {m.strip() for m in response.headers["access-control-allow-methods"].split(",")}
    assert methods == {"GET", "POST"}  # POST od E11 (`/v1/backtests`); zasada w api.md
    assert response.headers["access-control-max-age"] == "600"
    assert_security_headers(response)


@pytest.mark.parametrize(
    "origin",
    [
        "https://evil.example",
        "http://app.goatcash.app",  # bez TLS
        "https://app.goatcash.app.evil.example",
        "https://evilapp.goatcash.app",
        "https://goatcash.app",
        "https://app.goatcash.app:8443",
        "null",
    ],
)
def test_cors_rejects_other_origins(origin: str) -> None:
    simple = request("GET", "/v1/assets", headers={"Origin": origin})
    assert simple.status_code == 200  # odpowiedź jest, ale przeglądarka jej nie odda stronie
    assert "access-control-allow-origin" not in simple.headers
    assert_security_headers(simple)
    preflight = request(
        "OPTIONS",
        "/v1/assets",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )
    assert preflight.status_code == 400
    assert "access-control-allow-origin" not in preflight.headers
    assert_security_headers(preflight)


@pytest.mark.parametrize("method", ["HEAD", "PUT", "DELETE", "PATCH"])
def test_cors_preflight_rejects_writes(method: str) -> None:
    response = request(
        "OPTIONS",
        "/v1/assets",
        headers={"Origin": APP_ORIGIN, "Access-Control-Request-Method": method},
    )
    assert response.status_code == 400
    assert_security_headers(response)


# Ścieżki z zapisem tylko dla zalogowanych (G6p2, G10p): wymagają nagłówka `Authorization`,
# którego CORS nie przepuszcza (allow_headers tylko Content-Type), więc panel woła je z serwera
# `web`, nie z przeglądarki; bez tokena 401 (test_api_account, test_api_chat, test_api_generator).
# `/v1/backtests/jobs`: kolejka backtestów tylko dla zalogowanych (E11-7, rozmowa 06)
AUTH_ONLY_WRITES = (
    "/v1/me",
    "/v1/chat",
    "/v1/strategy-drafts",
    "/v1/admin",
    "/v1/alerts",
    "/v1/backtests/jobs",
)
# Zapis bez logowania poza backtestem: wypisanie z e-maili jednym kliknięciem (E13, RFC 8058;
# klient poczty wysyła POST z serwera, bez CORS; token z linku, test_api_alerts.py).
# `/v1/backtests/csv` (rozmowa 06): to samo obliczenie co `/v1/backtests`, bez zapisu
ANONYMOUS_WRITES = ["/v1/alerts/unsubscribe", "/v1/backtests", "/v1/backtests/csv"]


def test_cors_post_allowed_but_only_backtests_has_post() -> None:
    """CORS w Starlette dotyczy całej aplikacji: zapytanie wstępne POST przechodzi dla każdej
    ścieżki, ale metody inne niż GET mają tylko `ANONYMOUS_WRITES` (anonimowo) i ścieżki tylko dla
    zalogowanych (`AUTH_ONLY_WRITES`); reszta: 405."""
    response = request(
        "OPTIONS",
        "/v1/assets",
        headers={"Origin": APP_ORIGIN, "Access-Control-Request-Method": "POST"},
    )
    assert response.status_code == 200
    spec: dict[str, Any] = create_app(reader()).openapi()
    paths: dict[str, dict[str, Any]] = spec["paths"]
    posts = sorted(p for p, ops in paths.items() if set(ops) - {"get"})
    anonymous = [p for p in posts if not p.startswith(AUTH_ONLY_WRITES) or p in ANONYMOUS_WRITES]
    assert anonymous == ANONYMOUS_WRITES
    assert set(spec["paths"]["/v1/backtests"]) == {"post"}
    assert set(spec["paths"]["/v1/backtests/csv"]) == {"post"}
    assert request("POST", "/v1/assets").status_code == 405
    # Authorization nie przechodzi przez CORS, więc przeglądarka nie wyśle tokena do tych ścieżek
    response = request(
        "OPTIONS",
        "/v1/chat",
        headers={
            "Origin": APP_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert response.status_code == 400


def test_cors_preflight_rejects_custom_headers() -> None:
    response = request(
        "OPTIONS",
        "/v1/assets",
        headers={
            "Origin": APP_ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert response.status_code == 400


# --- adres panelu z konfiguracji (produkcja, rozmowa 10; rozmowa 02, 21.12.2026) ------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, APP_ORIGIN),
        ("", APP_ORIGIN),
        ("  ", APP_ORIGIN),
        ("https://beta.goatcash.app", "https://beta.goatcash.app"),
        (" https://beta.goatcash.app ", "https://beta.goatcash.app"),
        ("https://panel.example.com:8443", "https://panel.example.com:8443"),
        ("https://beta.goatcash.app:443", "https://beta.goatcash.app"),
    ],
)
def test_app_origin_accepts_https_host(value: str | None, expected: str) -> None:
    assert app_origin(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "*",
        "http://beta.goatcash.app",
        "https://beta.goatcash.app/",
        "https://beta.goatcash.app/konto",
        "https://*.goatcash.app",
        "https://beta.goatcash.app,https://app.goatcash.app",
        "https://localhost",
        "https://BETA.goatcash.app",
        "https://beta.goatcash.app:99999x",
        "https://beta.goatcash.app:99999",
        "https://beta.goatcash.app:0",
        "https://beta.goatcash.app:0443",
        "null",
    ],
)
def test_app_origin_rejects_anything_else(value: str) -> None:
    with pytest.raises(ValueError, match=ENV_APP_ORIGIN):
        app_origin(value)


def test_cors_follows_configured_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_APP_ORIGIN, "https://beta.goatcash.app")
    beta = TestClient(create_app(reader()))
    ok = beta.get("/v1/assets", headers={"Origin": "https://beta.goatcash.app"})
    assert ok.headers["access-control-allow-origin"] == "https://beta.goatcash.app"
    # adres stagingu nie jest już dozwolony na produkcji (jedna wartość, bez listy)
    old = beta.get("/v1/assets", headers={"Origin": APP_ORIGIN})
    assert "access-control-allow-origin" not in old.headers
    monkeypatch.delenv(ENV_APP_ORIGIN)
    staging = TestClient(create_app(reader()))
    same = staging.get("/v1/assets", headers={"Origin": APP_ORIGIN})
    assert same.headers["access-control-allow-origin"] == APP_ORIGIN


def test_bad_origin_config_stops_start(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_APP_ORIGIN, "*")
    with pytest.raises(ValueError, match=ENV_APP_ORIGIN):
        create_app(reader())
    monkeypatch.delenv(ENV_APP_ORIGIN)
    # parametr przechodzi tę samą walidację (recenzja R3)
    with pytest.raises(ValueError, match=ENV_APP_ORIGIN):
        create_app(reader(), app_origin="https://*.goatcash.app")


def test_stream_origin_follows_configured_origin(tmp_path: Any) -> None:
    app = create_app(reader(), app_origin="https://beta.goatcash.app", brain_status_dir=tmp_path)
    ws_client = TestClient(app)
    ip = {"x-goatcash-client-ip": "198.51.100.90"}
    with ws_client.websocket_connect(
        "/v1/stream", headers={**ip, "origin": "https://beta.goatcash.app"}
    ) as ws:
        assert ws.receive_json()["type"] == "data-status"
    with (
        ws_client.websocket_connect("/v1/stream", headers={**ip, "origin": APP_ORIGIN}) as ws,
        pytest.raises(WebSocketDisconnect) as closed,
    ):
        ws.receive_json()
    assert closed.value.code == 1008
