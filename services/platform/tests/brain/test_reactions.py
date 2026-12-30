"""Katalog zdarzeń (M5): reakcja cen = przeliczenie niezależne, bez zaglądania w przyszłość."""

from __future__ import annotations

import asyncio
import json
import math
import re
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from goatcash.brain.__main__ import main
from goatcash.brain._impl.news import NewsItem
from goatcash.brain._impl.news_cli import finder
from goatcash.brain._impl.reactions import (
    BTC,
    Happened,
    Kind,
    Reaction,
    happened,
    kind_of,
    points,
    react,
    summarise,
)
from goatcash.brain._impl.reactions_cli import (
    MAX_BROKEN,
    events_from_args,
    load_prices,
    price_at,
)
from goatcash.brain._impl.service import CLOSE_GRACE_MS
from goatcash.stream.api import RawArchive

MIN = 60_000
HOUR = 60 * MIN
DAY = 24 * HOUR
T0 = 1_797_000_000_000 // DAY * DAY + 5 * HOUR
FIND = finder()
OURS = ("BTC-USDT", "ETH-USDT", "SOL-USDT")


def news(title: str, at: int = T0, source: str = "theblock", category: str = "") -> NewsItem:
    return NewsItem(source, title, category, at, at)


def close_of(symbol: str, opened: int) -> float:
    """Zmyślony kurs: zależy od pary i minuty, w której świeca się otwarła."""
    n = opened // MIN
    return round(100 + len(symbol) + ord(symbol[0]) + 7 * math.sin(n / 37) + n % 11, 4)


def exchange(calls: list[tuple[str, dict[str, str]]] | None = None) -> Callable[..., Any]:
    """Jak OKX: `after` oddaje świece otwarte PRZED podaną chwilą, od najnowszej."""

    async def fetch(url: str, params: dict[str, str]) -> dict[str, Any]:
        if calls is not None:
            calls.append((url, params))
        opened = (int(params["after"]) - 1) // MIN * MIN
        close = close_of(params["instId"].removesuffix("-SWAP"), opened)
        row = [str(opened), str(close - 0.5), str(close + 1), str(close - 1), str(close)]
        return {"code": "0", "data": [[*row, "1", "1", "1", "1"]]}

    return fetch


def test_reaction_equals_an_independent_count() -> None:
    """Oczekiwane liczby liczone tu od nowa, na ułamkach: z zamknięć minut, nie z modułu."""
    at = T0 + 12 * MIN + 34_567  # w trakcie minuty
    now = at + 8 * DAY
    events = happened([news("Ethereum bridge hacked", at)], FIND, OURS)
    prices = asyncio.run(load_prices(exchange(), points(events, now), now))
    got = react(events[0], prices.found)

    start = T0 + 11 * MIN  # ostatnia świeca zamknięta przed dotarciem newsa

    def change(symbol: str, minutes: int) -> Fraction:
        old = Fraction(str(close_of(symbol, start)))
        return Fraction(str(close_of(symbol, start + minutes * MIN))) / old - 1

    for name, minutes in (("1 h", 60), ("24 h", 1_440), ("7 dni", 10_080)):
        eth, btc = change("ETH-USDT", minutes), change("BTC-USDT", minutes)
        assert got.change[name] == pytest.approx(float(eth), abs=1e-12)
        assert got.against_btc[name] == pytest.approx(float(eth - btc), abs=1e-12)
    hour_before = Fraction(str(close_of("ETH-USDT", start - 60 * MIN)))
    assert got.before == pytest.approx(
        float(Fraction(str(close_of("ETH-USDT", start))) / hour_before - 1), abs=1e-12
    )


def test_starting_price_was_known_before_the_news() -> None:
    for at in (T0, T0 + 1, T0 + MIN - 1):
        calls: list[tuple[str, dict[str, str]]] = []
        wanted = points([Happened("k", "ETH-USDT", "press", "theblock", at)], at)
        asyncio.run(load_prices(exchange(calls), wanted, at))
        assert max(int(p["after"]) for _, p in calls) == T0


