"""Uwierzytelnianie i limity zapytań w API (rozszerzenie 07.12.2026, G6p2; ADR-0004).

- `current_user`: token `Authorization: Bearer <JWT>` z Better Auth (weryfikacja w
  `goatcash.users`); brak albo zły token = 401 z `WWW-Authenticate: Bearer`, bez powodu dla
  klienta (powód w logu na poziomie debug). Logowanie nieskonfigurowane (brak
  `GOATCASH_AUTH_JWKS_URL` i `GOATCASH_AUTH_ISSUER`) = 503; JWKS niedostępny i pusty cache = 503.
- `optional_user`: to samo dla endpointów publicznych z dodatkami dla zalogowanych (backtest):
  brak nagłówka = gość, zły token = 401 (zły token to błąd, nie gość).
- `require_owner`: jedyne miejsce sprawdzania własności zasobu (G6p2: 0 IDOR); cudzy albo
  nieistniejący zasób = ta sama odpowiedź 404 (bez wycieku, że identyfikator istnieje).
- `limited(action)`: okno przesuwne w Valkey per użytkownik i per IP (`goatcash.users`);
  odpowiedź ma `RateLimit-Policy` i `RateLimit`, odmowa 429 dodatkowo `Retry-After`.
  Valkey niedostępny: backtest bez limitu (ma własny limit równoległości), czat i generator
  503 (bez limitu nie wołamy płatnego dostawcy LLM).

Pełny E6 (rozmowa 02 ścieżki produktu):
- konto zablokowane przez administratora (`profiles.blocked_at`) dostaje 403 na każdym
  endpoincie z logowaniem (`current_user`, `optional_user`), także z ważnym tokenem;
- `require_role(...)`: rola z bazy (`profiles.role`), nie z tokena (ADR-0004 pkt 3); brak
  roli = 403 (endpointy administratora); rola `admin` działa tylko z sesji silnego logowania
  (`amr` w tokenie: TOTP, passkey, Google; ADR-0004 pkt 6, audyt 19.12.2026, A1), inaczej 403
  z prośbą o takie logowanie;
- limit odczytu `read` per IP na każdym `GET /v1/*` poza `/v1/health` (`readlimit.py`) dla
  zapytań z adresem klienta od Caddy; dane rynkowe, które panel pobiera z serwera bez tego
  nagłówka, są poza limitem (ochrona wejścia panelu: E15, recenzja 02 B, R5).

Adres klienta do limitu per IP: nagłówek `X-GoatCash-Client-IP`, który ustawia Caddy z
`CF-Connecting-IP` (Cloudflare nadpisuje ten nagłówek, a do serwera wpuszczany jest tylko ruch
z Cloudflare) i nadpisuje wartość przysłaną przez klienta; panel (`web`, wywołania z serwera)
przekazuje ten sam nagłówek z zapytania przeglądarki. Bez nagłówka: adres połączenia.
"""

from __future__ import annotations

import ipaddress
import logging
from collections.abc import Callable
from typing import Annotated, Protocol

import redis
from fastapi import Depends, HTTPException, Request, Response

from goatcash.users.api import (
    AccountStore,
    Action,
    Decision,
    Identity,
    InvalidTokenError,
    JwksUnavailableError,
    RateLimitStore,
    Rule,
    UnknownUserError,
    Verifier,
    check,
    headers,
    net_subject,
)

