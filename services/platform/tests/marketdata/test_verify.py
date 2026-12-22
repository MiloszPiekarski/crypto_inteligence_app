"""Weryfikacja danych względem giełdy (E4-10, E4-11) bez sieci.

- dane zgodne ze źródłem: 500/500 świec identycznych, okresy 4 h zgodne → wynik OK;
- świeca w bazie różna od giełdy (np. przesunięcie czasu, zaokrąglenie) → niezgodność;
- agregat 4 h: close i high/low identyczne, wolumen < 0,5%; okres z luką pominięty.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Any

from md_helpers import FakeSource, gbm_series, mirror
from test_resilience import START, ingest

from goatcash.marketdata._impl.verify import aggregate_4h, print_verify, run_verify
from goatcash.marketdata.api import HOUR_MS, Candle, InMemoryStore, TimeRange

HOURS = 2000
NOW = START + HOURS * HOUR_MS + 10 * 60_000


class Exchange4h:
    """Źródło jak giełda: 1 h z listy, 4 h liczone niezależnie od kodu weryfikacji."""

    def __init__(self, inner: FakeSource, candles: list[Candle], vol_factor: Decimal = Decimal(1)):
        self.inner = inner
        self.by_ts = {c.ts_ms: c for c in candles}
        self.vol_factor = vol_factor

    def candles(self, symbol: str, timeframe: str, time_range: TimeRange) -> list[Candle]:
        if timeframe == "1h":
            return self.inner.candles(symbol, "1h", time_range)  # pyright: ignore[reportArgumentType]
        out: list[Candle] = []
        for start in range(time_range.start_ms, time_range.end_ms, 4 * HOUR_MS):
            bars = [
                self.by_ts[t] for t in range(start, start + 4 * HOUR_MS, HOUR_MS) if t in self.by_ts
            ]
            if len(bars) != 4:
                continue
            volume = bars[0].volume + bars[1].volume + bars[2].volume + bars[3].volume
            out.append(
                replace(
                    bars[0], timeframe="4h", high=max(b.high for b in bars),
                    low=min(b.low for b in bars), close=bars[3].close,
                    volume=volume * self.vol_factor,
                )
            )  # fmt: skip
        return out


def setup(vol_factor: Decimal = Decimal(1)) -> tuple[InMemoryStore, dict[str, Any]]:
    okx = gbm_series(HOURS, seed=7, t0=START, exchange="okx")
    bybit = mirror(okx, exchange="bybit", seed=8)
    store = InMemoryStore()
    ingest(store, FakeSource("okx", okx), FakeSource("bybit", bybit), 1000).backfill_pair(
        "BTC-USDT"
    )
    sources = {
        "okx": Exchange4h(FakeSource("okx", okx), okx, vol_factor),
        "bybit": Exchange4h(FakeSource("bybit", bybit), bybit, vol_factor),
    }
    return store, sources


def test_clean_data_matches_source() -> None:
    store, sources = setup()
    result = run_verify(store, sources, ["BTC-USDT"], now_ms=NOW, seed=1)
    assert result.sampled == 500
    assert result.matched == 500
    assert result.agg_periods > 100
    assert result.ok
    assert print_verify(result, lambda _: None) == 0


def test_stored_candle_different_from_source_is_reported() -> None:
    store, sources = setup()
    for key in list(store.candles)[:2000]:
        c = store.candles[key]
        store.candles[key] = replace(
            c, close=c.close + Decimal("0.01"), high=c.high + Decimal("0.01")
        )
    result = run_verify(store, sources, ["BTC-USDT"], now_ms=NOW, seed=1)
    assert result.mismatched
    assert not result.ok
    assert print_verify(result, lambda _: None) == 1


def test_aggregate_volume_tolerance_and_gap() -> None:
    store, _ = setup()
    _, off = setup(Decimal("1.01"))  # giełda: wolumen 4 h większy o 1% → niezgodny
    assert run_verify(store, off, ["BTC-USDT"], now_ms=NOW, seed=1).agg_mismatched
    _, near = setup(Decimal("1.001"))  # 0,1% < 0,5% → zgodny
    assert not run_verify(store, near, ["BTC-USDT"], now_ms=NOW, seed=1).agg_mismatched
    hourly = store.hourly("okx", "BTC-USDT", TimeRange(START, START + 8 * HOUR_MS))
    assert len(aggregate_4h(hourly)) == 2
    assert len(aggregate_4h(hourly[:3] + hourly[4:])) == 1  # okres z luką pominięty


def test_no_loopholes_small_sample_or_many_missing_at_source() -> None:
    """Niezależna recenzja G4, ustalenie 4: mniej niż 500 świec albo ponad 1% świec już
    niedostępnych na giełdzie nie daje wyniku OK."""
    store, sources = setup()
    small = InMemoryStore()
    for key in list(store.candles)[:10]:
        small.candles[key] = store.candles[key]
    assert not run_verify(small, sources, ["BTC-USDT"], now_ms=NOW, seed=1).ok

    class Forgetful(Exchange4h):
        def candles(self, symbol: str, timeframe: str, time_range: TimeRange) -> list[Candle]:
            if timeframe == "1h" and (time_range.start_ms // HOUR_MS) % 20 == 0:
                return []  # co dwudziesta świeca „już niedostępna” (5% > 1%)
            return super().candles(symbol, timeframe, time_range)

    forgetful = {ex: Forgetful(s.inner, list(s.by_ts.values())) for ex, s in sources.items()}
    result = run_verify(store, forgetful, ["BTC-USDT"], now_ms=NOW, seed=1)
    assert result.missing_at_source
    assert not result.mismatched
    assert not result.ok
