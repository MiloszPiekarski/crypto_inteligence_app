"""WebSocket `/v1/stream`: stan zbierania danych na żywo (E6-8, rozmowa 02 ścieżki produktu).

Źródło: ten sam plik stanu co `GET /v1/brain/data-status` (`stream.json` i `news.json`, które
procesy `stream` i `stream-history` Mózgu AI zapisują co minutę na wolumenie `streamstatus`;
api ma go tylko do odczytu), przez tę samą funkcję sprawdzającą i przycinającą pola
(`brain.data_status`). Bez zmian w module zbierania (`goatcash.stream`) i bez bazy.
Decyzja właściciela 20.12.2026 („nie czekamy aż jakieś bramki się zrobią”): E6-8 na danych,
które M1 już zbiera, bez czekania na G20a.

Protokół (tylko serwer → klient, JSON):
- po połączeniu: `{"type": "data-status", "data": <BrainDataStatus>}`;
- potem ta sama wiadomość przy każdej zmianie plików stanu (sprawdzanie co `POLL_S`);
- `{"type": "ping"}` co `PING_S` bez zmian (połączenie przez pośredników nie wygasa);
- po `MAX_LIFETIME_S` serwer zamyka połączenie kodem 1000 (klient łączy się ponownie).

Ochrona (dane publiczne, bez logowania, jak `GET /v1/brain/data-status`; recenzja
`docs/recenzje/produkt-02-logi-websocket-recenzja.md`, W1–W3, N2):
- `Origin` tylko panelu (`app.state.app_origin`, `GOATCASH_APP_ORIGIN`) albo brak (klient
  spoza przeglądarki): obca strona nie każe przeglądarkom odwiedzających zajmować miejsc;
  inaczej 1008;
- adres klienta z nagłówka od Caddy sprawdzony jak w limitach zapytań (`ipaddress`); przy
  wymaganym adresie (`GOATCASH_REQUIRE_CLIENT_IP=1`) brak albo zły nagłówek: 1008;
- każde połączenie liczy się do limitu odczytu (`auth.LIMITS["read"]`, jak każde `GET`):
  pętla „połącz i rozłącz” nie omija limitu GET; odmowa: 1013;
- najwyżej `MAX_PER_IP` połączeń z adresu, `MAX_PER_NET` z sieci IPv6 (/48 jak w limitach)
  i `MAX_TOTAL` w procesie (api działa jako jeden proces), nadmiar: 1013;
- wiadomość od klienta zamyka połączenie kodem 1008 (protokół jest jednokierunkowy); ramki
  od klienta najwyżej 4 KiB (`--ws-max-size` w poleceniu api w compose.yaml);
- jedna gotowa wiadomość na stan plików i 5 s dla wszystkich połączeń (nowe połączenie
  kosztuje tylko `stat`).
Brak katalogu stanu: zamknięcie kodem 1011 (jak 503 w GET).

To nie jest porada inwestycyjna (pole `disclaimer` w każdym stanie).
"""

from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import json
import logging
import threading
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import redis
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from goatcash.http_api import brain
from goatcash.http_api.auth import CLIENT_IP_HEADER, LIMITS
from goatcash.users.api import RateLimitStore, Rule, check, net_subject

log = logging.getLogger("goatcash.api.stream")
router = APIRouter(tags=["stream"])

POLL_S = 2.0
PING_S = 30.0
MAX_LIFETIME_S = 3600.0
MAX_PER_IP = 4
MAX_PER_NET = 16
MAX_TOTAL = 200
CACHE_MS = 5_000
CLOSE_BUSY = 1013
CLOSE_POLICY = 1008
CLOSE_UNAVAILABLE = 1011


