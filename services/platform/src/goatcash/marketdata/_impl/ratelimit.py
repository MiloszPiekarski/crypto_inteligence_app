"""Wspólny limit zapytań do źródeł danych (token bucket w Valkey) i metryki 429 (E4-8).

Roadmapa E4, zakres 11: „wspólny token bucket per źródło w Valkey; metryki 429 i czas
odpowiedzi”. Kilka procesów (ingest, zadania derywatów, w przyszłości pobieranie historii
Mózgu AI) pyta te same giełdy z jednego adresu IP serwera; limit giełdy dotyczy adresu, a nie
procesu, więc `enableRateLimit` ccxt w każdym kliencie osobno go nie pilnuje.

- `TokenBucket`: kubełek na źródło w Valkey, zmiana stanu atomowo skryptem Lua z zegarem
  serwera Valkey (`TIME`), więc procesy na różnych zegarach dzielą jeden limit. Brak tokenu:
  skrypt zwraca czas oczekiwania, klient śpi i pyta ponownie (nic nie jest pobierane na kredyt).
  Valkey niedostępny: kubełek lokalny w procesie z tym samym limitem (praca trwa, stan
  „zdegradowany” widać w `degraded`), bo brak limitera nie może zatrzymać zbierania danych.
- `RequestStats`: liczniki zapytań na źródło i godzinę UTC w Valkey (`requests`, `ok`,
  `rate_limited` = odpowiedzi 429 i blokady DDoS, `errors`, `latency_ms_sum`, `slow_1s`),
  przechowywane 8 dni; odczyt dla raportu danych (`stats`). Błąd zapisu metryki nie przerywa
  zapytania.

Limity (`LIMITS`) są celowo poniżej publicznych limitów giełd (stan 19.12.2026): OKX świece
historyczne 20 zapytań / 2 s na IP, Bybit 600 / 5 s na IP, Binance 6000 wag / min, Coinbase
10 / s publicznie, Deribit 20 / s bez dopasowania zleceń. Ingest (świece, derywaty, kontrakty
kwartalne, świece Binance S17) używa limitów przez `marketdata/__main__.py`; `stream*` (Mózg AI)
i klienci HTTP w `external.py` (E19) mogą użyć tego samego API (decyzja ich właścicieli).
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal, Protocol, cast

log = logging.getLogger(__name__)

KEY_PREFIX = "goatcash:ratelimit"
STATS_TTL_S = 8 * 24 * 3600
BUCKET_TTL_MS = 3_600_000
SLOW_MS = 1000

Outcome = Literal["ok", "rate_limited", "error"]


@dataclass(frozen=True, slots=True)
class Limit:
    """Średnie tempo (zapytań na sekundę) i pojemność kubełka (największa seria)."""

    rate_per_s: float
    burst: float

    def __post_init__(self) -> None:
        if self.rate_per_s <= 0 or self.burst < 1:
            raise ValueError(f"niepoprawny limit: {self}")


LIMITS: Mapping[str, Limit] = {
    "okx": Limit(rate_per_s=8.0, burst=8.0),
    "bybit": Limit(rate_per_s=20.0, burst=20.0),
    "binance": Limit(rate_per_s=10.0, burst=10.0),
    "coinbase": Limit(rate_per_s=6.0, burst=6.0),
    "deribit": Limit(rate_per_s=5.0, burst=5.0),
}

# KEYS[1] = kubełek; ARGV = tempo na sekundę, pojemność, koszt. Zwraca czas oczekiwania w ms
# (0 = token pobrany). Zegar z Valkey (TIME), wspólny dla wszystkich procesów.
_ACQUIRE_LUA = """
local t = redis.call('TIME')
local now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
local rate = tonumber(ARGV[1])
local burst = tonumber(ARGV[2])
local cost = tonumber(ARGV[3])
local state = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
local tokens = tonumber(state[1])
local ts = tonumber(state[2])
if tokens == nil or ts == nil then
    tokens = burst
    ts = now
end
if now > ts then
    tokens = math.min(burst, tokens + (now - ts) * rate / 1000)
end
local wait = 0
if tokens >= cost then
    tokens = tokens - cost
else
    wait = math.ceil((cost - tokens) * 1000 / rate)
