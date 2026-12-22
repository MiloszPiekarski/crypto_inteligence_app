"""Wykrywanie znikających zleceń na danych syntetycznych (G20b: ≥ 90% wykrytych przy ≤ 5%
fałszywych). Generator: zwykła minuta ma losowe anulowania (logarytmicznie normalne, średnio
ok. 20% głębokości strony) i transakcje zjadające część arkusza; minuta ze spoofingiem dokłada
po jednej stronie duże zlecenie (30–100% średniej głębokości), które znika bez transakcji.
Progi strojone na zarodku 1, sprawdzane na innych zarodkach."""

from __future__ import annotations

import math
import random

import polars as pl
import pytest

from goatcash.features.api import vanishing_scores

M = 60_000


def synthetic(n: int, seed: int, rate: float = 0.03) -> tuple[pl.DataFrame, pl.DataFrame, set[int]]:
    rng = random.Random(seed)
    books: list[tuple[int, float, float, float, float]] = []
    trades: list[tuple[int, float, float, float]] = []
    spoofed: set[int] = set()
    price = 100.0
    for i in range(n):
        ts = i * M
        depth_b = 80_000 * math.exp(rng.gauss(0, 0.15))
        depth_a = 80_000 * math.exp(rng.gauss(0, 0.15))
        buy = rng.expovariate(1 / 60)  # waluta bazowa
        sell = rng.expovariate(1 / 60)
        rem_b = depth_b * 0.2 * math.exp(rng.gauss(0, 0.35)) + sell * price
        rem_a = depth_a * 0.2 * math.exp(rng.gauss(0, 0.35)) + buy * price
        if i > 120 and rng.random() < rate:
            size = 80_000 * rng.uniform(0.3, 1.0)
            if rng.random() < 0.5:
                rem_b += size
            else:
                rem_a += size
            spoofed.add(ts)
        books.append((ts, depth_b, depth_a, rem_b, rem_a))
        trades.append((ts, buy, sell, price))
    book = pl.DataFrame(
        books,
        schema=["ts_ms", "bid_depth_1", "ask_depth_1", "bid_removed_1", "ask_removed_1"],
        orient="row",
    )
    tr = pl.DataFrame(trades, schema=["ts_ms", "buy_volume", "sell_volume", "vwap"], orient="row")
    return book, tr, spoofed


@pytest.mark.parametrize("seed", [2, 3, 4, 5, 6])
def test_detection_rate_and_false_positives_on_synthetic(seed: int) -> None:
    book, trades, spoofed = synthetic(6_000, seed)
    scores = vanishing_scores(book, trades).filter(pl.col("ts_ms") >= 121 * M)
    flagged = set(scores.filter(pl.col("flag"))["ts_ms"].to_list())
    normal = scores.height - len(spoofed)
    recall = len(flagged & spoofed) / len(spoofed)
    false_rate = len(flagged - spoofed) / normal
    assert recall >= 0.90, recall
    assert false_rate <= 0.05, false_rate


def test_no_look_ahead_scores_use_only_past() -> None:
    book, trades, _ = synthetic(600, 9)
    full = vanishing_scores(book, trades)
    head = vanishing_scores(book.head(400), trades.head(400))
    assert head.equals(full.head(400))


def test_traded_depth_is_not_vanishing() -> None:
    """Duży ubytek zjedzony przez transakcje (ten sam rozmiar co spoofing) nie jest oznaczany."""
    book, trades, _ = synthetic(400, 11, rate=0.0)
    i = 300
    big = 80_000.0
    book = book.with_columns(
        pl.when(pl.col("ts_ms") == i * M)
        .then(pl.col("ask_removed_1") + big)
        .otherwise(pl.col("ask_removed_1"))
        .alias("ask_removed_1")
    )
    trades = trades.with_columns(
        pl.when(pl.col("ts_ms") == i * M)
        .then(pl.col("buy_volume") + big / 100)
        .otherwise(pl.col("buy_volume"))
        .alias("buy_volume")
    )
    row = vanishing_scores(book, trades).filter(pl.col("ts_ms") == i * M)
    assert not row["flag"].item()
