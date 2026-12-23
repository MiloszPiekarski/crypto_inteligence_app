"""Klient JSON-RPC Solany z budżetem kredytów i limitem zapytań (karta E18, pkt 8).

Dostawca (Helius, plan darmowy: 1 mln kredytów miesięcznie, 10 zapytań RPC na sekundę) jest
za interfejsem `Transport`, więc testy idą na atrapach i kasetach bez klucza. Klucz nigdy nie
trafia do repo ani do logów: adres z kluczem czyta `transport_from_env` ze zmiennej
środowiskowej (SOPS na serwerze), a `repr` transportu go nie pokazuje.

Zasady:
- każde zapytanie kosztuje kredyty według `CREDITS` (tabela do potwierdzenia z cennikiem
  dostawcy przy kluczu; wartości zachowawcze, zapytania archiwalne liczone drożej);
- `Budget` pilnuje limitu zapytań na skan i miesięcznego limitu kredytów (domyślnie 80%
  planu, kryterium G18); przekroczenie = `BudgetExceededError`, a skan jest oznaczony jako niepełny;
- limit 429 i błędy sieci: ponowienie z wykładniczym opóźnieniem, po wyczerpaniu prób
  `RpcUnavailableError`; skaner nigdy nie zamienia błędu odczytu na „czysto”.
"""

from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import aiohttp

KEYED_URL_ENV = "GOATCASH_SOLANA_RPC_URL"

# Kredyty za metodę. Założenie zachowawcze (decyzja asystenta, zgoda ogólna właściciela
# 16.12.2026): zwykłe odczyty 1, archiwalne (historia transakcji) 10, getProgramAccounts 10.
# Przy kluczu porównać z cennikiem dostawcy i poprawić tabelę (stan 11.md, sprawy właściciela).
CREDITS: dict[str, int] = {
    "getAccountInfo": 1,
    "getMultipleAccounts": 1,
    "getTokenLargestAccounts": 1,
    "getTokenSupply": 1,
    "getBalance": 1,
    "getSlot": 1,
    "getSignaturesForAddress": 10,
    "getTransaction": 10,
    "getProgramAccounts": 10,
}
DEFAULT_CREDITS = 10
# Górna granica czekania po 429 (Retry-After od dostawcy nie może zawiesić skanu).
MAX_RETRY_AFTER_S = 10.0
HTTP_OK = 200
HTTP_TOO_MANY = 429
HTTP_SERVER_ERROR = 500
RPC_TOO_MANY = (429, -32429)

FREE_PLAN_MONTHLY_CREDITS = 1_000_000
FREE_PLAN_RPS = 10


class RpcError(RuntimeError):
    """Błąd zwrócony przez węzeł w polu `error` (np. nieistniejące konto, zła metoda)."""

    def __init__(self, method: str, code: int, message: str) -> None:
        super().__init__(f"{method}: {code} {message}")
        self.code = code


class RpcUnavailableError(RuntimeError):
    """Węzeł nie odpowiada albo odrzuca limitem 429 mimo ponowień."""


class BudgetExceededError(RuntimeError):
    """Zapytanie przekroczyłoby limit skanu albo miesięczny limit kredytów."""


class RateLimitedError(Exception):
    """Transport: odpowiedź 429 (opcjonalnie z Retry-After w sekundach)."""

    def __init__(self, retry_after_s: float | None = None) -> None:
        super().__init__("429")
        self.retry_after_s = retry_after_s


class TransportError(Exception):
    """Transport: błąd sieci albo HTTP 5xx (do ponowienia)."""


class Transport(Protocol):
    async def post(self, payload: dict[str, Any]) -> dict[str, Any]: ...


@dataclass(slots=True)
class Budget:
    """Liczniki kredytów: miesięczny (wspólny dla procesu) i na jeden skan."""

    monthly_limit: int = FREE_PLAN_MONTHLY_CREDITS
    max_share: float = 0.8
    used_this_month: int = 0
    calls: dict[str, int] = field(default_factory=dict[str, int])
    month: str = ""
    clock: Callable[[], float] = time.time

    def _roll(self) -> None:
        """Nowy miesiąc UTC = nowy budżet (licznik w pamięci procesu; restart też go zeruje,
        dlatego przed G16 przenosimy go do Valkey: recenzja PR 2, W2, stan 11.md)."""
        now = time.strftime("%Y-%m", time.gmtime(self.clock()))
        if now != self.month:
            if self.month:
                self.used_this_month = 0
                self.calls = {}
            self.month = now

    @property
    def cap(self) -> int:
        return int(self.monthly_limit * self.max_share)

    @property
    def share_used(self) -> float:
        return self.used_this_month / self.monthly_limit

    def charge(self, method: str) -> int:
        self._roll()
        cost = CREDITS.get(method, DEFAULT_CREDITS)
        if self.used_this_month + cost > self.cap:
            raise BudgetExceededError(
                f"limit kredytów: {self.used_this_month} + {cost} > {self.cap} "
                f"({self.max_share:.0%} z {self.monthly_limit})"
            )
        self.used_this_month += cost
        self.calls[method] = self.calls.get(method, 0) + 1
        return cost


