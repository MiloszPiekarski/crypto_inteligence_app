"""Serwis skanów: kolejka, cache wyników i dzienne limity (karta E18, pkt 8).

- Cache: wynik skanu mintu ważny `ttl_s` (domyślnie 10 min); ponowne pytanie w tym czasie nie
  kosztuje kredytów. Skan niepełny ma krótszy czas (`incomplete_ttl_s`). Najwyżej
  `max_cache` wpisów (najstarsze wypadają), wygasłe są usuwane przy każdym zapisie.
- Jedno zapytanie na mint naraz (single-flight): skan biegnie jako osobne zadanie, więc
  anulowanie zapytania, które go uruchomiło, nie przerywa innych czekających.
- Najwyżej `max_concurrent` skanów naraz i `max_waiting` w kolejce (więcej: `BusyError`);
  cały skan najwyżej `scan_timeout_s`.
- Dzienny limit nowych skanów na konto (`daily_per_account`) i na cały proces
  (`daily_global`, żeby kilka kont nie zużyło budżetu kredytów miesiąca w jeden dzień); dzień
  UTC. Odczyt z cache nie zużywa limitu, a skan zakończony błędem zwraca zużyty limit.
Bez klucza RPC serwis jest nieskonfigurowany (`NotConfiguredError`): API odpowiada 503 i nie
udaje wyniku. Liczniki są w pamięci procesu (restart je zeruje; przed G16 Valkey: recenzja
PR 2, W2, `docs/produkt/stan/11.md`).
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from goatcash.onchain._impl.creator import LaunchLog
from goatcash.onchain._impl.rpc import SolanaRpc, transport_from_env
from goatcash.onchain._impl.scan import ScanConfig, ScanResult, scan_token

LOG = logging.getLogger("goatcash.onchain")
Scanner = Callable[[str], Awaitable[ScanResult]]


class NotConfiguredError(RuntimeError):
    """Brak klucza RPC: skaner wyłączony."""


class DailyLimitError(RuntimeError):
    """Konto (albo cały skaner) wyczerpało dzienny limit nowych skanów."""

    def __init__(self, limit: int, retry_after_s: int, scope: str = "konto") -> None:
        super().__init__(f"dzienny limit skanów ({limit}, {scope}) wyczerpany")
        self.limit = limit
        self.retry_after_s = retry_after_s
        self.scope = scope


class BusyError(RuntimeError):
    """Za dużo skanów w kolejce: spróbuj za chwilę."""


@dataclass(frozen=True, slots=True)
class Cached:
    result: ScanResult
    stored_at: float
    from_cache: bool


@dataclass(slots=True)
class ScanService:
    scanner: Scanner | None
    ttl_s: float = 600.0
    incomplete_ttl_s: float = 60.0
    max_concurrent: int = 2
    max_waiting: int = 20
    max_cache: int = 1000
    scan_timeout_s: float = 45.0
    daily_per_account: int = 20
    daily_global: int = 60
    clock: Callable[[], float] = time.time
    launch_log: LaunchLog = field(default_factory=LaunchLog)
    config: ScanConfig = field(default_factory=ScanConfig)
    _cache: OrderedDict[str, tuple[float, ScanResult]] = field(
        default_factory=OrderedDict[str, tuple[float, ScanResult]]
    )
    _inflight: dict[str, asyncio.Task[ScanResult]] = field(
        default_factory=dict[str, "asyncio.Task[ScanResult]"]
    )
    _used: dict[str, int] = field(default_factory=dict[str, int])
    _used_day: int = -1
    _global: int = 0
    _sem: asyncio.Semaphore | None = None

    @property
    def configured(self) -> bool:
        return self.scanner is not None

    def _day(self) -> int:
        day = int(self.clock() // 86_400)
        if day != self._used_day:  # nowy dzień UTC: stare liczniki znikają
            self._used_day = day
            self._used = {}
            self._global = 0
        return day

    def _retry_after(self) -> int:
        return int(86_400 - self.clock() % 86_400) + 1

    def remaining(self, account: str) -> int:
        self._day()
        return max(0, self.daily_per_account - self._used.get(account, 0))

    def _ttl(self, result: ScanResult) -> float:
        complete = result.score is not None and result.score.complete
        return self.ttl_s if complete else self.incomplete_ttl_s

    def _prune(self) -> None:
        now = self.clock()
        for mint in [m for m, (t, r) in self._cache.items() if now - t > self._ttl(r)]:
            del self._cache[mint]
        while len(self._cache) > self.max_cache:
            self._cache.popitem(last=False)

    def cached(self, mint: str) -> Cached | None:
        hit = self._cache.get(mint)
        if hit is None:
            return None
        stored, result = hit
        if self.clock() - stored > self._ttl(result):
            self._cache.pop(mint, None)
            return None
        return Cached(result, stored, True)

    async def _run(self, mint: str) -> ScanResult:
        if self.scanner is None:
            raise NotConfiguredError("skaner Solana nie ma klucza RPC")
        if self._sem is None:
            self._sem = asyncio.Semaphore(self.max_concurrent)
        async with self._sem, asyncio.timeout(self.scan_timeout_s):
            result = await self.scanner(mint)
        self._cache[mint] = (self.clock(), result)
        self._cache.move_to_end(mint)
        self._prune()
        return result

    async def scan(self, mint: str, account: str) -> Cached:
        hit = self.cached(mint)
        if hit is not None:
            return hit
        if self.scanner is None:
            raise NotConfiguredError("skaner Solana nie ma klucza RPC")
        running = self._inflight.get(mint)
        if running is not None:
            result = await asyncio.shield(running)
            return Cached(result, self.clock(), True)
        self._day()
        if self._used.get(account, 0) >= self.daily_per_account:
            raise DailyLimitError(self.daily_per_account, self._retry_after())
        if self._global >= self.daily_global:
            raise DailyLimitError(self.daily_global, self._retry_after(), "cały skaner")
        if len(self._inflight) >= self.max_concurrent + self.max_waiting:
            raise BusyError("za dużo skanów w kolejce")
        self._used[account] = self._used.get(account, 0) + 1
        self._global += 1
        task = asyncio.ensure_future(self._run(mint))
        self._inflight[mint] = task
        task.add_done_callback(lambda _t, m=mint: self._inflight.pop(m, None))
        try:
            result = await asyncio.shield(task)
        except asyncio.CancelledError:
            raise  # zadanie biegnie dalej dla innych czekających; limit zostaje zużyty
        except BaseException:
            # skan zakończony błędem nie zużywa limitu (recenzja PR 2, W1)
            self._used[account] = max(0, self._used.get(account, 0) - 1)
            self._global = max(0, self._global - 1)
            raise
        return Cached(result, self.clock(), False)


def service_from_env() -> ScanService:
    """Serwis z klucza w `GOATCASH_SOLANA_RPC_URL`; bez klucza albo przy złym adresie
    nieskonfigurowany (503), bez wypisywania adresu."""
    try:
        transport = transport_from_env()
    except ValueError:
        LOG.warning("onchain: GOATCASH_SOLANA_RPC_URL odrzucony (dozwolony tylko https)")
        transport = None
    if transport is None:
        return ScanService(scanner=None)
    rpc = SolanaRpc(transport)
    service = ScanService(scanner=None)

    async def scanner(mint: str) -> ScanResult:
        return await scan_token(rpc, mint, launch_log=service.launch_log, config=service.config)

    service.scanner = scanner
    return service
