"""Migawka świec `candles_ref` do pliku Parquet i źródło świec z takiego pliku.

Workflow `ml-report.yml` (job `dane`) eksportuje świece ze staging kontem tylko do odczytu,
a trening (job bez sekretów) czyta je przez `parquet_source`: te same świece i ten sam
`MarketView`, więc cechy i hash świec są takie, jakby liczono je w bazie.
"""

from __future__ import annotations

from collections.abc import Sequence
from io import BytesIO
from pathlib import Path
from typing import Any

import polars as pl
import psycopg

from goatcash.features.api import InMemoryRefSource, MarketView, Pair, RefBar, RefCandleSource
from goatcash.marketdata.api import HOUR_MS

SCHEMA: dict[str, type[pl.DataType]] = {
    "base": pl.String,
    "quote": pl.String,
    "ts": pl.Int64,
    "open": pl.Float64,
    "high": pl.Float64,
    "low": pl.Float64,
    "close": pl.Float64,
    "volume": pl.Float64,
    "ingested_at": pl.Int64,
}


def candles_frame(
    source: RefCandleSource, until_ms: int, pairs: Sequence[Pair] | None = None
) -> pl.DataFrame:
    """Świece par zamknięte najpóźniej w `until_ms` (przez `MarketView`, z kontrolą widoku)."""
    chosen = sorted(pairs if pairs is not None else source.pairs())
    rows: list[tuple[str, str, int, float, float, float, float, float, int]] = []
    for pair in chosen:
        for b in source.ref_bars(pair, close_until_ms=until_ms, known_at_ms=None):
            rows.append(
                (pair.base, pair.quote, b.ts_ms, b.open, b.high, b.low, b.close, b.volume,
                 b.ingested_at_ms)
            )  # fmt: skip
    frame = pl.DataFrame(rows, schema=SCHEMA, orient="row").sort(["base", "quote", "ts"])
    # Kontrola widoku: nic zamkniętego po until (jak MarketView.bars).
    view = MarketView(source, until_ms)
    for pair in chosen:
        view.bars(pair)
    return frame


def connect_readonly(url: str) -> psycopg.Connection[Any]:
    """Połączenie eksportu kontem z adresu (na staging `goatcash_worker`, jak raport E7: bez
    `SET ROLE` i bez `goatcash_readonly`) w sesji tylko do odczytu (każde polecenie)."""
    return psycopg.connect(
        url.replace("postgresql+psycopg://", "postgresql://"),
        autocommit=True,
        options="-c default_transaction_read_only=on",
    )


def write_parquet(frame: pl.DataFrame) -> bytes:
    buf = BytesIO()
    frame.write_parquet(buf, compression="zstd", statistics=False)
    return buf.getvalue()


def auto_until(source: RefCandleSource) -> int:
    """00:00 UTC doby, w której zamyka się ostatnia świeca źródła (granica z eksportu)."""
    last = 0
    for pair in source.pairs():
        bars = source.ref_bars(pair, close_until_ms=2**62, known_at_ms=None)
        if bars:
            last = max(last, bars[-1].ts_ms + HOUR_MS)
    if not last:
        raise ValueError("puste źródło świec")
    return last - last % (24 * HOUR_MS)


def parquet_source(path: Path) -> InMemoryRefSource:
    frame = pl.read_parquet(path).cast(SCHEMA)  # pyright: ignore[reportArgumentType]
    bars: dict[Pair, list[RefBar]] = {}
    for base, quote, ts, o, h, lo, c, v, ing in frame.iter_rows():
        bars.setdefault(Pair(str(base), str(quote)), []).append(
            RefBar(
                ts_ms=int(ts),
                open=float(o),
                high=float(h),
                low=float(lo),
                close=float(c),
                volume=float(v),
                ingested_at_ms=int(ing),
            )
        )
    return InMemoryRefSource(bars)
