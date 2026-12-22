"""Cechy minutowe point-in-time (krok M2; bramka G20b: zgodność z referencją do 1e-9 dla ATR,
zmienności realizowanej i nierównowagi arkusza, brak zaglądania w przyszłość, archiwum i dane
na żywo dają te same cechy)."""

from __future__ import annotations

import math
import random

import polars as pl
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.features.api import (
    MINUTE_FEATURE_NAMES,
    MINUTE_FEATURES,
    compute_minute_features,
    features_asof,
    minute_feature_set_version,
)

M = 60_000
T0 = 1_797_000_000_000 - 1_797_000_000_000 % M


def make_data(
    n: int, seed: int, archive: bool = True
) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    rng = random.Random(seed)
    price = 100.0
    candles: list[tuple[float, ...]] = []
    trades: list[tuple[float, ...]] = []
    book: list[tuple[float, ...]] = []
    for i in range(n):
        ts = T0 + i * M
        o = price
        c = o * math.exp(rng.gauss(0, 0.002))
        h = max(o, c) * (1 + abs(rng.gauss(0, 0.001)))
        low = min(o, c) * (1 - abs(rng.gauss(0, 0.001)))
        price = c
        rx = ts + 65_000 if archive else ts + 60_000 + rng.randint(50, 900)
        candles.append((ts, o, h, low, c, rng.uniform(1, 10), rx))
        trades.append(
            (ts, rng.uniform(0, 5), rng.uniform(0, 5), float(rng.randint(1, 50)), ts + 59_000)
        )
        bd, ad = rng.uniform(5e4, 1e5), rng.uniform(5e4, 1e5)
        book.append(
            (
                ts,
                rng.uniform(0.5, 3),
                (bd - ad) / (bd + ad),
                bd,
                ad,
                rng.uniform(0, 3e4),
                rng.uniform(0, 3e4),
                rng.uniform(0, 3e4),
                rng.uniform(0, 3e4),
                ts + 59_500,
            )
        )
    cols_c = ["ts_ms", "open", "high", "low", "close", "volume", "known_at_ms"]
    cols_t = ["ts_ms", "buy_volume", "sell_volume", "trades", "last_received_at_ms"]
    cols_b = [
        "ts_ms",
        "spread_bps",
        "imbalance_1",
        "bid_depth_1",
        "ask_depth_1",
        "bid_removed_1",
        "ask_removed_1",
        "bid_added_1",
        "ask_added_1",
        "last_received_at_ms",
    ]
    return (
        pl.DataFrame(candles, schema=cols_c, orient="row"),
        pl.DataFrame(trades, schema=cols_t, orient="row"),
        pl.DataFrame(book, schema=cols_b, orient="row"),
    )


def test_feature_set_definition_and_markers() -> None:
    assert len(MINUTE_FEATURE_NAMES) == len(set(MINUTE_FEATURE_NAMES))
    assert {f.origin for f in MINUTE_FEATURES} == {"archival", "live"}
    assert minute_feature_set_version().startswith("fm-1-")
    live = {f.name for f in MINUTE_FEATURES if f.origin == "live"}
    assert "spread_bps" in live
    assert "removed_rel_60" in live
    assert "rv_60" not in live


