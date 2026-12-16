"""Różnica fundingu z modelem (krok S12b): czy LightGBM przewiduje, że różnica fundingu
Bybit − Binance w kolejnych 7 dniach (21 rozliczeń), zebrana pozycją ustawioną według średniej
z ostatnich 7 dni, przewyższy koszty (0,08%). Sam funding, bez zmiany różnicy cen kontraktów
(ta tylko dokłada wahań). Foldy roczne 2024–2026; trening tylko na przypadkach o wyniku znanym
co najmniej 7 dni przed początkiem foldu. Wynik: AUC, częstość dodatnich i trafność oraz średni
wynik w najwyżej ocenianych 10% przypadków foldu.

Użycie: `uv run python ml/sygnaly/roznica_fundingu_model.py --binance-funding …
--bybit-funding … --out wynik.json`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).parent))
import roznica_fundingu as rf

FEATS = ["d_1", "d_3", "d_9", "d_21", "d_63", "fb_21", "fy_21", "d_sd21"]


def frame(bf: pl.DataFrame, yf: pl.DataFrame) -> pl.DataFrame:
    b = rf.grid_funding(bf).rename({"funding": "fb"})
    y = rf.grid_funding(yf).rename({"funding": "fy"})
    f = b.join(y, on=["base", "ts"]).sort("base", "ts")
    f = f.with_columns((pl.col("fy") - pl.col("fb")).alias("d"))
    f = f.with_columns(
        *[pl.col("d").rolling_mean(w).over("base").alias(f"d_{w}") for w in (1, 3, 9, 21, 63)],
        *[pl.col(c).rolling_mean(21).over("base").alias(f"{c}_21") for c in ("fb", "fy")],
        pl.col("d").rolling_std(21).over("base").alias("d_sd21"),
        # Σ d w (t, t + 21 rozliczeń]
        pl.col("d").shift(-1).rolling_sum(21).shift(-20).over("base").alias("fwd"),
    )
    net = pl.col("d_21").sign() * pl.col("fwd") - rf.COST
    return f.with_columns(net.alias("net")).drop_nulls()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--binance-funding", type=Path, required=True)
    ap.add_argument("--bybit-funding", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    f = frame(
        pl.read_parquet(a.binance_funding).cast({"ts": pl.Int64}),
        pl.read_parquet(a.bybit_funding).cast({"ts": pl.Int64}),
    )
    x, net, t = f.select(FEATS).to_numpy(), f["net"].to_numpy(), f["ts"].to_numpy()
    y = (net > 0).astype(int)
    out = {}
    for year in (2024, 2025, 2026):
        s = int(np.datetime64(f"{year}-01-01", "ms").astype(np.int64))
        e = int(np.datetime64(f"{year + 1}-01-01", "ms").astype(np.int64))
        tr = t + 21 * rf.STEP <= s - 21 * rf.STEP
        te = (t >= s) & (t < e)
        m = lgb.LGBMClassifier(
            n_estimators=200, num_leaves=15, learning_rate=0.05, random_state=20261215, verbose=-1
        ).fit(x[tr], y[tr])
        p = m.predict_proba(x[te])[:, 1]
        top = p >= np.quantile(p, 0.9)
        out[str(year)] = {
            "cases": int(te.sum()),
            "auc": round(float(roc_auc_score(y[te], p)), 4),
            "base_rate": round(float(y[te].mean()), 4),
            "top10_hit": round(float(y[te][top].mean()), 4),
            "top10_mean_net": round(float(net[te][top].mean()), 6),
        }
        print(year, out[str(year)], flush=True)
    a.out.write_text(json.dumps(out, indent=1) + "\n", "utf-8")


if __name__ == "__main__":
    main()