log = logging.getLogger("goatcash.api.auth")
CLIENT_IP_HEADER = "x-goatcash-client-ip"
NOT_CONFIGURED = "Logowanie nie jest skonfigurowane."
JWKS_DOWN = "Weryfikacja logowania jest chwilowo niedostępna."
UNAUTHORIZED = "Wymagane zalogowanie (token Bearer z panelu GoatCash)."
NOT_FOUND = "Nie znaleziono zasobu na tym koncie."
LIMITS_DOWN = "Limity zapytań są chwilowo niedostępne; spróbuj za chwilę."
BLOCKED = "Konto zablokowane przez administratora."
FORBIDDEN_ROLE = "Brak uprawnień do tego zasobu."
STRONG_LOGIN_REQUIRED = (
    "Panel administratora wymaga silnego logowania: hasło z kodem z aplikacji, klucz passkey "
    "albo konto Google. Zaloguj się ponownie jednym z tych sposobów."
)
# role, które działają tylko z sesji silnego logowania (ADR-0004 pkt 6: 2FA dla roli admin)
# i nie starszej niż 12 h od logowania (`sat`; sesja Better Auth przesuwa się bez końca,
# recenzja silnego logowania, R4; ta sama wartość co `SILNA_SESJA_MAKS_S` w panelu)
STRONG_LOGIN_ROLES = frozenset({"admin"})
STRONG_LOGIN_MAX_AGE_S = 12 * 3600
WWW_AUTHENTICATE = 'Bearer realm="goatcash-api"'
WWW_AUTHENTICATE_INVALID = 'Bearer realm="goatcash-api", error="invalid_token"'

# Limity (ADR-0009 pkt 11: czat 20 pytań i generator 10 zdań dziennie na użytkownika, oraz
# per IP; reszta: decyzja asystenta, zgoda ogólna właściciela 07.12.2026). Okno dobowe dla
# akcji z płatnym modelem; IP z zapasem na wspólny adres (NAT uczelni, sieć domowa), sieć
# IPv6 /48 (`net`) 4 razy więcej niż IP. Dzienny budżet kosztu LLM pilnuje osobno warstwa llm
# (G10p). `account`: zapisy konta (obserwowane, strategie), żeby jeden użytkownik nie zajął
# połączenia magazynu kont (recenzja B, ustalenie 8).
DAY = 86_400
HOUR = 3_600
LIMITS: dict[Action, tuple[Rule, ...]] = {
    "chat": (
        Rule("chat", "user", 20, DAY),
        Rule("chat", "ip", 40, DAY),
        Rule("chat", "net", 160, DAY),
    ),
    "generator": (
        Rule("generator", "user", 10, DAY),
        Rule("generator", "ip", 20, DAY),
        Rule("generator", "net", 80, DAY),
    ),
    "backtest": (
        Rule("backtest", "user", 60, HOUR),
        Rule("backtest", "ip", 60, HOUR),
        Rule("backtest", "net", 240, HOUR),
    ),
    # Kolejka backtestów (E11-7, rozmowa 06): 10 zleceń dziennie na konto (inwentaryzacja
    # E11-7, karta E11), IP i sieć z zapasem jak przy generatorze; bez FAIL_OPEN, bo każde
    # zlecenie zajmuje worker na minuty (przy awarii licznika 503, nie zlecenia bez limitu).
    "backtest_job": (
        Rule("backtest_job", "user", 10, DAY),
        Rule("backtest_job", "ip", 20, DAY),
        Rule("backtest_job", "net", 80, DAY),
    ),
    "account": (
        Rule("account", "user", 300, HOUR),
        Rule("account", "ip", 600, HOUR),
        Rule("account", "net", 2400, HOUR),
    ),
    # Odczyt (pełny E6, rozmowa 02; decyzja asystenta, zgoda ogólna właściciela 16.12.2026):
    # 300 zapytań na minutę z adresu (5 na sekundę średnio), sieć IPv6 /48 4 razy więcej.
    # Panel woła API z serwera, a strona sceny to kilkanaście zapytań, więc limit nie psuje
    # strony nawet przy wielu kartach; jedna reguła na zakres (dwie reguły `ip` jednej akcji
    # dzieliłyby klucz w Valkey).
    "read": (
        Rule("read", "ip", 300, 60),
        Rule("read", "net", 1200, 60),
    ),
}
FAIL_OPEN: frozenset[Action] = frozenset({"backtest", "account", "read"})
CLIENT_IP_MISSING = "Brak adresu klienta od serwera pośredniczącego; zapytanie odrzucone."


def _unauthorized(invalid: bool) -> HTTPException:
    value = WWW_AUTHENTICATE_INVALID if invalid else WWW_AUTHENTICATE
    return HTTPException(401, UNAUTHORIZED, headers={"WWW-Authenticate": value})