def test_reference_values_atr_rv_imbalance_to_1e9() -> None:
    """Niezależnie, pętlami w czystym Pythonie, dla ostatniego wiersza."""
    candles, trades, book = make_data(300, 1)
    out = compute_minute_features(candles, trades, book)
    last = out.row(-1, named=True)
    c = candles.rows(named=True)
    b = book.rows(named=True)
    n = len(c)
    for w in (5, 15, 60, 240):
        rets = [math.log(c[i]["close"] / c[i - 1]["close"]) for i in range(n - w, n)]
        assert last[f"rv_{w}"] == pytest.approx(math.sqrt(sum(r * r for r in rets)), rel=1e-9)
        trs = [
            max(
                c[i]["high"] - c[i]["low"],
                abs(c[i]["high"] - c[i - 1]["close"]),
                abs(c[i]["low"] - c[i - 1]["close"]),
            )
            for i in range(n - w, n)
        ]
        assert last[f"atr_rel_{w}"] == pytest.approx(sum(trs) / w / c[-1]["close"], rel=1e-9)
        imb = [b[i]["imbalance_1"] for i in range(n - w, n)]
        assert last[f"imb_mean_{w}"] == pytest.approx(sum(imb) / w, rel=1e-9, abs=1e-12)
        depth = sum(b[i]["bid_depth_1"] + b[i]["ask_depth_1"] for i in range(n - w, n)) / w
        removed = sum(b[i]["bid_removed_1"] + b[i]["ask_removed_1"] for i in range(n - w, n))
        assert last[f"removed_rel_{w}"] == pytest.approx(removed / depth, rel=1e-9)
        assert last[f"ret_{w}"] == pytest.approx(
            math.log(c[-1]["close"] / c[-1 - w]["close"]), rel=1e-9
        )
        highs = max(c[i]["high"] for i in range(n - w, n))
        lows = min(c[i]["low"] for i in range(n - w, n))
        assert last[f"range_pos_{w}"] == pytest.approx(
            (c[-1]["close"] - lows) / (highs - lows), rel=1e-9
        )
    assert last["imb_1"] == pytest.approx(b[-1]["imbalance_1"], rel=1e-12)
    # nierównowaga = (bid − ask) / (bid + ask) z głębokości ±1% (wartość z `book_1m`, liczona
    # w `stream.book_metrics`; dokładne przeliczenie na ułamkach: test G20a
    # test_metrics_match_independent_exact)
    bd, ad = b[-1]["bid_depth_1"], b[-1]["ask_depth_1"]
    assert last["imb_1"] == pytest.approx((bd - ad) / (bd + ad), rel=1e-9)
    assert last["rv_1440"] is None  # okno niepełne
    gains = [max(math.log(c[i]["close"] / c[i - 1]["close"]), 0) for i in range(n - 14, n)]
    losses = [max(-math.log(c[i]["close"] / c[i - 1]["close"]), 0) for i in range(n - 14, n)]
    rsi = 100 - 100 / (1 + (sum(gains) / 14) / (sum(losses) / 14))
    assert last["rsi_14"] == pytest.approx(rsi, rel=1e-9)


@settings(max_examples=25, deadline=None)
@given(seed=st.integers(0, 1000), cut=st.integers(30, 250))
def test_no_look_ahead_prefix_equals_full(seed: int, cut: int) -> None:
    """Cechy minut < `cut` są identyczne, czy liczone z samej przeszłości, czy z całych danych
    (z inną przyszłością): żadna cecha nie widzi przyszłych minut."""
    candles, trades, book = make_data(300, seed)
    other_c, other_t, other_b = make_data(300, seed + 10_000)
    head = compute_minute_features(candles.head(cut), trades.head(cut), book.head(cut))
    mixed = compute_minute_features(
        pl.concat([candles.head(cut), other_c.slice(cut)]),
        pl.concat([trades.head(cut), other_t.slice(cut)]),
        pl.concat([book.head(cut), other_b.slice(cut)]),
    ).head(cut)
    assert head.equals(mixed)


def test_archive_and_live_give_same_values_only_known_time_differs() -> None:
    arch_c, t, b = make_data(200, 5, archive=True)
    live_c = arch_c.with_columns((pl.col("ts_ms") + 60_000 + 700).alias("known_at_ms"))
    a = compute_minute_features(arch_c, t, b)
    lv = compute_minute_features(live_c, t, b)
    assert a.drop("known_at_ms").equals(lv.drop("known_at_ms"))
    assert (a["known_at_ms"] >= lv["known_at_ms"]).all()


def test_features_asof_respects_known_time() -> None:
    candles, trades, book = make_data(50, 2)
    out = compute_minute_features(candles, trades, book)
    # świeca minuty 10 znana od T0 + 10 min + 65 s: tuż przed — jeszcze minuta 9
    row = features_asof(out, T0 + 10 * M + 64_999)
    assert row is not None
    assert row["ts_ms"] == T0 + 9 * M
    row = features_asof(out, T0 + 10 * M + 65_000)
    assert row is not None
    assert row["ts_ms"] == T0 + 10 * M
    assert features_asof(out, T0) is None


def test_known_at_is_monotone_and_covers_late_book() -> None:
    candles, trades, book = make_data(20, 3)
    late = book.with_columns(
        pl.when(pl.col("ts_ms") == T0 + 5 * M)
        .then(T0 + 15 * M)
        .otherwise(pl.col("last_received_at_ms"))
        .alias("last_received_at_ms")
    )
    out = compute_minute_features(candles, trades, late)
    known = out["known_at_ms"].to_list()
    assert known == sorted(known)
    assert out.filter(pl.col("ts_ms") == T0 + 5 * M)["known_at_ms"].item() == T0 + 15 * M


def test_candles_only_gives_live_features_null() -> None:
    candles, _, _ = make_data(100, 4)
    out = compute_minute_features(candles)
    assert out["spread_bps"].null_count() == out.height
    assert out["rv_60"].null_count() == 60
    with pytest.raises(ValueError, match="powtórzona"):
        compute_minute_features(pl.concat([candles, candles.head(1)]))
