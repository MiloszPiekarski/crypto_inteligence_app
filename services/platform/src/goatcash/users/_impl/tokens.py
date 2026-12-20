"""Weryfikacja JWT z Better Auth przez JWKS (ADR-0004 pkt 2, rozszerzenie 07.12.2026, G6p2).

Token wydaje wtyczka `jwt` Better Auth w `apps/web` (EdDSA, Ed25519, ważny 15 min) z `iss`
(adres panelu), `aud` (`goatcash-api`), `sub` (identyfikator użytkownika) i `sat` (chwila
utworzenia sesji, sekundy epoki; świeżość sesji przy usuwaniu konta). API:

- przyjmuje tylko `alg = EdDSA` (lista dozwolonych: bez `none` i HS*; token HS256 podpisany
  kluczem publicznym odrzuca już nagłówek, zanim dojdzie do klucza);
- klucz wybiera po `kid` z JWKS pobranego z `web` (sieć wewnętrzna), z cache odświeżanym
  co 10 min i przy nieznanym `kid`, najwyżej raz na 30 s (nieznany `kid` w tokenie
  atakującego nie wywołuje zalewu zapytań do `web`);
- wymaga `exp`, `iat`, `sub`, `iss`, `aud`; sprawdza `exp` i `nbf` z tolerancją 30 s,
  a `iat` nie może być w przyszłości (ponad tolerancję); `exp - iat` najwyżej 15 min (+ 30 s);
  `sat` tylko w sekundach, nie z przyszłości i nie po `iat` (inaczej brak `sat`). Czas
  sprawdza sam weryfikator zegarem `now` (PyJWT tylko podpis, `iss`, `aud` i obecność
  pól), więc testy i proces mają jeden zegar.

`amr` (sposób logowania sesji, ustawia panel z trasy, na której sesja powstała: `haslo`,
`totp`, `passkey`, `google`, `link`, `inne`) tylko z listy `AMR_VALUES`; inna wartość albo
brak = `None` (słabe logowanie). Rola `admin` wymaga silnego (ADR-0004 pkt 6, audyt
19.12.2026, A1).
"""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, TypeGuard, cast

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from jwt.algorithms import OKPAlgorithm

log = logging.getLogger("goatcash.users.tokens")

ALGORITHMS = ("EdDSA",)
AUDIENCE = "goatcash-api"
REFRESH_S = 600.0
UNKNOWN_KID_MIN_S = 30.0
LEEWAY_S = 30
MAX_TOKEN_CHARS = 4096
MAX_SUB_CHARS = 64
MAX_JWKS_BYTES = 65536
REQUIRED = ("exp", "iat", "sub", "iss", "aud")
MAX_LIFETIME_S = 15 * 60  # `expirationTime` wtyczki jwt w `web` (recenzja B, ustalenie 10)
AMR_VALUES = frozenset({"haslo", "totp", "passkey", "google", "link", "inne"})
STRONG_AMR = frozenset({"totp", "passkey", "google"})
MIN_SESSION_AT = 1_767_225_600  # 2026-01-01 UTC: starsze `sat` to błąd jednostki albo danych


class InvalidTokenError(Exception):
    """Token odrzucony; klient dostaje 401 bez szczegółów (powód tylko w logu)."""


class JwksUnavailableError(Exception):
    """JWKS niedostępny i brak kluczy w cache: 503, nie 401 (to nie wina tokena)."""


@dataclass(frozen=True, slots=True)
class Identity:
    user_id: str
    issued_at: int  # `iat`
    session_at: int | None  # `sat`: utworzenie sesji Better Auth (świeżość przy usuwaniu konta)
    amr: str | None = None  # `amr`: sposób logowania sesji (`AMR_VALUES`), brak = słabe

    @property
    def strong(self) -> bool:
        """Sesja z silnego logowania: kod TOTP, passkey z weryfikacją użytkownika, Google."""
        return self.amr in STRONG_AMR


Fetch = Callable[[], Mapping[str, Any]]


def http_fetch(url: str, timeout: float = 2.0) -> Fetch:
    """JWKS z `web` (sieć wewnętrzna); adres z konfiguracji procesu, nie od klienta."""

    def fetch() -> Mapping[str, Any]:
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310
            body = response.read(MAX_JWKS_BYTES + 1)
        if len(body) > MAX_JWKS_BYTES:
            raise ValueError("JWKS za duży")
        doc = json.loads(body)
        if not isinstance(doc, dict):
            raise TypeError("JWKS nie jest obiektem JSON")
        return cast(dict[str, Any], doc)

    return fetch


def parse_keys(doc: Mapping[str, Any]) -> dict[str, Ed25519PublicKey]:
    """Klucze Ed25519 po `kid`; inne typy, krzywe i wpisy bez `kid` są pomijane."""
    keys: dict[str, Ed25519PublicKey] = {}
    raw = doc.get("keys")
    if not isinstance(raw, list):
        return keys
    for item in cast(list[object], raw):
        if not isinstance(item, dict):
            continue
        jwk = cast(dict[str, object], item)
        kid = jwk.get("kid")
        if jwk.get("kty") != "OKP" or jwk.get("crv") != "Ed25519" or "d" in jwk:
            continue  # klucz prywatny w JWKS to błąd konfiguracji: nie używamy go
        if not isinstance(kid, str) or not kid:
            continue
        try:
            key = OKPAlgorithm.from_jwk(json.dumps(jwk))
        except (jwt.InvalidKeyError, ValueError, TypeError):
            continue
        if isinstance(key, Ed25519PublicKey):
            keys[kid] = key
    return keys


