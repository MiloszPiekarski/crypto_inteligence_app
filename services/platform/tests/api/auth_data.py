"""Dane testów kont (G6p2): klucze Ed25519, JWKS, tokeny jak z Better Auth i aplikacja z kontami.

Tokeny mają kształt tokena wtyczki `jwt` Better Auth (EdDSA, `kid`, `iss` panelu, `aud`
`goatcash-api`, `sub`, `iat`, `exp` za 15 min, `sat`). Zegar testów: `api_data.clock`.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

import jwt
from api_data import backtest_data, clock, reader
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from jwt.algorithms import OKPAlgorithm

from goatcash.alerts.api import InMemoryAlertUserStore
from goatcash.brain.api import RequestKind, Show
from goatcash.http_api.admin_dq import DqRow, InMemoryDqReader
from goatcash.http_api.app import create_app
from goatcash.http_api.brain_desk import DeskSource
from goatcash.marketdata.api import asset_public_id
from goatcash.users.api import InMemoryAccountStore, Jwks, RateLimitStore, Verifier

ISSUER = "https://app.goatcash.app"
AUDIENCE = "goatcash-api"
NOW = int(clock().timestamp())
ALICE = "u-alice-0001"
BOB = "u-bob-0002"
ADMIN = "u-admin-0003"
ASSETS = [asset_public_id(s) for s in ("BTC", "ETH", "SOL", "DOGE")]


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


@dataclass
class Keys:
    """Para kluczy Ed25519 z `kid` i JWKS jak z endpointu Better Auth."""

    kid: str = "k1"
    private: Ed25519PrivateKey = field(default_factory=Ed25519PrivateKey.generate)

    def jwk(self) -> dict[str, Any]:
        public = self.private.public_key()
        doc: dict[str, Any] = json.loads(OKPAlgorithm.to_jwk(public))
        return {**doc, "kid": self.kid, "alg": "EdDSA"}

    def public_raw(self) -> bytes:
        return self.private.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )

    def public_pem(self) -> bytes:
        return self.private.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )


@dataclass
class JwksSource:
    """Atrapa endpointu JWKS `web`: lista kluczy, licznik pobrań, awaria na żądanie."""

    keys: list[Keys]
    down: bool = False
    calls: int = 0

    def __call__(self) -> Mapping[str, Any]:
        self.calls += 1
        if self.down:
            raise OSError("web niedostępny")
        return {"keys": [k.jwk() for k in self.keys]}


def claims(sub: str = ALICE, **extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": sub,
        "iat": NOW,
        "exp": NOW + 900,
        "sat": NOW - 60,
    }
    base.update(extra)
    return {k: v for k, v in base.items() if v is not None}


def token(
    keys: Keys, sub: str = ALICE, *, header: Mapping[str, Any] | None = None, **extra: Any
) -> str:
    head = {"kid": keys.kid, **(header or {})}
    return jwt.encode(claims(sub, **extra), keys.private, algorithm="EdDSA", headers=head)


def raw_token(header: Mapping[str, Any], payload: Mapping[str, Any], signature: bytes) -> str:
    h = b64(json.dumps(header, separators=(",", ":")).encode())
    p = b64(json.dumps(payload, separators=(",", ":")).encode())
    return f"{h}.{p}.{b64(signature)}"


def hs256_with(secret: bytes, kid: str = "k1", **extra: Any) -> str:
    """Atak „HS256 kluczem publicznym”: podpis HMAC, sekret = klucz publiczny serwera."""
    header = {"alg": "HS256", "typ": "JWT", "kid": kid}
    h = b64(json.dumps(header, separators=(",", ":")).encode())
    p = b64(json.dumps(claims(**extra), separators=(",", ":")).encode())
    sig = hmac.new(secret, f"{h}.{p}".encode(), hashlib.sha256).digest()
    return f"{h}.{p}.{b64(sig)}"


def bearer(value: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {value}"}


def store() -> InMemoryAccountStore:
    return InMemoryAccountStore(users={ALICE, BOB}, assets=set(ASSETS), clock=clock)


def make_admin(accounts: InMemoryAccountStore, user_id: str = ADMIN) -> str:
    """Konto z rolą `admin` (w produkcji nadaje ją właściciel w bazie)."""
    accounts.users.add(user_id)
    accounts.profile(user_id)
    found = next(u for u in accounts.list_users(None, 10_000) if u.user_id == user_id)
    accounts.set_role(found.public_id, "admin", "właściciel")
    return user_id


def verifier(source: JwksSource, now: float = NOW) -> Verifier:
    return Verifier(Jwks(source), ISSUER, now=lambda: now)


def app(
    source: JwksSource | None = None,
    accounts: InMemoryAccountStore | None = None,
    ratelimit: RateLimitStore | None = None,
    desk: DeskSource | None = None,
) -> FastAPI:
    accounts = accounts if accounts is not None else store()
    return create_app(
        reader(),
        backtest_data=backtest_data(),
        clock=clock,
        verifier=verifier(source) if source is not None else None,
        accounts=accounts,
        ratelimit=ratelimit,
        alert_users=alert_store(accounts),
        dq_reader=dq_reader(),
        desk_source=desk if desk is not None else FakeDesk(),
    )


class FakeDesk:
    """Ekran Mózgu AI bez bazy: pusty odczyt i zapamiętane prośby."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, UUID]] = []
        self.searched: list[tuple[int, int, str, str | None, int | None]] = []
        self.weeks: list[int] = []

    def read(self) -> dict[str, Any]:
        empty: dict[str, list[Any]] = {
            k: [] for k in ("idle", "lights", "chances", "team", "limits", "requests")
        }
        nothing = dict.fromkeys(("last_cycle_ms", "stopped", "money"))
        weather: dict[str, Any] = {"now": None, "history": []}
        head: dict[str, Any] = {
            "now_ms": 1,
            "status": "empty",
            "text": "Mózg nie zaczął.",
            "weather": weather,
        }
        return {**head, **nothing, **empty}

    def decisions(
        self, from_ms: int, to_ms: int, show: Show, symbol: str | None, before: int | None
    ) -> dict[str, Any]:
        self.searched.append((from_ms, to_ms, show, symbol, before))
        return {"entries": [], "next": None}

    def decision(self, seq: int) -> dict[str, Any] | None:
        return None

    def week(self, back: int) -> dict[str, Any]:
        """Tydzień, w którym mózg nie pracował (te same pola co `brain._impl.week.week`)."""
        self.weeks.append(back)
        lists: dict[str, list[Any]] = {
            k: [] for k in ("outages", "reasons", "strategies", "agents", "owner")
        }
        counts = ("from_ms", "to_ms", "since_ms", "until_ms", "worked", "expected", "unreadable")
        zeros = dict.fromkeys((*counts, "found", "accepted", "refused", "late", "heard"), 0)
        nothing = dict.fromkeys(("equity", "result", "best", "worst"))
        head = {"weeks_ago": back, "finished": back > 0, "note": "wirtualne", "summary": ["Nic."]}
        return {**head, **zeros, **nothing, **lists}

    def ask(self, kind: RequestKind, who: UUID) -> None:
        self.asked.append((kind, who))


