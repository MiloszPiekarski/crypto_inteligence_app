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
- **Świece:** bez okna nieaktualności. Klucz zawiera wersję świec aktywa ze słuchacza zdarzeń
  cache (`cache.Invalidator.candle_versions`): `candle.closed` pary podbija jej aktywo, ponowne
  połączenie wszystkie; bez zdrowego słuchacza (brak Valkey, przerwa w XREAD) odczyt idzie prosto
  z bazy, jak przy cache odpowiedzi. TTL `CANDLES_TTL_S` tylko ogranicza pamięć.

Pamięć (soak rozmowy 09, 31.12.2026: RAM api 677 → 791 MiB w 5 h, progi łamane w porcjach
z pełną godziną): do tej pory klucz świec miał jedno pokolenie dla wszystkich aktywów, więc każde
zamknięcie świecy dowolnej pary unieważniało świece każdego aktywa, a stare wpisy zostawały do
wyparcia przez limit 2048 wpisów (TTL sprawdzany tylko przy odczycie), czyli do kilkuset MiB
obiektów `Bar` na proces. Teraz: wersja na aktywo, wygasłe wpisy usuwane przy każdym zapisie
i limit łącznej liczby świec `CANDLES_MAX_BARS` w cache procesu.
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
# Świeca `Bar` (int i pięć `Decimal`) to ok. 0,6 KB, więc 50 000 świec to ok. 30 MiB na proces;
# bieżące świece wszystkich aktywów i widoków mieszczą się z dużym zapasem.
CANDLES_MAX_BARS = 50_000


class Generation(Protocol):
    """Część `cache.Invalidator` potrzebna cache świec."""

    def healthy(self) -> bool: ...

    def candle_versions(self, public_id: UUID) -> tuple[int, int]: ...


class TtlCache:
    """Wartości na klucz przez `ttl_s`; jedno przeliczenie naraz na klucz (blokada klucza).

    Limity: `max_entries` wpisów i, gdy podano `weigh`, `max_weight` łącznej wagi wpisów (np.
    liczby świec); przy zapisie wypadają najpierw wpisy wygasłe, potem najstarsze."""

    def __init__(
        self,
        ttl_s: float,
        *,
        max_entries: int = MAX_ENTRIES,
        weigh: Callable[[Any], int] | None = None,
        max_weight: int = 0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl_s
        self._max = max_entries
        self._weigh = weigh
        self._max_weight = max_weight
        self._weight = 0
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
                self._store(key, value)
            return value

    @property
    def size(self) -> tuple[int, int]:
        """(wpisy, łączna waga); do testów i diagnostyki."""
        with self._mu:
            return len(self._data), self._weight

    def _cost(self, value: Any) -> int:
        return 0 if self._weigh is None else self._weigh(value)

    def _drop_oldest(self) -> None:
        old, (_, value) = self._data.popitem(last=False)
        self._locks.pop(old, None)
        self._weight -= self._cost(value)

    def _store(self, key: Hashable, value: Any) -> None:
        """Zapis pod blokadą `_mu`. Kolejność słownika = kolejność zapisów (odczyt jej nie
        zmienia), a zegar rośnie, więc wygasłe wpisy leżą na początku."""
        now = self._clock()
        data = self._data
        replaced = data.pop(key, None)
        if replaced is not None:
            self._weight -= self._cost(replaced[1])
        while data and now - next(iter(data.values()))[0] >= self._ttl:
            self._drop_oldest()
        data[key] = (now, value)
        self._weight += self._cost(value)
        limited = self._weigh is not None
        while len(data) > self._max or (
            limited and self._weight > self._max_weight and len(data) > 1
        ):
            self._drop_oldest()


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
        self,
        inner: MarketReader,
        events: Generation | None,
        ttl_s: float = CANDLES_TTL_S,
        max_bars: int = CANDLES_MAX_BARS,
    ) -> None:
        self._inner = inner
        self._events = events
        self._cache = TtlCache(ttl_s, weigh=len, max_weight=max_bars)

    def candles(
        self, public_id: UUID, timeframe: ApiTimeframe, before_ms: int | None, limit: int
    ) -> list[Bar]:
        events = self._events
        if events is None or not events.healthy():
            return self._inner.candles(public_id, timeframe, before_ms, limit)
        key = ("candles", events.candle_versions(public_id), public_id, timeframe, before_ms, limit)
        found: list[Bar] = self._cache.get(
            key, lambda: list(self._inner.candles(public_id, timeframe, before_ms, limit))
        )
        return list(found)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)
