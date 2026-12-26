"""Cache danych z bazy w procesie api (E15, beta10 rozmowy 09, 26.12.2026; decyzja rozmowy 01).

Top zapytań z `pg_stat_statements` po beta10 (run staging-admin 51914958012): 96% czasu zapytań
api dawały dwa odczyty wykonywane przy każdym żądaniu:

- ostatnie dowody agentów (`latest_evidence`, `DISTINCT ON` na `evidence`): 14 366 wywołań po
  37 ms; dowody zapisuje worker raz na godzinę;
- świece 1d agregowane z 1h (`candles`, `date_bin` na `candles_ref`) dla prognozy: 14 367
  wywołań po 17 ms.

Obie warstwy owijają czytniki z bazy tylko w procesie api (`create_app` bez czytników z testów),
bez zmian w modułach E7 i marketdata. Zasady jak przy statystykach sygnałów (#532): jedno
przeliczenie naraz na klucz (wygasły wpis przy ok. 100 żądaniach/s nie daje stu równoległych
zapytań), wynik równy odczytowi wprost (test), błąd odczytu nie jest zapamiętywany.

- **Dowody:** TTL `EVIDENCE_TTL_S` (60 s): dowód nowszy niż minuta może się pojawić o minutę
  później; wiek oceny i dowodów liczony jest w godzinach.
- **Świece:** bez okna nieaktualności. Klucz zawiera `generation` słuchacza zdarzeń cache
  (`cache.Invalidator`), które podbija każde `candle.closed` i każde ponowne połączenie; bez
  zdrowego słuchacza (brak Valkey, przerwa w XREAD) odczyt idzie prosto z bazy, jak przy cache
  odpowiedzi. TTL `CANDLES_TTL_S` tylko ogranicza pamięć.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from typing import Any, Protocol
from uuid import UUID

from goatcash.agents.api import AnalysisReader, Evidence
from goatcash.marketdata.api import ApiTimeframe, Bar, MarketReader

EVIDENCE_TTL_S = 60.0
CANDLES_TTL_S = 600.0
MAX_ENTRIES = 2048  # aktywa × horyzonty × parametry świec; najstarsze wypadają


class Generation(Protocol):
    """Część `cache.Invalidator` potrzebna cache świec."""

    def healthy(self) -> bool: ...

    @property
    def generation(self) -> int: ...


class TtlCache:
    """Wartości na klucz przez `ttl_s`; jedno przeliczenie naraz na klucz (blokada klucza)."""

    def __init__(
        self,
        ttl_s: float,
        *,
        max_entries: int = MAX_ENTRIES,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl_s
        self._max = max_entries
        self._clock = clock
        self._data: OrderedDict[Hashable, tuple[float, Any]] = OrderedDict()
        self._locks: dict[Hashable, threading.Lock] = {}
        self._mu = threading.Lock()

    def _fresh(self, key: Hashable) -> tuple[bool, Any]:
        with self._mu:
            found = self._data.get(key)
            if found is not None and self._clock() - found[0] < self._ttl:
                return True, found[1]
            return False, None

    def get(self, key: Hashable, load: Callable[[], Any]) -> Any:
        hit, value = self._fresh(key)
        if hit:
            return value
        with self._mu:
            lock = self._locks.setdefault(key, threading.Lock())
        with lock:
            hit, value = self._fresh(key)  # policzone przez wątek, na który czekaliśmy
            if hit:
                return value
            value = load()  # wyjątek przechodzi dalej i nic nie zostaje zapamiętane
            with self._mu:
                self._data[key] = (self._clock(), value)
                self._data.move_to_end(key)
                while len(self._data) > self._max:
                    old, _ = self._data.popitem(last=False)
                    self._locks.pop(old, None)
            return value


class CachedAnalysisReader:
    """`AnalysisReader` z cache `latest_evidence`; pozostałe metody bez zmian."""

    def __init__(
        self,
        inner: AnalysisReader,
        ttl_s: float = EVIDENCE_TTL_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._inner = inner
        self._cache = TtlCache(ttl_s, clock=clock)

    def latest_evidence(self, asset: str, horizon: str | None) -> list[Evidence]:
        found: list[Evidence] = self._cache.get(
            ("evidence", asset, horizon), lambda: list(self._inner.latest_evidence(asset, horizon))
        )
        return list(found)  # kopia listy: wywołujący nie zmienia wpisu cache

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


class CachedMarketReader:
    """`MarketReader` z cache `candles` unieważnianym przez `candle.closed`; reszta bez zmian."""

    def __init__(
        self, inner: MarketReader, events: Generation | None, ttl_s: float = CANDLES_TTL_S
    ) -> None:
        self._inner = inner
        self._events = events
        self._cache = TtlCache(ttl_s)

    def candles(
        self, public_id: UUID, timeframe: ApiTimeframe, before_ms: int | None, limit: int
    ) -> list[Bar]:
        events = self._events
        if events is None or not events.healthy():
            return self._inner.candles(public_id, timeframe, before_ms, limit)
        key = ("candles", events.generation, public_id, timeframe, before_ms, limit)
        found: list[Bar] = self._cache.get(
            key, lambda: list(self._inner.candles(public_id, timeframe, before_ms, limit))
        )
        return list(found)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)
