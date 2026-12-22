"""Wykrywanie znikających zleceń (spoofing) z minut arkusza (krok M2, G20b; dane M43).

Migawka nie mówi, czy głębokość zniknęła przez anulowanie, czy przez wypełnienie, więc od
ubytku strony odejmujemy wolumen agresorów, który ją zjadał (kupujący zjadają aski,
sprzedający bidy; w walucie kwotowania: wolumen × VWAP minuty). Nadwyżka ubytku nad
transakcjami to anulowania; jej stosunek do średniej głębokości strony z poprzednich
`baseline` minut porównujemy z odporną skalą tej samej przeszłości (mediana i rozstęp
ćwiartkowy / 1,349). Minuta jest oznaczona, gdy wynik przekracza `threshold` na którejkolwiek
stronie. Wszystko z przeszłości (przesunięcie o 1 minutę), więc znane w chwili odbioru minuty.

Jakość mierzymy na danych syntetycznych (G20b: ≥ 90% wykrytych przy ≤ 5% fałszywych);
na prawdziwych danych nie ma etykiet, więc liczby z rynku raportujemy jako częstość oznaczeń,
nie trafność.
"""

from __future__ import annotations

import polars as pl

DEFAULT_BASELINE = 60
DEFAULT_THRESHOLD = 4.0  # strojony na zarodku 1 generatora (96% przy 2,2%), test na 2–6
IQR_TO_SIGMA = 1.349


def vanishing_scores(
    book: pl.DataFrame,
    trades: pl.DataFrame,
    *,
    baseline: int = DEFAULT_BASELINE,
    threshold: float = DEFAULT_THRESHOLD,
) -> pl.DataFrame:
    """`book`: ts_ms, bid_depth_1, ask_depth_1, bid_removed_1, ask_removed_1;
    `trades`: ts_ms, buy_volume, sell_volume, vwap. Zwraca ts_ms, score_bid, score_ask, flag."""
    df = (
        book.select("ts_ms", "bid_depth_1", "ask_depth_1", "bid_removed_1", "ask_removed_1")
        .join(trades.select("ts_ms", "buy_volume", "sell_volume", "vwap"), on="ts_ms", how="left")
        .sort("ts_ms")
        .with_columns(
            pl.col("buy_volume").fill_null(0.0),
            pl.col("sell_volume").fill_null(0.0),
            pl.col("vwap").fill_null(0.0),
        )
    )
    out = df.select("ts_ms")
    scores: list[pl.Expr] = []
    for side, eaten_by in (("bid", "sell_volume"), ("ask", "buy_volume")):
        excess = (pl.col(f"{side}_removed_1") - pl.col(eaten_by) * pl.col("vwap")).clip(
            lower_bound=0
        )
        past_depth = (
            pl.col(f"{side}_depth_1")
            .shift(1)
            .rolling_mean(window_size=baseline, min_samples=baseline)
        )
        ratio = excess / past_depth
        df = df.with_columns(ratio.alias(f"_r_{side}"))
        past = pl.col(f"_r_{side}").shift(1)
        med = past.rolling_median(window_size=baseline, min_samples=baseline)
        q75 = past.rolling_quantile(0.75, window_size=baseline, min_samples=baseline)
        q25 = past.rolling_quantile(0.25, window_size=baseline, min_samples=baseline)
        scale = (q75 - q25) / IQR_TO_SIGMA
        scores.append(
            pl.when(scale > 0)
            .then((pl.col(f"_r_{side}") - med) / scale)
            .otherwise(None)
            .alias(f"score_{side}")
        )
    df = df.with_columns(*scores)
    out = df.select(
        "ts_ms",
        "score_bid",
        "score_ask",
        (
            (pl.col("score_bid").fill_null(0) > threshold)
            | (pl.col("score_ask").fill_null(0) > threshold)
        ).alias("flag"),
    )
    return out
