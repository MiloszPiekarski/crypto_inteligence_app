"""Pobranie danych eksperymentu S15 (`kierunek_s15.py`), dla powtarzalności (recenzja S17, D8).

Te same adresy i pola, których użył eksperyment 16.12.2026 (świece Binance i Coinbase pobrane
skryptami z tą samą logiką; dane dzienne pojedynczymi zapytaniami do tych adresów):

- `bn_<PARA>.json`: `data-api.binance.vision/api/v3/klines`, 1 h od 2019-01-01, wiersz
  `[czas, open, high, low, close, volume, taker_buy]`, gdzie `taker_buy` = pole 9 odpowiedzi
  (wolumen agresorów kupna w walucie bazowej) — to samo pole zapisuje ingest S17
  (`marketdata/_impl/external.py`, `binance_klines`);
- `cb_<BAZA>-USD.json`: `api.exchange.coinbase.com/products/<BAZA>-USD/candles`, 1 h,
  okna po 300 świec, wiersz `[czas s, low, high, open, close, volume]`;
- `cm_<btc|eth>.json`: Coin Metrics Community, metryki `METRICS`, dziennie (lista `data`);
- `fng.json`: alternative.me, `limit=0` (cała historia);
- `stable.json`: DefiLlama `stablecoincharts/all`.

Uruchomienie: `uv run python ml/sygnaly/dane_s15.py --out <katalog> [--pary BTC,ETH,...]`.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

START_MS = 1546300800000  # 2019-01-01 00:00 UTC
METRICS = "AdrActCnt,CapMVRVCur,FeeTotNtv,FlowInExNtv,FlowOutExNtv,HashRate,SplyExNtv,SplyCur,TxCnt"


def get(url: str) -> Any:
    for k in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "research-script"})  # noqa: S310
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 (stałe adresy https)
                return json.load(r)
        except OSError:
            time.sleep(2 + 3 * k)
    raise RuntimeError(url)


def binance(sym: str, end_ms: int) -> list[list[float]]:
    out: dict[int, list[float]] = {}
    t = START_MS
    while t < end_ms:
        rows = get(f"https://data-api.binance.vision/api/v3/klines?symbol={sym}USDT&interval=1h"
                   f"&startTime={t}&limit=1000")  # fmt: skip
        if not rows:
            break
        for r in rows:
            out[int(r[0])] = [r[0], *(float(r[i]) for i in (1, 2, 3, 4, 5, 9))]
        t = int(rows[-1][0]) + 3_600_000
        time.sleep(0.1)
    return [out[k] for k in sorted(out)]


def coinbase(base: str, end: datetime) -> list[list[float]]:
    out: dict[int, list[float]] = {}
    t = datetime(2019, 1, 1, tzinfo=UTC)
    while t < end:
        e = min(t + timedelta(hours=300), end)
        for r in get(f"https://api.exchange.coinbase.com/products/{base}-USD/candles?"
                     f"granularity=3600&start={t.isoformat()}&end={e.isoformat()}"):  # fmt: skip
            out[int(r[0])] = r
        t = e
        time.sleep(0.2)
    return [out[k] for k in sorted(out)]


def coinmetrics(asset: str) -> list[dict[str, Any]]:
    url: str | None = (
        "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?"
        f"assets={asset}&metrics={METRICS}&frequency=1d&start_time=2017-01-01&page_size=10000"
    )
    rows: list[dict[str, Any]] = []
    while url:
        page = get(url)
        rows += page["data"]
        url = page.get("next_page_url")
    return rows


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--pary", default="BTC,ETH")
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC)
    end_ms = int(now.timestamp() * 1000)
    for base in a.pary.split(","):
        (a.out / f"bn_{base}USDT.json").write_text(json.dumps(binance(base, end_ms)))
    for base in ("BTC", "ETH"):
        (a.out / f"cb_{base}-USD.json").write_text(json.dumps(coinbase(base, now)))
        (a.out / f"cm_{base.lower()}.json").write_text(json.dumps(coinmetrics(base.lower())))
    (a.out / "fng.json").write_text(json.dumps(get("https://api.alternative.me/fng/?limit=0")))
    (a.out / "stable.json").write_text(
        json.dumps(get("https://stablecoins.llama.fi/stablecoincharts/all"))
    )


if __name__ == "__main__":
    main()