class _Slots:
    """Licznik połączeń (na adres i łącznie) w procesie api; wątki: TestClient i uvicorn."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_ip: Counter[str] = Counter()
        self._total = 0

    def take(self, keys: list[tuple[str, int]], total: int) -> bool:
        """Zajmij miejsce dla każdego klucza (adres, sieć) albo żadne."""
        with self._lock:
            if self._total >= total or any(self._by_ip[k] >= cap for k, cap in keys):
                return False
            for k, _ in keys:
                self._by_ip[k] += 1
            self._total += 1
            return True

    def give(self, keys: list[tuple[str, int]]) -> None:
        with self._lock:
            for k, _ in keys:
                self._by_ip[k] -= 1
                if self._by_ip[k] <= 0:
                    del self._by_ip[k]
            self._total -= 1

    @property
    def total(self) -> int:
        with self._lock:
            return self._total


def _ip(ws: WebSocket) -> str | None:
    """Adres klienta jak w `auth.client_ip`: nagłówek od Caddy (sprawdzony); bez niego adres
    połączenia, ale tylko gdy adres od Caddy nie jest wymagany; inaczej None (odmowa)."""
    found = ws.headers.get(CLIENT_IP_HEADER, "").strip()
    if found:
        try:
            return str(ipaddress.ip_address(found))
        except ValueError:
            return None
    if getattr(ws.app.state, "require_client_ip", False):
        return None
    return ws.client.host if ws.client else "nieznany"


def _rate_allowed(ws: WebSocket, ip: str) -> bool:
    """Połączenie liczy się do limitu odczytu jak `GET` (adres i sieć); Valkey niedostępny:
    bez limitu (jak `readlimit.ReadLimit`), zostają limity połączeń."""
    state = ws.app.state
    store: RateLimitStore | None = getattr(state, "ratelimit", None)
    if store is None:
        return True
    rules: list[tuple[Rule, str]] = [(r, ip) for r in LIMITS["read"] if r.scope == "ip"]
    if net_subject(ip) is not None:
        rules += [(r, ip) for r in LIMITS["read"] if r.scope == "net"]
    try:
        return check(store, rules, int(state.clock().timestamp() * 1000)).allowed
    except redis.RedisError as exc:
        log.warning(
            "Valkey limitów niedostępny (strumień bez limitu tempa): %s", type(exc).__name__
        )
        return True


def _keys(ip: str, limits: dict[str, float]) -> list[tuple[str, int]]:
    keys = [(f"ip:{ip}", int(limits["per_ip"]))]
    net = net_subject(ip)
    if net is not None:
        keys.append((f"net:{net}", int(limits["per_net"])))
    return keys


def _signature(directory: Path) -> tuple[tuple[int, int], ...]:
    """Czas zmiany i rozmiar plików stanu: zmiana = nowy stan do wysłania."""
    out: list[tuple[int, int]] = []
    for name in (brain.STREAM_FILE, brain.NEWS_FILE):
        try:
            st = (directory / name).stat()
            out.append((st.st_mtime_ns, st.st_size))
        except OSError:
            out.append((0, 0))
    return tuple(out)


class _Cache:
    """Jedna gotowa wiadomość na stan plików i okno `CACHE_MS` (pole `fresh` zależy od czasu)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._key: tuple[object, ...] | None = None
        self._text = ""

    def message(self, directory: Path, signature: tuple[object, ...], now_ms: int) -> str:
        key = (str(directory), signature, now_ms // CACHE_MS)
        with self._lock:
            if key == self._key:
                return self._text
        status = brain.data_status(directory, now_ms)
        text = json.dumps({"type": "data-status", "data": status.model_dump(mode="json")})
        with self._lock:
            self._key, self._text = key, text
        return text


async def _watch_client(ws: WebSocket) -> None:
    """Czeka na cokolwiek od klienta: wiadomość albo rozłączenie kończy połączenie."""
    with contextlib.suppress(WebSocketDisconnect):
        await ws.receive()


@router.websocket("/stream")
async def stream(ws: WebSocket) -> None:
    """Stan zbierania danych na żywo (OKX, Bybit; krok M1 Mózgu AI) jako strumień."""
    state = ws.app.state
    slots: _Slots = state.stream_slots
    limits: dict[str, float] = state.stream_limits
    await ws.accept()
    origin = ws.headers.get("origin")
    if origin is not None and origin != getattr(state, "app_origin", None):
        await ws.close(code=CLOSE_POLICY, reason="obce źródło")
        return
    ip = _ip(ws)
    if ip is None:
        await ws.close(code=CLOSE_POLICY, reason="brak adresu klienta")
        return
    if not await asyncio.to_thread(_rate_allowed, ws, ip):
        await ws.close(code=CLOSE_BUSY, reason="limit zapytań wyczerpany; spróbuj później")
        return
    keys = _keys(ip, limits)
    if not slots.take(keys, int(limits["total"])):
        await ws.close(code=CLOSE_BUSY, reason="za dużo połączeń; spróbuj później")
        return
    try:
        directory: Path | None = getattr(state, "brain_status_dir", None)
        if directory is None:
            await ws.close(code=CLOSE_UNAVAILABLE, reason="dane na żywo niedostępne")
            return
        await _serve(ws, directory, state.clock, limits, state.stream_cache)
    except WebSocketDisconnect:
        pass
    except Exception:
        # błąd serwera nie zostawia połączenia ani miejsca (recenzja N4); jak 500 w GET
        log.exception("strumień: błąd obsługi połączenia")
        if ws.client_state == WebSocketState.CONNECTED:
            with contextlib.suppress(Exception):
                await ws.close(code=CLOSE_UNAVAILABLE, reason="błąd serwera")
    finally:
        slots.give(keys)


async def _serve(
    ws: WebSocket,
    directory: Path,
    clock: Callable[[], object],
    limits: dict[str, float],
    cache: _Cache,
) -> None:
    def now_ms() -> int:
        return int(clock().timestamp() * 1000)  # type: ignore[attr-defined]

    loop = asyncio.get_running_loop()
    client = asyncio.ensure_future(_watch_client(ws))
    try:
        last = await asyncio.to_thread(_signature, directory)
        await ws.send_text(await asyncio.to_thread(cache.message, directory, last, now_ms()))
        start = loop.time()
        last_sent = start
        while not client.done():
            await asyncio.wait({client}, timeout=limits["poll_s"])
            if client.done():
                # wiadomość od klienta (protokół jednokierunkowy) albo rozłączenie
                if ws.client_state == WebSocketState.CONNECTED:
                    await ws.close(code=CLOSE_POLICY, reason="strumień tylko do odczytu")
                return
            now = loop.time()
            if now - start >= limits["lifetime_s"]:
                await ws.close(code=1000, reason="koniec czasu połączenia; połącz ponownie")
                return
            current = await asyncio.to_thread(_signature, directory)
            if current != last:
                last = current
                text = await asyncio.to_thread(cache.message, directory, last, now_ms())
                await ws.send_text(text)
                last_sent = now
            elif now - last_sent >= limits["ping_s"]:
                await ws.send_text('{"type":"ping"}')
                last_sent = now
    finally:
        client.cancel()
        with contextlib.suppress(asyncio.CancelledError, WebSocketDisconnect, RuntimeError):
            await client


def install(app_state: object, **overrides: float) -> None:
    """Stan endpointu w `app.state` (liczniki i progi; testy podają krótsze czasy)."""
    limits = {
        "per_ip": float(MAX_PER_IP),
        "per_net": float(MAX_PER_NET),
        "total": float(MAX_TOTAL),
        "poll_s": POLL_S,
        "ping_s": PING_S,
        "lifetime_s": MAX_LIFETIME_S,
    }
    limits.update(overrides)
    app_state.stream_slots = _Slots()  # type: ignore[attr-defined]
    app_state.stream_cache = _Cache()  # type: ignore[attr-defined]
    app_state.stream_limits = limits  # type: ignore[attr-defined]
