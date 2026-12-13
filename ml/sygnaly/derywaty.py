"""Historia derywatów z publicznego API Bybit (bez klucza; ADR-0011, krok S0 i S4): funding
(co 8 h), open interest i proporcja kont long/short (co 4 h) dla 20 par od 2023-01-01.

    uv run python -I ml/sygnaly/derywaty.py derywaty.parquet [END_MS]

Każda para zapisuje się osobno w katalogu obok pliku wyniku (wznowienie po przerwie);
zapytania po kolei (równoległe kończyły się przekroczeniem czasu połączenia).
Kolumny wyniku: base, kind (oi | ls | fr), ts (ms UTC), value."""

import concurrent.futures as cf
import http.client
import json
import sys
import time
import urllib.parse
from pathlib import Path

import polars as pl

BASES = [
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
]
START = 1672531200000
END_ARG = 2
END = int(sys.argv[END_ARG]) if len(sys.argv) > END_ARG else 1796428800000
H = 3_600_000


_CONN: list[http.client.HTTPSConnection] = []


def get(path: str, **params: object) -> dict:
    """Zapytanie przez jedno trwałe połączenie (keep-alive); po błędzie nowe połączenie."""
    url = f"{path}?{urllib.parse.urlencode(params)}"
    for attempt in range(12):
        try:
            if not _CONN:
                _CONN.append(http.client.HTTPSConnection("api.bybit.com", timeout=15))
            conn = _CONN[0]
            conn.request("GET", url, headers={"User-Agent": "research-client"})
            d = json.loads(conn.getresponse().read())
            if d.get("retCode") == 0:
                return d["result"]
            print("retCode", d.get("retCode"), d.get("retMsg"), path, flush=True)
        except Exception as exc:
            print("błąd", type(exc).__name__, exc, path, params.get("symbol"), flush=True)
            if _CONN:
                _CONN.pop().close()
        time.sleep(1 + attempt)
    raise RuntimeError(url)


def paged(path: str, key_ts: str, window_ms: int, limit: int, **params: object) -> list[dict]:
    out: list[dict] = []
    t = START
    while t < END:
        e = min(t + window_ms, END)
        res = get(path, startTime=t, endTime=e, limit=limit, **params)
        out.extend(res.get("list", []))
        t = e
        time.sleep(0.03)
    return out


outdir = Path(sys.argv[1]).with_suffix("")
outdir.mkdir(exist_ok=True)


def one(b: str) -> None:
    target = outdir / f"{b}.parquet"
    if target.exists():
        return
    rows = []
    sym = f"{b}USDT"
    t0 = time.time()
    oi = paged(
        "/v5/market/open-interest",
        "timestamp",
        199 * 4 * H,
        200,
        category="linear",
        symbol=sym,
        intervalTime="4h",
    )
    ls = paged(
        "/v5/market/account-ratio",
        "timestamp",
        499 * 4 * H,
        500,
        category="linear",
        symbol=sym,
        period="4h",
    )
    fr = paged(
        "/v5/market/funding/history",
        "fundingRateTimestamp",
        199 * 8 * H,
        200,
        category="linear",
        symbol=sym,
    )
    for x in oi:
        rows.append((b, "oi", int(x["timestamp"]), float(x["openInterest"])))
    for x in ls:
        rows.append((b, "ls", int(x["timestamp"]), float(x["buyRatio"])))
    for x in fr:
        rows.append((b, "fr", int(x["fundingRateTimestamp"]), float(x["fundingRate"])))
    print(b, len(oi), len(ls), len(fr), round(time.time() - t0, 1), flush=True)
    pl.DataFrame(
        rows,
        schema={"base": pl.String, "kind": pl.String, "ts": pl.Int64, "value": pl.Float64},
        orient="row",
    ).unique().sort(["base", "kind", "ts"]).write_parquet(target)


with cf.ThreadPoolExecutor(1) as ex:
    list(ex.map(one, BASES))
df = pl.concat([pl.read_parquet(outdir / f"{b}.parquet") for b in BASES])
df.write_parquet(sys.argv[1])
print("zapisano", df.shape)
