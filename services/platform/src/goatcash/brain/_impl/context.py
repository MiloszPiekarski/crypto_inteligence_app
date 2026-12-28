"""Cechy kontekstu reżimu `fc-1` dla zespołu ML (Mózg AI, krok M3, decyzja M64).

Badanie z 23.12.2026 (M62, M63) zmierzyło silną zależność wyników od reżimu: wariancja sum
21-dniowych 3–5 razy, a 63-dniowych do 7 razy większa niż przy niezależnych epizodach.
Zestaw `fm-1` ma okna najwyżej 1 doby i nie widzi reżimu, więc zespół nie może wybierać
epizodów zależnie od niego. `fc-1` dokłada cechy znane w chwili decyzji (tylko dane
archiwalne, decyzja M15):

- własne pary (okna w wierszach minutowych, jak `fm-1`): `ctx_ret_10080` i `ctx_ret_43200`
  (logarytmiczna stopa zwrotu 7 i 30 dni), `ctx_rv_10080` (zmienność zrealizowana 7 dni,
  pierwiastek sumy kwadratów zwrotów minutowych), `ctx_dd_43200` (zamknięcie względem
  najwyższego szczytu 30 dni, minus 1);
- funding kontraktu wieczystego pary (także w badaniu spot, jako informacja o pozycjonowaniu
  rynku): `ctx_funding_last` (ostatnia rozliczona stawka) i `ctx_funding_mean_21` (średnia 21
  ostatnich rozliczeń, ok. 7 dni); stawka jest znana w chwili rozliczenia (`ts_ms`), więc
  prognozy stawki przed rozliczeniem nie używamy;
- rynek (BTC-USDT tej samej giełdy i rynku): `ctx_mkt_ret_1440`, `ctx_mkt_ret_10080`,
  `ctx_mkt_rv_1440`.

Każda cecha jest dołączana do decyzji przez `join_asof` wstecz po chwili poznania
(`known_at_ms` minuty albo chwila rozliczenia fundingu ≤ chwila decyzji). Brak danych (np.
pierwsze 30 dni historii, brak pliku fundingu) daje NaN; LightGBM traktuje go jako osobną
gałąź.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
import polars as pl

FEATURE_SET = "fc-1"
MARKET_SYMBOL = "BTC-USDT"
OWN = ("ctx_ret_10080", "ctx_ret_43200", "ctx_rv_10080", "ctx_dd_43200")
FUNDING = ("ctx_funding_last", "ctx_funding_mean_21")
MARKET = ("ctx_mkt_ret_1440", "ctx_mkt_ret_10080", "ctx_mkt_rv_1440")
CONTEXT = OWN + FUNDING + MARKET
FUNDING_MEAN = 21

FloatArray = npt.NDArray[np.float64]


def _ret(w: int) -> pl.Expr:
    c = pl.col("close")
    return (c / c.shift(w)).log()


def _rv(w: int) -> pl.Expr:
    r1 = (pl.col("close") / pl.col("close").shift(1)).log()
    return (r1**2).rolling_sum(window_size=w, min_samples=w).sqrt()


def own_context(frame: pl.DataFrame) -> pl.DataFrame:
    """`known_at_ms` i cechy `OWN` dla każdej minuty pary (`frame` z ts_ms, high, close,
    known_at_ms); każda wartość liczona z minut ≤ tej minuty."""
    high30 = pl.col("high").rolling_max(window_size=43_200, min_samples=43_200)
    return (
        frame.sort("ts_ms")
        .select(
            "known_at_ms",
            _ret(10_080).alias("ctx_ret_10080"),
            _ret(43_200).alias("ctx_ret_43200"),
            _rv(10_080).alias("ctx_rv_10080"),
            (pl.col("close") / high30 - 1).alias("ctx_dd_43200"),
        )
        .sort("known_at_ms")
    )


def market_context(frame: pl.DataFrame) -> pl.DataFrame:
    """`known_at_ms` i cechy `MARKET` z minut pary rynkowej (BTC-USDT)."""
    return (
        frame.sort("ts_ms")
        .select(
            "known_at_ms",
            _ret(1_440).alias("ctx_mkt_ret_1440"),
            _ret(10_080).alias("ctx_mkt_ret_10080"),
            _rv(1_440).alias("ctx_mkt_rv_1440"),
        )
        .sort("known_at_ms")
    )


def funding_context(funding: pl.DataFrame | None) -> pl.DataFrame | None:
    """`known_at_ms` (= chwila rozliczenia) i cechy `FUNDING`; None bez danych."""
    if funding is None or funding.height == 0:
        return None
    v = pl.col("value")
    return (
        funding.sort("ts_ms")
        .select(
            pl.col("ts_ms").cast(pl.Int64).alias("known_at_ms"),
            v.alias("ctx_funding_last"),
            v.rolling_mean(window_size=FUNDING_MEAN, min_samples=FUNDING_MEAN).alias(
                "ctx_funding_mean_21"
            ),
        )
        .unique("known_at_ms", keep="last")
        .sort("known_at_ms")
    )


@dataclass(frozen=True, slots=True)
class Context:
    """Źródła cech kontekstu jednej pary: rynek (wspólny dla par giełdy) i funding pary."""

    market: pl.DataFrame | None = None
    funding: pl.DataFrame | None = None


def context_at(frame: pl.DataFrame, decided_ms: Sequence[int], ctx: Context) -> FloatArray:
    """Macierz (decyzje × `CONTEXT`) w kolejności `decided_ms`: ostatnia wartość każdej
    cechy poznana ≤ chwila decyzji."""
    decisions = (
        pl.DataFrame({"decided_ms": list(decided_ms)}, schema={"decided_ms": pl.Int64})
        .with_row_index("i")
        .sort("decided_ms")
    )
    sources: list[tuple[pl.DataFrame | None, tuple[str, ...]]] = [
        (own_context(frame), OWN),
        (ctx.funding, FUNDING),
        (ctx.market, MARKET),
    ]
    out = decisions
    for source, cols in sources:
        if source is None or source.height == 0:
            out = out.with_columns(*(pl.lit(None, pl.Float64).alias(c) for c in cols))
            continue
        out = out.join_asof(
            source.select("known_at_ms", *cols).sort("known_at_ms"),
            left_on="decided_ms",
            right_on="known_at_ms",
            strategy="backward",
        ).drop("known_at_ms")
    return (
        out.sort("i")
        .select(pl.col(c).cast(pl.Float64).fill_nan(None) for c in CONTEXT)
        .to_numpy()
        .astype(np.float64)
    )
