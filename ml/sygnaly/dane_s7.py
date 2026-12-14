"""Dane kroku S7 „przewaga 2” (decyzja S22; raport: docs/praca/raport-sygnaly-s7.md).

Tylko darmowe źródła bez klucza:

- data.binance.vision (kontrakty wieczyste USD-M, pliki miesięczne i dzienne):
  świece 1 h z wolumenem agresorów kupujących (`taker_buy_volume`), świece indeksu premii
  1 h (basis kontraktu względem indeksu spot), historia fundingu, metryki co 5 min
  (open interest, proporcje long/short kont i największych traderów, proporcja wolumenu
  agresorów);
- publiczne API Deribit: indeks zmienności implikowanej DVOL (BTC, ETH) co 1 h.

Użycie (dane nie są w repo; pliki źródłowe są w katalogu pamięci podręcznej):

    uv run python ml/sygnaly/dane_s7.py --out katalog [--start 2022-01] [--end 2026-11]

Wynik w katalogu `--out`: `klines.parquet`, `premium.parquet`, `funding.parquet`,
`metrics.parquet`, `dvol.parquet`; każdy z kolumną `base` (oprócz DVOL: `currency`) i `ts`
w milisekundach UTC (początek świecy albo chwila pomiaru).
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import polars as pl

BASES = (
    "AAVE",
    "ADA",
    "APT",
    "ATOM",
    "AVAX",
    "BCH",
    "BTC",
    "DOGE",
    "DOT",
    "ETC",
    "ETH",
    "FIL",
    "LINK",
    "LTC",
    "NEAR",
    "SOL",
    "TRX",
    "UNI",
    "XLM",
    "XRP",
)
VISION = "https://data.binance.vision/data/futures/um"
DERIBIT = "https://www.deribit.com/api/v2/public/get_volatility_index_data"
HOUR_MS = 3_600_000
USER_AGENT = "goatcash-research/1.0"
NOT_FOUND = 404
DECEMBER = 12
KLINE_COLS = [
    "open_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "close_time",
    "quote_volume",
    "count",
    "taker_buy_volume",
    "taker_buy_quote_volume",
    "ignore",
]


def _get(url: str, tries: int = 4) -> bytes | None:
    """Pobranie z ponowieniem; None, gdy pliku nie ma (404: para jeszcze nie istniała)."""
    if not url.startswith(("https://data.binance.vision/", "https://www.deribit.com/")):
        raise ValueError(f"nieznane źródło: {url}")
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == NOT_FOUND:
                return None
            time.sleep(2**attempt)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            time.sleep(2**attempt)
    raise RuntimeError(f"nie udało się pobrać {url}")


def _cached(cache: Path, url: str) -> bytes | None:
    path = cache / url.removeprefix("https://")
    miss = path.with_suffix(path.suffix + ".brak")
    if path.exists():
        return path.read_bytes()
    if miss.exists():
        return None
    data = _get(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    if data is None:
        miss.touch()
    else:
        path.write_bytes(data)
    return data


def _csv(data: bytes, names: list[str] | None = None) -> pl.DataFrame:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        raw = z.read(z.namelist()[0])
    first = raw.split(b"\n", 1)[0]
    has_header = not first[:1].isdigit()
    if names is not None:
        return pl.read_csv(
            raw, has_header=has_header, new_columns=names, infer_schema_length=10_000
        )
    return pl.read_csv(raw, has_header=has_header, infer_schema_length=10_000)


def _months(start: str, end: str) -> list[str]:
    y, m = map(int, start.split("-"))
    ey, em = map(int, end.split("-"))
    out = []
    while (y, m) <= (ey, em):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > DECEMBER:
            y, m = y + 1, 1
    return out


def _days(start: str, end: str) -> list[str]:
    d = dt.date.fromisoformat(start + "-01")
    ey, em = map(int, end.split("-"))
    stop = dt.date(ey + (em == DECEMBER), em % DECEMBER + 1, 1)
    out = []
    while d < stop:
        out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def _parallel(
    jobs: Iterable[tuple[str, str]], parse: Callable[[bytes], pl.DataFrame], cache: Path
) -> pl.DataFrame:
    jobs = list(jobs)

    def one(job: tuple[str, str]) -> pl.DataFrame | None:
        base, url = job
        data = _cached(cache, url)
        if data is None:
            return None
        return parse(data).with_columns(pl.lit(base).alias("base"))

    with ThreadPoolExecutor(max_workers=16) as ex:
        frames = [f for f in ex.map(one, jobs) if f is not None and f.height]
    return pl.concat(frames, how="diagonal_relaxed")


def klines(cache: Path, months: list[str], kind: str) -> pl.DataFrame:
    """kind: `klines` (świece kontraktu) albo `premiumIndexKlines` (premia względem spot)."""
    jobs = [
        (b, f"{VISION}/monthly/{kind}/{b}USDT/1h/{b}USDT-1h-{m}.zip") for b in BASES for m in months
    ]
    df = _parallel(jobs, lambda d: _csv(d, KLINE_COLS), cache)
    cols = ["open", "high", "low", "close"]
    if kind == "klines":
        cols += ["volume", "quote_volume", "count", "taker_buy_volume", "taker_buy_quote_volume"]
    return (
        df.select(
            "base",
            pl.col("open_time").cast(pl.Int64).alias("ts"),
            *[pl.col(c).cast(pl.Float64) for c in cols],
        )
        .unique(["base", "ts"])
        .sort("base", "ts")
    )


def funding(cache: Path, months: list[str]) -> pl.DataFrame:
    jobs = [
        (b, f"{VISION}/monthly/fundingRate/{b}USDT/{b}USDT-fundingRate-{m}.zip")
        for b in BASES
        for m in months
    ]
    df = _parallel(jobs, _csv, cache)
    return (
        df.select(
            "base",
            pl.col("calc_time").cast(pl.Int64).alias("ts"),
            pl.col("last_funding_rate").cast(pl.Float64).alias("funding"),
        )
        .unique(["base", "ts"])
        .sort("base", "ts")
    )


def metrics(cache: Path, days: list[str]) -> pl.DataFrame:
    jobs = [
        (b, f"{VISION}/daily/metrics/{b}USDT/{b}USDT-metrics-{d}.zip") for b in BASES for d in days
    ]

    def parse(data: bytes) -> pl.DataFrame:
        df = _csv(data)
        return df.select(
            pl.col("create_time")
            .str.to_datetime("%Y-%m-%d %H:%M:%S", time_zone="UTC")
            .dt.epoch("ms")
            .alias("ts"),
            *[
                pl.col(c).cast(pl.Float64, strict=False)
                for c in (
                    "sum_open_interest_value",
                    "count_toptrader_long_short_ratio",
                    "sum_toptrader_long_short_ratio",
                    "count_long_short_ratio",
                    "sum_taker_long_short_vol_ratio",
                )
                if c in df.columns
            ],
        )

    return _parallel(jobs, parse, cache).unique(["base", "ts"]).sort("base", "ts")


def dvol(start_ms: int, end_ms: int) -> pl.DataFrame:
    rows = []
    for cur in ("BTC", "ETH"):
        end = end_ms
        while end > start_ms:
            q = f"?currency={cur}&start_timestamp={start_ms}&end_timestamp={end}&resolution=3600"
            payload = json.loads(_get(DERIBIT + q) or b"{}")
            data = payload.get("result", {}).get("data", [])
            if not data:
                break
            rows += [(cur, int(t), float(c)) for t, _o, _h, _l, c in data]
            first = min(int(r[0]) for r in data)
            if first >= end:
                break
            end = first - 1
            time.sleep(0.2)
    return (
        pl.DataFrame(rows, schema=["currency", "ts", "dvol"], orient="row")
        .unique(["currency", "ts"])
        .sort("currency", "ts")
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cache", type=Path, default=None)
    ap.add_argument("--start", default="2022-01")
    ap.add_argument("--end", default="2026-11")
    a = ap.parse_args()
    out: Path = a.out
    cache: Path = a.cache or out / "zrodla"
    out.mkdir(parents=True, exist_ok=True)
    months = _months(a.start, a.end)
    steps: list[tuple[str, Callable[[], pl.DataFrame]]] = [
        ("klines", lambda: klines(cache, months, "klines")),
        ("premium", lambda: klines(cache, months, "premiumIndexKlines")),
        ("funding", lambda: funding(cache, months)),
        ("metrics", lambda: metrics(cache, _days(a.start, a.end))),
    ]
    start_ms = int(dt.datetime.fromisoformat(a.start + "-01T00:00:00+00:00").timestamp() * 1000)
    end_ms = int(time.time() * 1000)
    steps.append(("dvol", lambda: dvol(start_ms, end_ms)))
    for name, fn in steps:
        if (out / f"{name}.parquet").exists():  # wznowienie: gotowy plik zostaje
            print(f"{name}: jest, pomijam", flush=True)
            continue
        t0 = time.time()
        df = fn()
        df.write_parquet(out / f"{name}.parquet")
        print(f"{name}: {df.height} wierszy, {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