ASSET_SYMBOLS = frozenset({"BTC", "ETH", "SOL", "DOGE"})


def alert_store(accounts: InMemoryAccountStore) -> InMemoryAlertUserStore:
    """Magazyn alertów (E13) na tych samych kontach i e-mailach co magazyn kont testu."""
    return InMemoryAlertUserStore(
        users=accounts.users, assets=set(ASSET_SYMBOLS), emails=accounts.emails
    )


DQ_AT = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)


def dq_reader() -> InMemoryDqReader:
    """Stan DQ jak z `dq_status`: dwie giełdy, różne statusy (podgląd w panelu administratora)."""

    def row(exchange: str, symbol: str, status: str, completeness: float | None) -> DqRow:
        return DqRow(
            exchange,
            symbol,
            "spot",
            symbol[:3],
            "USDT",
            "candles_1h",
            status,
            completeness,
            DQ_AT,
            DQ_AT,
        )

    return InMemoryDqReader(
        [
            row("okx", "BTC-USDT", "ok", 1.0),
            row("bybit", "BTCUSDT", "degraded", 0.97),
            row("okx", "ETH-USDT", "stale", 0.5),
            row("bybit", "ETHUSDT", "down", None),
        ]
    )


def strategy_body(name: str = "EMA 20/50") -> dict[str, Any]:
    return {"name": name, "strategy": {"type": "ema_cross", "fast": 20, "slow": 50}}


def ids(items: list[dict[str, Any]]) -> list[UUID]:
    return [UUID(i["id"]) for i in items]


class Api:
    """Klient testowy z typami (metody `TestClient` są bez typów; wzorzec `cast` z E11)."""

    def __init__(self, app: FastAPI) -> None:
        self.app = app
        self._c = TestClient(app, raise_server_exceptions=False)

    def request(self, method: str, url: str, **kwargs: Any) -> Response:
        return cast(Response, self._c.request(method, url, **kwargs))  # pyright: ignore[reportUnknownMemberType]

    def get(self, url: str, **kwargs: Any) -> Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> Response:
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs: Any) -> Response:
        return self.request("PUT", url, **kwargs)

    def delete(self, url: str, **kwargs: Any) -> Response:
        return self.request("DELETE", url, **kwargs)

    def patch(self, url: str, **kwargs: Any) -> Response:
        return self.request("PATCH", url, **kwargs)
