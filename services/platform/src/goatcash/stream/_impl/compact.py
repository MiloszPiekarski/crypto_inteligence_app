"""Dzienne archiwum Parquet z archiwum surowego (krok M1, decyzja M38).

Archiwum surowe (decyzja M30) to dosłowne wiadomości giełd w gzip: dobre do odtworzenia,
złe do analizy (tydzień to dziesiątki milionów wierszy JSON). Po zakończeniu dnia UTC
`compact_day` przepuszcza wiadomości tego dnia przez **ten sam `Pipeline` co proces na
żywo** (parsery, kontrola jakości świec, agregaty minutowe) i zapisuje tabele Parquet:

- `candles_1m`: zamknięte świece 1 min z WebSocket (z flagą kontroli jakości);
- `trades_1m`: agregaty transakcji (liczba, wolumen agresorów kupna i sprzedaży, VWAP);
- `book_1m`: metryki arkusza z migawek 20 poziomów co 1 s (stan na końcu minuty i średnie);
- `liquidations`: każda likwidacja (OKX to próbka, decyzja M29);
- `derivatives_1m`: funding, OI, mark i indeks z minutowych migawek procesu `stream`
  (`ts_ms` = minuta, w której zrobiono migawkę; dokładna chwila w `snapshot_ms`, więc cecha
  dla decyzji w chwili t bierze tylko wiersze z `snapshot_ms` ≤ t);
- `tickers_1m`: ostatnia cena w minucie (stablecoiny, wejście wyłącznika depeg w M4).

Układ: `<wyjście>/<tabela>/<RRRR-MM-DD>.parquet` i znacznik `<wyjście>/_done/<dzień>.json`
(zapisywany na końcu, z liczbą wierszy i wersją formatu), więc przerwany przebieg powtarza
dzień od zera, a zmiana `VERSION` przelicza wszystkie dni. Wiadomości dnia D to pliki D
i wiadomości odebrane w pierwszych `TAIL_MS` dnia D+1 (świeca 23:59 zamyka się po północy);
do tabel trafiają tylko wiersze z minut dnia D. Każdy plik zapisujemy obok i przenosimy
(`os.replace`), więc czytelnik nigdy nie widzi połowy pliku.

Bez bazy i bez sieci; tabele w bazie (PR a2) wczytamy z tych plików albo odtworzymy
z archiwum tym samym kodem.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import time
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import polars as pl

from goatcash.stream._impl.archive import BOOK_URL_PREFIX, ReadStatus, iter_archive
from goatcash.stream._impl.book import book_metrics
from goatcash.stream._impl.feed import Feed
from goatcash.stream._impl.minute import BookMinute, BookMinuteSampler, minute_of
from goatcash.stream._impl.parse import OKX_BUSINESS_URL, OKX_PUBLIC_URL
from goatcash.stream._impl.replay import Output, Pipeline
from goatcash.stream._impl.runner import DERIV_URL_PREFIX
from goatcash.stream._impl.types import MINUTE_MS

LOG = logging.getLogger("goatcash.stream")
VERSION = 1
DAY_MS = 86_400_000
TAIL_MS = 2 * MINUTE_MS
# dzień jest gotowy, gdy minął ogon i opróżnienie bufora archiwum (co 10 s) z zapasem
READY_AFTER_MS = 10 * MINUTE_MS
DRAIN_EVERY = 20_000  # wiadomości; `Output` trzyma m.in. wszystkie opóźnienia, więc opróżniamy
TABLES = ("candles_1m", "trades_1m", "book_1m", "liquidations", "derivatives_1m", "tickers_1m")
OLD_OKX = {
    OKX_PUBLIC_URL.replace(":443", ":8443"): OKX_PUBLIC_URL,
    OKX_BUSINESS_URL.replace(":443", ":8443"): OKX_BUSINESS_URL,
}
DERIV_FIELDS = ("funding_rate", "next_funding_ms", "open_interest", "mark_price", "index_price")


def day_start_ms(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp() * 1000)


def _files(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    # <GG>.<start procesu>.jsonl.gz: kolejność godzin, a w godzinie kolejność uruchomień
    return sorted(p for p in directory.iterdir() if p.name.endswith(".jsonl.gz"))


@dataclass(slots=True)
class DayStats:
    messages: int = 0
    bad_lines: int = 0
    damaged_files: list[str] = field(default_factory=list[str])
    parse_errors: int = 0
    exchange_errors: int = 0
    dq_events: Counter[str] = field(default_factory=Counter[str])
    book_gaps: int = 0
    bad_books: int = 0


def iter_day(
    root: Path, exchange: str, day: date, stats: DayStats
) -> Iterator[tuple[str, int, str]]:
    """Wiadomości giełdy odebrane w dniu D i w pierwszych `TAIL_MS` dnia D+1."""
    start = day_start_ms(day)
    end = start + DAY_MS
    following = day + timedelta(days=1)
    sources = [
        *((p, False) for p in _files(root / exchange / day.isoformat())),
        *(
            (p, True)
            for p in _files(root / exchange / following.isoformat())
            if p.name.startswith("00.")
        ),
    ]
    for path, tail in sources:
        status = ReadStatus()
        for url, received, raw in iter_archive(path, status):
            if tail and received >= end + TAIL_MS:
                break
            if not tail and not start <= received < end:
                continue
            yield url, received, raw
        stats.bad_lines += status.bad_lines
        if status.damaged:
            stats.damaged_files.append(f"{exchange}/{path.parent.name}/{path.name}")


def _f(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


@dataclass(slots=True)
class _Rows:
    candles: dict[tuple[str, str, str, int], dict[str, Any]] = field(
        default_factory=dict[tuple[str, str, str, int], dict[str, Any]]
    )
    trades: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    books: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    liquidations: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    derivatives: dict[tuple[str, str, int], dict[str, Any]] = field(
        default_factory=dict[tuple[str, str, int], dict[str, Any]]
    )
    tickers: dict[tuple[str, str, str, int], dict[str, Any]] = field(
        default_factory=dict[tuple[str, str, str, int], dict[str, Any]]
    )


def _take(out: Output, rows: _Rows, stats: DayStats) -> None:
    for c in out.candles:
        rows.candles[c.exchange, c.symbol, c.market, c.ts_ms] = {
            "exchange": c.exchange,
            "symbol": c.symbol,
            "market": c.market,
            "ts_ms": c.ts_ms,
            "open": float(c.open),
            "high": float(c.high),
            "low": float(c.low),
            "close": float(c.close),
            "volume": float(c.volume),
            "flagged": (c.exchange, c.symbol, c.ts_ms) in out.flagged,
            "exchange_ts_ms": c.exchange_ts_ms,
            "received_at_ms": c.received_at_ms,
        }
    for t in out.trade_minutes:
        rows.trades.append(
            {
                "exchange": t.exchange,
                "symbol": t.symbol,
                "ts_ms": t.ts_ms,
                "trades": t.trades,
                "buy_volume": float(t.buy_volume),
                "sell_volume": float(t.sell_volume),
                "vwap": _f(t.vwap),
                "max_trade_size": float(t.max_trade_size),
            }
        )
    rows.books.extend(_book_row(b) for b in out.book_minutes)
    for liq in out.liquidations:
        rows.liquidations.append(
            {
                "exchange": liq.exchange,
                "symbol": liq.symbol,
                "liquidated": liq.liquidated,
                "price": float(liq.price),
                "size": float(liq.size),
                "size_unit": liq.size_unit,
                "exchange_ts_ms": liq.exchange_ts_ms,
                "received_at_ms": liq.received_at_ms,
            }
        )
    for tick in out.tickers:
        key = (tick.exchange, tick.symbol, tick.market, minute_of(tick.exchange_ts_ms))
        known = rows.tickers.get(key)
        if known is None or tick.exchange_ts_ms >= known["exchange_ts_ms"]:
            rows.tickers[key] = {
                "exchange": tick.exchange,
                "symbol": tick.symbol,
                "market": tick.market,
                "ts_ms": key[3],
                "last": float(tick.last),
                "exchange_ts_ms": tick.exchange_ts_ms,
            }
    stats.parse_errors += sum(out.parse_errors.values())
    stats.exchange_errors += len(out.exchange_errors)
    stats.book_gaps += sum(out.book_gaps.values())
    stats.dq_events.update(e.kind for e in out.dq_events)


def _book_row(b: BookMinute) -> dict[str, Any]:
    m = b.last
    return {
        "exchange": b.exchange,
        "symbol": b.symbol,
        "ts_ms": b.ts_ms,
        "mid": float(m.mid),
        "spread_bps": float(m.spread_bps),
        "bid_depth_05": float(m.bid_depth_05),
        "ask_depth_05": float(m.ask_depth_05),
        "bid_depth_1": float(m.bid_depth_1),
        "ask_depth_1": float(m.ask_depth_1),
        "imbalance_1": float(m.imbalance_1),
        "mean_spread_bps": float(b.mean_spread_bps),
        "mean_imbalance_1": float(b.mean_imbalance_1),
        "samples": b.samples,
        "levels_bid": m.levels_bid,
        "levels_ask": m.levels_ask,
    }


class _Books:
    """Migawki arkusza z archiwum (co 1 s) → minuty arkusza (`BookMinuteSampler` z potoku)."""

    def __init__(self, exchange: str) -> None:
        self.exchange = exchange
        self.samplers: dict[str, BookMinuteSampler] = {}
        self.last: dict[str, int] = {}

    def add(self, raw: str, stats: DayStats) -> list[BookMinute]:
        try:
            snap = cast(dict[str, Any], json.loads(raw))
            symbol = str(snap["symbol"])
            ts = int(snap["exchange_ts_ms"])
            bids = [(Decimal(p), Decimal(s)) for p, s in snap["bids"]]
            asks = [(Decimal(p), Decimal(s)) for p, s in snap["asks"]]
        except (ValueError, KeyError, TypeError, ArithmeticError):
            stats.bad_books += 1
            return []
        if not bids or not asks:
            stats.bad_books += 1
            return []
        # migawki są już co ~1 s zegara procesu; bierzemy każdą nowszą (reguła odstępu
        # `DEFAULT_SAMPLE_MS` z potoku gubiłaby co drugą przy odstępach tuż poniżej 1 s)
        last = self.last.get(symbol)
        if last is not None and ts <= last:
            return []
        self.last[symbol] = ts
        sampler = self.samplers.setdefault(symbol, BookMinuteSampler(self.exchange, symbol))
        return sampler.sample(book_metrics(bids, asks, ts))

    def flush(self, now_ms: int) -> list[BookMinute]:
        result: list[BookMinute] = []
        for sampler in self.samplers.values():
            result.extend(sampler.flush(now_ms))
        return result


def _derivative(exchange: str, received: int, raw: str, rows: _Rows, stats: DayStats) -> None:
    try:
        snap = cast(dict[str, Any], json.loads(raw))
        row: dict[str, Any] = {
            "exchange": exchange,
            "symbol": str(snap["symbol"]),
            "ts_ms": minute_of(received),
            "snapshot_ms": received,
        }
        for name in DERIV_FIELDS:
            value = snap.get(name)
            row[name] = None if value is None else float(value)
        row["next_funding_ms"] = (
            None if row["next_funding_ms"] is None else int(row["next_funding_ms"])
        )
        row["exchange_ts_ms"] = snap.get("exchange_ts_ms")
    except (ValueError, KeyError, TypeError):
        stats.bad_lines += 1
        return
    rows.derivatives[exchange, row["symbol"], row["ts_ms"]] = row


SCHEMAS: dict[str, dict[str, Any]] = {
    "candles_1m": {
        "exchange": pl.String,
        "symbol": pl.String,
        "market": pl.String,
        "ts_ms": pl.Int64,
        "open": pl.Float64,
        "high": pl.Float64,
        "low": pl.Float64,
        "close": pl.Float64,
        "volume": pl.Float64,
        "flagged": pl.Boolean,
        "exchange_ts_ms": pl.Int64,
        "received_at_ms": pl.Int64,
    },
    "trades_1m": {
        "exchange": pl.String,
        "symbol": pl.String,
        "ts_ms": pl.Int64,
        "trades": pl.Int64,
        "buy_volume": pl.Float64,
        "sell_volume": pl.Float64,
        "vwap": pl.Float64,
        "max_trade_size": pl.Float64,
    },
    "book_1m": {
        "exchange": pl.String,
        "symbol": pl.String,
        "ts_ms": pl.Int64,
        "mid": pl.Float64,
        "spread_bps": pl.Float64,
        "bid_depth_05": pl.Float64,
        "ask_depth_05": pl.Float64,
        "bid_depth_1": pl.Float64,
        "ask_depth_1": pl.Float64,
        "imbalance_1": pl.Float64,
        "mean_spread_bps": pl.Float64,
        "mean_imbalance_1": pl.Float64,
        "samples": pl.Int64,
        "levels_bid": pl.Int64,
        "levels_ask": pl.Int64,
    },
    "liquidations": {
        "exchange": pl.String,
        "symbol": pl.String,
        "liquidated": pl.String,
        "price": pl.Float64,
        "size": pl.Float64,
        "size_unit": pl.String,
        "exchange_ts_ms": pl.Int64,
        "received_at_ms": pl.Int64,
    },
    "derivatives_1m": {
        "exchange": pl.String,
        "symbol": pl.String,
        "ts_ms": pl.Int64,
        "funding_rate": pl.Float64,
        "next_funding_ms": pl.Int64,
        "open_interest": pl.Float64,
        "mark_price": pl.Float64,
        "index_price": pl.Float64,
        "exchange_ts_ms": pl.Int64,
        "snapshot_ms": pl.Int64,
    },
    "tickers_1m": {
        "exchange": pl.String,
        "symbol": pl.String,
        "market": pl.String,
        "ts_ms": pl.Int64,
        "last": pl.Float64,
        "exchange_ts_ms": pl.Int64,
    },
}
SORT = {
    "liquidations": ["exchange", "symbol", "exchange_ts_ms"],
}


def compact_day(
    root: Path, out: Path, feed: Feed, day: date, tick: Callable[[], None] | None = None
) -> dict[str, Any]:
    """Tabele Parquet dnia `day` z archiwum `root`; zwraca znacznik (zapisany jako ostatni).

    `tick` jest wołane co `DRAIN_EVERY` wiadomości (heartbeat usługi przy długim dniu).
    """
    start = day_start_ms(day)
    end = start + DAY_MS
    stats = DayStats()
    rows = _Rows()
    for exchange in feed.exchanges:
        pipeline = Pipeline(feed)
        books = _Books(exchange)
        for n, (raw_url, received, raw) in enumerate(iter_day(root, exchange, day, stats), 1):
            stats.messages += 1
            if raw_url.startswith(BOOK_URL_PREFIX):
                pipeline.out.book_minutes.extend(books.add(raw, stats))
                pipeline.out.book_minutes.extend(books.flush(received))
            elif raw_url.startswith(DERIV_URL_PREFIX):
                _derivative(exchange, received, raw, rows, stats)
            else:
                pipeline.handle(OLD_OKX.get(raw_url, raw_url), raw, received)
                pipeline.requests.clear()  # odtworzenie nie wysyła próśb o migawkę
            if n % DRAIN_EVERY == 0:
                _take(pipeline.drain(), rows, stats)
                if tick is not None:
                    tick()
        final = end + TAIL_MS + DAY_MS  # zamyka wszystkie otwarte minuty
        pipeline.flush(final)
        pipeline.out.book_minutes.extend(books.flush(final))
        _take(pipeline.drain(), rows, stats)

    def in_day(ts: int) -> bool:
        return start <= ts < end

    data: dict[str, list[dict[str, Any]]] = {
        "candles_1m": [r for r in rows.candles.values() if in_day(r["ts_ms"])],
        "trades_1m": [r for r in rows.trades if in_day(r["ts_ms"])],
        "book_1m": [r for r in rows.books if in_day(r["ts_ms"])],
        "liquidations": [r for r in rows.liquidations if in_day(r["exchange_ts_ms"])],
        "derivatives_1m": [r for r in rows.derivatives.values() if in_day(r["ts_ms"])],
        "tickers_1m": [r for r in rows.tickers.values() if in_day(r["ts_ms"])],
    }
    counts: dict[str, int] = {}
    for table in TABLES:
        keys = SORT.get(table, ["exchange", "symbol", "ts_ms"])
        frame = pl.DataFrame(data[table], schema=SCHEMAS[table], orient="row").sort(keys)
        _write_atomic(frame, out / table / f"{day.isoformat()}.parquet")
        counts[table] = frame.height
    marker: dict[str, Any] = {
        "version": VERSION,
        "day": day.isoformat(),
        "rows": counts,
        "messages": stats.messages,
        "bad_lines": stats.bad_lines,
        "damaged_files": stats.damaged_files,
        "parse_errors": stats.parse_errors,
        "exchange_errors": stats.exchange_errors,
        "book_gaps": stats.book_gaps,
        "bad_books": stats.bad_books,
        "dq_events": dict(sorted(stats.dq_events.items())),
    }
    done = out / "_done" / f"{day.isoformat()}.json"
    done.parent.mkdir(parents=True, exist_ok=True)
    tmp = done.with_name(done.name + ".tmp")
    tmp.write_text(json.dumps(marker, sort_keys=True))
    os.replace(tmp, done)
    return marker


def _write_atomic(frame: pl.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    frame.write_parquet(tmp, compression="zstd")
    os.replace(tmp, path)


def is_done(out: Path, day: date) -> bool:
    done = out / "_done" / f"{day.isoformat()}.json"
    try:
        marker = cast(dict[str, Any], json.loads(done.read_text()))
    except (OSError, ValueError):
        return False
    return marker.get("version") == VERSION and all(
        (out / t / f"{day.isoformat()}.parquet").is_file() for t in TABLES
    )


def pending_days(root: Path, out: Path, feed: Feed, now_ms: int) -> list[date]:
    """Dni z danymi w archiwum, już zakończone (z ogonem), bez aktualnego znacznika."""
    days: set[date] = set()
    for exchange in feed.exchanges:
        base = root / exchange
        if not base.is_dir():
            continue
        for directory in base.iterdir():
            try:
                day = date.fromisoformat(directory.name)
            except ValueError:
                continue
            if directory.is_dir() and day_start_ms(day) + DAY_MS + READY_AFTER_MS <= now_ms:
                days.add(day)
    return sorted(d for d in days if not is_done(out, d))


def compact_pending(  # noqa: PLR0913
    root: Path,
    out: Path,
    feed: Feed,
    now_ms: int,
    *,
    on_day: Callable[[dict[str, Any]], None] | None = None,
    tick: Callable[[], None] | None = None,
    stop: Callable[[], bool] | None = None,
) -> list[dict[str, Any]]:
    """Kompaktuje wszystkie gotowe dni bez znacznika (od najstarszego)."""
    markers: list[dict[str, Any]] = []
    for day in pending_days(root, out, feed, now_ms):
        if stop is not None and stop():
            break
        began = time.monotonic()
        marker = compact_day(root, out, feed, day, tick)
        marker["seconds"] = round(time.monotonic() - began, 1)
        markers.append(marker)
        if on_day is not None:
            on_day(marker)
    return markers


def read_table(out: Path, table: str, days: list[date] | None = None) -> pl.DataFrame:
    """Tabela z wielu dni (do analizy w M2); pusta ramka z właściwym schematem, gdy brak plików."""
    if table not in SCHEMAS:
        raise ValueError(f"nieznana tabela {table!r}")
    directory = out / table
    if days is None:
        paths = sorted(directory.glob("*.parquet")) if directory.is_dir() else []
    else:
        paths = [p for d in days if (p := directory / f"{d.isoformat()}.parquet").is_file()]
    if not paths:
        return pl.DataFrame(schema=SCHEMAS[table])
    return pl.concat([pl.read_parquet(p) for p in paths], how="vertical")


CHECK_EVERY_S = 600


def run_compact_from_args(root: Path, out: Path, paused: bool) -> int:
    """`python -m goatcash.stream compact`: usługa `stream-compact` (co 10 min gotowe dni).

    Proces ma niższy priorytet (`nice` 10), żeby nie zabierał procesora zbieraniu na żywo;
    bez sieci i z wolumenem tylko do odczytu poza katalogiem wyjścia (Compose).
    """
    import signal  # noqa: PLC0415

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    heartbeat = Path("/tmp/goatcash-compact.heartbeat")  # noqa: S108 (tmpfs kontenera)
    stopping = False

    def on_signal(_signum: int, _frame: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    with contextlib.suppress(OSError):
        os.nice(10)
    feed = Feed.from_universe()

    def log_day(marker: dict[str, Any]) -> None:
        LOG.info(json.dumps({"event": "compact_day", **marker}, sort_keys=True))

    while not stopping:
        heartbeat.touch()
        if not paused:
            try:
                compact_pending(
                    root,
                    out,
                    feed,
                    int(time.time() * 1000),
                    on_day=log_day,
                    tick=heartbeat.touch,
                    stop=lambda: stopping,
                )
            except OSError as exc:  # pełny dysk, uprawnienia: spróbujemy za 10 min
                LOG.error("kompaktacja: błąd zapisu (%s)", exc)
        for _ in range(CHECK_EVERY_S // 10):
            if stopping:
                break
            heartbeat.touch()
            time.sleep(10)
    return 0
