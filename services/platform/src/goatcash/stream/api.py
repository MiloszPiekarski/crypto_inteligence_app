"""Publiczny interfejs modułu stream (Mózg AI, krok M1, etap E20a; ADR-0012)."""

from goatcash.stream._impl.archive import RawArchive, iter_archive
from goatcash.stream._impl.book import (
    BookFlow,
    BookGapError,
    BookMetrics,
    BookNotReadyError,
    LocalBook,
    book_flow,
    book_metrics,
)
from goatcash.stream._impl.compact import (
    TABLES,
    compact_day,
    compact_pending,
    read_table,
    run_compact_from_args,
)
from goatcash.stream._impl.dq import FreshnessTracker, KlineChecker, StreamDqConfig
from goatcash.stream._impl.feed import STABLES, Feed
from goatcash.stream._impl.history import (
    History,
    HistoryStats,
    Pacer,
    Series,
    http_fetch,
    read_months,
    run_history_from_args,
    series_for,
)
from goatcash.stream._impl.minute import (
    BookMinute,
    BookMinuteSampler,
    TradeMinute,
    TradeMinuteAggregator,
)
from goatcash.stream._impl.record import Cassette, Recorded, RecordResult, record
from goatcash.stream._impl.replay import Output, Pipeline
from goatcash.stream._impl.report import (
    build_report,
    load_from_args,
    render_markdown,
    report_from_args,
)
from goatcash.stream._impl.runner import Collector, run, run_from_args
from goatcash.stream._impl.status import NEWS_FILE, STREAM_FILE
from goatcash.stream._impl.tape import CONTRACT, FLOW, TAPE_FILE, TAPE_VERSION, MinuteTape
from goatcash.stream._impl.transport import (
    Backoff,
    Connection,
    ConnectionStats,
    aiohttp_connector,
    run_connection,
)
from goatcash.stream._impl.types import (
    BookMessage,
    Event,
    ExchangeError,
    Kline,
    Liquidation,
    ParseError,
    Ticker,
    Trade,
)

__all__ = [
    "CONTRACT",
    "FLOW",
    "NEWS_FILE",
    "STABLES",
    "STREAM_FILE",
    "TABLES",
    "TAPE_FILE",
    "TAPE_VERSION",
    "Backoff",
    "BookFlow",
    "BookGapError",
    "BookMessage",
    "BookMetrics",
    "BookMinute",
    "BookMinuteSampler",
    "BookNotReadyError",
    "Cassette",
    "Collector",
    "Connection",
    "ConnectionStats",
    "Event",
    "ExchangeError",
    "Feed",
    "FreshnessTracker",
    "History",
    "HistoryStats",
    "Kline",
    "KlineChecker",
    "Liquidation",
    "LocalBook",
    "MinuteTape",
    "Output",
    "Pacer",
    "ParseError",
    "Pipeline",
    "RawArchive",
    "RecordResult",
    "Recorded",
    "Series",
    "StreamDqConfig",
    "Ticker",
    "Trade",
    "TradeMinute",
    "TradeMinuteAggregator",
    "aiohttp_connector",
    "book_flow",
    "book_metrics",
    "build_report",
    "compact_day",
    "compact_pending",
    "http_fetch",
    "iter_archive",
    "load_from_args",
    "read_months",
    "read_table",
    "record",
    "render_markdown",
    "report_from_args",
    "run",
    "run_compact_from_args",
    "run_connection",
    "run_from_args",
    "run_history_from_args",
    "series_for",
]
