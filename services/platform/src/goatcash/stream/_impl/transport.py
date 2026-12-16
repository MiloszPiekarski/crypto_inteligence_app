"""Połączenia WebSocket z ponownym łączeniem, pingiem i strażnikiem ciszy (krok M1, punkt 1).

Jedno połączenie = jeden adres giełdy i lista wiadomości subskrypcji. Po każdym połączeniu
subskrypcje są wysyłane od nowa, więc giełda przysyła świeże migawki arkusza (lokalne arkusze
czyści `on_connect`). Gdy przez `ping_interval_s` nie przyjdzie nic, wysyłamy ping (OKX: tekst
`ping`; Bybit: `{"op": "ping"}`); gdy przez `max_idle_s` nie przyjdzie nic, połączenie jest
uznane za martwe i zamykane. Ponowne łączenie z wykładniczym opóźnieniem z losowym
rozrzutem, z resetem opóźnienia po połączeniu, które przetrwało `stable_after_s`.

Czas odbioru (`received_at_ms`) jest brany tuż po odebraniu wiadomości z gniazda, przed
parsowaniem, zegarem `clock_ms` (w testach wstrzykiwanym).
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import ssl
import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field
from typing import Protocol, cast

import aiohttp

LOG = logging.getLogger("goatcash.stream")


class WsLike(Protocol):
    """Minimalny interfejs gniazda (aiohttp w produkcji, atrapa w testach)."""

    async def send(self, text: str) -> None: ...

    async def recv(self, timeout_s: float) -> str | None:
        """Tekst wiadomości; `None` = gniazdo zamknięte; `TimeoutError` = cisza."""
        ...


Connector = Callable[[str], AbstractAsyncContextManager[WsLike]]


@dataclass(frozen=True, slots=True)
class Connection:
    url: str
    subscribe: tuple[str, ...]
    ping_text: str
    ping_interval_s: float = 20.0
    max_idle_s: float = 30.0


def okx_connection(url: str, subscribe: list[str]) -> Connection:
    return Connection(url=url, subscribe=tuple(subscribe), ping_text="ping", ping_interval_s=20.0)


def bybit_connection(url: str, subscribe: list[str]) -> Connection:
    return Connection(
        url=url,
        subscribe=tuple(subscribe),
        ping_text=json.dumps({"op": "ping"}),
        ping_interval_s=20.0,
    )


@dataclass(slots=True)
class Backoff:
    base_s: float = 1.0
    max_s: float = 60.0
    stable_after_s: float = 60.0
    attempt: int = 0
    rng: random.Random = field(default_factory=random.Random)

    def next_delay(self) -> float:
        delay = min(self.max_s, self.base_s * (2**self.attempt))
        self.attempt += 1
        return delay * (0.5 + self.rng.random() / 2)

    def reset(self) -> None:
        self.attempt = 0


@dataclass(slots=True)
class ConnectionStats:
    connects: int = 0
    disconnects: int = 0
    messages: int = 0
    pings: int = 0
    idle_timeouts: int = 0
    errors: int = 0


def wall_clock_ms() -> int:
    return int(time.time() * 1000)


async def run_connection(  # noqa: PLR0913 (zależności wstrzykiwane w testach)
    conn: Connection,
    on_message: Callable[[str, int], None],
    stop: asyncio.Event,
    connector: Connector,
    *,
    on_connect: Callable[[], None] | None = None,
    clock_ms: Callable[[], int] = wall_clock_ms,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    backoff: Backoff | None = None,
    stats: ConnectionStats | None = None,
) -> ConnectionStats:
    """Utrzymuj połączenie do `stop`; każdą wiadomość przekaż do `on_message(raw, received_at)`.

    Wyjątek z `on_message` (np. `ExchangeError` po odrzuconej subskrypcji) przerywa połączenie
    i jest liczony w `stats.errors`; potem ponowne łączenie z opóźnieniem.
    """
    backoff = backoff or Backoff()
    stats = stats or ConnectionStats()
    while not stop.is_set():
        started = clock_ms()
        try:
            async with connector(conn.url) as ws:
                stats.connects += 1
                if on_connect is not None:
                    on_connect()
                for text in conn.subscribe:
                    await ws.send(text)
                await _pump(
                    conn=conn,
                    ws=ws,
                    on_message=on_message,
                    stop=stop,
                    clock_ms=clock_ms,
                    stats=stats,
                )
        except (OSError, TimeoutError, RuntimeError, ValueError) as exc:
            stats.errors += 1
            LOG.warning("%s: połączenie przerwane (%s: %s)", conn.url, type(exc).__name__, exc)
        stats.disconnects += 1
        if stop.is_set():
            break
        if (clock_ms() - started) / 1000 >= backoff.stable_after_s:
            backoff.reset()
        await sleep(backoff.next_delay())
    return stats


async def _pump(  # noqa: PLR0913
    *,
    conn: Connection,
    ws: WsLike,
    on_message: Callable[[str, int], None],
    stop: asyncio.Event,
    clock_ms: Callable[[], int],
    stats: ConnectionStats,
) -> None:
    last_rx = clock_ms()
    while not stop.is_set():
        try:
            raw = await ws.recv(conn.ping_interval_s)
        except TimeoutError:
            if (clock_ms() - last_rx) / 1000 >= conn.max_idle_s:
                stats.idle_timeouts += 1
                LOG.warning("%s: cisza ponad %.0f s, ponowne łączenie", conn.url, conn.max_idle_s)
                return
            await ws.send(conn.ping_text)
            stats.pings += 1
            continue
        if raw is None:
            return
        received = clock_ms()
        last_rx = received
        stats.messages += 1
        on_message(raw, received)


class _AiohttpWs:
    def __init__(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        self._ws = ws

    async def send(self, text: str) -> None:
        await self._ws.send_str(text)

    async def recv(self, timeout_s: float) -> str | None:
        msg = await self._ws.receive(timeout=timeout_s)
        if msg.type == aiohttp.WSMsgType.TEXT:
            return str(cast(str, msg.data))
        if msg.type == aiohttp.WSMsgType.BINARY:
            return cast(bytes, msg.data).decode("utf-8")
        return None  # CLOSE, CLOSED, ERROR


def aiohttp_connector(proxy: str | None = None, cafile: str | None = None) -> Connector:
    """Łącznik produkcyjny (aiohttp); `proxy` i `cafile` tylko gdy potrzebne."""

    @asynccontextmanager
    async def connect(url: str) -> AsyncGenerator[WsLike]:
        ctx = ssl.create_default_context(cafile=cafile) if cafile else True
        timeout = aiohttp.ClientTimeout(total=None, connect=15)
        async with (
            aiohttp.ClientSession(timeout=timeout) as session,
            session.ws_connect(url, ssl=ctx, proxy=proxy, autoping=True) as ws,
        ):
            yield _AiohttpWs(ws)

    return connect
