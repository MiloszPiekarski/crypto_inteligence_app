"""`python -m goatcash.brain events ARCHIWUM`: jak ceny reagowały na zebrane newsy (M5).

Newsy z archiwum `stream`, ceny z publicznej historii OKX, bez kluczy, bazy i modelu. Dla każdej
potrzebnej chwili pobiera jedną świecę. Kody wyjścia: 0 = raport, 2 = za dużo zdarzeń na jeden
przebieg albo giełda nie odpowiada, 4 = w archiwum nie ma newsa o naszych walutach."""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from goatcash.brain._impl.feed import (
    OKX_CANDLES,
    OKX_HISTORY,
    FeedError,
    Fetch,
    parse_candles,
)
from goatcash.brain._impl.live import DAY_MS, HOUR_MS, MINUTE_MS
from goatcash.brain._impl.news_cli import archived, finder
from goatcash.brain._impl.reactions import (
    HORIZONS,
    Happened,
    Kind,
    Point,
    Reaction,
    happened,
    points,
    react,
    summarise,
)
from goatcash.brain._impl.service import CLOSE_GRACE_MS, wall_clock_ms

DAYS, MAX_DAYS = 14, 60
MAX_POINTS = 4_000  # przy czterech zapytaniach na sekundę to niecałe 17 minut
REQUESTS_PER_S = 4.0
ATTEMPTS = 5
MAX_BROKEN = 20  # tyle nieudanych cen z rzędu znaczy: giełda nie odpowiada
RECENT_MS = 3 * HOUR_MS  # najświeższych świec może jeszcze nie być w historii
NOTHING = 4
LABEL: dict[Kind, str] = {
    "delisting": "wycofanie z giełdy",
    "listing": "wejście na giełdę",
    "outage": "przerwa na giełdzie",
    "notice": "inne ogłoszenie giełdy",
    "press": "artykuł w prasie",
}


@dataclass(slots=True)
class Prices:
    found: dict[Point, float] = field(default_factory=dict[Point, float])
    missing: Counter[str] = field(default_factory=Counter[str])  # para → ile cen brakuje


async def price_at(fetch: Fetch, point: Point, now_ms: int) -> float:
    """Zamknięcie minuty, która skończyła się dokładnie w tej chwili. Inna świeca to błąd."""
    symbol, moment = point
    url = OKX_CANDLES if moment > now_ms - RECENT_MS else OKX_HISTORY
    params = {"instId": f"{symbol}-SWAP", "bar": "1m", "after": str(moment), "limit": "1"}
    rows = parse_candles(await fetch(url, params), MINUTE_MS, wall_clock_ms())
    if not rows or rows[-1][0] != moment - MINUTE_MS:
        raise FeedError(f"{symbol}: brak świecy")
    return rows[-1][4]


async def load_prices(fetch: Fetch, wanted: Sequence[Point], now_ms: int) -> Prices:
    """Brak jednej ceny zostaje brakiem i jest policzony; nigdy nie zastępuje go sąsiednia."""
    out = Prices()
    broken = 0
    for point in wanted:
        try:
            out.found[point] = await price_at(fetch, point, now_ms)
            broken = 0
        except Exception:
            out.missing[point[0]] += 1
            broken += 1
            if broken >= MAX_BROKEN:
                raise
    return out


def text(reactions: Sequence[Reaction], prices: Prices, days: int) -> str:
    kinds = Counter[Kind](r.event.kind for r in reactions)
    lines = [
        f"newsy o naszych walutach z {days} dób: {len(reactions)} "
        f"({', '.join(f'{LABEL[k]} {n}' for k, n in kinds.most_common())})",
        "",
        "ruch względem BTC od chwili, gdy news do nas dotarł "
        "(ten sam coin liczony raz na okno; opis przeszłości, nie prognoza):",
    ]
    for s in summarise(reactions):
        lines.append(
            f"- {LABEL[s.kind]}, {s.horizon}: zdarzeń {s.count}, "
            f"mediana {_percent(s.median)}, w górę {s.up}"
        )
    if prices.missing:
        gone = ", ".join(f"{s} {n}" for s, n in sorted(prices.missing.items()))
        lines += ["", f"brakuje cen: {gone}"]
    lines += ["", "zdarzenia:"]
    lines += [_line(r) for r in reactions]
    return "\n".join(lines) + "\n"


def _line(r: Reaction) -> str:
    """Bez tytułu: to obcy tekst, a do znalezienia newsa wystarczy klucz."""
    e = r.event
    when = datetime.fromtimestamp(e.at_ms / 1000, tz=UTC).strftime("%d.%m %H:%M")
    before = "brak" if r.before is None else _percent(r.before)
    after = " ".join(
        f"{name}: {_percent(r.change[name])}"
        + (f" (względem BTC {_percent(r.against_btc[name])})" if name in r.against_btc else "")
        if name in r.change
        else f"{name}: brak"
        for name in HORIZONS
    )
    return (
        f"- {when} {e.symbol} {LABEL[e.kind]} [{e.source} {e.key[:8]}] "
        f"godzinę przed: {before}; {after}"
    )


def _percent(x: float) -> str:
    return f"{x * 100:+.2f}%".replace(".", ",")


def catalogue(
    archive: Path, days: int, now_ms: int, symbols: Sequence[str]
) -> tuple[list[Happened], list[Point]]:
    events = happened(archived(archive, now_ms - days * DAY_MS, now_ms), finder(), symbols)
    return events, points(events, now_ms)


def events_from_args(
    argv: Sequence[str], *, clock: Callable[[], int] = wall_clock_ms, fetch: Fetch | None = None
) -> int:
    from goatcash.stream.api import Feed  # noqa: PLC0415

    parser = argparse.ArgumentParser(prog="python -m goatcash.brain events")
    parser.add_argument("archive", type=Path, metavar="ARCHIWUM")
    parser.add_argument("--days", type=int, default=DAYS)
    args = parser.parse_args(argv)
    days = int(args.days)
    if not 1 <= days <= MAX_DAYS:
        parser.error(f"--days: od 1 do {MAX_DAYS}")
    now = clock() - CLOSE_GRACE_MS  # świeżo zamknięta świeca może jeszcze nie być gotowa
    events, wanted = catalogue(args.archive, days, now, Feed.from_universe().symbols)
    if not events:
        sys.stdout.write("w archiwum nie ma newsów o naszych walutach\n")
        return NOTHING
    if len(wanted) > MAX_POINTS:
        sys.stderr.write(
            f"za dużo na jeden przebieg: {len(events)} zdarzeń, {len(wanted)} cen "
            f"(najwyżej {MAX_POINTS}); podaj mniejsze --days\n"
        )
        return 2
    try:
        prices = asyncio.run(_download(wanted, now, fetch))
    except Exception as exc:
        sys.stderr.write(f"historia giełdy niedostępna: {type(exc).__name__}: {exc}\n")
        return 2
    reactions = [react(e, prices.found) for e in events]
    sys.stdout.write(text(reactions, prices, days))
    return 0


async def _download(wanted: Sequence[Point], now_ms: int, fetch: Fetch | None) -> Prices:
    if fetch is not None:
        return await load_prices(fetch, wanted, now_ms)
    import aiohttp  # noqa: PLC0415

    from goatcash.stream.api import HistoryStats, Pacer, http_fetch  # noqa: PLC0415

    timeout = aiohttp.ClientTimeout(total=20)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        live = http_fetch(session, Pacer(REQUESTS_PER_S), HistoryStats(), attempts=ATTEMPTS)
        return await load_prices(live, wanted, now_ms)