def _bearer(request: Request) -> str | None:
    header = request.headers.get("authorization")
    if header is None:
        return None
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise _unauthorized(invalid=True)
    return token.strip()


def _verify(request: Request, token: str) -> Identity:
    verifier: Verifier | None = getattr(request.app.state, "verifier", None)
    if verifier is None:
        raise HTTPException(503, NOT_CONFIGURED)
    try:
        return verifier.verify(token)
    except InvalidTokenError as exc:
        log.debug("token odrzucony: %s", exc)
        raise _unauthorized(invalid=True) from exc
    except JwksUnavailableError as exc:
        log.warning("JWKS niedostępny")
        raise HTTPException(503, JWKS_DOWN, headers={"Retry-After": "30"}) from exc


def _not_blocked(request: Request, identity: Identity) -> Identity:
    """403 dla konta zablokowanego przez administratora (stan z bazy przy każdym zapytaniu,
    więc blokada działa od razu, także dla tokenów wydanych wcześniej)."""
    accounts: AccountStore | None = getattr(request.app.state, "accounts", None)
    if accounts is not None and accounts.is_blocked(identity.user_id):
        raise HTTPException(403, BLOCKED)
    request.state.identity = identity
    return identity


def current_user(request: Request) -> Identity:
    if getattr(request.app.state, "verifier", None) is None:
        raise HTTPException(503, NOT_CONFIGURED)
    token = _bearer(request)
    if token is None:
        raise _unauthorized(invalid=False)
    return _not_blocked(request, _verify(request, token))


def current_user_even_blocked(request: Request) -> Identity:
    """Zalogowany użytkownik także z zablokowanym kontem: tylko podgląd konta, wycofanie zgody
    i usunięcie konta (RODO: blokada nie odbiera prawa do usunięcia danych; recenzja 02 B,
    R2)."""
    if getattr(request.app.state, "verifier", None) is None:
        raise HTTPException(503, NOT_CONFIGURED)
    token = _bearer(request)
    if token is None:
        raise _unauthorized(invalid=False)
    identity = _verify(request, token)
    request.state.identity = identity
    return identity


def optional_user(request: Request) -> Identity | None:
    token = _bearer(request)
    if token is None:
        return None
    return _not_blocked(request, _verify(request, token))


CurrentUser = Annotated[Identity, Depends(current_user)]
AnyUser = Annotated[Identity, Depends(current_user_even_blocked)]
OptionalUser = Annotated[Identity | None, Depends(optional_user)]


def require_role(*roles: str) -> Callable[..., Identity]:
    """Zależność: zalogowany użytkownik z jedną z ról (rola z bazy, nie z tokena); inaczej
    403 bez szczegółów. Rola z `STRONG_LOGIN_ROLES` liczy się tylko przy sesji silnego
    logowania (`Identity.strong`), inaczej 403 z prośbą o takie logowanie. Bez magazynu kont:
    503 (roli nie da się sprawdzić)."""
    allowed = frozenset(roles)

    def with_role(request: Request, user: CurrentUser) -> Identity:
        accounts: AccountStore | None = getattr(request.app.state, "accounts", None)
        if accounts is None:
            raise HTTPException(503, NOT_CONFIGURED)
        try:
            role = accounts.profile(user.user_id).role
        except UnknownUserError as exc:
            raise _unauthorized(invalid=True) from exc
        if role not in allowed:
            raise HTTPException(403, FORBIDDEN_ROLE)
        if role in STRONG_LOGIN_ROLES and not _strong_recent(user):
            raise HTTPException(403, STRONG_LOGIN_REQUIRED)
        return user

    return with_role


def _strong_recent(user: Identity) -> bool:
    """Silne logowanie (`amr`) w sesji nie starszej niż `STRONG_LOGIN_MAX_AGE_S`; wiek liczony
    do `iat` tokena (token żyje najwyżej 15 min, więc to prawie „teraz”, bez drugiego zegara).
    Brak `sat` (wartość odrzucona przez weryfikator) = sesja nieznanego wieku: nie."""
    if not user.strong or user.session_at is None:
        return False
    return user.issued_at - user.session_at <= STRONG_LOGIN_MAX_AGE_S


