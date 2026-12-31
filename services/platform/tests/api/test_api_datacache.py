"""Cache danych z bazy w procesie api (`http_api.datacache`; E15, beta10 rozmowy 09, 26.12.2026).

Sprawdza: wynik z cache równy odczytowi wprost; jedno przeliczenie naraz na klucz (20 równoczesnych
wywołań = jeden odczyt); TTL i limit wpisów; błąd odczytu nie jest zapamiętywany; dowody wygasają
po TTL; świece bez okna nieaktualności (nowe `candle.closed` albo ponowne połączenie słuchacza =
nowy odczyt; bez zdrowego słuchacza zawsze prosto z bazy); `Invalidator.candle_versions`
(zamknięcie świecy jednej pary nie unieważnia świec innych aktywów, soak 31.12.2026); wygasłe
wpisy usuwane przy zapisie i limit łącznej liczby świec.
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
ETH = asset_public_id("ETH")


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
        self.shared = 1
        self.assets: dict[UUID, int] = {}

    def healthy(self) -> bool:
        return self.ok

    def candle_versions(self, public_id: UUID) -> tuple[int, int]:
        return self.shared, self.assets.get(public_id, 0)

    def closed(self, public_id: UUID) -> None:
        self.assets[public_id] = self.assets.get(public_id, 0) + 1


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
    events.closed(BTC)  # ... i jej candle.closed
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


def test_candle_event_of_one_asset_keeps_other_assets_cached() -> None:
    inner, events = Market(), Events()
    reader = CachedMarketReader(cast(Any, inner), events)
    reader.candles(BTC, "1h", None, 30)
    reader.candles(ETH, "1h", None, 30)
    assert inner.calls == 2
    events.closed(ETH)  # zamknięcie świecy ETH ...
    reader.candles(BTC, "1h", None, 30)
    assert inner.calls == 2  # ... nie unieważnia świec BTC
    reader.candles(ETH, "1h", None, 30)
    assert inner.calls == 3
    events.shared += 1  # ponowne połączenie słuchacza: wszystko od nowa
    reader.candles(BTC, "1h", None, 30)
    assert inner.calls == 4


def test_ttl_cache_drops_expired_entries_on_store() -> None:
    clock = Monotonic()
    cached = TtlCache(60.0, clock=clock)
    for i in range(10):
        cached.get(i, lambda i=i: i)
    assert cached.size == (10, 0)
    clock.t += 60  # wszystkie wygasłe; zostają w pamięci tylko do następnego zapisu
    cached.get("nowy", lambda: 1)
    assert cached.size == (1, 0)


def test_ttl_cache_bounds_total_weight() -> None:
    clock = Monotonic()
    cached = TtlCache(600.0, weigh=len, max_weight=10, clock=clock)
    cached.get("a", lambda: [0] * 4)
    cached.get("b", lambda: [0] * 4)
    assert cached.size == (2, 8)
    cached.get("c", lambda: [0] * 4)  # 12 > 10: wypada najstarszy
    assert cached.size == (2, 8)
    calls = [0]

    def load_a() -> list[int]:
        calls[0] += 1
        return [0] * 4

    cached.get("a", load_a)
    assert calls[0] == 1  # "a" wypadło
    cached.get("big", lambda: [0] * 50)  # pojedynczy wpis ponad limit zostaje sam
    assert cached.size == (1, 50)
    clock.t += 600
    cached.get("d", lambda: [0] * 3)  # wygasły "big" wypada, waga liczona od nowa
    assert cached.size == (1, 3)
    clock.t += 600
    cached.get("d", lambda: [0] * 5)  # ten sam klucz po wygaśnięciu: waga starej wartości odjęta
    assert cached.size == (1, 5)


def test_candles_cache_bounded_by_bars() -> None:
    inner, events = Market(), Events()
    reader = CachedMarketReader(cast(Any, inner), events, max_bars=2)
    for limit in (1, 2, 3):
        reader.candles(BTC, "1h", None, limit)  # każda odpowiedź to 1 świeca (atrapa)
    reader.candles(BTC, "1h", None, 1)
    assert inner.calls == 4  # najstarszy wpis wypadł po przekroczeniu 2 świec


def test_invalidator_candle_versions_per_asset() -> None:
    clock = Clock()
    valkey = FakeValkey(clock)
    inv = cache.Invalidator(valkey, clock=clock)
    assert inv.candle_versions(BTC) == (0, 0)
    inv.poll(block_ms=0)  # pierwsze połączenie
    assert inv.candle_versions(BTC) == (1, 0)
    assert inv.healthy()
    valkey.xadd_assessment("BTC")
    inv.poll(block_ms=0)
    assert inv.candle_versions(BTC) == (1, 0)  # ocena nie zmienia świec
    valkey.xadd("BTC-USDT")
    valkey.xadd("ETH-USDT")
    valkey.xadd("ETH-USDT")
    inv.poll(block_ms=0)
    assert inv.candle_versions(BTC) == (1, 1)
    assert inv.candle_versions(ETH) == (1, 2)
    valkey.down = True
    with pytest.raises(Exception):  # noqa: B017, PT011 (dowolny błąd Valkey)
        inv.poll(block_ms=0)
    assert not inv.healthy()
    valkey.down = False
    inv.poll(block_ms=0)  # ponowne połączenie: mogły przepaść zdarzenia
    assert inv.candle_versions(BTC) == (2, 1)