end
redis.call('HSET', KEYS[1], 'tokens', tostring(tokens), 'ts', tostring(math.max(now, ts)))
redis.call('PEXPIRE', KEYS[1], tonumber(ARGV[4]))
return wait
"""


class _Script(Protocol):
    def __call__(self, keys: list[str], args: list[str | float | int]) -> Any: ...


class ValkeyClient(Protocol):
    """Część klienta `redis.Redis` używana przez limiter i metryki."""

    def register_script(self, script: str) -> Any: ...

    def pipeline(self, transaction: bool = True) -> Any: ...

    def hgetall(self, name: str) -> Any: ...


def refill(tokens: float, elapsed_ms: float, limit: Limit) -> float:
    """Tokeny po upływie `elapsed_ms` (ta sama arytmetyka co skrypt Lua)."""
    return min(limit.burst, tokens + max(elapsed_ms, 0.0) * limit.rate_per_s / 1000)


def wait_ms(tokens: float, cost: float, limit: Limit) -> int:
    """Czas oczekiwania na `cost` tokenów (0, gdy są)."""
    return 0 if tokens >= cost else math.ceil((cost - tokens) * 1000 / limit.rate_per_s)


@dataclass(slots=True)
class LocalBucket:
    """Kubełek w pamięci procesu (zapas przy niedostępnym Valkey i w testach)."""

    limit: Limit
    clock_ms: Callable[[], float] = field(default=lambda: time.monotonic() * 1000)
    tokens: float = -1.0
    ts_ms: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def try_acquire(self, cost: float = 1.0) -> int:
        with self._lock:
            now = self.clock_ms()
            if self.tokens < 0:
                self.tokens, self.ts_ms = self.limit.burst, now
            self.tokens = refill(self.tokens, now - self.ts_ms, self.limit)
            self.ts_ms = max(self.ts_ms, now)
            wait = wait_ms(self.tokens, cost, self.limit)
            if wait == 0:
                self.tokens -= cost
            return wait


@dataclass(slots=True)
class TokenBucket:
    """Wspólny limit jednego źródła (Valkey); przy awarii Valkey kubełek lokalny."""

    source: str
    limit: Limit
    client: ValkeyClient | None = None
    sleep: Callable[[float], None] = time.sleep
    local: LocalBucket | None = None
    degraded: bool = False
    _script: _Script | None = None

    def __post_init__(self) -> None:
        if self.local is None:
            self.local = LocalBucket(self.limit)
        if self.client is not None:
            self._script = cast(_Script, self.client.register_script(_ACQUIRE_LUA))

    @property
    def key(self) -> str:
        return f"{KEY_PREFIX}:bucket:{self.source}"

    def _try(self, cost: float) -> int:
        if self._script is not None:
            try:
                wait = int(
                    self._script(
                        keys=[self.key],
                        args=[self.limit.rate_per_s, self.limit.burst, cost, BUCKET_TTL_MS],
                    )
                )
            except Exception as exc:  # każdy błąd Valkey: praca dalej lokalnie
                if not self.degraded:
                    log.warning(
                        "limit %s: Valkey niedostępny, kubełek lokalny: %s", self.source, exc
                    )
                self.degraded = True
            else:
                self.degraded = False
                return wait
        local = self.local if self.local is not None else LocalBucket(self.limit)
        self.local = local
        return local.try_acquire(cost)

    def acquire(self, cost: float = 1.0) -> float:
        """Czeka na token; zwraca łączny czas oczekiwania w sekundach."""
        if cost > self.limit.burst:
            raise ValueError(f"koszt {cost} większy niż pojemność {self.limit.burst}")
        waited = 0.0
        while (wait := self._try(cost)) > 0:
            self.sleep(wait / 1000)
            waited += wait / 1000
        return waited


def _hour(now: datetime) -> str:
    return now.astimezone(UTC).strftime("%Y%m%d%H")


@dataclass(slots=True)
class RequestStats:
    """Liczniki zapytań na źródło i godzinę UTC w Valkey (8 dni)."""

    client: ValkeyClient | None
    now: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))

    def key(self, source: str, hour: str) -> str:
        return f"{KEY_PREFIX}:stats:{source}:{hour}"

    def record(self, source: str, outcome: Outcome, latency_ms: float) -> None:
        if self.client is None:
            return
        key = self.key(source, _hour(self.now()))
        try:
            pipe = self.client.pipeline(transaction=False)
            pipe.hincrby(key, "requests", 1)
            pipe.hincrby(key, outcome, 1)
            pipe.hincrby(key, "latency_ms_sum", max(round(latency_ms), 0))
            if latency_ms >= SLOW_MS:
                pipe.hincrby(key, "slow_1s", 1)
            pipe.expire(key, STATS_TTL_S)
            pipe.execute()
        except Exception as exc:  # metryka nie może przerwać pobierania
            log.warning("metryki %s: zapis do Valkey nieudany: %s", source, exc)

    def stats(self, source: str, hour: datetime) -> dict[str, int]:
        if self.client is None:
            return {}
        raw = cast(Mapping[Any, Any], self.client.hgetall(self.key(source, _hour(hour))))
        return {(k.decode() if isinstance(k, bytes) else str(k)): int(v) for k, v in raw.items()}


@dataclass(slots=True)
class SourceLimiter:
    """Limit i metryki dla zapytań jednego źródła: `call(fn)` = token, zapytanie, licznik."""

    bucket: TokenBucket
    stats: RequestStats
    classify: Callable[[BaseException], Outcome] = field(default=lambda _exc: "error")
    clock_s: Callable[[], float] = time.monotonic

    def call[T](self, fn: Callable[[], T]) -> T:
        self.bucket.acquire()
        start = self.clock_s()
        try:
            result = fn()
        except BaseException as exc:
            self.stats.record(
                self.bucket.source, self.classify(exc), (self.clock_s() - start) * 1000
            )
            raise
        self.stats.record(self.bucket.source, "ok", (self.clock_s() - start) * 1000)
        return result


def limiter_for(
    source: str,
    client: ValkeyClient | None,
    *,
    classify: Callable[[BaseException], Outcome] = lambda _exc: "error",
    sleep: Callable[[float], None] = time.sleep,
) -> SourceLimiter:
    """Limiter źródła z `LIMITS` (nieznane źródło: błąd, żeby nowa giełda dostała limit jawnie)."""
    if source not in LIMITS:
        raise KeyError(f"brak limitu dla źródła {source!r} (dodaj do LIMITS)")
    return SourceLimiter(
        bucket=TokenBucket(source, LIMITS[source], client, sleep=sleep),
        stats=RequestStats(client),
        classify=classify,
    )


def ccxt_outcome(exc: BaseException) -> Outcome:
    """Wynik zapytania ccxt do metryk: 429 i blokada DDoS = `rate_limited`, reszta = `error`."""
    import ccxt  # noqa: PLC0415  # pyright: ignore[reportMissingTypeStubs]

    limited = (ccxt.RateLimitExceeded, ccxt.DDoSProtection)
    return "rate_limited" if isinstance(exc, limited) else "error"


def limited_call(
    call: Callable[[str, dict[str, str]], dict[str, Any]], limiter: SourceLimiter
) -> Callable[[str, dict[str, str]], dict[str, Any]]:
    """Wywołanie API niejawnego ccxt (`derivatives.ccxt_call`) przez wspólny limit i metryki."""

    def wrapped(method: str, params: dict[str, str]) -> dict[str, Any]:
        return limiter.call(lambda: call(method, params))

    return wrapped


def limiters_from_url(url: str | None) -> Callable[[str], SourceLimiter]:
    """Fabryka limiterów procesu: jeden klient Valkey, jeden limiter na źródło.

    Brak adresu albo błąd połączenia: limity lokalne w procesie i bez metryk (zbieranie
    danych nie może zależeć od Valkey).
    """
    client: ValkeyClient | None = None
    if url:
        try:
            import redis  # noqa: PLC0415

            client = cast(ValkeyClient, redis.Redis.from_url(url))  # pyright: ignore[reportUnknownMemberType]
        except Exception as exc:  # błędny adres: limity lokalne
            log.warning("limity zapytań: Valkey niedostępny (%s), limity lokalne", exc)
    made: dict[str, SourceLimiter] = {}

    def get(source: str) -> SourceLimiter:
        if source not in made:
            made[source] = limiter_for(source, client, classify=ccxt_outcome)
        return made[source]

    return get
