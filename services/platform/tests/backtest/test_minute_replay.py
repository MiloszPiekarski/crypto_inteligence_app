"""Test odtworzenia (krok M2, bramka G20b): strategia na zapisanym strumieniu (kaseta ze
stagingu przez potok `stream`, jak proces na żywo) i w backteście (te same dane po kompaktacji
do Parquet) składa identyczne zlecenia w tych samych chwilach."""

from __future__ import annotations

import gzip
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from goatcash.backtest.api import (
    Bar,
    Context,
    Event,
    MinuteEngine,
    Order,
    SqrtParams,
    bar_from_kline,
    bars_from_candles_1m,
)
from goatcash.bot_core.api import DEFAULT_FEES, Instrument
from goatcash.stream._impl.archive import DiskUsage
from goatcash.stream.api import (
    Cassette,
    Collector,
    Feed,
    Pipeline,
    RawArchive,
    compact_day,
    read_table,
)

FIXTURE = Path(__file__).parents[1] / "stream" / "fixtures" / "kaseta-staging-20261217b.jsonl.gz"


@dataclass
class Recorder:
    """Strategia deterministyczna: na każdej świecy zlecenie zależne od jej ceny i historii."""

    orders: list[tuple[int, str, str, str, Decimal]] = field(
        default_factory=list[tuple[int, str, str, str, Decimal]]
    )

    def on_event(self, event: Event, ctx: Context) -> None:
        if not isinstance(event, Bar):
            return
        history = ctx.bars(event.instrument)
        side = "buy" if len(history) % 2 else "sell"
        qty = (event.close * 1000).to_integral_value() / 1000
        self.orders.append(
            (ctx.now_ms, event.instrument.exchange, event.instrument.symbol, side, qty)
        )
        if event.instrument.market == "perp" or side == "buy":  # spot: bez shortu
            ctx.submit(Order(event.instrument, side, "market", Decimal("0.001")))


def plenty(_: Path) -> DiskUsage:
    return DiskUsage(100, 10, 90)


def test_strategy_orders_identical_on_live_stream_and_compacted_backtest(tmp_path: Path) -> None:
    cassette = Cassette.loads(gzip.decompress(FIXTURE.read_bytes()).decode("utf-8"))
    pairs = tuple(p for p in cassette.pairs if p != "USDC-USDT")
    feed = Feed(symbols=pairs)

    # ścieżka „na żywo”: potok stream, świece z czasem odbioru, w kolejności odbioru
    live = Pipeline(feed)
    for message in cassette.messages:
        live.handle(message.url, message.raw, message.received_at_ms)
    live.flush(cassette.messages[-1].received_at_ms + 120_000)
    live_bars = [bar_from_kline(k) for k in live.out.candles]
    assert live_bars

    # ścieżka „backtest”: archiwum surowe → kompaktacja Parquet → candles_1m
    root, out = tmp_path / "stream", tmp_path / "parquet"
    archive = RawArchive(root, disk_usage=plenty, run_id="1")
    first = cassette.messages[0].received_at_ms
    collector = Collector(feed, archive, lambda: first)
    collector.write_run_header(first)
    for message in cassette.messages:
        collector.on_message(message.url)(message.raw, message.received_at_ms)
    archive.flush(first, force=True)
    day = datetime.fromtimestamp(first / 1000, tz=UTC).date()
    compact_day(root, out, Feed(symbols=(), stables=()), day)
    back_bars = bars_from_candles_1m(read_table(out, "candles_1m"))

    params = {
        b.instrument: SqrtParams(Decimal("0.0002"), Decimal("0.03"), Decimal(10**9))
        for b in live_bars
    }
    a, b = Recorder(), Recorder()
    res_a = MinuteEngine(DEFAULT_FEES, sqrt_params=params).run(live_bars, a)
    res_b = MinuteEngine(DEFAULT_FEES, sqrt_params=params).run(back_bars, b)
    assert a.orders
    assert a.orders == b.orders
    assert [(f.fill.ts_ms, f.fill.price) for f in res_a.fills] == [
        (f.fill.ts_ms, f.fill.price) for f in res_b.fills
    ]
    assert {bar.instrument for bar in live_bars} <= set(params)
    assert all(isinstance(bar.instrument, Instrument) for bar in back_bars)
