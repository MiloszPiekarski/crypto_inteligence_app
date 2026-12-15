"""Cechy modelu sygnałów (ADR-0011, E19a, pkt 2).

19 cech `fs-1p` (E5, z `MarketView(as_of)`, z kontrolą wycieku `build_dataset`), do tego
cechy przekrojowe z tej samej chwili: ranga pary wśród par w `as_of` (zwrot 24 h i 168 h,
z-score ceny, zmienność, wolumen względny, RSI) oraz kontekst BTC (zwrot 24 h i 168 h,
zmienność 24 h). Ranga i kontekst zależą wyłącznie od wierszy o tym samym `as_of`, więc
nie zaglądają w przyszłość, jeśli nie zaglądają cechy `fs-1p` (test w
`tests/signals/test_signals_model.py`). Ta sama funkcja `cross_section` liczy cechy
w treningu (cały zbiór) i na żywo (wiersze jednej chwili).
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import numpy.typing as npt
import polars as pl

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]

RANK_COLS = (
    "ret_log_24h",
    "ret_log_168h",
    "zscore_close_168h",
    "vol_realized_24h",
    "volume_rel_168h",
    "rsi_14",
)
BTC_COLS = (
    ("ret_log_24h", "btc_ret_24h"),
    ("ret_log_168h", "btc_ret_168h"),
    ("vol_realized_24h", "btc_vol_24h"),
)
EXTRA = tuple(f"xs_{c}" for c in RANK_COLS) + tuple(n for _, n in BTC_COLS)


def cross_section(
    as_of: IntArray,
    pair_idx: IntArray,
    x: FloatArray,
    names: Sequence[str],
    btc_index: int,
) -> tuple[FloatArray, tuple[str, ...]]:
    """`x` z dołączonymi rangami przekrojowymi i kontekstem BTC (kolejność wierszy bez zmian).
    Ranga: średnia ranga wartości wśród wierszy o tym samym `as_of` podzielona przez ich
    liczbę (NaN zostaje NaN). Brak wiersza BTC w danej chwili: kontekst NaN."""
    col = {n: i for i, n in enumerate(names)}
    missing = [c for c in RANK_COLS if c not in col]
    if missing:
        raise ValueError(f"brak cech: {missing}")
    df = pl.DataFrame(
        {"as_of": as_of, "pi": pair_idx} | {c: x[:, col[c]] for c in RANK_COLS},
        schema_overrides=dict.fromkeys(RANK_COLS, pl.Float64),
    ).with_columns(pl.col(c).fill_nan(None) for c in RANK_COLS)
    df = df.with_columns(
        (pl.col(c).rank("average").over("as_of") / pl.len().over("as_of")).alias(f"xs_{c}")
        for c in RANK_COLS
    )
    btc = df.filter(pl.col("pi") == btc_index).select(
        "as_of", *(pl.col(src).alias(dst) for src, dst in BTC_COLS)
    )
    df = df.join(btc, on="as_of", how="left", maintain_order="left")
    extra = df.select(EXTRA).to_numpy().astype(np.float64)
    return np.hstack([x, extra]), (*names, *EXTRA)
