"""Serwis skanów: kolejka, cache wyników i dzienny limit na konto (karta E18, pkt 8).

- Cache: wynik skanu mintu ważny `ttl_s` (domyślnie 10 min); ponowne pytanie w tym czasie nie
  kosztuje kredytów. Skan niepełny ma krótszy czas (`incomplete_ttl_s`), żeby szybko spróbować
  jeszcze raz, ale nie w pętli.
- Jedno zapytanie na mint naraz (single-flight): równoległe prośby o ten sam token czekają na
  ten sam skan.
- Najwyżej `max_concurrent` skanów naraz (kolejka przed limitem RPC dostawcy).
- Dzienny limit nowych skanów na konto (`daily_per_account`, dzień UTC); odczyt z cache nie
  zużywa limitu.
Bez klucza RPC serwis jest nieskonfigurowany (`NotConfiguredError`): API odpowiada 503 i nie
udaje wyniku.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from goatcash.onchain._impl.creator import LaunchLog
from goatcash.onchain._impl.rpc import SolanaRpc, transport_from_env
from goatcash.onchain._impl.scan import ScanConfig, ScanResult, scan_token

Scanner = Callable[[str], Awaitable[ScanResult]]


class NotConfiguredError(RuntimeError):
    """Brak klucza RPC: skaner wyłączony."""


class DailyLimitError(RuntimeError):
    """Konto wyczerpało dzienny limit nowych skanów."""

    def __init__(self, limit: int, retry_after_s: int) -> None:
        super().__init__(f"dzienny limit skanów ({limit}) wyczerpany")
        self.limit = limit
        self.retry_after_s = retry_after_s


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
    daily_per_account: int = 20
    clock: Callable[[], float] = time.time
    launch_log: LaunchLog = field(default_factory=LaunchLog)
    config: ScanConfig = field(default_factory=ScanConfig)
    _cache: dict[str, tuple[float, ScanResult]] = field(
        default_factory=dict[str, tuple[float, ScanResult]]
    )
    _inflight: dict[str, asyncio.Future[ScanResult]] = field(
        default_factory=dict[str, "asyncio.Future[ScanResult]"]
    )
    _used: dict[tuple[str, int], int] = field(default_factory=dict[tuple[str, int], int])
    _sem: asyncio.Semaphore | None = None

    @property
    def configured(self) -> bool:
        return self.scanner is not None

    def _day(self) -> int:
        return int(self.clock() // 86_400)

    def remaining(self, account: str) -> int:
        return max(0, self.daily_per_account - self._used.get((account, self._day()), 0))

    def cached(self, mint: str) -> Cached | None:
        hit = self._cache.get(mint)
        if hit is None:
            return None
        stored, result = hit
        ttl = (
            self.ttl_s
            if (result.score is not None and result.score.complete)
            else self.incomplete_ttl_s
        )
        if self.clock() - stored > ttl:
            self._cache.pop(mint, None)
            return None
        return Cached(result, stored, True)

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
        day = self._day()
        if self._used.get((account, day), 0) >= self.daily_per_account:
            raise DailyLimitError(self.daily_per_account, int(86_400 - self.clock() % 86_400))
        self._used[(account, day)] = self._used.get((account, day), 0) + 1
        if self._sem is None:
            self._sem = asyncio.Semaphore(self.max_concurrent)
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[ScanResult] = loop.create_future()
        self._inflight[mint] = fut
        try:
            async with self._sem:
                result = await self.scanner(mint)
            self._cache[mint] = (self.clock(), result)
            fut.set_result(result)
            return Cached(result, self.clock(), False)
        except BaseException as exc:
            fut.set_exception(exc)
            fut.exception()  # oznacz jako odebrany, gdy nikt inny nie czekał
            raise
        finally:
            self._inflight.pop(mint, None)


def service_from_env() -> ScanService:
    """Serwis z klucza w `GOATCASH_SOLANA_RPC_URL`; bez klucza nieskonfigurowany (503)."""
    transport = transport_from_env()
    if transport is None:
        return ScanService(scanner=None)
    rpc = SolanaRpc(transport)
    service = ScanService(scanner=None)

    async def scanner(mint: str) -> ScanResult:
        return await scan_token(rpc, mint, launch_log=service.launch_log, config=service.config)

    service.scanner = scanner
    return service
