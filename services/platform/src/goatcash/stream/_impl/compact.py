"""Dzienne archiwum Parquet z archiwum surowego (krok M1, decyzja M38).

Archiwum surowe (decyzja M30) to dosłowne wiadomości giełd w gzip: dobre do odtworzenia,
złe do analizy (tydzień to dziesiątki milionów wierszy JSON). Po zakończeniu dnia UTC
`compact_day` przepuszcza wiadomości tego dnia przez **ten sam `Pipeline` co proces na
żywo** (parsery, kontrola jakości świec, agregaty minutowe) i zapisuje tabele Parquet:

- `candles_1m`: zamknięte świece 1 min z WebSocket (z flagą kontroli jakości);
- `trades_1m`: agregaty transakcji (liczba, wolumen agresorów kupna i sprzedaży, VWAP)
  i `last_received_at_ms` (odbiór ostatniej transakcji minuty: od tej chwili wiersz jest
  znany, decyzja M43);
- `book_1m`: metryki arkusza z migawek 20 poziomów co 1 s (stan na końcu minuty i średnie),
  `last_received_at_ms` ostatniej migawki i przepływ ±1% (`bid_removed_1`, `ask_removed_1`,
  `bid_added_1`, `ask_added_1`, suma z `flow_pairs` par kolejnych migawek; M43, opis
  w `book.py`), bo po retencji surowych migawek (M42) nie da się go już policzyć;
  to jest kanoniczna definicja minut arkusza (także dla tabel w bazie, PR a2);
- `liquidations`: każda likwidacja (OKX to próbka, decyzja M29);
- `derivatives_1m`: funding, OI, mark i indeks z minutowych migawek procesu `stream`;
  `ts_ms` = minuta, w której zrobiono migawkę (`snapshot_ms`), więc wiersz jest znany
  dopiero na końcu tej minuty: cecha dla chwili t bierze wiersze z `snapshot_ms` ≤ t;
  `<pole>_received_ms` mówi, kiedy pole ostatnio przyszło (zamilknięty kanał OI widać);
- `tickers_1m`: ostatnia cena w minucie z czasem odbioru (stablecoiny, wyłącznik depeg w M4).

Wiadomości dnia D: pliki dnia D, pierwsze `TAIL_MS` dnia D+1 (świeca 23:59 zamyka się po
północy) i ostatnie `HEAD_MS` dnia D−1 (różnica zegarów); do tabel trafiają tylko wiersze
z minut dnia D. Kontrola świec (`KlineChecker`) potrzebuje doby historii, więc przed dniem
D dostaje same świece dnia D−1 (rozgrzewka): flaga `flagged` jest wtedy taka jak w procesie
na żywo, który działa bez przerwy (recenzja M38, uwaga 1). Pary dnia to pary z nagłówków
uruchomień procesu `stream` (`meta:run`) i bieżące uniwersum, więc zmiana listy par nie
gubi starych dni.

Układ: `<wyjście>/<tabela>/<RRRR-MM-DD>.parquet` i znacznik `<wyjście>/_done/<dzień>.json`
zapisywany na końcu: wiersze, błędy, straty agregatów, pokrycie minut na giełdę i pole
`complete` (każda giełda ma wiadomości w każdej z 1440 minut). Przerwany przebieg powtarza
dzień od zera, zmiana `VERSION` przelicza wszystkie dni, a dzień z błędem dostaje
`_failed/<dzień>.json` i nie blokuje następnych. Pliki zapisujemy obok, z `fsync`,
i przenosimy (`os.replace`), więc czytelnik nigdy nie widzi połowy pliku.

Bez bazy i bez sieci; archiwum surowe tylko do odczytu (osobny wolumen na tabele).
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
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
from goatcash.stream._impl.book import book_flow, book_metrics
from goatcash.stream._impl.feed import Feed
from goatcash.stream._impl.minute import BookMinute, BookMinuteSampler, minute_of
from goatcash.stream._impl.parse import OKX_BUSINESS_URL, OKX_PUBLIC_URL
from goatcash.stream._impl.replay import Output, Pipeline
from goatcash.stream._impl.runner import DERIV_URL_PREFIX, RUN_URL
from goatcash.stream._impl.types import MINUTE_MS

LOG = logging.getLogger("goatcash.stream")
# Podbicie wersji przelicza dni, które mają jeszcze archiwum surowe; dni po retencji (M42,
# `raw_pruned` w znaczniku) zostają w swojej wersji („zamrożone”), bo nie ma ich z czego liczyć.
# 2: czas odbioru w `trades_1m`, `book_1m` i `tickers_1m` oraz przepływ arkusza (M43)
VERSION = 2
FLOW_MAX_GAP_MS = 5_000
DAY_MS = 86_400_000
TAIL_MS = 2 * MINUTE_MS
HEAD_MS = 2 * MINUTE_MS
# dzień jest gotowy, gdy minął ogon i opróżnienie bufora archiwum (co 10 s) z zapasem
READY_AFTER_MS = 10 * MINUTE_MS
DRAIN_EVERY = 20_000  # wiadomości; `Output` trzyma m.in. wszystkie opóźnienia, więc opróżniamy
KLINE_MARKERS = ("candle1m", "kline.")  # bez cudzysłowów: JSON ze spacjami też pasuje
TABLES = ("candles_1m", "trades_1m", "book_1m", "liquidations", "derivatives_1m", "tickers_1m")
OLD_OKX = {
    OKX_PUBLIC_URL.replace(":443", ":8443"): OKX_PUBLIC_URL,
    OKX_BUSINESS_URL.replace(":443", ":8443"): OKX_BUSINESS_URL,
}
DERIV_FIELDS = ("funding_rate", "next_funding_ms", "open_interest", "mark_price", "index_price")
DERIV_TIMED = ("funding_rate", "open_interest", "mark_price")


class CompactStoppedError(Exception):
    """Zatrzymanie procesu w trakcie dnia (SIGTERM): dzień zostanie powtórzony."""


def day_start_ms(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp() * 1000)


def _files(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    # <GG>.<start procesu>.jsonl.gz: kolejność godzin, a w godzinie kolejność uruchomień
    return sorted(p for p in directory.iterdir() if p.name.endswith(".jsonl.gz"))


def _run_of(path: Path) -> str:
    return path.name.split(".")[1]


@dataclass(slots=True)
class Coverage:
    first_ms: int | None = None
    last_ms: int | None = None
    minutes: set[int] = field(default_factory=set[int])
    runs: set[str] = field(default_factory=set[str])
    files: int = 0

    def seen(self, received: int) -> None:
        if self.first_ms is None:
            self.first_ms = received
        self.first_ms = min(self.first_ms, received)
        self.last_ms = received if self.last_ms is None else max(self.last_ms, received)
        self.minutes.add(minute_of(received))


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
    losses: Counter[str] = field(default_factory=Counter[str])
    coverage: dict[str, Coverage] = field(default_factory=dict[str, Coverage])


@dataclass(frozen=True, slots=True)
class Message:
    url: str
    received: int
    raw: str
    phase: str  # "warmup" (tylko świece D−1), "head", "day", "tail"


def iter_day(  # noqa: PLR0912
    root: Path, exchange: str, day: date, stats: DayStats
) -> Iterator[Message]:
    """Wiadomości giełdy dla dnia D: rozgrzewka i głowa z D−1, dzień D, ogon z D+1."""
    start = day_start_ms(day)
    end = start + DAY_MS
    previous = root / exchange / (day - timedelta(days=1)).isoformat()
    sources: list[tuple[Path, str]] = [(p, "warmup") for p in _files(previous)]
    sources += [(p, "day") for p in _files(root / exchange / day.isoformat())]
    following = root / exchange / (day + timedelta(days=1)).isoformat()
    sources += [(p, "tail") for p in _files(following) if p.name.startswith("00.")]
    coverage = stats.coverage.setdefault(exchange, Coverage())
    for path, kind in sources:
        status = ReadStatus()
        if kind == "day":
            coverage.files += 1
            coverage.runs.add(_run_of(path))
        for url, received, raw in iter_archive(path, status):
            if kind == "tail":
                if received >= end + TAIL_MS:
                    break
                phase = "day" if received < end else "tail"
            elif kind == "warmup":
                if received >= start:  # pliki D−1 mają tylko wiadomości sprzed północy
                    continue
                if received >= start - HEAD_MS:
                    phase = "head"
                elif any(m in raw for m in KLINE_MARKERS):
                    phase = "warmup"
                else:
                    continue
            elif not start <= received < end:
                phase = "head" if received < start else "tail"
            else:
                phase = "day"
            if phase == "day":
                coverage.seen(received)
            yield Message(url, received, raw, phase)
        if kind != "warmup":
            stats.bad_lines += status.bad_lines
            if status.damaged:
                stats.damaged_files.append(f"{exchange}/{path.parent.name}/{path.name}")


def day_feed(root: Path, day: date, base: Feed, out: Path | None = None) -> Feed:
    """Pary dnia: bieżące uniwersum i pary z nagłówków uruchomień, których pliki są w dniu
    (nagłówek z pierwszego pliku uruchomienia, a po retencji M42 z kopii w `out/_runs`)."""
    symbols, stables = set(base.symbols), set(base.stables)
    for exchange in base.exchanges:
        runs = {
            _run_of(p)
            for d in (day, day + timedelta(days=1))
            for p in _files(root / exchange / d.isoformat())
        }
        for run in runs:
            first = sorted(root.glob(f"{exchange}/*/*.{run}.jsonl.gz"))
            saved = None if out is None else _marker(out / RUNS_DIR / f"{exchange}.{run}.json")
            if saved is not None:
                with contextlib.suppress(ValueError, TypeError, KeyError):
                    symbols.update(str(s) for s in saved["symbols"])
                    stables.update(str(s) for s in saved["stables"])
            if not first:
                continue
            for n, (url, _, raw) in enumerate(iter_archive(first[0], ReadStatus())):
                if url == RUN_URL:
                    with contextlib.suppress(ValueError, TypeError, KeyError):
                        header = cast(dict[str, list[str]], json.loads(raw))
                        symbols.update(str(s) for s in header["symbols"])
                        stables.update(str(s) for s in header["stables"])
                    break
                if n >= 100:  # noqa: PLR2004 (nagłówek jest pierwszym wierszem uruchomienia)
                    break
    return Feed(
        symbols=tuple(sorted(symbols)), stables=tuple(sorted(stables)), exchanges=base.exchanges
    )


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


def _take(out: Output, rows: _Rows, stats: DayStats, start: int, end: int) -> None:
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
                "last_received_at_ms": t.last_received_at_ms,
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
                "received_at_ms": tick.received_at_ms,
            }
    # zdarzenia kontroli jakości i dziury arkusza tylko z minut dnia (bez rozgrzewki i ogona)
    stats.dq_events.update(e.kind for e in out.dq_events if start <= e.ts_ms < end)
    stats.losses["book_dropped"] += sum(out.book_dropped.values())


def _book_row(b: BookMinute) -> dict[str, Any]:
    m, flow = b.last, b.flow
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
        "last_received_at_ms": b.last_received_at_ms,
        "flow_pairs": b.flow_pairs,
        "bid_removed_1": None if flow is None else float(flow.bid_removed),
        "ask_removed_1": None if flow is None else float(flow.ask_removed),
        "bid_added_1": None if flow is None else float(flow.bid_added),
        "ask_added_1": None if flow is None else float(flow.ask_added),
    }


Levels = list[tuple[Decimal, Decimal]]


class _Books:
    """Migawki arkusza z archiwum (co 1 s) → minuty arkusza (`BookMinuteSampler`).

    Przepływ (M43) liczymy tylko między migawkami odebranymi najwyżej `FLOW_MAX_GAP_MS`
    po sobie: po przerwie (restart procesu, utrata arkusza) różnica dwóch migawek nie jest
    przepływem jednej sekundy, więc pierwsza migawka po przerwie nie ma pary.
    """

    def __init__(self, exchange: str) -> None:
        self.exchange = exchange
        self.samplers: dict[str, BookMinuteSampler] = {}
        self.last: dict[str, int] = {}
        self.levels: dict[str, tuple[int, Levels, Levels]] = {}
        self.older = 0

    def add(self, raw: str, stats: DayStats, received: int | None = None) -> list[BookMinute]:
        try:
            snap = cast(dict[str, Any], json.loads(raw))
            symbol = str(snap["symbol"])
            ts = int(snap["exchange_ts_ms"])
            bids = [(Decimal(p), Decimal(s)) for p, s in snap["bids"]]
            asks = [(Decimal(p), Decimal(s)) for p, s in snap["asks"]]
            if not bids or not asks:
                raise ValueError("pusta strona arkusza")
            metrics = book_metrics(bids, asks, ts)
        except (ValueError, KeyError, TypeError, ArithmeticError):
            stats.bad_books += 1
            return []
        # Migawki są co ~1 s zegara procesu, więc każda to próbka stanu w tej sekundzie
        # (także gdy arkusz się nie zmienił i czas giełdy jest ten sam): średnie minuty są
        # ważone czasem. Reguła odstępu `DEFAULT_SAMPLE_MS` z potoku gubiłaby co drugą
        # przy odstępach tuż poniżej 1 s. Pomijamy tylko migawkę starszą od poprzedniej.
        last = self.last.get(symbol)
        if last is not None and ts < last:
            self.older += 1
            return []
        self.last[symbol] = ts
        flow = None
        if received is not None:
            previous = self.levels.get(symbol)
            if previous is not None and 0 <= received - previous[0] <= FLOW_MAX_GAP_MS:
                flow = book_flow(previous[1], previous[2], bids, asks)
            self.levels[symbol] = (received, bids, asks)
        sampler = self.samplers.setdefault(symbol, BookMinuteSampler(self.exchange, symbol))
        return sampler.sample(metrics, received, flow)

    def flush(self, now_ms: int) -> list[BookMinute]:
        result: list[BookMinute] = []
        for sampler in self.samplers.values():
            result.extend(sampler.flush(now_ms))
        return result

    @property
    def late(self) -> int:
        return self.older + sum(s.late for s in self.samplers.values())


def _opt_int(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | str | float):
        raise TypeError(f"nie liczba: {value!r}")
    return int(value)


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
        row["next_funding_ms"] = _opt_int(snap.get("next_funding_ms"))
        row["exchange_ts_ms"] = _opt_int(snap.get("exchange_ts_ms"))
        row["received_at_ms"] = _opt_int(snap.get("received_at_ms"))
        for name in DERIV_TIMED:
            row[f"{name}_received_ms"] = _opt_int(snap.get(f"{name}_received_ms"))
    except (ValueError, KeyError, TypeError, ArithmeticError):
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
        "last_received_at_ms": pl.Int64,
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
        "last_received_at_ms": pl.Int64,
        "flow_pairs": pl.Int64,
        "bid_removed_1": pl.Float64,
        "ask_removed_1": pl.Float64,
        "bid_added_1": pl.Float64,
        "ask_added_1": pl.Float64,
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
        "snapshot_ms": pl.Int64,
        "funding_rate": pl.Float64,
        "next_funding_ms": pl.Int64,
        "open_interest": pl.Float64,
        "mark_price": pl.Float64,
        "index_price": pl.Float64,
        "exchange_ts_ms": pl.Int64,
        "received_at_ms": pl.Int64,
        "funding_rate_received_ms": pl.Int64,
        "open_interest_received_ms": pl.Int64,
        "mark_price_received_ms": pl.Int64,
    },
    "tickers_1m": {
        "exchange": pl.String,
        "symbol": pl.String,
        "market": pl.String,
        "ts_ms": pl.Int64,
        "last": pl.Float64,
        "exchange_ts_ms": pl.Int64,
        "received_at_ms": pl.Int64,
    },
}
KEYS = {
    "candles_1m": ["exchange", "symbol", "market", "ts_ms"],
    "trades_1m": ["exchange", "symbol", "ts_ms"],
    "book_1m": ["exchange", "symbol", "ts_ms"],
    "liquidations": ["exchange", "symbol", "exchange_ts_ms", "price", "size", "liquidated"],
    "derivatives_1m": ["exchange", "symbol", "ts_ms"],
    "tickers_1m": ["exchange", "symbol", "market", "ts_ms"],
}


def _replay_exchange(  # noqa: PLR0913, PLR0917
    root: Path,
    feed: Feed,
    exchange: str,
    day: date,
    rows: _Rows,
    stats: DayStats,
    tick: Callable[[], None] | None,
    stop: Callable[[], bool] | None,
) -> None:
    start = day_start_ms(day)
    end = start + DAY_MS
    pipeline = Pipeline(feed)
    books = _Books(exchange)
    for n, msg in enumerate(iter_day(root, exchange, day, stats), 1):
        url = msg.url
        if msg.phase == "day":
            stats.messages += 1
        if url == RUN_URL:
            pass
        elif url.startswith(BOOK_URL_PREFIX):
            pipeline.out.book_minutes.extend(books.add(msg.raw, stats, msg.received))
            pipeline.out.book_minutes.extend(books.flush(msg.received))
        elif url.startswith(DERIV_URL_PREFIX):
            _derivative(exchange, msg.received, msg.raw, rows, stats)
        else:
            out = pipeline.out
            errors = sum(out.parse_errors.values()) + len(out.exchange_errors)
            gaps = sum(out.book_gaps.values())
            pipeline.handle(OLD_OKX.get(url, url), msg.raw, msg.received)
            pipeline.requests.clear()  # odtworzenie nie wysyła próśb o migawkę
            if msg.phase == "day":
                out = pipeline.out
                stats.parse_errors += (
                    sum(out.parse_errors.values()) + len(out.exchange_errors) - errors
                )
                stats.book_gaps += sum(out.book_gaps.values()) - gaps
        if n % DRAIN_EVERY == 0:
            _take(pipeline.drain(), rows, stats, start, end)
            if tick is not None:
                tick()
            if stop is not None and stop():
                raise CompactStoppedError(day.isoformat())
    final = end + TAIL_MS + DAY_MS  # zamyka wszystkie otwarte minuty
    pipeline.flush(final)
    pipeline.out.book_minutes.extend(books.flush(final))
    _take(pipeline.drain(), rows, stats, start, end)
    stats.losses.update(pipeline.losses())
    stats.losses["book_snapshots_late"] += books.late


def compact_day(  # noqa: PLR0913, PLR0917
    root: Path,
    out: Path,
    feed: Feed,
    day: date,
    tick: Callable[[], None] | None = None,
    stop: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Tabele Parquet dnia `day` z archiwum `root`; zwraca znacznik (zapisany jako ostatni).

    `tick` jest wołane co `DRAIN_EVERY` wiadomości (heartbeat usługi przy długim dniu),
    `stop` też: prawda przerywa dzień wyjątkiem `CompactStoppedError` (bez znacznika).
    """
    start = day_start_ms(day)
    end = start + DAY_MS
    feed = day_feed(root, day, feed, out)
    stats = DayStats()
    rows = _Rows()
    for exchange in feed.exchanges:
        _replay_exchange(root, feed, exchange, day, rows, stats, tick, stop)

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
    duplicates: dict[str, int] = {}
    for table in TABLES:
        frame = pl.DataFrame(data[table], schema=SCHEMAS[table], orient="row")
        unique = frame.unique(subset=KEYS[table], keep="last", maintain_order=True)
        duplicates[table] = frame.height - unique.height
        unique = unique.sort(KEYS[table])
        _write_atomic(unique, out / table / f"{day.isoformat()}.parquet")
        counts[table] = unique.height
    coverage = {
        exchange: {
            "first_received_ms": c.first_ms,
            "last_received_ms": c.last_ms,
            "minutes_with_data": len(c.minutes),
            "runs": len(c.runs),
            "files": c.files,
        }
        for exchange, c in sorted(stats.coverage.items())
    }
    marker: dict[str, Any] = {
        "version": VERSION,
        "day": day.isoformat(),
        "pairs": list(feed.symbols),
        "stables": list(feed.stables),
        "rows": counts,
        "duplicate_keys": duplicates,
        "messages": stats.messages,
        "bad_lines": stats.bad_lines,
        "damaged_files": stats.damaged_files,
        "parse_errors": stats.parse_errors,
        "book_gaps": stats.book_gaps,
        "bad_books": stats.bad_books,
        "dq_events": dict(sorted(stats.dq_events.items())),
        "losses": dict(sorted(stats.losses.items())),
        "coverage": coverage,
        "complete": all(
            len(stats.coverage.get(e, Coverage()).minutes) == DAY_MS // MINUTE_MS
            for e in feed.exchanges
        ),
    }
    _write_text_atomic(
        out / "_done" / f"{day.isoformat()}.json", json.dumps(marker, sort_keys=True)
    )
    with contextlib.suppress(FileNotFoundError):
        (out / "_failed" / f"{day.isoformat()}.json").unlink()
    return marker


