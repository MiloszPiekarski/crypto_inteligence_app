"""Dane carry z Bybit (krok S8, decyzja S25): funding i indeks premii (basis) kontraktów
wieczystych USDT z publicznego API Bybit, bez klucza. Bot projektu działa na OKX i Bybit
(E14), więc przewagę carry trzeba potwierdzić na giełdzie, na której da się ją wykonać.

Użycie: `uv run python ml/sygnaly/dane_bybit_carry.py --out katalog [--start 2022-01-01]`.
Wynik: `funding.parquet` (base, ts, funding) i `premium.parquet` (base, ts, open, high, low,
close) w formacie `dane_s7.py`, do podmiany w katalogu danych eksperymentu S7/S8.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import time
import urllib.request
from pathlib import Path

import polars as pl

API = "https://api.bybit.com"
BASES = ("AAVE", "ADA", "APT", "ATOM", "AVAX", "BCH", "BTC", "DOGE", "DOT", "ETC", "ETH", "FIL",
         "LINK", "LTC", "NEAR", "SOL", "TRX", "UNI", "XLM", "XRP")  # fmt: skip
HOUR_MS = 3_600_000
PAGE = 1000


def get(path: str, **params: object) -> dict[str, object]:
    q = "&".join(f"{k}={v}" for k, v in params.items())
    req = urllib.request.Request(  # noqa: S310 (stały adres API Bybit)
        f"{API}{path}?{q}", headers={"User-Agent": "goatcash-research"}
    )
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 (stały adres API)
                doc = json.loads(r.read())
            if doc.get("retCode") == 0:
                return doc["result"]
        except (OSError, ValueError):
            pass
        time.sleep(2**attempt)
    raise RuntimeError(f"Bybit: {path} {params}")


def premium(base: str, start: int, end: int) -> list[tuple[str, int, float, float, float, float]]:
    rows: list[tuple[str, int, float, float, float, float]] = []
    cur = start
    while cur < end:
        stop = min(end, cur + PAGE * HOUR_MS)
        res = get(
            "/v5/market/premium-index-price-kline",
            category="linear",
            symbol=f"{base}USDT",
            interval=60,
            start=cur,
            end=stop - 1,
            limit=PAGE,
        )
        for k in res.get("list", []):  # type: ignore[union-attr]
            rows.append((base, int(k[0]), float(k[1]), float(k[2]), float(k[3]), float(k[4])))
        cur = stop
        time.sleep(0.05)
    return rows


def funding(base: str, start: int, end: int) -> list[tuple[str, int, float]]:
    rows: list[tuple[str, int, float]] = []
    stop = end
    while stop > start:
        res = get(
            "/v5/market/funding/history",
            category="linear",
            symbol=f"{base}USDT",
            startTime=max(start, stop - 200 * 8 * HOUR_MS),
            endTime=stop,
            limit=200,
        )
        items = res.get("list", [])  # type: ignore[union-attr]
        if not items:
            stop -= 200 * 8 * HOUR_MS
            continue
        for it in items:  # type: ignore[union-attr]
            rows.append((base, int(it["fundingRateTimestamp"]), float(it["fundingRate"])))
        stop = min(int(it["fundingRateTimestamp"]) for it in items) - 1  # type: ignore[union-attr]
        time.sleep(0.05)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--start", default="2022-01-01")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    start = int(dt.datetime.fromisoformat(a.start + "T00:00:00+00:00").timestamp() * 1000)
    end = int(time.time() * 1000) // HOUR_MS * HOUR_MS
    prem: list[tuple[str, int, float, float, float, float]] = []
    fund: list[tuple[str, int, float]] = []
    for b in BASES:
        prem += premium(b, start, end)
        fund += funding(b, start, end)
        print(b, len(prem), len(fund), flush=True)
    pl.DataFrame(prem, schema=["base", "ts", "open", "high", "low", "close"], orient="row").unique(
        ["base", "ts"]
    ).sort("base", "ts").write_parquet(a.out / "premium.parquet")
    pl.DataFrame(fund, schema=["base", "ts", "funding"], orient="row").unique(["base", "ts"]).sort(
        "base", "ts"
    ).write_parquet(a.out / "funding.parquet")


if __name__ == "__main__":
    main()
