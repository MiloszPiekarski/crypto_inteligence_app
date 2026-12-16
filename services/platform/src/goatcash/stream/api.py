"""Publiczny interfejs modułu stream (Mózg AI, krok M1, etap E20a; ADR-0012)."""

from goatcash.stream._impl.book import (
    BookGapError,
    BookMetrics,
    BookNotReadyError,
    LocalBook,
    book_metrics,
)
from goatcash.stream._impl.dq import FreshnessTracker, KlineChecker, StreamDqConfig
from goatcash.stream._impl.feed import STABLES, Feed
from goatcash.stream._impl.minute import BookMinute, TradeMinute, TradeMinuteAggregator
from goatcash.stream._impl.record import Cassette, Recorded, RecordResult, record
from goatcash.stream._impl.replay import Output, Pipeline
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
    "STABLES",
    "Backoff",
    "BookGapError",
    "BookMessage",
    "BookMetrics",
    "BookMinute",
    "BookNotReadyError",
    "Cassette",
    "Connection",
    "ConnectionStats",
    "Event",
    "ExchangeError",
    "Feed",
    "FreshnessTracker",
    "Kline",
    "KlineChecker",
    "Liquidation",
    "LocalBook",
    "Output",
    "ParseError",
    "Pipeline",
    "RecordResult",
    "Recorded",
    "StreamDqConfig",
    "Ticker",
    "Trade",
    "TradeMinute",
    "TradeMinuteAggregator",
    "aiohttp_connector",
    "book_metrics",
    "record",
    "run_connection",
]
