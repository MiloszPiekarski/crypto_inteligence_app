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
  i `MAX_TOTAL` łącznie, nadmiar: 1013. Liczniki są wspólne dla wszystkich procesów api
  (`uvicorn --workers`, E15 N3, 28.12.2026) w Valkey: każde połączenie ma dzierżawę
  (`LEASE_S`) w zbiorze sortowanym na klucz (adres, sieć, łącznie), odnawianą w trakcie
  połączenia; zajęcie, odnowienie i zwolnienie to skrypty Lua (atomowo, czas z `TIME`
  serwera), a dzierżawa procesu, który padł, wygasa sama. Valkey niedostępny: limity
  w pamięci procesu podzielone przez liczbę procesów (`WEB_CONCURRENCY`, ta sama zmienna
  ustawia `--workers` uvicorn), więc suma po procesach nie przekracza limitów; po błędzie
  Valkey przez `BREAKER_S` nie pytamy go wcale. Połączenie, którego miejsce nie zostało
  potwierdzone przez `LEASE_S` (dzierżawa utracona albo miejsce z czasu awarii), kończy się
  kodem 1013 (recenzja `produkt-02-dwa-procesy-api-recenzja.md`, D1–D3);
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
import time
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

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
LEASE_S = 60.0  # dzierżawa miejsca w Valkey; odnawiana co LEASE_S / 3
BREAKER_S = 5.0  # po błędzie Valkey tyle sekund od razu limity procesu (recenzja D3)
SLOT_PREFIX = "ws:slots:"
TOTAL_KEY = "total"

# KEYS: klucze miejsc (adres, [sieć], łącznie); ARGV: identyfikator połączenia, dzierżawa w ms,
# limity kluczy w tej samej kolejności. Najpierw usuwa wygasłe dzierżawy, potem zajmuje miejsce
# na wszystkich kluczach albo na żadnym (1 = zajęte, 0 = pełno).
TAKE_SCRIPT = """
local t = redis.call('TIME')
local now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
local lease = tonumber(ARGV[2])
for i, key in ipairs(KEYS) do
  redis.call('ZREMRANGEBYSCORE', key, '-inf', now)
  if redis.call('ZCARD', key) >= tonumber(ARGV[2 + i]) then
    return 0
  end
end
for _, key in ipairs(KEYS) do
  redis.call('ZADD', key, now + lease, ARGV[1])
  redis.call('PEXPIRE', key, lease * 2)
end
return 1
"""
# Odnowienie tylko istniejącej dzierżawy (XX): po wygaśnięciu albo utracie danych Valkey
# połączenie nie wraca do licznika ponad limit, tylko dokańcza swój czas.
RENEW_SCRIPT = """
local t = redis.call('TIME')
local now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
local lease = tonumber(ARGV[2])
local kept = 0
for _, key in ipairs(KEYS) do
  kept = kept + redis.call('ZADD', key, 'XX', 'CH', now + lease, ARGV[1])
  if redis.call('EXISTS', key) == 1 then
    redis.call('PEXPIRE', key, lease * 2)
  end
end
return kept
"""
RELEASE_SCRIPT = """
for _, key in ipairs(KEYS) do
  redis.call('ZREM', key, ARGV[1])
end
return 1
"""


class SlotClient(Protocol):
    """Część klienta Valkey potrzebna miejscom (ten sam klient co limity zapytań)."""

    def eval(self, script: str, numkeys: int, *keys_and_args: str | int) -> object: ...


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


@dataclass(frozen=True)
class _Lease:
    """Zajęte miejsce: w Valkey (`member`) albo w pamięci procesu (`member` None)."""

    keys: tuple[tuple[str, int], ...]
    member: str | None