def test_future_is_neither_asked_nor_guessed() -> None:
    event = Happened("k", "ETH-USDT", "press", "theblock", T0)
    assert points([event], T0 + DAY - 1) == [
        (s, t) for s in ("BTC-USDT", "ETH-USDT") for t in (T0 - HOUR, T0, T0 + HOUR)
    ]
    got = react(event, {("ETH-USDT", T0): 100.0, ("ETH-USDT", T0 + HOUR): 90.0})
    assert dict(got.change) == {"1 h": pytest.approx(-0.1)}
    assert (got.before, dict(got.against_btc)) == (None, {})  # bez ceny BTC nie ma porównania


def test_bitcoin_is_not_compared_with_itself() -> None:
    prices = {(BTC, T0): 100.0, (BTC, T0 + HOUR): 101.0}
    got = react(Happened("k", BTC, "press", "theblock", T0), prices)
    assert dict(got.change) == {"1 h": pytest.approx(0.01)}
    assert dict(got.against_btc) == {}


@pytest.mark.parametrize(
    ("source", "category", "kind"),
    [
        ("okx-announcements", "announcements-delistings", "delisting"),
        ("okx-announcements", "announcements-new-listings", "listing"),
        ("okx-announcements", "announcements-api", "notice"),
        ("bybit-announcements", "delistings,Spot", "delisting"),
        ("bybit-announcements", "new_crypto,Spot,Spot Listings", "listing"),
        ("bybit-announcements", "latest_activities,Delistings", "notice"),
        ("okx-status", "status:ongoing:typ1:usluga5", "outage"),
        ("coindesk", "delistings", "press"),
    ],
)
def test_kind_comes_from_the_section_of_the_exchange(
    source: str, category: str, kind: Kind
) -> None:
    assert kind_of(news("Ethereum", T0, source, category)) == kind


def test_only_fresh_news_about_our_coins_counts_once() -> None:
    late = NewsItem("theblock", "Solana halts", "", T0 - HOUR - 1, T0)
    in_time = NewsItem("theblock", "Solana returns", "", T0 - HOUR, T0)
    again = news("Ethereum and Solana upgrade", T0 + 5 * MIN)
    found = happened(
        [again, news("Fed holds rates"), late, in_time, news("Ethereum and Solana upgrade")],
        FIND,
        ("ETH-USDT", "SOL-USDT"),
    )
    assert sorted((e.symbol, e.at_ms) for e in found) == [
        ("ETH-USDT", T0),
        ("SOL-USDT", T0),
        ("SOL-USDT", T0),
    ]
    assert happened([news("Bitcoin rallies")], FIND, ("ETH-USDT",)) == []


def moved(symbol: str, at: int, move: float, kind: Kind = "press") -> Reaction:
    names: dict[str, float] = {"1 h": move, "24 h": move, "7 dni": move}
    return Reaction(Happened(str(at), symbol, kind, "theblock", at), None, names, names)


def test_ten_articles_about_one_event_are_one_event() -> None:
    many = [moved("ETH-USDT", T0 + i * MIN, 0.5) for i in range(10)]
    after = [moved("ETH-USDT", T0 + HOUR, -0.1), moved("SOL-USDT", T0 + MIN, -0.2)]
    got = {(s.kind, s.horizon): (s.count, s.median, s.up) for s in summarise([*after, *many])}
    assert got == {
        ("press", "1 h"): (3, -0.1, 1),
        ("press", "24 h"): (2, pytest.approx(0.15), 1),
        ("press", "7 dni"): (2, pytest.approx(0.15), 1),
    }


def test_wrong_candle_is_a_missing_price() -> None:
    async def hole(url: str, params: dict[str, str]) -> dict[str, Any]:
        return await exchange()(url, params | {"after": str(int(params["after"]) - MIN)})

    prices = asyncio.run(load_prices(hole, [("ETH-USDT", T0)], T0 + DAY))
    assert (prices.found, dict(prices.missing)) == ({}, {"ETH-USDT": 1})
    wanted = [("ETH-USDT", T0 + i * MIN) for i in range(MAX_BROKEN)]
    with pytest.raises(Exception, match="brak świecy"):
        asyncio.run(load_prices(hole, wanted, T0 + DAY))

    async def every_tenth(url: str, params: dict[str, str]) -> dict[str, Any]:
        good = int(params["after"]) // MIN % 10 == 0
        return await (exchange() if good else hole)(url, params)

    many = [("ETH-USDT", T0 + i * MIN) for i in range(3 * MAX_BROKEN)]
    prices = asyncio.run(load_prices(every_tenth, many, T0 + DAY))  # pojedyncze braki to nie awaria
    assert (len(prices.found), prices.missing["ETH-USDT"]) == (6, 54)


