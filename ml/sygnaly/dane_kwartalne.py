"""Dane kontraktów kwartalnych (krok S12a, decyzja S27): świece 1 h kontraktów USDT-M
z datą wygaśnięcia (`BTCUSDT_YYMMDD`, `ETHUSDT_YYMMDD`) i spot z publicznego archiwum
data.binance.vision (bez klucza).

Wynik: `kwartalne.parquet` (base, contract, expiry_ms, ts, close), `spot.parquet` (base, ts,
close) i `rozliczenia.parquet` (base, expiry_ms, delivery, source, index_twap, spot_exit,
window_min): cena rozliczenia (oficjalna albo zastępcza z indeksu, `settlements`), średnia
indeksu i średnia minutowych zamknięć spot z okna rozliczenia (60 min do IX 2024, 30 min od
XII 2024; sprzedaż spotu w równych częściach w tym oknie). `ts` = początek świecy w ms UTC.
Kontrakt wygasa o 08:00 UTC w dniu z nazwy; ostatnie zamknięcie świecy kontraktu to ostatnia
transakcja, nie cena rozliczenia.

Użycie: `uv run python ml/sygnaly/dane_kwartalne.py --out katalog [--bases BTC ETH]`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import re
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import polars as pl

ARCHIVE = "https://data.binance.vision"
LIST = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"


def _get(url: str) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": "goatcash-research"})  # noqa: S310
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 (stały adres archiwum)
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:  # noqa: PLR2004 (miesiąc bez handlu)
                return None
        except OSError:
            pass
        time.sleep(2**attempt)
    raise RuntimeError(url)


def _list(prefix: str) -> list[str]:
    raw = _get(f"{LIST}?prefix={prefix}&delimiter=/")
    return re.findall(r"<Prefix>([^<]*)</Prefix>", (raw or b"").decode())[1:]


def _klines(path: str, months: list[str], name: str) -> list[tuple[int, float]]:
    rows: list[tuple[int, float]] = []
    for m in months:
        raw = _get(f"{ARCHIVE}/{path}/{name}-1h-{m}.zip")
        if raw is None:
            continue
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            text = z.read(z.namelist()[0]).decode()
        for line in text.splitlines():
            parts = line.split(",")
            if not parts[0].isdigit():
                continue  # nagłówek
            ts = int(parts[0])
            ts = ts // 1000 if ts > 10**14 else ts
            rows.append((ts, float(parts[4])))
    return rows


def _months(start: dt.date, end: dt.date) -> list[str]:
    out, d = [], dt.date(start.year, start.month, 1)
    while d <= end:
        out.append(f"{d.year}-{d.month:02d}")
        d = dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1)  # noqa: PLR2004
    return out


def contract(base: str, sym: str) -> pl.DataFrame:
    expiry = dt.datetime.strptime(sym.split("_")[1], "%y%m%d").replace(hour=8, tzinfo=dt.UTC)
    months = _months((expiry - dt.timedelta(days=200)).date(), expiry.date())
    path = f"data/futures/um/monthly/klines/{sym}/1h"
    rows = _klines(path, months, sym)
    print(sym, len(rows), flush=True)
    return pl.DataFrame(
        {
            "base": base,
            "contract": sym,
            "expiry_ms": int(expiry.timestamp() * 1000),
            "ts": [r[0] for r in rows],
            "close": [r[1] for r in rows],
        },
        schema={
            "base": pl.Utf8,
            "contract": pl.Utf8,
            "expiry_ms": pl.Int64,
            "ts": pl.Int64,
            "close": pl.Float64,
        },
    )


# Okno ceny rozliczenia Binance (niezależna recenzja S12a, B1): średnia indeksu z 60 min
# (07:00–08:00 UTC) do kontraktów IX 2024, z 30 min (07:30–08:00) od XII 2024; sprawdzone
# na `indexPriceKlines`: właściwe okno różni się od oficjalnej ceny o ≤ 0,07%, drugie o 0,1–0,66%.
CUTOVER_MS = 1_733_011_200_000  # 2024-12-01 00:00 UTC


def window_min(expiry_ms: int) -> int:
    return 30 if expiry_ms >= CUTOVER_MS else 60


def _index_twap(base: str, start: int, end: int) -> float | None:
    import json  # noqa: PLC0415

    raw = _get(
        "https://fapi.binance.com/fapi/v1/indexPriceKlines?"
        f"pair={base}USDT&interval=1m&startTime={start}&endTime={end - 1}&limit=60"
    )
    closes = [float(k[4]) for k in json.loads(raw or b"[]")]
    return sum(closes) / len(closes) if len(closes) == (end - start) // 60_000 else None


def settlements(base: str, expiries: list[int]) -> pl.DataFrame:
    """Rozliczenia kontraktów `expiries` (ms, 08:00 UTC): cena oficjalna z
    `/futures/data/delivery-price` (pole `deliveryTime` to data dnia, nie godzina; API zwraca
    tylko ostatnie 18 rozliczeń), a dla starszych cena zastępcza = średnia indeksu z okna
    rozliczenia; wyjście ze spotu = średnia minutowych zamknięć spot Binance z tego okna."""
    import json  # noqa: PLC0415

    raw = _get(f"https://fapi.binance.com/futures/data/delivery-price?pair={base}USDT")
    official: dict[int, float] = {}
    for d in json.loads(raw or b"[]"):
        day = dt.datetime.fromtimestamp(int(d["deliveryTime"]) / 1000, dt.UTC).date()
        ms = int(dt.datetime(day.year, day.month, day.day, 8, tzinfo=dt.UTC).timestamp() * 1000)
        official[ms] = float(d["deliveryPrice"])
    rows = []
    for ms in sorted(set(expiries)):
        w = window_min(ms)
        start = ms - w * 60_000
        idx = _index_twap(base, start, ms)
        day = dt.datetime.fromtimestamp(ms / 1000, dt.UTC).date().isoformat()
        minutes = _minutes(base, day)
        cl = [minutes[t] for t in range(start, ms, 60_000) if t in minutes]
        spot = sum(cl) / len(cl) if len(cl) == w else None
        delivery = official.get(ms, idx)
        source = "oficjalna" if ms in official else "indeks"
        rows.append((base, ms, delivery, source, idx, spot, w))
    return pl.DataFrame(
        rows,
        schema=["base", "expiry_ms", "delivery", "source", "index_twap", "spot_exit", "window_min"],
        orient="row",
    )


def _minutes(base: str, day: str) -> dict[int, float]:
    name = f"{base}USDT-1m-{day}"
    raw = _get(f"{ARCHIVE}/data/spot/daily/klines/{base}USDT/1m/{name}.zip")
    if raw is None:
        return {}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        text = z.read(z.namelist()[0]).decode()
    out: dict[int, float] = {}
    for line in text.splitlines():
        parts = line.split(",")
        if parts[0].isdigit():
            ts = int(parts[0])
            out[ts // 1000 if ts > 10**14 else ts] = float(parts[4])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--bases", nargs="+", default=["BTC", "ETH"])
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    jobs: list[tuple[str, str]] = []
    for b in a.bases:
        for p in _list(f"data/futures/um/monthly/klines/{b}USDT_"):
            jobs.append((b, p.rstrip("/").split("/")[-1]))
    with ThreadPoolExecutor(8) as ex:
        frames = list(ex.map(lambda j: contract(*j), jobs))
    pl.concat(frames).unique(["contract", "ts"]).sort("contract", "ts").write_parquet(
        a.out / "kwartalne.parquet"
    )
    spot = []
    for b in a.bases:
        rows = _klines(
            f"data/spot/monthly/klines/{b}USDT/1h",
            _months(dt.date(2020, 6, 1), dt.date.today()),
            f"{b}USDT",
        )
        spot.append(
            pl.DataFrame({"base": b, "ts": [r[0] for r in rows], "close": [r[1] for r in rows]})
        )
        print(b, "spot", len(rows), flush=True)
    pl.concat(spot).unique(["base", "ts"]).sort("base", "ts").write_parquet(a.out / "spot.parquet")
    now_ms = int(time.time() * 1000)
    fut = pl.read_parquet(a.out / "kwartalne.parquet")
    exp = {b: fut.filter(pl.col("base") == b)["expiry_ms"].unique().to_list() for b in a.bases}
    pl.concat([settlements(b, [e for e in exp[b] if e < now_ms]) for b in a.bases]).sort(
        "base", "expiry_ms"
    ).write_parquet(a.out / "rozliczenia.parquet")


if __name__ == "__main__":
    main()
