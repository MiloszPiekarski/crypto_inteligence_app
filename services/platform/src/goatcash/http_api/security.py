"""Nagłówki bezpieczeństwa i CORS (roadmapa E6, punkt 1; bramka G6p).

- Nagłówki dostaje **każda** odpowiedź: 2xx, błędy RFC 9457, odpowiedzi CORS (także
  odrzucone zapytania wstępne) i 500 z nieobsłużonego wyjątku. Dlatego middleware jest
  zewnętrzną warstwą i sam zamienia nieobsłużony wyjątek na 500 w formacie RFC 9457
  (domyślny `ServerErrorMiddleware` Starlette leży poza middleware aplikacji i zwróciłby
  odpowiedź bez nagłówków).
- API zwraca tylko JSON, więc CSP blokuje wszystko (`default-src 'none'`); strony
  dokumentacji (Swagger UI, ReDoc) są wyłączone, specyfikacja jest pod `/openapi.json`.
- CORS: tylko `https://app.goatcash.app`, bez ciasteczek (w ścieżce pracy nie ma kont);
  metody GET i od E11 POST (jedyny endpoint POST: `/v1/backtests`, bez skutków ubocznych
  i bez zapisu), nagłówek zapytania tylko `Content-Type` (JSON wymaga zapytania wstępnego).
  Zmiana zasady z E6: `docs/praca/api.md` (sekcja 5b, decyzja API-D8)
  i `docs/architektura/stride.md`.
"""

from __future__ import annotations

import logging
import os
import re

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from goatcash.http_api.errors import problem

# Adres panelu dla CORS i `Origin` WebSocketu `/v1/stream`: z `GOATCASH_APP_ORIGIN` (produkcja,
# rozmowa 10 ścieżki produktu), domyślnie staging. Tylko `https://host[:port]`, bez ścieżki
# i bez `*`: zła wartość zatrzymuje start api zamiast otwierać CORS.
APP_ORIGIN = "https://app.goatcash.app"
ENV_APP_ORIGIN = "GOATCASH_APP_ORIGIN"
MAX_PORT = 65535
_ORIGIN_RE = re.compile(
    r"https://[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+"
    r"(:(?P<port>[1-9][0-9]{0,4}))?"
)


def app_origin(value: str | None) -> str:
    """Adres panelu z wartości zmiennej (brak albo pusta: staging); zła wartość: ValueError."""
    if value is None or not value.strip():
        return APP_ORIGIN
    origin = value.strip()
    match = _ORIGIN_RE.fullmatch(origin)
    if match is None or int(match.group("port") or 1) > MAX_PORT:
        raise ValueError(f"{ENV_APP_ORIGIN}: oczekiwano https://host[:port] bez ścieżki")
    # przeglądarka wysyła `Origin` bez domyślnego portu: jawne :443 nie pasowałoby nigdy
    # (CORS i strumień po cichu wyłączone; audyt końcowy rozmowy 02, F4)
    return origin.removesuffix(":443")


def app_origin_from_env() -> str:
    return app_origin(os.environ.get(ENV_APP_ORIGIN))


SECURITY_HEADERS: dict[str, str] = {
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cross-Origin-Resource-Policy": "same-site",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
log = logging.getLogger("goatcash.api")


class SecurityHeaders:
    """Czysty middleware ASGI: dopisuje nagłówki do startu każdej odpowiedzi HTTP."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self._raw = [(k.lower().encode(), v.encode()) for k, v in SECURITY_HEADERS.items()]

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def send_with_headers(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                names = {k for k, _ in self._raw}
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() not in names]
                message["headers"] = headers + self._raw
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception:
            log.exception("nieobsłużony wyjątek w api")
            if started:
                raise
            await problem(500)(scope, receive, send_with_headers)


def install(app: FastAPI, origin: str = APP_ORIGIN) -> None:
    # Kolejność: ostatni dodany jest zewnętrzny, więc nagłówki obejmują też odpowiedzi CORS.
    app.state.app_origin = origin
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        allow_credentials=False,
        max_age=600,
    )
    app.add_middleware(SecurityHeaders)
