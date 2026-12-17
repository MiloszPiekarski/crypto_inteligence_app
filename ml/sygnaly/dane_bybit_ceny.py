"""Premia kontraktu z prawdziwych cen Bybit (krok S11, recenzja S9 W3): świece 1 h spot
(`category=spot`) i kontraktu wieczystego (`category=linear`) z publicznego API Bybit, bez klucza.

Indeks premii Bybit porównuje cenę kontraktu z indeksem wielu giełd spot, a carry wykonuje się
na spot i kontrakcie Bybit; premia z cen = zamknięcie kontraktu / zamknięcie spot − 1 na tej
samej świecy 1 h. Wynik `premium_ceny.parquet` w formacie `premium.parquet` (base, ts, open,
high, low, close; close = premia z zamknięć), do podmiany w `carry_opoznienie.py`.

Użycie: `uv run python ml/sygnaly/dane_bybit_ceny.py --out katalog [--start 2022-01-01]`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).parent))
from dane_bybit_carry import BASES, HOUR_MS, PAGE, get


def kline(category: str, base: str, start: int, end: int) -> list[tuple[str, int, float]]:
    rows: list[tuple[str, int, float]] = []
    cur = start
    while cur < end:
        stop = min(end, cur + PAGE * HOUR_MS)
        res = get(
            "/v5/market/kline",
            category=category,
            symbol=f"{base}USDT",
            interval=60,
            start=cur,
            end=stop - 1,
            limit=PAGE,
        )
        for k in res.get("list", []):  # type: ignore[union-attr]
            rows.append((base, int(k[0]), float(k[4])))
        cur = stop
        time.sleep(0.05)
    return rows


def pair(base: str, start: int, end: int, cache: Path) -> pl.DataFrame:
    """Spot i kontrakt jednej pary (zapis w `cache`, wznowienie bez ponownego pobierania)."""
    fn = cache / f"{base}.parquet"
    if fn.exists():
        return pl.read_parquet(fn)
    spot = pl.DataFrame(
        kline("spot", base, start, end), schema=["base", "ts", "spot"], orient="row"
    )
    perp = pl.DataFrame(
        kline("linear", base, start, end), schema=["base", "ts", "perp"], orient="row"
    )
    j = spot.unique(["base", "ts"]).join(perp.unique(["base", "ts"]), on=["base", "ts"])
    j.write_parquet(fn)
    print(base, spot.height, perp.height, j.height, flush=True)
    return j


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--start", default="2022-01-01")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    cache = a.out / "pary"
    cache.mkdir(parents=True, exist_ok=True)
    start = int(dt.datetime.fromisoformat(a.start + "T00:00:00+00:00").timestamp() * 1000)
    end = int(time.time() * 1000) // HOUR_MS * HOUR_MS
    with ThreadPoolExecutor(a.workers) as ex:
        frames = list(ex.map(lambda b: pair(b, start, end, cache), BASES))
    d = pl.concat(frames).sort("base", "ts")
    prem = (pl.col("perp") / pl.col("spot") - 1).alias("close")
    out = d.select("base", "ts", prem).with_columns(
        pl.col("close").alias("open"), pl.col("close").alias("high"), pl.col("close").alias("low")
    )
    out.select("base", "ts", "open", "high", "low", "close").write_parquet(
        a.out / "premium_ceny.parquet"
    )
    d.write_parquet(a.out / "ceny_spot_kontrakt.parquet")


if __name__ == "__main__":
    main()
