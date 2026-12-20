"""Dane kroku S24 (decyzja S44, `docs/praca/preregistracja-s24.md`): wygasłe kontrakty BTC
i ETH z datą wygaśnięcia na Deribit (rozliczane w BTC/ETH), świece 1 h z wolumenem,
oficjalne ceny rozliczenia indeksu i spot Binance (te same funkcje co S12a).

Wynik w katalogu `--out`:
- `kontrakty.parquet` (base, contract, period, expiry_ms, ts, close, volume),
- `spot.parquet` (base, ts, close), świece 1 h Binance,
- `rozliczenia.parquet` (base, expiry_ms, delivery, spot_exit, spot_after): oficjalna cena
  rozliczenia Deribit z dnia wygaśnięcia i średnie minutowych zamknięć spot Binance
  z 07:30–08:00 UTC (S24) i z 08:05–08:35 UTC (wyjście po rozliczeniu, S25).

`ts` = początek świecy w ms UTC. Bez klucza (publiczne API Deribit i archiwum Binance).

Użycie: `uv run python ml/sygnaly/dane_deribit_terminowe.py --out katalog`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import ModuleType

import polars as pl

HIST = "https://history.deribit.com/api/v2/public"
LIVE = "https://www.deribit.com/api/v2/public"
FIRST_EXPIRY = dt.datetime(2021, 1, 15, tzinfo=dt.UTC)
H = 3_600_000
CHUNK = 150 * 24 * H  # świece 1 h pobierane po 150 dni
EXIT_MIN = 30  # sprzedaż spotu w równych częściach w 07:30–08:00 UTC
AFTER_MIN = 5  # S25: sprzedaż po rozliczeniu, 08:05–08:35 UTC (po przerwie rozliczenia)


def _mod(name: str) -> ModuleType:
    path = Path(__file__).with_name(f"{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def _json(url: str) -> dict:  # type: ignore[type-arg]
    req = urllib.request.Request(url, headers={"User-Agent": "goatcash-research"})  # noqa: S310
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 (stały adres API)
                return json.loads(r.read())
        except OSError:
            time.sleep(2**attempt)
    raise RuntimeError(url)


def instruments(base: str, end_ms: int) -> list[dict]:  # type: ignore[type-arg]
    """Wygasłe kontrakty z datą wygaśnięcia (bez wieczystych) z wygaśnięciem w okresie S24."""
    res = _json(f"{HIST}/get_instruments?currency={base}&kind=future&expired=true")["result"]
    lo = int(FIRST_EXPIRY.timestamp() * 1000)
    return [
        x
        for x in res
        if x["settlement_period"] != "perpetual" and lo <= int(x["expiration_timestamp"]) <= end_ms
    ]


def candles(base: str, inst: dict) -> pl.DataFrame:  # type: ignore[type-arg]
    name, exp = inst["instrument_name"], int(inst["expiration_timestamp"])
    start = max(int(inst["creation_timestamp"]), exp - 130 * 24 * H) // H * H
    ts: list[int] = []
    close: list[float] = []
    vol: list[float] = []
    t = start
    while t < exp:
        end = min(t + CHUNK, exp)
        r = _json(
            f"{HIST}/get_tradingview_chart_data?instrument_name={name}"
            f"&start_timestamp={t}&end_timestamp={end}&resolution=60"
        )["result"]
        if r.get("status") == "ok":
            for a, c, v in zip(r["ticks"], r["close"], r["volume"], strict=True):
                if t <= a < end:
                    ts.append(int(a))
                    close.append(float(c))
                    vol.append(float(v))
        t = end
    print(name, len(ts), flush=True)
    return pl.DataFrame(
        {
            "base": base,
            "contract": name,
            "period": inst["settlement_period"],
            "expiry_ms": exp,
            "ts": ts,
            "close": close,
            "volume": vol,
        },
        schema={
            "base": pl.Utf8,
            "contract": pl.Utf8,
            "period": pl.Utf8,
            "expiry_ms": pl.Int64,
            "ts": pl.Int64,
            "close": pl.Float64,
            "volume": pl.Float64,
        },
    )


def delivery_prices(base: str) -> dict[str, float]:
    """Oficjalne ceny rozliczenia indeksu `<base>_usd` (data → cena), cała historia."""
    out: dict[str, float] = {}
    offset = 0
    while True:
        r = _json(
            f"{LIVE}/get_delivery_prices?index_name={base.lower()}_usd&count=100&offset={offset}"
        )["result"]
        for d in r["data"]:
            out[d["date"]] = float(d["delivery_price"])
        offset += len(r["data"])
        if not r["data"] or offset >= int(r["records_total"]):
            return out


def settlements(base: str, expiries: list[int], kw: ModuleType) -> pl.DataFrame:
    official = delivery_prices(base)

    def avg(minutes: dict[int, float], start: int) -> float | None:
        cl = [minutes[t] for t in range(start, start + EXIT_MIN * 60_000, 60_000) if t in minutes]
        return sum(cl) / len(cl) if len(cl) == EXIT_MIN else None

    def one(ms: int) -> tuple[str, int, float | None, float | None, float | None]:
        day = dt.datetime.fromtimestamp(ms / 1000, dt.UTC).date().isoformat()
        minutes = kw._minutes(base, day)
        # w oknie rozliczenia (S24) i po rozliczeniu (S25, recenzja B1/B2): 08:05–08:35 UTC
        return (
            base,
            ms,
            official.get(day),
            avg(minutes, ms - EXIT_MIN * 60_000),
            avg(minutes, ms + AFTER_MIN * 60_000),
        )

    with ThreadPoolExecutor(8) as ex:
        rows = list(ex.map(one, sorted(set(expiries))))
    return pl.DataFrame(
        rows,
        schema={
            "base": pl.Utf8,
            "expiry_ms": pl.Int64,
            "delivery": pl.Float64,
            "spot_exit": pl.Float64,
            "spot_after": pl.Float64,
        },
        orient="row",
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--bases", nargs="+", default=["BTC", "ETH"])
    ap.add_argument("--resume", action="store_true", help="użyj pobranych już świec")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    kw = _mod("dane_kwartalne")
    end_ms = int(dt.datetime(2026, 12, 18, 8, tzinfo=dt.UTC).timestamp() * 1000)
    # rozliczenia do 17.12.2026: minut spot z 18.12 nie było w chwili S24 (powtarzalny wynik)
    settle_end = end_ms - 24 * H
    if a.resume and (a.out / "kontrakty.parquet").exists():
        fut = pl.read_parquet(a.out / "kontrakty.parquet")
    else:
        jobs = [(b, x) for b in a.bases for x in instruments(b, end_ms)]
        print("kontrakty", len(jobs), flush=True)
        with ThreadPoolExecutor(6) as ex:
            frames = list(ex.map(lambda j: candles(*j), jobs))
        fut = pl.concat(frames).unique(["contract", "ts"]).sort("contract", "ts")
        fut.write_parquet(a.out / "kontrakty.parquet")
    spot = []
    for b in a.bases:
        rows = kw._klines(
            f"data/spot/monthly/klines/{b}USDT/1h",
            kw._months(dt.date(2020, 8, 1), dt.date(2026, 12, 1)),
            f"{b}USDT",
        )
        spot.append(
            pl.DataFrame({"base": b, "ts": [r[0] for r in rows], "close": [r[1] for r in rows]})
        )
    pl.concat(spot).unique(["base", "ts"]).sort("base", "ts").write_parquet(a.out / "spot.parquet")
    # kontrakty dzienne nigdy nie mają 14 dni do wygaśnięcia: ich rozliczeń nie pobieramy
    dated = fut.filter((pl.col("period") != "day") & (pl.col("expiry_ms") <= settle_end))
    exp = {b: dated.filter(pl.col("base") == b)["expiry_ms"].unique().to_list() for b in a.bases}
    with ThreadPoolExecutor(len(a.bases)) as ex:
        st = list(ex.map(lambda b: settlements(b, exp[b], kw), a.bases))
    pl.concat(st).sort("base", "expiry_ms").write_parquet(a.out / "rozliczenia.parquet")


if __name__ == "__main__":
    main()