def test_newest_candles_come_from_the_live_address() -> None:
    calls: list[tuple[str, dict[str, str]]] = []
    for moment in (T0, T0 - 3 * HOUR):
        asyncio.run(price_at(exchange(calls), ("ETH-USDT", moment), T0))
    assert [url.rsplit("/", 1)[1] for url, _ in calls] == ["candles", "history-candles"]


# --- polecenie ------------------------------------------------------------------------------


def archive(root: Path, rows: list[tuple[str, int]]) -> Path:
    store = RawArchive(root)
    for title, at in rows:
        doc = {"source": "theblock", "title": title, "published_ms": at, "received_at_ms": at}
        store.add("news", "news:theblock", at, json.dumps(doc))
    store.flush(rows[-1][1], force=True)
    return root


def test_report_has_numbers_and_no_foreign_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = archive(tmp_path, [("Ethereum ##[error] hacked", T0), ("Fed holds rates", T0)])
    now = T0 + 2 * DAY + CLOSE_GRACE_MS
    assert events_from_args([str(root)], clock=lambda: now, fetch=exchange()) == 0
    out = capsys.readouterr().out
    assert "newsy o naszych walutach z 14 dób: 1 (artykuł w prasie 1)" in out
    assert re.search(
        r"- artykuł w prasie, 24 h: zdarzeń 1, mediana [+-]\d+,\d\d%, w górę [01]", out
    )
    assert "7 dni: brak" in out
    assert "hacked" not in out
    assert "##" not in out


def test_candle_closed_a_moment_ago_is_not_asked(tmp_path: Path) -> None:
    root = archive(tmp_path, [("Ethereum hacked", T0)])
    asked: list[set[int]] = []
    for now in (T0 + HOUR + CLOSE_GRACE_MS - 1, T0 + HOUR + CLOSE_GRACE_MS):
        calls: list[tuple[str, dict[str, str]]] = []
        assert events_from_args([str(root)], clock=lambda n=now: n, fetch=exchange(calls)) == 0
        asked.append({int(p["after"]) for _, p in calls})
    assert asked == [{T0 - HOUR, T0}, {T0 - HOUR, T0, T0 + HOUR}]


def test_missing_prices_are_named(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    async def no_eth(url: str, params: dict[str, str]) -> dict[str, Any]:
        if params["instId"].startswith("ETH"):
            return {"code": "0", "data": []}
        return await exchange()(url, params)

    root = archive(tmp_path, [("Ethereum hacked", T0)])
    now = T0 + 2 * HOUR + CLOSE_GRACE_MS
    assert events_from_args([str(root)], clock=lambda: now, fetch=no_eth) == 0
    out = capsys.readouterr().out
    assert "brakuje cen: ETH-USDT 3" in out
    assert "zdarzeń" not in out


def test_codes_for_nothing_too_much_and_no_exchange(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def run(root: Path, fetch: Any) -> int:
        return events_from_args([str(root)], clock=lambda: T0 + 9 * DAY, fetch=fetch)

    async def down(url: str, params: dict[str, str]) -> dict[str, Any]:
        raise OSError("sieć")

    assert run(archive(tmp_path / "a", [("Fed holds rates", T0)]), exchange()) == 4
    some = archive(tmp_path / "b", [(f"Ethereum {i}", T0 + i * MIN) for i in range(5)])
    assert run(some, down) == 2
    monkeypatch.setattr("goatcash.brain._impl.reactions_cli.MAX_POINTS", 5)
    assert run(some, exchange()) == 2
    assert "za dużo na jeden przebieg: 5 zdarzeń" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(["events", str(tmp_path), "--days", "61"])