@dataclass(slots=True)
class ScanBudget:
    """Limit kredytów na jeden skan (głębokość odczytu)."""

    max_credits: int = 800
    used: int = 0

    def charge(self, cost: int, method: str) -> None:
        if self.used + cost > self.max_credits:
            raise BudgetExceededError(
                f"limit skanu: {self.used} + {cost} > {self.max_credits} ({method})"
            )
        self.used += cost


class RateLimiter:
    """Najwyżej `rps` zapytań na sekundę (równe odstępy; zegar wstrzykiwany w testach)."""

    def __init__(
        self,
        rps: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.interval = 1.0 / rps
        self.clock = clock
        self.sleep = sleep
        self.next_at = 0.0
        self.lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self.lock:
            now = self.clock()
            wait = self.next_at - now
            if wait > 0:
                await self.sleep(wait)
                now += wait
            self.next_at = max(now, self.next_at) + self.interval


class SolanaRpc:
    """Wywołania JSON-RPC z budżetem, limitem i ponowieniami."""

    def __init__(  # noqa: PLR0913 (zależności wstrzykiwane w testach)
        self,
        transport: Transport,
        *,
        budget: Budget | None = None,
        rps: float = FREE_PLAN_RPS * 0.8,
        max_attempts: int = 4,
        base_delay_s: float = 0.5,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.transport = transport
        self.budget = budget or Budget()
        self.limiter = RateLimiter(rps, clock=clock, sleep=sleep)
        self.max_attempts = max_attempts
        self.base_delay_s = base_delay_s
        self.sleep = sleep
        self.retries = 0
        self._id = 0

    async def call(self, method: str, params: list[Any], scan: ScanBudget | None = None) -> Any:
        cost = CREDITS.get(method, DEFAULT_CREDITS)
        if scan is not None:
            scan.charge(cost, method)
        self.budget.charge(method)
        self._id += 1
        payload = {"jsonrpc": "2.0", "id": self._id, "method": method, "params": params}
        for attempt in range(self.max_attempts):
            await self.limiter.acquire()
            try:
                reply = await self.transport.post(payload)
            except RateLimitedError as exc:
                delay = min(MAX_RETRY_AFTER_S, exc.retry_after_s or self.base_delay_s * 2**attempt)
            except TransportError:
                delay = self.base_delay_s * 2**attempt
            else:
                if "error" in reply and reply["error"] is not None:
                    err = reply["error"]
                    code = int(err.get("code", 0))
                    if code in RPC_TOO_MANY:
                        delay = self.base_delay_s * 2**attempt
                    else:
                        raise RpcError(method, code, str(err.get("message", "")))
                else:
                    return reply.get("result")
            if attempt + 1 < self.max_attempts:
                self.retries += 1
                await self.sleep(delay)
        raise RpcUnavailableError(f"{method}: brak odpowiedzi po {self.max_attempts} próbach")


class AiohttpTransport:
    """Transport HTTP (aiohttp). Adres z kluczem nie pojawia się w `repr` ani w wyjątkach."""

    def __init__(self, url: str, timeout_s: float = 10.0) -> None:
        self._url = url
        self._timeout_s = timeout_s
        self._session: Any = None

    def __repr__(self) -> str:
        return "AiohttpTransport(<adres ukryty>)"

    async def post(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self._session is None:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=self._timeout_s)
            )
        try:
            async with self._session.post(self._url, json=payload) as resp:
                if resp.status == HTTP_TOO_MANY:
                    retry = resp.headers.get("Retry-After")
                    raise RateLimitedError(float(retry) if retry and retry.isdigit() else None)
                if resp.status >= HTTP_SERVER_ERROR:
                    raise TransportError(f"HTTP {resp.status}")
                if resp.status != HTTP_OK:
                    raise RpcError("http", resp.status, "odpowiedź inna niż 200")
                data: dict[str, Any] = await resp.json()
                return data
        except (aiohttp.ClientError, TimeoutError, ValueError) as exc:
            # ValueError: uszkodzony JSON od dostawcy (recenzja PR 2, W1)
            raise TransportError(type(exc).__name__) from None

    async def close(self) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None


def transport_from_env(env: dict[str, str] | None = None) -> AiohttpTransport | None:
    """Transport z adresu w `GOATCASH_SOLANA_RPC_URL` (tylko https); `None`, gdy brak klucza."""
    url = (env if env is not None else dict(os.environ)).get(KEYED_URL_ENV, "").strip()
    if not url:
        return None
    if not url.startswith("https://"):
        raise ValueError(f"{KEYED_URL_ENV}: dozwolony tylko adres https://")
    return AiohttpTransport(url)
