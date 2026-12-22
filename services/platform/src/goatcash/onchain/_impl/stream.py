"""Strumień premier pump.fun (karta E18, pkt 1).

Źródło główne: websocket PumpPortal (nieoficjalne API strony trzeciej, darmowe Data API
w limitach), więc za adapterem `LaunchSource`. Zapasowo: własny odczyt programu pump.fun
przez `logsSubscribe` RPC (podpis transakcji `create` → mint z `getTransaction`).
Bufor ostatnich 1000 premier; każda premiera trafia też do `LaunchLog` (historia twórcy).

Proces strumienia nie jest uruchamiany na stagingu przed końcem tygodnia pomiaru G20a
(24.12.2026; `koordynacja.md`, „CI i wdrożenie”) i wchodzi wyłączony flagą
`GOATCASH_ONCHAIN_STREAM=1`.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
from collections import deque
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from typing import Any, Protocol

from goatcash.onchain._impl.accounts import PUMP_PROGRAM
from goatcash.onchain._impl.base58 import is_pubkey
from goatcash.onchain._impl.creator import Launch, LaunchLog
from goatcash.onchain._impl.txparse import as_dict, as_list

LOG = logging.getLogger("goatcash.onchain")

PUMPPORTAL_URL = "wss://pumpportal.fun/api/data"
PUMPPORTAL_SUBSCRIBE = json.dumps({"method": "subscribeNewToken"})
STREAM_FLAG_ENV = "GOATCASH_ONCHAIN_STREAM"
BUFFER_SIZE = 1000


@dataclass(frozen=True, slots=True)
class NewToken:
    mint: str
    creator: str
    signature: str
    name: str
    symbol: str
    bonding_curve: str | None
    received_ms: int
    source: str  # "pumpportal" | "rpc"
    initial_buy: float | None = None
    market_cap_sol: float | None = None


class ParseError(ValueError):
    """Wiadomość strumienia nie jest premierą albo ma złe pola."""


def parse_pumpportal(raw: str, received_ms: int) -> NewToken | None:
    """Premiera z wiadomości PumpPortal; `None` dla potwierdzeń subskrypcji i innych typów."""
    try:
        loaded: object = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ParseError(f"nie JSON: {exc}") from None
    msg = as_dict(loaded)
    if msg.get("txType") != "create":
        return None
    mint, creator = msg.get("mint"), msg.get("traderPublicKey")
    if not (isinstance(mint, str) and is_pubkey(mint)):
        raise ParseError("brak poprawnego pola mint")
    if not (isinstance(creator, str) and is_pubkey(creator)):
        raise ParseError("brak poprawnego pola traderPublicKey")
    curve = msg.get("bondingCurveKey")
    return NewToken(
        mint=mint,
        creator=creator,
        signature=str(msg.get("signature", "")),
        name=str(msg.get("name", ""))[:64],
        symbol=str(msg.get("symbol", ""))[:16],
        bonding_curve=curve if isinstance(curve, str) and is_pubkey(curve) else None,
        received_ms=received_ms,
        source="pumpportal",
        initial_buy=_num(msg.get("initialBuy")),
        market_cap_sol=_num(msg.get("marketCapSol")),
    )


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, int | float) and not isinstance(v, bool) else None


def logs_subscribe_message(request_id: int = 1) -> str:
    """Subskrypcja logów programu pump.fun (zapasowe źródło przez RPC)."""
    return json.dumps(
        {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": "logsSubscribe",
            "params": [{"mentions": [PUMP_PROGRAM]}, {"commitment": "confirmed"}],
        }
    )


def parse_logs_notification(raw: str) -> str | None:
    """Podpis transakcji tworzącej token z powiadomienia `logsNotification`; inaczej `None`."""
    try:
        msg = as_dict(json.loads(raw))
    except json.JSONDecodeError:
        return None
    if msg.get("method") != "logsNotification":
        return None
    value = as_dict(as_dict(as_dict(msg.get("params")).get("result")).get("value"))
    if value.get("err") is not None or "signature" not in value:
        return None
    logs = as_list(value.get("logs"))
    if any(
        line in ("Program log: Instruction: Create", "Program log: Instruction: CreateV2")
        for line in logs
    ):
        return str(value["signature"])
    return None


class WsLike(Protocol):
    async def send(self, text: str) -> None: ...

    async def recv(self, timeout_s: float) -> str | None: ...


Connector = Callable[[str], AbstractAsyncContextManager[WsLike]]


@dataclass(slots=True)
class StreamStats:
    connects: int = 0
    disconnects: int = 0
    launches: int = 0
    parse_errors: int = 0
    duplicates: int = 0


@dataclass(slots=True)
class LaunchBuffer:
    """Ostatnie `size` premier bez duplikatów (ponowne połączenie może powtórzyć wiadomości)."""

    size: int = BUFFER_SIZE
    items: deque[NewToken] = field(default_factory=lambda: deque(maxlen=BUFFER_SIZE))
    seen: dict[str, None] = field(default_factory=dict[str, None])

    def add(self, token: NewToken) -> bool:
        if token.mint in self.seen:
            return False
        if len(self.items) == self.items.maxlen:
            self.seen.pop(self.items[0].mint, None)
        self.items.append(token)
        self.seen[token.mint] = None
        return True

    def latest(self, n: int = 50) -> list[NewToken]:
        return list(self.items)[-n:][::-1]


async def run_pumpportal(  # noqa: PLR0913 (zależności wstrzykiwane w testach)
    connector: Connector,
    buffer: LaunchBuffer,
    stop: asyncio.Event,
    *,
    launch_log: LaunchLog | None = None,
    on_launch: Callable[[NewToken], Awaitable[None]] | None = None,
    clock_ms: Callable[[], int],
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    max_idle_s: float = 60.0,
    base_delay_s: float = 1.0,
    max_delay_s: float = 60.0,
    rng: random.Random | None = None,
    stats: StreamStats | None = None,
) -> StreamStats:
    """Utrzymuj połączenie z PumpPortal do `stop`; po zerwaniu łącz ponownie z opóźnieniem."""
    stats = stats or StreamStats()
    rng = rng or random.Random()  # noqa: S311 (rozrzut opóźnienia, nie kryptografia)
    attempt = 0
    while not stop.is_set():
        try:
            async with connector(PUMPPORTAL_URL) as ws:
                stats.connects += 1
                await ws.send(PUMPPORTAL_SUBSCRIBE)
                while not stop.is_set():
                    raw = await ws.recv(max_idle_s)
                    if raw is None:
                        break
                    attempt = 0
                    try:
                        token = parse_pumpportal(raw, clock_ms())
                    except ParseError:
                        stats.parse_errors += 1
                        continue
                    if token is None:
                        continue
                    if not buffer.add(token):
                        stats.duplicates += 1
                        continue
                    stats.launches += 1
                    if launch_log is not None:
                        launch_log.record(Launch(token.mint, token.creator, token.received_ms))
                    if on_launch is not None:
                        await on_launch(token)
        except (OSError, TimeoutError) as exc:
            LOG.warning("PumpPortal: zerwane połączenie (%s)", type(exc).__name__)
        stats.disconnects += 1
        if stop.is_set():
            break
        delay = min(max_delay_s, base_delay_s * 2**attempt) * (0.5 + rng.random() / 2)
        attempt += 1
        await sleep(delay)
    return stats