class _SharedSlots:
    """Miejsca wspólne dla procesów api w Valkey; bez Valkey limity procesu podzielone przez
    liczbę procesów (`workers`). Bez klienta i przy jednym procesie: jak dawniej `_Slots`.

    Recenzja `produkt-02-dwa-procesy-api-recenzja.md`: po błędzie Valkey przez `BREAKER_S` nie
    pytamy go wcale (D3: wolny Valkey nie zajmuje wątków każdym połączeniem); odnowienie mówi,
    czy dzierżawa nadal się liczy (D2), a miejsce w pamięci procesu przy skonfigurowanym Valkey
    nie odnawia się (połączenie z czasu awarii kończy się po `lease_s` i wraca na wspólny
    licznik)."""

    def __init__(
        self,
        client: SlotClient | None,
        workers: int,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._workers = max(1, workers)
        self._clock = clock
        self._down_until = 0.0
        self.local = _Slots()

    def _usable(self) -> bool:
        return self._client is not None and self._clock() >= self._down_until

    def _failed(self, what: str, exc: Exception) -> None:
        self._down_until = self._clock() + BREAKER_S
        log.warning("Valkey miejsc: %s nieudane: %s", what, type(exc).__name__)

    def take(self, keys: list[tuple[str, int]], total: int, lease_s: float) -> _Lease | None:
        if self._client is not None and self._usable():
            member = uuid.uuid4().hex
            all_keys = [*keys, (TOTAL_KEY, total)]
            try:
                taken = self._client.eval(
                    TAKE_SCRIPT,
                    len(all_keys),
                    *[SLOT_PREFIX + k for k, _ in all_keys],
                    member,
                    int(lease_s * 1000),
                    *[cap for _, cap in all_keys],
                )
            except Exception as exc:  # każdy błąd Valkey = limity procesu
                self._failed("zajęcie", exc)
            else:
                return _Lease(tuple(all_keys), member) if cast_int(taken) == 1 else None
        local = [(k, max(1, cap // self._workers)) for k, cap in keys]
        if self.local.take(local, max(1, total // self._workers)):
            return _Lease(tuple(local), None)
        return None

    def renew(self, lease: _Lease, lease_s: float) -> bool:
        """True, gdy miejsce nadal się liczy (dzierżawa odnowiona na wszystkich kluczach albo
        miejsce w pamięci procesu bez Valkey w konfiguracji)."""
        if lease.member is None:
            return self._client is None
        if self._client is None or not self._usable():
            return False
        try:
            kept = self._client.eval(
                RENEW_SCRIPT,
                len(lease.keys),
                *[SLOT_PREFIX + k for k, _ in lease.keys],
                lease.member,
                int(lease_s * 1000),
            )
        except Exception as exc:  # dzierżawa wygaśnie sama
            self._failed("odnowienie", exc)
            return False
        return cast_int(kept) == len(lease.keys)

    def give_local(self, lease: _Lease) -> bool:
        """Zwolnienie miejsca w pamięci procesu (synchronicznie, bez wątku); False = dzierżawa
        w Valkey, do zwolnienia przez `give`."""
        if lease.member is not None:
            return False
        self.local.give(list(lease.keys))
        return True

    def give(self, lease: _Lease) -> None:
        if self.give_local(lease) or self._client is None or not self._usable():
            return  # dzierżawa Valkey przy niedostępnym Valkey wygaśnie sama
        try:
            self._client.eval(
                RELEASE_SCRIPT,
                len(lease.keys),
                *[SLOT_PREFIX + k for k, _ in lease.keys],
                lease.member or "",
            )
        except Exception as exc:  # dzierżawa wygaśnie sama
            self._failed("zwolnienie", exc)


async def _take(
    slots: _SharedSlots, keys: list[tuple[str, int]], total: int, lease_s: float
) -> _Lease | None:
    """Zajęcie w wątku; anulowanie (rozłączenie, zamykanie serwera) nie gubi miejsca, które wątek
    zdążył zająć: zostaje zwolnione po zakończeniu wątku (recenzja D1)."""
    task = asyncio.ensure_future(asyncio.to_thread(slots.take, keys, total, lease_s))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:

        def release(done: asyncio.Future[_Lease | None]) -> None:
            if done.cancelled() or done.exception() is not None:
                return
            lease = done.result()
            if lease is not None and not slots.give_local(lease):
                threading.Thread(target=slots.give, args=(lease,), daemon=True).start()

        task.add_done_callback(release)
        raise


async def _give(slots: _SharedSlots, lease: _Lease) -> None:
    """Miejsce w pamięci procesu od razu; dzierżawa Valkey w wątku osłoniętym przed anulowaniem
    (recenzja D1: anulowane zadanie po rozłączeniu nie może zostawić zajętego miejsca)."""
    if slots.give_local(lease):
        return
    # Zlecenie trafia do puli wątków od razu, przed pierwszym `await`. `asyncio.to_thread` zleca
    # pracę dopiero wtedy, gdy ruszy jego zadanie; anulowane drugi raz zadanie połączenia
    # (zamykanie pętli) mogło więc nigdy nie zwolnić dzierżawy (padający test w G6p, #572).
    released = asyncio.get_running_loop().run_in_executor(None, slots.give, lease)
    await asyncio.shield(released)


def cast_int(value: object) -> int:
    """Odpowiedź skryptu jako liczba (klient zwraca int albo bajty)."""
    if isinstance(value, bytes):
        return int(value)
    if isinstance(value, (int, str)):
        return int(value)
    raise TypeError(type(value).__name__)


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
    slots: _SharedSlots = state.stream_slots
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
    lease = await _take(slots, _keys(ip, limits), int(limits["total"]), limits["lease_s"])
    if lease is None:
        await ws.close(code=CLOSE_BUSY, reason="za dużo połączeń; spróbuj później")
        return
    try:
        directory: Path | None = getattr(state, "brain_status_dir", None)
        if directory is None:
            await ws.close(code=CLOSE_UNAVAILABLE, reason="dane na żywo niedostępne")
            return

        async def renew() -> bool:
            return await asyncio.to_thread(slots.renew, lease, limits["lease_s"])

        await _serve(ws, directory, state.clock, limits, state.stream_cache, renew=renew)
    except WebSocketDisconnect:
        pass
    except Exception:
        # błąd serwera nie zostawia połączenia ani miejsca (recenzja N4); jak 500 w GET
        log.exception("strumień: błąd obsługi połączenia")
        if ws.client_state == WebSocketState.CONNECTED:
            with contextlib.suppress(Exception):
                await ws.close(code=CLOSE_UNAVAILABLE, reason="błąd serwera")
    finally:
        await _give(slots, lease)


async def _serve(  # noqa: PLR0913 (odnowienie dzierżawy jako argument nazwany)
    ws: WebSocket,
    directory: Path,
    clock: Callable[[], object],
    limits: dict[str, float],
    cache: _Cache,
    *,
    renew: Callable[[], Awaitable[bool]],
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
        last_renew = start
        last_kept = start  # ostatnia chwila, w której miejsce na pewno się liczyło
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
            if now - last_renew >= limits["lease_s"] / 3:
                last_renew = now
                if await renew():
                    last_kept = now
            if now - last_kept >= limits["lease_s"]:
                # dzierżawa wygasła albo miejsce z czasu awarii Valkey: bez liczenia połączenie
                # nie może trwać (recenzja D2); klient łączy się ponownie
                await ws.close(code=CLOSE_BUSY, reason="miejsce wygasło; połącz ponownie")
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


def install(
    app_state: object,
    *,
    valkey: SlotClient | None = None,
    workers: int = 1,
    **overrides: float,
) -> None:
    """Stan endpointu w `app.state` (liczniki i progi; testy podają krótsze czasy). `valkey`:
    miejsca wspólne dla procesów api; `workers`: liczba procesów (limity bez Valkey)."""
    limits = {
        "per_ip": float(MAX_PER_IP),
        "per_net": float(MAX_PER_NET),
        "total": float(MAX_TOTAL),
        "poll_s": POLL_S,
        "ping_s": PING_S,
        "lifetime_s": MAX_LIFETIME_S,
        "lease_s": LEASE_S,
    }
    limits.update(overrides)
    app_state.stream_slots = _SharedSlots(valkey, workers)  # type: ignore[attr-defined]
    app_state.stream_cache = _Cache()  # type: ignore[attr-defined]
    app_state.stream_limits = limits  # type: ignore[attr-defined]
