"""Różnica fundingu między giełdami (krok S12b, decyzja S27): sprzedaj kontrakt wieczysty na
giełdzie z wyższym fundingiem, kup ten sam kontrakt na giełdzie z niższym, na tę samą ilość.
Ruch ceny się znosi; zarabiasz różnicę fundingu, płacisz koszty i zmianę różnicy cen kontraktów
między giełdami.

Dane: funding i świece 1 h kontraktów USDT Binance (`ml/sygnaly/dane_s7.py`) i Bybit
(`dane_bybit_carry.py`, `dane_bybit_ceny.py`), 20 par, od 2022 r. Rozliczenia co 8 h (00, 08,
16 UTC; chwile Binance z kilkoma ms opóźnienia zaokrąglone do godziny).

Reguła (bez modelu, bez zaglądania w przyszłość): w chwili rozliczenia t (po zapisaniu stawek
z t) różnica d = średnia z ostatnich `LOOKBACK` rozliczeń (f_bybit − f_binance). Krótka noga na
giełdzie z wyższą średnią, długa na drugiej. Trzymanie `hold` rozliczeń. Wynik na nominał jednej
nogi = Σ (f_krótka − f_długa) w (t, t + hold] + (ruch długiej − ruch krótkiej ceny kontraktu)
− koszty (4 strony, zlecenia z limitem: 0,02% × 4 = 0,08%). Wejście po zamknięciu świecy
w chwili t (ceny z świecy kończącej się w t), wyjście tak samo w t + hold.
Sygnał, gdy oczekiwany przychód |d| · hold przewyższa koszty co najmniej `margin` razy.

Użycie: `uv run python ml/sygnaly/roznica_fundingu.py --binance-funding … --bybit-funding …
--binance-klines … --bybit-prices … --out wynik.json`.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import polars as pl

H = 3_600_000
STEP = 8 * H
COST = 0.0008
LOOKBACK = 21  # 7 dni rozliczeń
HOLDS = (3, 21)  # 1 dzień, 7 dni
MARGINS = (1.0, 1.5, 2.0, 3.0)
START = 1_704_067_200_000  # ocena od 2024-01-01


def grid_funding(f: pl.DataFrame) -> pl.DataFrame:
    """Stawki na siatce 8 h (chwila zaokrąglona do godziny, tylko 00/08/16 UTC)."""
    return (
        f.with_columns(((pl.col("ts") + H // 2) // H * H).alias("ts"))
        .filter(pl.col("ts") % STEP == 0)
        .unique(["base", "ts"], keep="last")
    )


def cases(bf: pl.DataFrame, yf: pl.DataFrame, bp: pl.DataFrame, yp: pl.DataFrame) -> pl.DataFrame:
    f = (
        grid_funding(bf)
        .rename({"funding": "fb"})
        .join(grid_funding(yf).rename({"funding": "fy"}), on=["base", "ts"], how="inner")
    )
    # cena kontraktu na zamknięciu świecy kończącej się w t: świeca o początku t − 1 h
    p = bp.select("base", (pl.col("ts") + H).alias("ts"), pl.col("close").alias("pb")).join(
        yp.select("base", (pl.col("ts") + H).alias("ts"), pl.col("perp").alias("py")),
        on=["base", "ts"],
        how="inner",
    )
    rows = []
    for (base,), raw in f.sort("base", "ts").group_by("base", maintain_order=True):
        g = raw.join(p.filter(pl.col("base") == base), on=["base", "ts"], how="left").sort("ts")
        ts = g["ts"].to_numpy()
        fb, fy = g["fb"].to_numpy(), g["fy"].to_numpy()
        pb, py = g["pb"].to_numpy(), g["py"].to_numpy()
        d = fy - fb
        for i in range(LOOKBACK, len(ts)):
            if ts[i] - ts[i - LOOKBACK] != LOOKBACK * STEP:
                continue  # luka w rozliczeniach
            mean_d = float(d[i - LOOKBACK + 1 : i + 1].mean())
            for hold in HOLDS:
                j = i + hold
                if j >= len(ts) or ts[j] - ts[i] != hold * STEP:
                    continue
                if not (np.isfinite(pb[i]) and np.isfinite(py[i]) and np.isfinite(pb[j])
                        and np.isfinite(py[j])):  # fmt: skip
                    continue
                short_bybit = mean_d > 0  # krótka tam, gdzie funding wyższy
                fund = d[i + 1 : j + 1].sum() * (1 if short_bybit else -1)
                ret_b, ret_y = pb[j] / pb[i] - 1, py[j] / py[i] - 1
                price = (ret_b - ret_y) if short_bybit else (ret_y - ret_b)
                rows.append((base, int(ts[i]), hold, mean_d, abs(mean_d) * hold, fund, price,
                             fund + price - COST))  # fmt: skip
    return pl.DataFrame(
        rows,
        schema=["base", "t", "hold", "mean_d", "expected", "funding", "price", "net"],
        orient="row",
    )


def summary(df: pl.DataFrame) -> dict[str, object]:
    out: dict[str, object] = {}
    d = df.filter(pl.col("t") >= START).with_columns(
        pl.from_epoch("t", time_unit="ms").dt.year().alias("y")
    )
    last = int(d["t"].max())
    for hold in HOLDS:
        for m in MARGINS:
            s = d.filter((pl.col("hold") == hold) & (pl.col("expected") >= m * COST))
            if s.height == 0:
                continue
            rec = s.filter(pl.col("t") >= last - 365 * 24 * H)
            out[f"hold{hold}_margin{m}"] = {
                "entries": s.height,
                "pairs": s["base"].n_unique(),
                "hit": round(float((s["net"] > 0).mean()), 4),
                "mean_net": round(float(s["net"].mean()), 6),
                "min_net": round(float(s["net"].min()), 6),
                "funding_mean": round(float(s["funding"].mean()), 6),
                "price_mean": round(float(s["price"].mean()), 6),
                "price_p01": round(float(s["price"].quantile(0.01)), 6),
                "by_year": {
                    str(y): {
                        "n": g.height,
                        "hit": round(float((g["net"] > 0).mean()), 4),
                        "mean": round(float(g["net"].mean()), 6),
                    }
                    for (y,), g in s.group_by("y", maintain_order=True)
                },
                "recent_365d": {
                    "n": rec.height,
                    "hit": round(float((rec["net"] > 0).mean()), 4) if rec.height else None,
                    "mean": round(float(rec["net"].mean()), 6) if rec.height else None,
                },
            }
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--binance-funding", type=Path, required=True)
    ap.add_argument("--bybit-funding", type=Path, required=True)
    ap.add_argument("--binance-klines", type=Path, required=True)
    ap.add_argument("--bybit-prices", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    df = cases(
        pl.read_parquet(a.binance_funding).cast({"ts": pl.Int64}),
        pl.read_parquet(a.bybit_funding).cast({"ts": pl.Int64}),
        pl.read_parquet(a.binance_klines).cast({"ts": pl.Int64}),
        pl.read_parquet(a.bybit_prices).cast({"ts": pl.Int64}),
    )
    res = summary(df)
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for k, v in res.items():
        print(k, {x: v[x] for x in ("entries", "hit", "mean_net", "min_net", "price_p01")},
              {y: (b["n"], b["hit"]) for y, b in v["by_year"].items()}, v["recent_365d"])  # type: ignore[index]  # fmt: skip


if __name__ == "__main__":
    main()
