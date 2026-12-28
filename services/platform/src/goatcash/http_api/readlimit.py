"""Limit odczytu na całym API z nagłówkami `RateLimit-*` (pełny E6, punkt 5 karty; rozmowa 02).

Czysty middleware ASGI **przed** cache odpowiedzi: odpowiedź z cache też jest liczona i ma
nagłówki. Obejmuje `GET` i `HEAD` pod `/v1/` poza `/v1/health` (sprawdzenia zdrowia
kontenerów i monitoringu); zapisy mają własne limity akcji (`auth.LIMITS`: czat, generator,
backtest, konto), więc nie liczą się podwójnie.

Licznik per IP (i per sieć IPv6 /48) z adresu klienta od Caddy (`auth.client_ip`). Zapytanie
**bez** nagłówka adresu klienta nie jest limitowane: z internetu przychodzi wyłącznie przez
Caddy, który zawsze go ustawia, więc brak nagłówka oznacza zapytanie z sieci wewnętrznej
(panel renderujący stronę bez zapytania przeglądarki, sprawdzenia zdrowia). Inaczej niż przy
zapisach (503 przy wymaganym adresie): odczyt nie może zepsuć strony panelu. Valkey niedostępny:
bez limitu (fail-open), jak backtest; dane rynkowe są publiczne i tanie dzięki cache.

Odmowa: 429 w formacie RFC 9457 z `RateLimit-Policy`, `RateLimit` i `Retry-After`.
"""

from __future__ import annotations

import ipaddress
import logging
from typing import Any

import anyio
import anyio.to_thread
import redis
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from goatcash.http_api.auth import CLIENT_IP_HEADER, LIMITS
from goatcash.http_api.errors import TITLES, problem
from goatcash.http_api.schemas import Problem
from goatcash.users.api import Decision, RateLimitStore, Rule, check, headers, net_subject

log = logging.getLogger("goatcash.api.readlimit")
EXEMPT = frozenset({"/v1/health"})
# Własna pula wątków licznika (profil beta10 rozmowy 09, 25.12.2026): we wspólnej puli anyio
# (40 wątków) sprawdzenie limitu czekało za wątkami endpointów zablokowanymi na bazie, więc nawet
# odpowiedź z cache stała w kolejce. Licznik to jedno krótkie wywołanie Valkey z limitem gniazda.
LIMITER_THREADS = 16


def _threads(scope: Scope) -> anyio.CapacityLimiter:
    """Limiter aplikacji, tworzony leniwie w jej pętli zdarzeń (jeden na aplikację)."""
    state = scope["app"].state
    found: anyio.CapacityLimiter | None = getattr(state, "readlimit_threads", None)
    if found is None:
        found = anyio.CapacityLimiter(LIMITER_THREADS)
        state.readlimit_threads = found
    return found


def _client_ip(scope: Scope) -> str | None:
    for name, value in scope.get("headers", []):
        if name == CLIENT_IP_HEADER.encode():
            try:
                return str(ipaddress.ip_address(value.decode("latin-1").strip()))
            except ValueError:
                return None
    return None


def limited(scope: Scope) -> bool:
    """Czy zapytanie podlega limitowi odczytu."""
    path = str(scope.get("path", ""))
    return (
        scope["type"] == "http"
        and scope.get("method") in ("GET", "HEAD")
        and path.startswith("/v1/")
        and path not in EXEMPT
    )


class ReadLimit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    def _decide(self, scope: Scope, ip: str) -> Decision | None:
        app_state = scope["app"].state
        store: RateLimitStore | None = getattr(app_state, "ratelimit", None)
        if store is None:
            return None
        rules: list[tuple[Rule, str]] = [(r, ip) for r in LIMITS["read"] if r.scope == "ip"]
        if net_subject(ip) is not None:
            rules += [(r, ip) for r in LIMITS["read"] if r.scope == "net"]
        now_ms = int(app_state.clock().timestamp() * 1000)
        try:
            return check(store, rules, now_ms)
        except redis.RedisError as exc:
            log.warning("Valkey limitów niedostępny (odczyt bez limitu): %s", type(exc).__name__)
            return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not limited(scope):
            await self.app(scope, receive, send)
            return
        ip = _client_ip(scope)
        decision = (
            None
            if ip is None
            else await anyio.to_thread.run_sync(self._decide, scope, ip, limiter=_threads(scope))
        )
        if decision is None:
            await self.app(scope, receive, send)
            return
        found = headers(decision)
        if not decision.allowed:
            minutes = max(1, -(-decision.retry_after_s // 60))
            detail = f"Limit zapytań wyczerpany. Spróbuj ponownie za {minutes} min."
            await problem(429, detail, found)(scope, receive, send)
            return

        async def with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                raw = list(message.get("headers", []))
                # limit akcji ustawiony przez endpoint ma pierwszeństwo (bardziej szczegółowy)
                present = {k.lower() for k, _ in raw}
                for name, value in found.items():
                    if name.lower().encode() not in present:
                        raw.append((name.lower().encode(), value.encode()))
                message = {**message, "headers": raw}
            await send(message)

        await self.app(scope, receive, with_headers)


def document(spec: dict[str, Any]) -> dict[str, Any]:
    """Odpowiedź 429 w OpenAPI każdej operacji `GET` objętej limitem odczytu (kontrakt zgodny
    z zachowaniem: Schemathesis sprawdza udokumentowane kody)."""
    ref = {"$ref": "#/components/schemas/Problem"}
    spec.setdefault("components", {}).setdefault("schemas", {}).setdefault(
        "Problem", Problem.model_json_schema(ref_template="#/components/schemas/{model}")
    )
    for path, ops in spec.get("paths", {}).items():
        full = path if path.startswith("/v1/") else f"/v1{path}"
        if full in EXEMPT or "get" not in ops:
            continue
        ops["get"].setdefault("responses", {}).setdefault(
            "429",
            {"description": TITLES[429], "content": {"application/json": {"schema": ref}}},
        )
    return spec
