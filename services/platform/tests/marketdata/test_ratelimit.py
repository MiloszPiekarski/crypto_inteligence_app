"""Wspólny limit zapytań i metryki 429 (E4-8).

- kubełek lokalny: seria do pojemności, potem tempo; nigdy więcej niż pojemność + tempo × czas
  (test właściwości z zegarem atrapą);
- Valkey niedostępny: praca dalej na kubełku lokalnym, stan „zdegradowany”;
- metryki: zapytanie udane, 429 (ccxt `RateLimitExceeded`, `DDoSProtection`) i błąd;
- adapter giełdy pyta przez limiter (każde zapytanie = jeden token i jeden licznik);
- na prawdziwym Valkey (marker `db`): dwa procesy dzielą jeden limit, skrypt Lua liczy tokeny
  zegarem serwera.
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import ccxt  # pyright: ignore[reportMissingTypeStubs]
import pytest
import redis
from hypothesis import given, settings
from hypothesis import strategies as st
from testcontainers.community.redis import RedisContainer

from goatcash.marketdata._impl.ratelimit import (
    LIMITS,
    Limit,
    LocalBucket,
    RequestStats,
    SourceLimiter,
    TokenBucket,
    ccxt_outcome,
    limited_call,
    limiter_for,
)

VALKEY_IMAGE = (
    "valkey/valkey:9.0.8-alpine"
    "@sha256:139d21c97b1a956e42e29b1e4ede4752a6ff52d1a0db9ef0ff4954a570f23976"
)
NOW = datetime(2026, 12, 19, 14, 30, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.ms = 0.0

    def __call__(self) -> float:
        return self.ms

    def sleep(self, seconds: float) -> None:
        self.ms += seconds * 1000


class FakeValkey:
    """Liczniki w pamięci; skrypt Lua niedostępny (jak przy awarii Valkey)."""

    def __init__(self, *, script_fails: bool = True) -> None:
        self.hashes: dict[str, dict[str, int]] = {}
        self.script_fails = script_fails

    def register_script(self, script: str) -> Any:
        def run(keys: list[str], args: list[Any]) -> int:
            raise redis.ConnectionError("Valkey niedostępny (test)")

        return run

    def pipeline(self, transaction: bool = True) -> Any:
        outer = self

        class Pipe:
            def __init__(self) -> None:
                self.ops: list[tuple[str, str, int]] = []

            def hincrby(self, key: str, field: str, n: int) -> None:
                self.ops.append((key, field, n))

            def expire(self, key: str, ttl: int) -> None:
                pass

            def execute(self) -> None:
                for key, field, n in self.ops:
                    h = outer.hashes.setdefault(key, {})
                    h[field] = h.get(field, 0) + n

        return Pipe()

    def hgetall(self, name: str) -> dict[str, int]:
        return dict(self.hashes.get(name, {}))


def test_local_bucket_burst_then_rate() -> None:
    clock = Clock()
    bucket = LocalBucket(Limit(rate_per_s=2.0, burst=3.0), clock_ms=clock)
    assert [bucket.try_acquire() for _ in range(3)] == [0, 0, 0]
    assert bucket.try_acquire() == 500  # następny token za 0,5 s przy 2 na sekundę
    clock.ms += 500
    assert bucket.try_acquire() == 0


@settings(max_examples=200, deadline=None)
@given(
    rate=st.floats(min_value=0.5, max_value=50),
    burst=st.integers(min_value=1, max_value=30),
    steps=st.lists(st.floats(min_value=0, max_value=400), min_size=1, max_size=300),
)
def test_local_bucket_never_exceeds_limit(rate: float, burst: int, steps: list[float]) -> None:
    clock = Clock()
    bucket = LocalBucket(Limit(rate_per_s=rate, burst=float(burst)), clock_ms=clock)
    granted = 0
    for step in steps:
        clock.ms += step
        if bucket.try_acquire() == 0:
            granted += 1
    assert granted <= burst + rate * clock.ms / 1000 + 1e-9


def test_valkey_down_falls_back_to_local_bucket() -> None:
    clock = Clock()
    bucket = TokenBucket("okx", Limit(4.0, 2.0), FakeValkey(), sleep=clock.sleep)
    assert bucket.local is not None
    bucket.local.clock_ms = clock
    waited = sum(bucket.acquire() for _ in range(6))
    assert bucket.degraded
    assert waited == pytest.approx(1.0)  # 2 z serii, 4 kolejne po 0,25 s


def test_stats_count_ok_429_and_errors() -> None:
    fake = FakeValkey()
    clock = Clock()
    limiter = SourceLimiter(
        bucket=TokenBucket("bybit", Limit(100.0, 100.0), None, sleep=clock.sleep),
        stats=RequestStats(fake, now=lambda: NOW),
        classify=ccxt_outcome,
        clock_s=lambda: clock.ms / 1000,
    )
    assert limiter.call(lambda: "ok") == "ok"

    def raises(exc: BaseException) -> Any:
        def fn() -> Any:
            clock.ms += 1500  # wolna odpowiedź
            raise exc

        return fn

    for exc in (ccxt.RateLimitExceeded("429"), ccxt.DDoSProtection("ddos"), ccxt.NetworkError()):
        with pytest.raises(type(exc)):
            limiter.call(raises(exc))
    assert limiter.stats.stats("bybit", NOW) == {
        "requests": 4,
        "ok": 1,
        "rate_limited": 2,
        "error": 1,
        "latency_ms_sum": 4500,
        "slow_1s": 3,
    }


def test_exchange_adapter_counts_429_and_retries_through_limiter() -> None:
    """Adapter OKX na kasetach: 2 odpowiedzi 429, potem świece; każde zapytanie przez limiter."""
    from md_helpers import replay_source  # noqa: PLC0415
    from test_resilience import fail_first, series_window  # noqa: PLC0415

    fake = FakeValkey()
    limiter = limiter_for("okx", None, classify=ccxt_outcome)
    limiter.stats = RequestStats(fake, now=lambda: NOW)
    source, _ = replay_source("okx", ["series_BTC-USDT"], override=fail_first(2), limiter=limiter)
    candles = source.candles("BTC-USDT", "1h", series_window())
    assert candles
    stats = limiter.stats.stats("okx", NOW)
    assert stats["rate_limited"] == 2
    assert stats["requests"] == stats["ok"] + 2


def test_limited_call_wraps_implicit_api() -> None:
    fake = FakeValkey()
    limiter = limiter_for("binance", None)
    limiter.stats = RequestStats(fake, now=lambda: NOW)
    call = limited_call(lambda method, params: {"m": method, **params}, limiter)
    assert call("publicGetKlines", {"symbol": "BTCUSDT"}) == {
        "m": "publicGetKlines",
        "symbol": "BTCUSDT",
    }
    assert limiter.stats.stats("binance", NOW) == {"requests": 1, "ok": 1, "latency_ms_sum": 0}


def test_every_exchange_in_use_has_a_limit() -> None:
    assert {"okx", "bybit", "binance", "coinbase", "deribit"} <= set(LIMITS)
    with pytest.raises(KeyError, match="brak limitu"):
        limiter_for("kraken", None)


@pytest.fixture(scope="module")
def valkey() -> Iterator[redis.Redis]:
    if url := os.environ.get("GOATCASH_TEST_VALKEY_URL"):
        yield redis.Redis.from_url(url)  # pyright: ignore[reportUnknownMemberType]
        return
    with RedisContainer(VALKEY_IMAGE) as container:
        yield container.get_client()


@pytest.mark.db
def test_two_processes_share_one_limit_in_valkey(valkey: redis.Redis) -> None:
    valkey.delete("goatcash:ratelimit:bucket:okx")
    limit = Limit(rate_per_s=20.0, burst=5.0)
    first = TokenBucket("okx", limit, valkey)  # pyright: ignore[reportArgumentType]
    second = TokenBucket("okx", limit, valkey)  # pyright: ignore[reportArgumentType]
    start = time.monotonic()
    granted = 0
    while time.monotonic() - start < 1.0:
        for bucket in (first, second):
            if bucket._try(1.0) == 0:  # pyright: ignore[reportPrivateUsage]
                granted += 1
    elapsed = time.monotonic() - start
    assert not first.degraded
    assert not second.degraded
    # razem nie więcej niż jeden limit (z zapasem na zaokrąglenie zegara Valkey do 1 ms)
    assert granted <= limit.burst + limit.rate_per_s * elapsed + 1
    assert granted >= limit.burst + limit.rate_per_s * 0.8  # limit nie jest też zaniżony


@pytest.mark.db
def test_stats_in_valkey_expire_after_eight_days(valkey: redis.Redis) -> None:
    stats = RequestStats(valkey, now=lambda: NOW)  # pyright: ignore[reportArgumentType]
    stats.record("coinbase", "rate_limited", 120.0)
    key = stats.key("coinbase", "2026121914")
    assert stats.stats("coinbase", NOW) == {"requests": 1, "rate_limited": 1, "latency_ms_sum": 120}
    assert 0 < int(valkey.ttl(key)) <= 8 * 24 * 3600  # pyright: ignore[reportArgumentType]


def test_shared_limit_is_off_by_default() -> None:
    """Do zaliczenia G20a kolektory na stagingu działają jak dotąd (warunek rozmowy 01)."""
    from goatcash.marketdata.__main__ import shared_limits_enabled  # noqa: PLC0415

    assert not shared_limits_enabled({})
    assert not shared_limits_enabled({"GOATCASH_SHARED_RATELIMIT": "0"})
    assert shared_limits_enabled({"GOATCASH_SHARED_RATELIMIT": "1"})
