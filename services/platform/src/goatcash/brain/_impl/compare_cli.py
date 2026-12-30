"""`python -m goatcash.brain compare`: czy wirtualne transakcje zgadzają się z badaniem (BA4).

Dziennik tylko do odczytu, świece i stawki jeszcze raz z publicznej historii OKX, bez kluczy.
Adres bazy z `GOATCASH_DATABASE_URL`, nigdy z argumentu (byłby widoczny w `ps`). Zapytania idą
wolniej niż w pętli decyzji, bo oba procesy mają jeden limit giełdy na adres.

Kody wyjścia: 0 = zgodne, 1 = różnica co najmniej 1% albo transakcja bez karty, 2 = zły sposób
użycia, brak bazy albo giełdy, 4 = za mało danych do oceny."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Iterator, Sequence
from typing import Any, LiteralString

import polars as pl
import psycopg

from goatcash.brain._impl.compare import WARMUP_MS, History, compare, holes, seen, text
from goatcash.brain._impl.desk import Closed
from goatcash.brain._impl.feed import (
    CANDLE_SCHEMA,
    FUNDING_SCHEMA,
    HISTORY_LIMIT,
    OKX_FUNDING,
    OKX_HISTORY,
    WIDTH,
    Bar,
    FeedError,
    Fetch,
    parse_candles,
    parse_funding,
)
from goatcash.brain._impl.ledger import Row
from goatcash.brain._impl.live import DAY_MS, HOUR_MS, MINUTE_MS, last_closed
from goatcash.brain._impl.results import closed_trades
from goatcash.brain._impl.service import DB_OPTIONS, URL_VAR, wall_clock_ms
from goatcash.brain._impl.week import entries

MAX_DAYS = 7
REQUESTS_PER_S = 4.0
ATTEMPTS = 5
TOO_LITTLE = 4

_FINISHED: LiteralString = """
SELECT portfolio, seq, kind, prev_digest, body, digest FROM brain_ledger
 WHERE portfolio = 'shadow' AND kind = 'prices'
   AND created_at >= to_timestamp(%s) AND created_at < to_timestamp(%s)
   AND (body NOT LIKE '%%"closed":[]%%' OR body NOT LIKE '%%"late":[]%%')
 ORDER BY seq"""


async def load_candles(
    fetch: Fetch, symbol: str, bar: Bar, from_ms: int, now_ms: int
) -> pl.DataFrame:
    """Zamknięte świece kontraktu od `from_ms` do teraz, stronami wstecz."""
    width = WIDTH[bar]
    after = last_closed(now_ms, width) + width
    rows: list[tuple[int, float, float, float, float, int]] = []
    while after > from_ms:
        params = {
            "instId": f"{symbol}-SWAP",
            "bar": bar,
            "after": str(after),
            "limit": str(HISTORY_LIMIT),
        }
        page = parse_candles(await fetch(OKX_HISTORY, params), width, wall_clock_ms())
        if not page:
            break  # początek notowań
        if page[0][0] >= after:
            raise FeedError(f"okx {symbol}: strona świec bez postępu")
        rows += page
        after = page[0][0]
    frame = pl.DataFrame(rows, schema=CANDLE_SCHEMA, orient="row").unique("ts_ms").sort("ts_ms")
    missing = holes(frame, width)
    if missing:
        raise FeedError(f"okx {symbol} {bar}: w historii brakuje {missing} świec")
    return frame


async def load_history(fetch: Fetch, symbol: str, from_ms: int, now_ms: int) -> History:
    funding = parse_funding(
        await fetch(OKX_FUNDING, {"instId": f"{symbol}-SWAP", "limit": str(HISTORY_LIMIT)})
    )
    return History(
        await load_candles(fetch, symbol, "1m", from_ms - WARMUP_MS["1m"], now_ms),
        await load_candles(
            fetch, symbol, "1H", (from_ms - WARMUP_MS["1h"]) // HOUR_MS * HOUR_MS, now_ms
        ),
        pl.DataFrame([r for r in funding if r[0] <= now_ms], schema=FUNDING_SCHEMA, orient="row"),
    )


def finished(conn: psycopg.Connection[Any], from_ms: int, to_ms: int) -> list[Closed]:
    """Transakcje zakończone od `from_ms`, z fundingiem poznanym później."""
    rows = conn.execute(_FINISHED, (from_ms / 1000, to_ms / 1000)).fetchall()
    return closed_trades((Row(*r) for r in rows), partial=True)


def compare_from_args(argv: Sequence[str]) -> int:
    from goatcash.stream.api import Feed  # noqa: PLC0415

    parser = argparse.ArgumentParser(prog="python -m goatcash.brain compare")
    parser.add_argument("--days", type=int, default=3)
    days = int(parser.parse_args(argv).days)
    if not 1 <= days <= MAX_DAYS:
        parser.error(f"--days: od 1 do {MAX_DAYS}")
    url = os.environ.get(URL_VAR, "").replace("postgresql+psycopg://", "postgresql://", 1)
    if not url:
        sys.stderr.write(f"brak zmiennej {URL_VAR}\n")
        return 2
    now = wall_clock_ms()
    to_ms = now // MINUTE_MS * MINUTE_MS
    from_ms = to_ms - days * DAY_MS
    try:
        with psycopg.connect(url, autocommit=True, connect_timeout=5, options=DB_OPTIONS) as conn:
            conn.read_only = True
            closed = finished(conn, from_ms, now)
            brain = seen(_bodies(conn, from_ms, now), from_ms, to_ms)
    except psycopg.Error as exc:  # treść błędu połączenia zawiera adres i konto
        sys.stderr.write(f"baza niedostępna: {type(exc).__name__}\n")
        return 2
    try:
        histories = asyncio.run(_download(Feed.from_universe().symbols, from_ms, now))
    except Exception as exc:
        sys.stderr.write(f"historia giełdy niedostępna: {type(exc).__name__}: {exc}\n")
        return 2
    report = compare(closed, brain, histories, from_ms, to_ms)
    sys.stdout.write(text(report))
    return {True: 0, False: 1, None: TOO_LITTLE}[report["passed"]]


def _bodies(conn: psycopg.Connection[Any], from_ms: int, to_ms: int) -> Iterator[str]:
    return (body for _, _, body in entries(conn, from_ms, to_ms))


async def _download(symbols: Sequence[str], from_ms: int, now_ms: int) -> dict[str, History]:
    import aiohttp  # noqa: PLC0415

    from goatcash.stream.api import HistoryStats, Pacer, http_fetch  # noqa: PLC0415

    timeout = aiohttp.ClientTimeout(total=20)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        fetch = http_fetch(session, Pacer(REQUESTS_PER_S), HistoryStats(), attempts=ATTEMPTS)
        return {s: await load_history(fetch, s, from_ms, now_ms) for s in symbols}
