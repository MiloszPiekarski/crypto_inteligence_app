"""Cache odpowiedzi rynkowych w Valkey (roadmapa E6, punkt 3 ścieżki pracy; bramka G6p).

- **Co:** odpowiedzi 200 na GET endpointów rynkowych (`/v1/assets…`, `/v1/market/overview`),
  całe ciało JSON. Klucz: ścieżka i posortowane parametry zapytania.
- **TTL** dopasowany do interwału: do końca bieżącego okresu UTC (świece `1h`/`4h`/`1d`
  według parametru `timeframe`, pozostałe endpointy do końca bieżącej godziny), najwyżej
  doba; po tej chwili dane i tak mogą się zmienić (nowa świeca).
- **Unieważnianie po `candle.closed`:** każda instancja api czyta strumień `ev:candle.closed`
  przez `XREAD` (bez grupy konsumentów, więc każda dostaje każde zdarzenie; decyzja
  właściciela 28.11.2026) i podbija licznik wersji aktywa (`INCR`). Wersje (globalna
  i aktywa) są częścią klucza i są czytane **przed** zapytaniem do bazy, więc odpowiedź
  policzona przed zdarzeniem, a zapisana po nim, ląduje pod starą wersją i nie zostanie
  odczytana (bez wyścigu). Zdarzenie bez rozpoznawalnego aktywa podbija wersję globalną.
- **Brak Valkey nie daje nieaktualnych danych:** cache jest używany tylko wtedy, gdy
  słuchacz strumienia tej instancji jest zdrowy (ostatnie udane `XREAD` niedawno); po
  każdym (ponownym) połączeniu słuchacz podbija wersję globalną (mógł przegapić zdarzenia)
  i czyta tylko nowe zdarzenia. Błąd Valkey przy odczycie albo zapisie = odpowiedź prosto
  z bazy. Nagłówek `Cache-Status` (RFC 9211): `goatcash; hit`, `; fwd=miss` albo
  `; fwd=bypass`.
- **Przegląd rynku i oceny (E9):** przegląd zawiera ostatnią ocenę aktywa, która powstaje
  kilka minut po świecy (worker: cechy, agenci, ocena). Słuchacz czyta też
  `ev:assessment.updated`; to zdarzenie i `candle.closed` podbijają wersję przeglądu
  (`ver:overview`), więc przegląd nie pokazuje starej oceny do końca godziny.
  `/v1/assets/{id}/assessment` nie jest buforowany w Valkey (krótko w procesie, niżej).
- Status DQ w przeglądzie zmienia się bez zdarzenia; jego opóźnienie ogranicza TTL przeglądu
  (koniec bieżącej godziny).
- **Kopia w procesie (E15, profil py-spy rozmowy 09 z 30.12.2026):** trafienie w Valkey to dwa
  synchroniczne polecenia (MGET wersji i GET) w pętli zdarzeń; ResponseCache z redis-py dawał
  ok. 24% czasu CPU api pod beta10. Słuchacz każdej instancji widzi każde zdarzenie, więc trzyma
  też wersje w pamięci procesu (podbijane razem z INCR w Valkey i przy każdym połączeniu).
  Odpowiedź zapisana w Valkey albo odczytana z niego trafia też do kopii w procesie pod
  wersjami lokalnymi odczytanymi **przed** zapytaniem (ta sama zasada co przy Valkey: odpowiedź
  sprzed zdarzenia ląduje pod starą wersją). Trafienie w kopii nie wysyła nic do Valkey.
  Ten sam warunek zdrowego słuchacza, TTL jak w Valkey, limit `LOCAL_MAX_BYTES` na proces.
- **Ocena, perspektywa i sygnał aktywa (E15):** zależą od zegara (wiek oceny, ważność sygnału,
  następne sprawdzenie), więc nie idą do Valkey; w procesie są trzymane krótko
  (`SHORT_TTL_S`, 15 s) pod wersją globalną, aktywa i przeglądu (`assessment.updated`
  i `candle.closed` unieważniają od razu). Nowy sygnał z workera (bez zdarzenia) pojawia się
  najwyżej 15 s później, a sygnał wygasły (`entry_valid_until`) albo rozliczony bez nowego
  zdarzenia bywa jeszcze do 15 s pokazany jako aktywny, z `next_check` sprzed tej chwili
  (tylko wyświetlanie: bot papierowy i E14 nie czytają tego endpointu; recenzja N3); granice
  wieku oceny przesuwają się najwyżej o 15 s. Kopia w procesie zależy od słuchacza własnego
  procesu: zdarzenie widzi on najpóźniej po `STALE_AFTER_S`, inaczej jest niezdrowy, a cache
  omijany (recenzja N2). Odpowiedzi nie
  zależą od konta ani nagłówków (endpointy publiczne, bez zależności od użytkownika).
- **Jedno liczenie naraz i zapas przeglądu (E15, soak i beta10 rozmowy 09, 31.12.2026):**
  równoczesne chybienia tego samego klucza w procesie czekają na jedno liczenie i dostają jego
  odpowiedź, także inną niż 200 (np. 503 z `Retry-After`: kolejne liczenie pod tym samym
  obciążeniem tylko dokłada pracy bazie); po anulowaniu liczenia czekający liczą sami.
  Przegląd rynku liczy się o pełnej godzinie (po `candle.closed` i nowych ocenach) kilka
  zapytań na aktywo w jednym terminie `OVERVIEW_BUDGET_S`; pod beta10 przekraczał termin
  (11 × 503 `QueryCanceled`). Dlatego proces trzyma ostatni dobry przegląd i przez
  `STALE_S` (60 s) od pierwszego chybienia po nim podaje go czekającym od razu, a liczącemu,
  gdy liczenie skończy się inaczej niż 200 (nagłówek `Cache-Status: goatcash; hit;
  detail=stale`). Przegląd bywa więc do 60 s starszy niż ostatnie zdarzenie, nigdy dłużej
  (decyzja asystenta, zgoda ogólna właściciela 16.12.2026); po 60 s bez udanego liczenia
  błąd idzie do klienta jak dotąd.
  Beta10 po #607 (01.01.2027): przegląd 0 × 503, ale to samo zjawisko przeszło na ocenę
  i prognozę (243 + 5 × 503 „czytnik danych rynkowych zajęty”): po `assessment.updated` kopie
  15 s wszystkich aktywów znikają naraz. Zapas obejmuje więc także ocenę, prognozę i sygnał
  aktywa (`SHORT`), na tych samych zasadach i z tym samym limitem 60 s (decyzja asystenta,
  zgoda ogólna właściciela 16.12.2026); sygnał pochodzi dalej wyłącznie z silnika sygnałów,
  zapas podaje tylko jego ostatnią odpowiedź sprzed najwyżej 60 s.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from typing import Any, Protocol, cast
from urllib.parse import parse_qsl
from uuid import UUID

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from goatcash.fusion.api import ASSESSMENT_UPDATED
from goatcash.marketdata.api import CANDLE_STREAM, asset_public_id

log = logging.getLogger("goatcash.api.cache")
PREFIX = "api:v1"
GLOBAL = f"{PREFIX}:ver:all"
OVERVIEW = f"{PREFIX}:ver:overview"
OVERVIEW_PATH = "/v1/market/overview"
ASSESSMENT_STREAM = f"ev:{ASSESSMENT_UPDATED}"
STREAMS = (CANDLE_STREAM, ASSESSMENT_STREAM)
HOUR_S = 3600
OK = 200
PERIOD_S = {"1h": HOUR_S, "4h": 4 * HOUR_S, "1d": 24 * HOUR_S}
MAX_TTL_S = 24 * HOUR_S
BLOCK_MS = 5000  # XREAD BLOCK; słuchacz zdrowy, gdy ostatnie XREAD skończyło się niedawno
STALE_AFTER_S = 3 * BLOCK_MS / 1000
# Tylko kanoniczny zapis UUID (recenzja N4): inny zapis tego samego aktywa omija cache, zamiast
# trafić pod klucz wersji, którego `candle.closed` nie podbija.
UUID_RE = r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}"
CACHED = re.compile(rf"^/v1/(assets(/{UUID_RE}(/(candles|indicators))?)?|market/overview)$")
SHORT = re.compile(rf"^/v1/assets/{UUID_RE}/(assessment|outlook|signal)$")
SHORT_TTL_S = 15
LOCAL_MAX_BYTES = 32 * 1024 * 1024
LOCAL_MAX_ENTRIES = 4096
ASSET_IN_PATH = re.compile(rf"^/v1/assets/({UUID_RE})")
STALE_PATHS = frozenset({OVERVIEW_PATH})  # ścieżki z zapasem ostatniej dobrej odpowiedzi
STALE_S = 60  # jak długo po pierwszym chybieniu wolno podać zapas
STALE_MAX_KEYS = 512  # zapas na proces: ścieżka z parametrami, najstarsze wypadają
STALE_MAX_BYTES = 8 * 1024 * 1024  # łączny rozmiar zapasu na proces


class Valkey(Protocol):
    """Część klienta redis-py używana przez cache (atrapa w testach ma te same metody)."""

    def get(self, name: str) -> Any: ...
    def mget(self, keys: list[str]) -> list[Any]: ...
    def set(self, name: str, value: bytes, ex: int) -> Any: ...
    def incr(self, name: str) -> Any: ...
    def xread(self, streams: dict[str, str], count: int, block: int) -> Any: ...
    def xrevrange(self, name: str, max: str, min: str, count: int) -> Any: ...


def ttl_seconds(path: str, query: list[tuple[str, str]], now: float) -> int:
    """Sekundy do końca bieżącego okresu interwału (co najmniej 1, najwyżej doba)."""
    timeframe = dict(query).get("timeframe", "")
    period = (
        PERIOD_S.get(timeframe, HOUR_S) if path.endswith(("/candles", "/indicators")) else HOUR_S
    )
    left = period - int(now) % period
    return max(1, min(left, MAX_TTL_S))


def asset_version_key(public_id: UUID | str) -> str:
    return f"{PREFIX}:ver:{str(public_id).lower()}"


def asset_from_event(fields: dict[Any, Any]) -> UUID | None:
    """Publiczny identyfikator aktywa bazowego z koperty `candle.closed` (None = nieznane)."""
    raw = fields.get("event", fields.get(b"event"))
    try:
        text = raw.decode() if isinstance(raw, bytes) else str(raw)
        symbol = str(json.loads(text)["payload"]["symbol"])
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    base = symbol.split("-", maxsplit=1)[0] if "-" in symbol else ""
    return asset_public_id(base.upper()) if re.fullmatch(r"[A-Za-z0-9]{2,15}", base) else None


class Invalidator:
    """Słuchacz `ev:candle.closed` i `ev:assessment.updated` (XREAD) jednej instancji api;
    podbija wersje w Valkey."""

    def __init__(self, client: Valkey, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._client = client
        self._clock = clock
        self._last_ok: float | None = None
        self._last_ids: dict[str, str] | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        # Wersje w pamięci procesu (kopia odpowiedzi w procesie i cache świec
        # `datacache.CachedMarketReader`): te same klucze co w Valkey, podbijane razem z nimi;
        # odczyt bez polecenia do Valkey.
        self._local: dict[str, int] = {}

    def candle_versions(self, public_id: UUID) -> tuple[int, int]:
        """Wersja świec aktywa w procesie: (wspólna, aktywa). `candle.closed` jednej pary podbija
        tylko jej aktywo (wcześniej jedno pokolenie dla wszystkich unieważniało świece każdego
        aktywa przy każdym zamknięciu świecy, czyli wiele razy w minutach po pełnej godzinie,
        soak 31.12.2026); ponowne połączenie i zdarzenie bez aktywa podbijają wspólną."""
        local = self._local
        return local.get(GLOBAL, 0), local.get(asset_version_key(public_id), 0)

    def local_versions(self, keys: tuple[str, ...]) -> tuple[int, ...]:
        """Wersje kluczy w pamięci procesu (0 = jeszcze nie podbita)."""
        local = self._local
        return tuple(local.get(k, 0) for k in keys)

    def _bump(self, key: str) -> None:
        self._local[key] = self._local.get(key, 0) + 1

    def healthy(self) -> bool:
        last = self._last_ok
        return last is not None and self._clock() - last < STALE_AFTER_S

    def connect(self) -> None:
        """Start albo powrót po błędzie: mogły przepaść zdarzenia, więc wszystko nieważne."""
        self._last_ok = None
        last: dict[str, str] = {}
        for stream in STREAMS:
            newest = self._client.xrevrange(stream, max="+", min="-", count=1)
            last[stream] = _id(newest[0][0]) if newest else "0-0"
        self._last_ids = last
        self._client.incr(GLOBAL)
        self._bump(GLOBAL)
        self._last_ok = self._clock()

    def poll(self, block_ms: int = BLOCK_MS) -> int:
        """Jedno XREAD; zwraca liczbę zdarzeń. Wyjątek Valkey = słuchacz niezdrowy."""
        try:
            if self._last_ids is None:
                self.connect()
            last = cast(dict[str, str], self._last_ids)
            reply = cast(
                list[tuple[Any, list[tuple[Any, dict[Any, Any]]]]] | None,
                self._client.xread(dict(last), count=500, block=block_ms),
            )
            handled = 0
            for stream, entries in reply or []:
                name = _id(stream)
                for entry_id, fields in entries:
                    if name == CANDLE_STREAM:
                        asset = asset_from_event(fields)
                        key = GLOBAL if asset is None else asset_version_key(asset)
                        self._client.incr(key)
                        self._bump(key)
                    self._client.incr(OVERVIEW)
                    self._bump(OVERVIEW)
                    last[name] = _id(entry_id)
                    handled += 1
        except Exception:
            # Stan nieznany (mogło przepaść zdarzenie): cache wyłączony do ponownego connect().
            self._last_ok = None
            self._last_ids = None
            raise
        self._last_ok = self._clock()
        return handled

    def run(self) -> None:
        backoff = 1.0
        while not self._stop.is_set():
            try:
                self.poll()
                backoff = 1.0
            except Exception as exc:
                log.warning("słuchacz zdarzeń: %s; cache wyłączony", type(exc).__name__)
                self._stop.wait(backoff)
                backoff = min(backoff * 2, 30.0)

    def start(self) -> None:
        self._thread = threading.Thread(target=self.run, name="cache-invalidator", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()


def _id(value: Any) -> str:
    return value.decode() if isinstance(value, bytes) else str(value)


@dataclass
class _Outcome:
    """Odpowiedź aplikacji zebrana przez middleware (do zapisu, podziału i ponownego wysłania)."""

    status: int
    headers: list[tuple[bytes, bytes]]
    body: bytes
    json: bool
    sent: bool  # czy już poszła do klienta

    @property
    def ok(self) -> bool:
        return self.status == OK and self.json


@dataclass
class _Stale:
    """Ostatnia dobra odpowiedź ścieżki z zapasem: klucz kopii w procesie, treść i chwila
    pierwszego chybienia po niej (None, póki jest aktualna)."""

    key: Hashable
    body: bytes
    missed_at: float | None = None


class LocalResponses:
    """Kopia odpowiedzi w pamięci procesu: klucz z wersjami lokalnymi, wygaśnięcie, limit bajtów
    i wpisów (najstarsze użycie wypada pierwsze)."""

    def __init__(
        self, max_bytes: int = LOCAL_MAX_BYTES, max_entries: int = LOCAL_MAX_ENTRIES
    ) -> None:
        self._max_bytes = max_bytes
        self._max_entries = max_entries
        self._data: OrderedDict[Hashable, tuple[float, bytes]] = OrderedDict()
        self._bytes = 0
        self._mu = threading.Lock()

    def get(self, key: Hashable, now: float) -> bytes | None:
        with self._mu:
            found = self._data.get(key)
            if found is None:
                return None
            if found[0] <= now:
                self._drop(key)
                return None
            self._data.move_to_end(key)
            return found[1]

    def put(self, key: Hashable, body: bytes, expires_at: float) -> None:
        if len(body) > self._max_bytes:
            return
        with self._mu:
            if key in self._data:
                self._drop(key)
            self._data[key] = (expires_at, body)
            self._bytes += len(body)
            while self._bytes > self._max_bytes or len(self._data) > self._max_entries:
                self._drop(next(iter(self._data)))

    def _drop(self, key: Hashable) -> None:
        _, body = self._data.pop(key)
        self._bytes -= len(body)

    @property
    def size(self) -> tuple[int, int]:
        """(wpisy, bajty) do testów."""
        with self._mu:
            return len(self._data), self._bytes


class ResponseCache:
    """Middleware ASGI cache odpowiedzi 200 dla GET endpointów rynkowych (Valkey i kopia
    w procesie) oraz krótkiej kopii w procesie dla oceny, perspektywy i sygnału aktywa."""

    def __init__(
        self,
        app: ASGIApp,
        client: Valkey | None,
        invalidator: Invalidator | None,
        now: Callable[[], float] = time.time,
        local: LocalResponses | None = None,
    ) -> None:
        self.app = app
        self._client = client
        self._invalidator = invalidator
        self._now = now
        self._local = local if local is not None else LocalResponses()
        # Jedno liczenie naraz na klucz kopii w procesie (soak rozmowy 09, 31.12.2026): po
        # `candle.closed` i nowych ocenach o pełnej godzinie każde równoczesne chybienie liczyło
        # przegląd rynku osobno, przeglądy zajmowały całą pulę czytnika i odpowiedzi kończyły się
        # po ok. 30 s 503 z `Retry-After`. Teraz pierwsze chybienie liczy, a pozostałe w tym
        # procesie czekają na jego odpowiedź (każdą); po anulowaniu liczenia liczą same.
        self._inflight: dict[Hashable, asyncio.Future[_Outcome | None]] = {}
        self._stale: OrderedDict[Hashable, _Stale] = OrderedDict()
        self._stale_bytes = 0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        get = scope["type"] == "http" and scope.get("method") == "GET"
        short = get and SHORT.match(path) is not None
        if not short and not (get and CACHED.match(path)):
            await self.app(scope, receive, send)
            return
        client, inv = self._client, self._invalidator
        if client is None or inv is None or not inv.healthy():
            await self._forward(scope, receive, send, "bypass")
            return
        query = _query(scope)
        # Wersje lokalne przed jakimkolwiek odczytem: odpowiedź sprzed zdarzenia, zapisana po
        # nim, trafia pod starą wersję i nie zostanie odczytana.
        local_key = _local_key(inv, path, query, short=short)
        now = self._now()
        hit = self._local.get(local_key, now)
        if hit is not None:
            await _send_cached(send, hit)
            return
        stale = self._stale_body(path, query, local_key, now)
        leader = self._inflight.get(local_key)
        if leader is not None:
            await self._follow(leader, stale, (scope, receive, send))
            return
        result: asyncio.Future[_Outcome | None] = asyncio.get_running_loop().create_future()
        self._inflight[local_key] = result
        out: _Outcome | None = None
        try:
            out = await self._lead(client, (scope, receive, send), local_key, short, stale)
        finally:
            del self._inflight[local_key]
            result.set_result(out)

    async def _follow(
        self,
        leader: asyncio.Future[_Outcome | None],
        stale: bytes | None,
        asgi: tuple[Scope, Receive, Send],
    ) -> None:
        """Chybienie przy liczeniu w toku: zapas od razu, inaczej odpowiedź liczącego (każda);
        po anulowaniu liczenia liczy samo, bez cache."""
        scope, receive, send = asgi
        if stale is not None:
            await _send_cached(send, stale, STALE_HIT)
            return
        done = await asyncio.shield(leader)
        if done is None:
            await self._forward(scope, receive, send, "bypass")
        elif done.ok:
            await _send_cached(send, done.body)
        else:
            await _replay(send, done)

    async def _lead(
        self,
        client: Valkey,
        asgi: tuple[Scope, Receive, Send],
        local_key: Hashable,
        short: bool,
        stale: bytes | None,
    ) -> _Outcome:
        """Liczenie chybienia; przy zapasie odpowiedź wstrzymana, a 503 i inne błędy zastępuje
        zapas."""
        scope, receive, send = asgi
        path = scope.get("path", "")
        query = _query(scope)
        now = self._now()
        if short:
            out = await self._forward(scope, receive, send, "miss", hold=stale is not None)
            if out.ok:
                self._local.put(local_key, out.body, now + SHORT_TTL_S)
        else:
            out = await self._shared(client, asgi, local_key, now, hold=stale is not None)
        if out.ok:
            self._stale_put(path, query, local_key, out.body)
        if not out.sent:
            if stale is not None and out.status != OK:
                await _send_cached(send, stale, STALE_HIT)
            else:
                await _replay(send, out)
        return out

    def _stale_body(
        self, path: str, query: list[tuple[str, str]], local_key: Hashable, now: float
    ) -> bytes | None:
        """Zapas ścieżki przy chybieniu kopii w procesie: ostatnia dobra treść, najwyżej
        `STALE_S` od pierwszego chybienia po niej."""
        if not _has_stale(path):
            return None
        entry = self._stale.get((path, tuple(_canonical(query))))
        if entry is None:
            return None
        if entry.missed_at is None:
            entry.missed_at = now
        return entry.body if now - entry.missed_at <= STALE_S else None

    def _stale_put(
        self, path: str, query: list[tuple[str, str]], local_key: Hashable, body: bytes
    ) -> None:
        if not _has_stale(path) or len(body) > STALE_MAX_BYTES:
            return
        name = (path, tuple(_canonical(query)))
        old = self._stale.pop(name, None)
        if old is not None:
            self._stale_bytes -= len(old.body)
        self._stale[name] = _Stale(local_key, body)
        self._stale_bytes += len(body)
        while len(self._stale) > STALE_MAX_KEYS or self._stale_bytes > STALE_MAX_BYTES:
            _, dropped = self._stale.popitem(last=False)
            self._stale_bytes -= len(dropped.body)

    async def _shared(
        self,
        client: Valkey,
        asgi: tuple[Scope, Receive, Send],
        local_key: Hashable,
        now: float,
        *,
        hold: bool,
    ) -> _Outcome:
        """Odpowiedź z Valkey albo policzona i zapisana w Valkey; w obu razach też w procesie.
        Trafienie w Valkey nie jest wysyłane (wysyła wołający); policzona odpowiedź idzie do
        klienta od razu, chyba że `hold`."""
        scope, receive, send = asgi
        path = scope.get("path", "")
        query = _query(scope)
        ttl = ttl_seconds(path, query, now)
        try:
            key = self._key(client, path, query)
            stored = client.get(key)
        except Exception as exc:
            log.warning("cache: odczyt nieudany (%s)", type(exc).__name__)
            return await self._forward(scope, receive, send, "bypass", hold=hold)
        if stored is not None:
            body = stored if isinstance(stored, bytes) else str(stored).encode()
            self._local.put(local_key, body, now + ttl)
            return _Outcome(OK, _hit_headers(body, HIT), body, json=True, sent=False)
        out = await self._forward(scope, receive, send, "miss", hold=hold)
        if out.ok:
            self._local.put(local_key, out.body, now + ttl)
            try:
                client.set(key, out.body, ex=ttl)
            except Exception as exc:
                log.warning("cache: zapis nieudany (%s)", type(exc).__name__)
        return out

    @staticmethod
    def _key(client: Valkey, path: str, query: list[tuple[str, str]]) -> str:
        versions = [_id(v) if v is not None else "0" for v in client.mget(_version_keys(path))]
        canonical = json.dumps([path, _canonical(query)], separators=(",", ":"))
        digest = hashlib.sha256(canonical.encode()).hexdigest()
        return f"{PREFIX}:resp:{versions[0]}:{versions[1]}:{digest}"

    async def _forward(
        self, scope: Scope, receive: Receive, send: Send, state: str, *, hold: bool = False
    ) -> _Outcome:
        """Przekazuje zapytanie do aplikacji i zbiera odpowiedź; z `hold` nic nie wysyła
        (wysyła wołający po ocenie wyniku). `ok` tylko dla 200 JSON policzonego jako `miss`."""
        start: dict[str, Any] = {"status": 0, "headers": [], "json": False}
        chunks: list[bytes] = []

        async def capture(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                start["status"] = int(message["status"])
                start["json"] = state == "miss" and any(
                    k.lower() == b"content-type" and v == b"application/json" for k, v in headers
                )
                headers.append((b"cache-status", f"goatcash; fwd={state}".encode()))
                start["headers"] = headers
                message["headers"] = headers
            elif message["type"] == "http.response.body":
                chunks.append(message.get("body", b""))
            if not hold:
                await send(message)

        await self.app(scope, receive, capture)
        return _Outcome(
            int(start["status"]),
            cast(list[tuple[bytes, bytes]], start["headers"]),
            b"".join(chunks),
            json=bool(start["json"]),
            sent=not hold,
        )


def _version_keys(path: str) -> list[str]:
    """Klucze wersji odpowiedzi: globalna i aktywa (albo przeglądu, albo żadna)."""
    match = ASSET_IN_PATH.match(path)
    if match:
        return [GLOBAL, asset_version_key(match.group(1))]
    return [GLOBAL, OVERVIEW if path == OVERVIEW_PATH else f"{PREFIX}:ver:none"]


def _has_stale(path: str) -> bool:
    """Czy ścieżka ma zapas ostatniej dobrej odpowiedzi (przegląd, ocena, prognoza, sygnał)."""
    return path in STALE_PATHS or SHORT.match(path) is not None


def _local_key(
    inv: Invalidator, path: str, query: list[tuple[str, str]], *, short: bool
) -> Hashable:
    """Klucz kopii w procesie: wersje lokalne (przy ocenie, perspektywie i sygnale także
    przeglądu, bo podbija ją `assessment.updated`), ścieżka i posortowane parametry."""
    keys = _version_keys(path) + ([OVERVIEW] if short else [])
    return (inv.local_versions(tuple(keys)), path, tuple(_canonical(query)))


def _canonical(query: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Pary posortowane po nazwie, a powtórzenia jednej nazwy w kolejności z adresu (sortowanie
    stabilne): `?h=1d&h=4h` i `?h=4h&h=1d` to różne klucze, bo aplikacja bierze ostatnią
    wartość (recenzja N1); inna kolejność różnych parametrów daje ten sam klucz."""
    return sorted(query, key=lambda pair: pair[0])


def _query(scope: Scope) -> list[tuple[str, str]]:
    raw = scope.get("query_string", b"").decode("latin-1")
    return parse_qsl(raw, keep_blank_values=True)


HIT = b"goatcash; hit"
STALE_HIT = b"goatcash; hit; detail=stale"


def _hit_headers(body: bytes, status: bytes) -> list[tuple[bytes, bytes]]:
    return [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode()),
        (b"cache-status", status),
    ]


async def _send_cached(send: Send, body: bytes, status: bytes = HIT) -> None:
    await _replay(send, _Outcome(OK, _hit_headers(body, status), body, json=True, sent=False))


async def _replay(send: Send, out: _Outcome) -> None:
    """Wysyła zebraną odpowiedź jednym ciałem (nagłówki jak u liczącego)."""
    await send({"type": "http.response.start", "status": out.status, "headers": out.headers})
    await send({"type": "http.response.body", "body": out.body})
