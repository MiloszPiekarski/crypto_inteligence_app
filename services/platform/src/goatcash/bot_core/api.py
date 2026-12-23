"""Publiczny interfejs modułu bot_core: księga pozycji i prowizje (Mózg AI, krok M2, M46–M47).

Bez zależności spoza biblioteki standardowej (executor importuje tylko `bot_core.api`)."""

from goatcash.bot_core._impl.book import (
    BookError,
    Fill,
    Instrument,
    Liquidity,
    Market,
    Position,
    PositionBook,
    RoundTrip,
    Side,
    quantize_quote,
)
from goatcash.bot_core._impl.fees import DEFAULT_FEES, FeeRate, FeeTable

__all__ = [
    "DEFAULT_FEES",
    "BookError",
    "FeeRate",
    "FeeTable",
    "Fill",
    "Instrument",
    "Liquidity",
    "Market",
    "Position",
    "PositionBook",
    "RoundTrip",
    "Side",
    "quantize_quote",
]