class Jwks:
    """Cache kluczy publicznych: odświeżanie co `REFRESH_S` i przy nieznanym `kid`.

    Pobranie JWKS odbywa się poza blokadą słownika kluczy (jedno naraz, `_fetch_lock`):
    weryfikacja tokenów ze znanym `kid` nie czeka na wolny `web` (recenzja B, ustalenie 9).
    Pobranie udane, ale bez żadnego klucza Ed25519 (błąd konfiguracji, start `web`), nie
    zastępuje dobrych kluczy w cache (ustalenie 11).
    """

    def __init__(self, fetch: Fetch, clock: Callable[[], float] = time.monotonic) -> None:
        self._fetch = fetch
        self._clock = clock
        self._keys: dict[str, Ed25519PublicKey] = {}
        self._loaded: float | None = None
        self._lock = threading.Lock()
        self._fetch_lock = threading.Lock()
        self._failed = False
        self.fetches = 0

    def _refresh(self) -> None:
        with self._fetch_lock:
            self.fetches += 1
            try:
                keys = parse_keys(self._fetch())
            except Exception:
                with self._lock:
                    self._failed = True
                return
            with self._lock:
                if keys:
                    self._keys = keys
                    self._failed = False
                elif not self._keys:
                    self._failed = True
                else:
                    log.warning("JWKS bez kluczy Ed25519: zostają poprzednie klucze")

    def key(self, kid: str) -> Ed25519PublicKey:
        with self._lock:
            now = self._clock()
            age = None if self._loaded is None else now - self._loaded
            stale = age is None or age >= REFRESH_S
            unknown = kid not in self._keys and (age is None or age >= UNKNOWN_KID_MIN_S)
            refresh = stale or unknown
            if refresh:
                self._loaded = now  # także przed błędem: bez zalewu `web` zapytaniami
            known = kid in self._keys
        if refresh:
            self._refresh()
        elif not known and self._fetch_lock.locked():
            with self._fetch_lock:  # trwa pobranie: nowy klucz może właśnie dochodzić
                pass
        with self._lock:
            found = self._keys.get(kid)
            if found is None and not self._keys and self._failed:
                raise JwksUnavailableError  # brak kluczy i JWKS niedostępny: 503, nie 401
        if found is None:
            raise InvalidTokenError("nieznany kid")
        return found


class Verifier:
    def __init__(
        self,
        jwks: Jwks,
        issuer: str,
        audience: str = AUDIENCE,
        now: Callable[[], float] = time.time,
    ) -> None:
        self._jwks = jwks
        self._issuer = issuer
        self._audience = audience
        self._now = now

    def verify(self, token: str) -> Identity:
        if not token or len(token) > MAX_TOKEN_CHARS:
            raise InvalidTokenError("pusty albo za długi token")
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise InvalidTokenError("zły nagłówek") from exc
        if header.get("alg") not in ALGORITHMS:
            raise InvalidTokenError("niedozwolony algorytm")
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise InvalidTokenError("brak kid")
        key = self._jwks.key(kid)
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=list(ALGORITHMS),
                audience=self._audience,
                issuer=self._issuer,
                leeway=LEEWAY_S,
                options={
                    "require": list(REQUIRED),
                    "strict_aud": True,
                    "verify_exp": False,  # czas sprawdza `_times` zegarem weryfikatora
                    "verify_nbf": False,
                    "verify_iat": False,
                },
            )
        except jwt.PyJWTError as exc:
            raise InvalidTokenError("token nieważny") from exc
        return self._identity(claims)

    def _identity(self, claims: Mapping[str, Any]) -> Identity:
        sub = claims.get("sub")
        if not isinstance(sub, str) or not sub or len(sub) > MAX_SUB_CHARS:
            raise InvalidTokenError("zły sub")
        iat = self._times(claims)
        amr = claims.get("amr")
        return Identity(
            sub,
            iat,
            self._session_at(claims.get("sat"), iat),
            amr if isinstance(amr, str) and amr in AMR_VALUES else None,
        )

    def _session_at(self, sat: object, iat: int) -> int | None:
        """`sat` w sekundach epoki, nie z przyszłości i nie po `iat`; inaczej brak (usunięcie
        konta wymaga wtedy nowego logowania). Wartość w milisekundach (`getTime()` w JS) albo
        z przyszłości przeszłaby każde sprawdzenie świeżości (recenzja B, ustalenie 2)."""
        if not _is_int(sat):
            return None
        if sat < MIN_SESSION_AT or sat > self._now() + LEEWAY_S or sat > iat + LEEWAY_S:
            return None
        return sat

    def _times(self, claims: Mapping[str, Any]) -> int:
        now = self._now()
        exp, iat, nbf = claims.get("exp"), claims.get("iat"), claims.get("nbf")
        if not _is_int(exp) or exp <= now - LEEWAY_S:
            raise InvalidTokenError("wygasły albo zły exp")
        if not _is_int(iat) or iat > now + LEEWAY_S:
            raise InvalidTokenError("zły iat")
        if exp - iat > MAX_LIFETIME_S + LEEWAY_S:
            raise InvalidTokenError("token ważny dłużej niż 15 min")
        if nbf is not None and (not _is_int(nbf) or nbf > now + LEEWAY_S):
            raise InvalidTokenError("jeszcze nieważny (nbf)")
        return iat


def _is_int(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)