def _fsync(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_atomic(frame: pl.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    frame.write_parquet(tmp, compression="zstd")
    _fsync(tmp)
    os.replace(tmp, path)


def _write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    _fsync(tmp)
    os.replace(tmp, path)


def _marker(path: Path) -> dict[str, Any] | None:
    try:
        return cast(dict[str, Any], json.loads(path.read_text()))
    except (OSError, ValueError):
        return None


def is_done(out: Path, day: date) -> bool:
    marker = _marker(out / "_done" / f"{day.isoformat()}.json")
    return (
        marker is not None
        and (marker.get("version") == VERSION or marker.get("raw_pruned") is True)
        and all((out / t / f"{day.isoformat()}.parquet").is_file() for t in TABLES)
    )


def has_failed(out: Path, day: date) -> bool:
    marker = _marker(out / "_failed" / f"{day.isoformat()}.json")
    return marker is not None and marker.get("version") == VERSION


def pending_days(root: Path, out: Path, feed: Feed, now_ms: int) -> list[date]:
    """Dni z danymi w archiwum, już zakończone (z ogonem), bez aktualnego znacznika i bez
    błędu w tej wersji (dzień z błędem nie blokuje następnych; powtórka po zmianie wersji
    albo po usunięciu `_failed/<dzień>.json`)."""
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
    return sorted(d for d in days if not is_done(out, d) and not has_failed(out, d))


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
    """Kompaktuje wszystkie gotowe dni bez znacznika (od najstarszego).

    Błąd zapisu (`OSError`: pełny dysk, uprawnienia) przerywa przebieg, bo dotyczy każdego
    dnia; każdy inny błąd dnia trafia do `_failed/<dzień>.json` i przebieg idzie dalej.
    """
    markers: list[dict[str, Any]] = []
    for day in pending_days(root, out, feed, now_ms):
        if stop is not None and stop():
            break
        # widać w logu, że dzień ruszył (przeliczenie trwa kilkanaście minut, a restart przy
        # wdrożeniu zaczyna go od nowa; recenzja wdrożenia 18.12.2026)
        LOG.info("kompaktacja: dzień %s start", day.isoformat())
        began = time.monotonic()
        try:
            marker = compact_day(root, out, feed, day, tick, stop)
        except CompactStoppedError:
            LOG.info("kompaktacja: dzień %s przerwany (zatrzymanie procesu)", day.isoformat())
            break
        except OSError:
            raise
        except Exception as exc:  # jeden zły dzień nie blokuje następnych
            LOG.exception("kompaktacja: dzień %s nieudany", day.isoformat())
            failed = {"version": VERSION, "day": day.isoformat(), "error": repr(exc)[:2000]}
            _write_text_atomic(out / "_failed" / f"{day.isoformat()}.json", json.dumps(failed))
            continue
        marker["seconds"] = round(time.monotonic() - began, 1)
        markers.append(marker)
        if on_day is not None:
            on_day(marker)
    return markers


RETENTION_FILE = "_retention.json"
RUNS_DIR = "_runs"
MIN_KEEP_DAYS = 2  # dzień D czyta ogon D−1 i głowę D+1


def _day_dirs(base: Path) -> dict[date, Path]:
    """Katalogi dni giełdy o nazwie dokładnie RRRR-MM-DD (bez dowiązań; `fromisoformat`
    przyjmuje też 20261201 i 2026-W49-2, recenzja M42)."""
    found: dict[date, Path] = {}
    if not base.is_dir():
        return found
    for directory in base.iterdir():
        try:
            day = date.fromisoformat(directory.name)
        except ValueError:
            continue
        if directory.name == day.isoformat() and directory.is_dir() and not directory.is_symlink():
            found[day] = directory
    return found


def _keep_reason(out: Path, directory: Path, day: date, next_dirs: bool) -> str | None:
    """Dlaczego dzień zostaje mimo wieku (None: można usunąć)."""
    if not is_done(out, day):
        return "bez gotowych tabel Parquet"
    # D+1 czyta z D rozgrzewkę i głowę: D zostaje, dopóki D+1 (jeśli jest) nie ma tabel
    if next_dirs and not is_done(out, day + timedelta(days=1)):
        return "dzień następny bez gotowych tabel Parquet"
    marker_time = (out / "_done" / f"{day.isoformat()}.json").stat().st_mtime
    if any(p.stat().st_mtime > marker_time for p in directory.iterdir() if p.is_file()):
        return "pliki dopisane po kompaktacji (nie ma ich w Parquet)"
    return None


def _save_run_headers(directory: Path, exchange: str, out: Path) -> None:
    """Nagłówki uruchomień (`meta:run`) z plików dnia do `out/_runs`, zanim dzień zniknie:
    `day_feed` dalszych dni bierze z nich pary długo działającego procesu (recenzja M42)."""
    for path in _files(directory):
        target = out / RUNS_DIR / f"{exchange}.{_run_of(path)}.json"
        if target.exists():
            continue
        for n, (url, _, raw) in enumerate(iter_archive(path, ReadStatus())):
            if url == RUN_URL:
                with contextlib.suppress(ValueError):
                    json.loads(raw)
                    _write_text_atomic(target, raw)
                break
            if n >= 100:  # noqa: PLR2004 (nagłówek jest pierwszym wierszem uruchomienia)
                break


def _mark_pruned(out: Path, day: date) -> None:
    path = out / "_done" / f"{day.isoformat()}.json"
    marker = _marker(path) or {}
    if marker.get("raw_pruned") is not True:
        marker["raw_pruned"] = True
        _write_text_atomic(path, json.dumps(marker, sort_keys=True))


def prune_raw(  # noqa: PLR0913
    root: Path,
    out: Path,
    feed: Feed,
    keep_days: int | None,
    today: date,
    *,
    dry_run: bool = False,
    now_ms: int | None = None,
) -> list[str]:
    """Retencja archiwum surowego (decyzja M42): usuwa katalogi `<giełda>/<RRRR-MM-DD>` starsze
    niż `keep_days` dni przed `today`, tylko gdy:
    - dzień ma gotowe tabele Parquet (`is_done`), a dzień następny, jeśli jest, też;
    - żaden plik dnia nie jest nowszy niż jego znacznik `_done` (dopisane później zostają);
    - giełda ma co najmniej `keep_days` nowszych katalogów dni (skok zegara w przód nie skasuje
      całego okna naraz).
    Newsy, statystyki i historia REST nie są ruszane. Przed usunięciem: nagłówki uruchomień
    do `out/_runs`, znacznik dnia z `raw_pruned` (dzień zostaje widoczny po podbiciu wersji).
    `keep_days=None` = nic nie usuwa. Na końcu zapis polityki z czasem (`_retention.json`) dla
    raportu G20a; najpierw usuwanie, bo przy pełnym dysku zapis polityki może się nie udać.
    Zwraca usunięte (przy `dry_run`: przeznaczone do usunięcia) ścieżki względne.
    """
    if keep_days is not None and keep_days < MIN_KEEP_DAYS:
        raise ValueError("retencja archiwum surowego: co najmniej 2 dni")
    removed: list[str] = []
    if keep_days is not None:
        cutoff = today - timedelta(days=keep_days)
        exchanges = sorted(set(feed.exchanges))
        dirs = {exchange: _day_dirs(root / exchange) for exchange in exchanges}
        for exchange in exchanges:
            days = sorted(dirs[exchange])
            for index, day in enumerate(days):
                if day >= cutoff or len(days) - index - 1 < keep_days:
                    break
                next_dirs = any(day + timedelta(days=1) in dirs[e] for e in exchanges)
                directory = dirs[exchange][day]
                reason = _keep_reason(out, directory, day, next_dirs)
                if reason is not None:
                    LOG.warning("retencja: %s/%s zostaje: %s", exchange, day, reason)
                    continue
                removed.append(f"{exchange}/{day.isoformat()}")
                if not dry_run:
                    _save_run_headers(directory, exchange, out)
                    _mark_pruned(out, day)
                    shutil.rmtree(directory)
        if removed:
            LOG.info(
                "retencja: %s %d katalogów dni starszych niż %s (%s)",
                "do usunięcia (próba)" if dry_run else "usunięte",
                len(removed),
                cutoff.isoformat(),
                ", ".join(removed),
            )
    written = int(time.time() * 1000) if now_ms is None else now_ms
    policy = {"raw_keep_days": keep_days, "dry_run": dry_run, "written_at_ms": written}
    try:
        _write_text_atomic(out / RETENTION_FILE, json.dumps(policy, sort_keys=True))
    except OSError as exc:
        LOG.error("retencja: zapis polityki nieudany (%s)", exc)
    return removed


def retention_policy(out: Path) -> dict[str, Any] | None:
    """Polityka retencji zapisana przez `stream-compact` (None: brak pliku)."""
    return _marker(out / RETENTION_FILE)


def done_days(out: Path) -> list[date]:
    directory = out / "_done"
    if not directory.is_dir():
        return []
    days: list[date] = []
    for path in directory.glob("*.json"):
        with contextlib.suppress(ValueError):
            day = date.fromisoformat(path.stem)
            if is_done(out, day):
                days.append(day)
    return sorted(days)


def read_table(out: Path, table: str, days: list[date] | None = None) -> pl.DataFrame:
    """Tabela z dni ze znacznikiem bieżącej wersji (do analizy w M2); `days=None` = wszystkie
    zakończone dni. Pusta ramka z właściwym schematem, gdy brak plików. Dzień „zamrożony”
    po retencji w starszej wersji (M42) nie ma kolumn dodanych później: dostają `null`."""
    if table not in SCHEMAS:
        raise ValueError(f"nieznana tabela {table!r}")
    chosen = done_days(out) if days is None else [d for d in days if is_done(out, d)]
    paths = [out / table / f"{d.isoformat()}.parquet" for d in chosen]
    if not paths:
        return pl.DataFrame(schema=SCHEMAS[table])
    schema = SCHEMAS[table]

    def conform(frame: pl.DataFrame) -> pl.DataFrame:
        return frame.select(
            pl.col(name).cast(kind) if name in frame.columns else pl.lit(None, kind).alias(name)
            for name, kind in schema.items()
        )

    return pl.concat([conform(pl.read_parquet(p)) for p in paths], how="vertical")


CHECK_EVERY_S = 600


def compact_and_prune(  # noqa: PLR0913, PLR0917
    root: Path,
    out: Path,
    feed: Feed,
    now_ms: int,
    raw_keep_days: int | None,
    raw_prune_dry_run: bool,
    *,
    on_day: Callable[[dict[str, Any]], None] | None = None,
    tick: Callable[[], None] | None = None,
    stop: Callable[[], bool] | None = None,
) -> None:
    """Jeden przebieg usługi: gotowe dni do Parquet, potem retencja archiwum surowego (M42).
    Retencja działa także po błędzie zapisu kompaktacji (pełny dysk), bo usuwa tylko dni
    z gotowymi tabelami (`prune_raw`)."""
    try:
        compact_pending(root, out, feed, now_ms, on_day=on_day, tick=tick, stop=stop)
    except OSError as exc:  # pełny dysk, uprawnienia: spróbujemy za 10 min
        LOG.error("kompaktacja: błąd zapisu (%s)", exc)
    if stop is not None and stop():
        return
    today = datetime.fromtimestamp(now_ms / 1000, tz=UTC).date()
    try:
        prune_raw(root, out, feed, raw_keep_days, today, dry_run=raw_prune_dry_run, now_ms=now_ms)
    except OSError as exc:
        LOG.error("retencja: błąd (%s)", exc)


def run_compact_from_args(
    root: Path,
    out: Path,
    paused: bool,
    raw_keep_days: int | None = None,
    raw_prune_dry_run: bool = False,
) -> int:
    """`python -m goatcash.stream compact`: usługa `stream-compact` (co 10 min gotowe dni).

    Proces ma niższy priorytet (`nice` 10), żeby nie zabierał procesora zbieraniu na żywo.
    Tabele na osobnym wolumenie (Compose). Archiwum surowe tylko do odczytu, chyba że działa
    retencja (`raw_keep_days`, decyzja M42): wtedy po kompaktacji usuwa stare dni z gotowymi
    tabelami (`prune_raw`).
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
    done = done_days(out)
    LOG.info(
        "kompaktacja: start, gotowe dni: %d (ostatni %s), wersja %d",
        len(done),
        done[-1].isoformat() if done else "brak",
        VERSION,
    )

    def log_day(marker: dict[str, Any]) -> None:
        LOG.info(json.dumps({"event": "compact_day", **marker}, sort_keys=True))

    while not stopping:
        heartbeat.touch()
        if not paused:
            compact_and_prune(
                root,
                out,
                feed,
                int(time.time() * 1000),
                raw_keep_days,
                raw_prune_dry_run,
                on_day=log_day,
                tick=heartbeat.touch,
                stop=lambda: stopping,
            )
        for _ in range(CHECK_EVERY_S // 10):
            if stopping:
                break
            heartbeat.touch()
            time.sleep(10)
    return 0