class Owned(Protocol):
    """Zasób konta z właścicielem (strategia, od E13 reguła i kanał alertów)."""

    @property
    def owner(self) -> str: ...


def require_owner[T: Owned](resource: T | None, user: Identity) -> T:
    """Zasób konta albo 404: nie istnieje, albo należy do kogoś innego (G6p2: 0 IDOR)."""
    if resource is None or resource.owner != user.user_id:
        raise HTTPException(404, NOT_FOUND)
    return resource


def client_ip(request: Request) -> str:
    """Adres klienta z nagłówka `X-GoatCash-Client-IP` (ustawia Caddy z `CF-Connecting-IP`).

    Bez nagłówka: adres połączenia, ale tylko gdy `app.state.require_client_ip` jest wyłączone
    (testy, uruchomienie lokalne). Na staging (`GOATCASH_REQUIRE_CLIENT_IP=1`) brak albo zły
    nagłówek to 503 i log ERROR: adres połączenia byłby adresem Cloudflare albo kontenera
    `web`, czyli jednym licznikiem dla wszystkich (recenzja B, ustalenie 5)."""
    forwarded = request.headers.get(CLIENT_IP_HEADER, "").strip()
    if forwarded:
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            log.debug("zły %s", CLIENT_IP_HEADER)
    if getattr(request.app.state, "require_client_ip", False):
        log.error("brak poprawnego %s przy wymaganym adresie klienta", CLIENT_IP_HEADER)
        raise HTTPException(503, CLIENT_IP_MISSING, headers={"Retry-After": "30"})
    return request.client.host if request.client is not None else "unknown"


def _now_ms(request: Request) -> int:
    return int(request.app.state.clock().timestamp() * 1000)


def apply_limit(
    request: Request, response: Response, action: Action, user: Identity | None
) -> Decision | None:
    """Sprawdza limity akcji; 429 z nagłówkami przy przekroczeniu. None = limity wyłączone."""
    store: RateLimitStore | None = getattr(request.app.state, "ratelimit", None)
    if store is None:
        if action in FAIL_OPEN:
            return None
        raise HTTPException(503, LIMITS_DOWN, headers={"Retry-After": "30"})
    ip = client_ip(request)
    rules: list[tuple[Rule, str]] = [(r, ip) for r in LIMITS[action] if r.scope == "ip"]
    if net_subject(ip) is not None:
        rules += [(r, ip) for r in LIMITS[action] if r.scope == "net"]
    if user is not None:
        rules = [(r, user.user_id) for r in LIMITS[action] if r.scope == "user"] + rules
    try:
        decision = check(store, rules, _now_ms(request))
    except redis.RedisError as exc:
        log.warning("Valkey limitów niedostępny: %s", type(exc).__name__)
        if action in FAIL_OPEN:
            return None
        raise HTTPException(503, LIMITS_DOWN, headers={"Retry-After": "30"}) from exc
    found = headers(decision)
    if not decision.allowed:
        minutes = max(1, -(-decision.retry_after_s // 60))
        detail = f"Limit zapytań wyczerpany. Spróbuj ponownie za {minutes} min."
        raise HTTPException(429, detail, headers=found)
    response.headers.update(found)
    return decision


def limited(
    action: Action, *, login: bool, allow_blocked: bool = False
) -> Callable[..., Decision | None]:
    """Zależność limitu akcji; `login=True`: tylko dla zalogowanych (czat, generator);
    `allow_blocked`: także zablokowane konto (usunięcie konta, wycofanie zgody)."""
    if allow_blocked:

        def with_any_user(request: Request, response: Response, user: AnyUser) -> Decision | None:
            return apply_limit(request, response, action, user)

        return with_any_user
    if login:

        def with_user(request: Request, response: Response, user: CurrentUser) -> Decision | None:
            return apply_limit(request, response, action, user)

        return with_user

    def with_optional(request: Request, response: Response, user: OptionalUser) -> Decision | None:
        return apply_limit(request, response, action, user)

    return with_optional
