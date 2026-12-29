"""Cache danych z bazy w procesie api (`http_api.datacache`; E15, beta10 rozmowy 09, 26.12.2026).

Sprawdza: wynik z cache równy odczytowi wprost; jedno przeliczenie naraz na klucz (20 równoczesnych
wywołań = jeden odczyt); TTL i limit wpisów; błąd odczytu nie jest zapamiętywany; dowody wygasają
po TTL; świece bez okna nieaktualności (nowe `candle.closed` albo ponowne połączenie słuchacza =
nowy odczyt; bez zdrowego słuchacza zawsze prosto z bazy); `Invalidator.generation`.
"""

from __future__ import annotations

import threading
import time
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

import pytest
from test_api_cache import Clock, FakeValkey

from goatcash.http_api import cache
from goatcash.http_api.datacache import (
    CachedAnalysisReader,
    CachedMarketReader,
    TtlCache,
)
from goatcash.marketdata.api import Bar, asset_public_id

BTC = asset_public_id("BTC")


class Monotonic:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def test_ttl_cache_single_flight_and_expiry() -> None:
    clock = Monotonic()
    cached = TtlCache(60.0, clock=clock)
    calls = [0]
    mu = threading.Lock()

    def load() -> int:
        with mu:
            calls[0] += 1
        time.sleep(0.1)
        return 42

    out: list[int] = []
    threads = [
        threading.Thread(target=lambda: out.append(cached.get("k", load))) for _ in range(20)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(5)
    assert out == [42] * 20
    assert calls[0] == 1  # jedno przeliczenie naraz
    clock.t += 59.9
    assert cached.get("k", load) == 42
    assert calls[0] == 1
    clock.t += 0.2  # po TTL
    assert cached.get("k", load) == 42
    assert calls[0] == 2


def test_ttl_cache_does_not_keep_errors_and_bounds_entries() -> None:
    cached = TtlCache(60.0, max_entries=3, clock=Monotonic())

    def fail() -> int:
        raise RuntimeError("baza niedostępna")

    with pytest.raises(RuntimeError):
        cached.get("k", fail)
    assert cached.get("k", lambda: 7) == 7  # błąd nie został zapamiętany
    for i in range(5):
        cached.get(i, lambda i=i: i)
    calls = [0]

    def again() -> int:
        calls[0] += 1
        return 7

    assert cached.get("k", again) == 7
    assert calls[0] == 1  # najstarszy wpis wypadł (limit 3)


class Analysis:
    def __init__(self) -> None:
        self.calls = 0
        self.rows: list[Any] = ["dowód-1", "dowód-2"]

    def latest_evidence(self, asset: str, horizon: str | None) -> list[Any]:
        self.calls += 1
        return [f"{asset}/{horizon}/{r}" for r in self.rows]

    def settlements(self, agents: Any) -> list[Any]:
        return ["rozliczenie"]


def test_evidence_cache_equals_direct_read_and_expires() -> None:
    inner, clock = Analysis(), Monotonic()
    reader = CachedAnalysisReader(inner, clock=clock)  # pyright: ignore[reportArgumentType]
    direct = Analysis().latest_evidence("BTC", "1d")
    first: list[Any] = list(reader.latest_evidence("BTC", "1d"))
    assert first == direct
    cast(list[Any], reader.latest_evidence("BTC", "1d")).append("zmiana")  # kopia listy
    assert reader.latest_evidence("BTC", "1d") == direct
    assert inner.calls == 1
    assert reader.latest_evidence("ETH", "1d") != direct  # inny klucz
    assert reader.latest_evidence("BTC", None) != direct
    assert inner.calls == 3
    assert reader.settlements(["a"]) == ["rozliczenie"]  # pozostałe metody bez zmian
    clock.t += 61
    inner.rows = ["dowód-3"]
    assert reader.latest_evidence("BTC", "1d") == ["BTC/1d/dowód-3"]  # po TTL nowy odczyt


class Market:
    def __init__(self) -> None:
        self.calls = 0
        self.close = 100.0

    def candles(
        self, public_id: UUID, timeframe: str, before_ms: int | None, limit: int
    ) -> list[Bar]:
        self.calls += 1
        d = Decimal
        return [Bar(0, d(1), d(2), d("0.5"), d(str(self.close)), d(10))]

    def get_asset(self, public_id: UUID) -> str:
        return "BTC"


class Events:
    def __init__(self) -> None:
        self.ok = True
        self.generation = 1

    def healthy(self) -> bool:
        return self.ok


def test_candles_cache_invalidated_by_candle_event_and_bypassed_when_unhealthy() -> None:
    inner, events = Market(), Events()
    reader = CachedMarketReader(cast(Any, inner), events)
    first = reader.candles(BTC, "1d", None, 30)
    assert first == Market().candles(BTC, "1d", None, 30)
    assert reader.candles(BTC, "1d", None, 30) == first
    assert inner.calls == 1
    assert reader.candles(BTC, "1h", None, 30) == first  # inny klucz: osobny odczyt
    assert inner.calls == 2
    inner.close = 101.0  # nowa świeca w bazie ...
    events.generation += 1  # ... i jej candle.closed
    assert reader.candles(BTC, "1d", None, 30)[0].close == Decimal("101.0")
    events.ok = False  # słuchacz niezdrowy: zawsze prosto z bazy
    inner.close = 102.0
    assert reader.candles(BTC, "1d", None, 30)[0].close == Decimal("102.0")
    assert reader.candles(BTC, "1d", None, 30)[0].close == Decimal("102.0")
    assert inner.calls == 5
    assert CachedMarketReader(cast(Any, inner), None).candles(BTC, "1d", None, 30)[
        0
    ].close == Decimal("102.0")
    assert reader.get_asset(BTC) == "BTC"


def test_invalidator_generation_grows_on_connect_and_candle_events() -> None:
    clock = Clock()
    valkey = FakeValkey(clock)
    inv = cache.Invalidator(valkey, clock=clock)
    assert inv.generation == 0
    inv.poll(block_ms=0)  # pierwsze połączenie
    assert inv.generation == 1
    assert inv.healthy()
    valkey.xadd_assessment("BTC")
    inv.poll(block_ms=0)
    assert inv.generation == 1  # ocena nie zmienia świec
    valkey.xadd("BTC-USDT")
    valkey.xadd("ETH-USDT")
    inv.poll(block_ms=0)
    assert inv.generation == 3
    valkey.down = True
    with pytest.raises(Exception):  # noqa: B017, PT011 (dowolny błąd Valkey)
        inv.poll(block_ms=0)
    assert not inv.healthy()
    valkey.down = False
    inv.poll(block_ms=0)  # ponowne połączenie: mogły przepaść zdarzenia
    assert inv.generation == 4
