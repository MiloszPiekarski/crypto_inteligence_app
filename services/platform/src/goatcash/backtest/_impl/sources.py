"""Źródła zdarzeń silnika minutowego (krok M2): ten sam `Bar` z danych na żywo i z archiwum.

- `bar_from_kline`: zamknięta świeca z potoku `stream` (proces na żywo albo odtworzenie
  kasety); znana od czasu odbioru.
- `bars_from_candles_1m`: tabela `candles_1m` z kompaktacji Parquet (dane zebrane na żywo,
  `received_at_ms` zachowany), więc chwila poznania jest ta sama co na żywo.
- `bars_from_history`: świece z historii REST (bez czasu odbioru): znane od `ts + 65 s` (M44).

Parquet trzyma ceny jako float; giełdy podają je z kilkoma cyframi znaczącymi, więc
`Decimal(repr(x))` odtwarza dokładnie wartość z giełdy (najkrótszy zapis, który wraca do tej
samej liczby). Test odtworzenia (G20b) sprawdza to na kasecie ze stagingu.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from decimal import Decimal

import polars as pl

from goatcash.backtest._impl.minute_engine import ARCHIVE_KNOWN_AFTER_MS, Bar
from goatcash.bot_core.api import Instrument, Market
from goatcash.stream.api import Kline


def _d(value: float) -> Decimal:
    return Decimal(repr(float(value)))


def bar_from_kline(kline: Kline, instrument: Instrument | None = None) -> Bar:
    if not kline.closed:
        raise ValueError("świeca niezamknięta")
    inst = instrument or Instrument(kline.exchange, kline.symbol, _market(kline.market))
    return Bar(
        inst,
        kline.ts_ms,
        kline.open,
        kline.high,
        kline.low,
        kline.close,
        kline.volume,
        kline.received_at_ms,
    )


def _market(market: str) -> Market:
    return "spot" if market == "spot" else "perp"


def _bars(frame: pl.DataFrame, known: Callable[[dict[str, object]], int]) -> list[Bar]:
    return list(_iter_bars(frame, known))


def _iter_bars(frame: pl.DataFrame, known: Callable[[dict[str, object]], int]) -> Iterator[Bar]:
    for row in frame.sort("ts_ms").iter_rows(named=True):
        inst = Instrument(str(row["exchange"]), str(row["symbol"]), _market(str(row["market"])))
        yield Bar(
            inst,
            int(row["ts_ms"]),
            _d(row["open"]),
            _d(row["high"]),
            _d(row["low"]),
            _d(row["close"]),
            _d(row["volume"]),
            known(row),
        )


def bars_from_candles_1m(frame: pl.DataFrame) -> list[Bar]:
    """Świece z kompaktacji (zebrane na żywo): znane od `received_at_ms`."""
    return _bars(frame, lambda row: int(str(row["received_at_ms"])))


def bars_from_history(frame: pl.DataFrame) -> list[Bar]:
    """Świece z historii REST: znane od `ts + 65 s` (decyzja M44)."""
    return list(iter_bars_from_history(frame))


def iter_bars_from_history(frame: pl.DataFrame) -> Iterator[Bar]:
    """Jak `bars_from_history`, leniwie (lata minut bez listy obiektów w pamięci)."""
    return _iter_bars(frame, lambda row: int(str(row["ts_ms"])) + ARCHIVE_KNOWN_AFTER_MS)
