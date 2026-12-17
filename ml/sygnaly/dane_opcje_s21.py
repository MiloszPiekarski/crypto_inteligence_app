"""Dane opcji Deribit dla kroku S21 (decyzja S39, `docs/praca/preregistracja-s21.md`).

- Łańcuch opcji: Tardis.dev `options_chain` z pierwszego dnia miesiąca (bez klucza). Plik
  dnia jest czytany strumieniowo tylko do chwili, gdy czas odbioru (`local_timestamp`)
  przekroczy 00:02:00 UTC; z rekordów z czasem giełdy (`timestamp`) ≤ 00:01:00 zostaje
  ostatni rekord każdej opcji put BTC i ETH. Wynik: `chain/RRRR-MM.csv` (te same kolumny co
  Tardis) i SHA-256 wyciągu w `chain/sha256.json`.
- Ceny rozliczenia: Deribit `public/get_delivery_prices` (`btc_usd`, `eth_usd`), cała
  historia: `delivery.json` ({indeks: {data: cena}}).

Surowe dane Tardis nie trafiają do repozytorium (licencja dostawcy); katalog wyjściowy
podaj poza repo albo w `data/` (ignorowany przez git).

Użycie: `uv run python ml/sygnaly/dane_opcje_s21.py --out data/s21`.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

TARDIS = "https://datasets.tardis.dev/v1/deribit/options_chain/{y:04d}/{m:02d}/01/OPTIONS.csv.gz"
DELIVERY = (
    "https://www.deribit.com/api/v2/public/get_delivery_prices?index_name={i}&count=1000&offset={o}"
)
FIRST = (2019, 4)
LAST = (2026, 11)
DECISION_S = 60  # decyzja 00:01:00 UTC
STOP_S = 120  # czytanie kończy się po czasie odbioru 00:02:00 UTC
BASES = ("BTC", "ETH")
MAX_WAIT_S = 600  # dłuższa odmowa = limit, nie chwilowe przeciążenie
PAUSE_S = 15  # przerwa między plikami (łagodnie dla darmowego dostępu)
UA = {"User-Agent": "goatcash-research"}


def months() -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    y, m = FIRST
    while (y, m) <= LAST:
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)  # noqa: PLR2004
    return out


def day_start_us(y: int, m: int) -> int:
    return int(datetime(y, m, 1, tzinfo=UTC).timestamp()) * 1_000_000


def extract(lines: io.TextIOBase, start_us: int) -> tuple[list[str], list[dict[str, str]]]:
    """Ostatni rekord put BTC/ETH z `timestamp` ≤ decyzja; czyta do `local_timestamp` > stop."""
    rd = csv.DictReader(lines)
    cols = list(rd.fieldnames or [])
    decision = start_us + DECISION_S * 1_000_000
    stop = start_us + STOP_S * 1_000_000
    last: dict[str, dict[str, str]] = {}
    for row in rd:
        if int(row["local_timestamp"]) > stop:
            break
        if row["type"] != "put" or row["symbol"].split("-")[0] not in BASES:
            continue
        if int(row["timestamp"]) <= decision:
            last[row["symbol"]] = row
    return cols, [last[s] for s in sorted(last)]


def chain(y: int, m: int, out: Path) -> str:
    dest = out / "chain" / f"{y:04d}-{m:02d}.csv"
    if not dest.exists():
        cols: list[str] = []
        rows: list[dict[str, str]] = []
        req = urllib.request.Request(TARDIS.format(y=y, m=m), headers=UA)  # noqa: S310
        for attempt in range(6):
            try:
                with (
                    urllib.request.urlopen(req, timeout=120) as r,  # noqa: S310 (stały adres)
                    gzip.GzipFile(fileobj=r) as gz,
                ):
                    cols, rows = extract(io.TextIOWrapper(gz, encoding="utf-8"), day_start_us(y, m))
                break
            except OSError as e:
                if attempt == 5:  # noqa: PLR2004
                    raise
                wait = 60 * (attempt + 1)  # limit zapytań Tardis (HTTP 429): długie przerwy
                if isinstance(e, urllib.error.HTTPError):
                    body = e.read().decode("utf-8", "replace")[:300]
                    print(f"{y:04d}-{m:02d} HTTP {e.code}: {body}", flush=True)
                    after = int(e.headers.get("Retry-After") or 0)
                    if after > MAX_WAIT_S:
                        # 17.12.2026: kod 277 „data transfer limit”, ok. 30 dni (lekcje S21)
                        msg = f"Tardis odmawia na {after} s (limit transferu?): przerywam"
                        raise RuntimeError(msg) from e
                    wait = max(wait, after)
                time.sleep(wait)
        tmp = dest.with_suffix(".tmp")
        with tmp.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
        tmp.replace(dest)
        time.sleep(PAUSE_S)
    return hashlib.sha256(dest.read_bytes()).hexdigest()


def delivery(out: Path) -> None:
    res: dict[str, dict[str, float]] = {}
    for idx in ("btc_usd", "eth_usd"):
        got: dict[str, float] = {}
        off = 0
        while True:
            req = urllib.request.Request(DELIVERY.format(i=idx, o=off), headers=UA)  # noqa: S310
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 (stały adres API)
                data = json.load(r)["result"]["data"]
            if not data:
                break
            for d in data:
                got[d["date"]] = float(d["delivery_price"])
            off += len(data)
        res[idx] = dict(sorted(got.items()))
    (out / "delivery.json").write_text(json.dumps(res, indent=0))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    (a.out / "chain").mkdir(parents=True, exist_ok=True)
    delivery(a.out)
    sums = {}
    for y, m in months():
        sums[f"{y:04d}-{m:02d}"] = chain(y, m, a.out)
        print(f"{y:04d}-{m:02d} {sums[f'{y:04d}-{m:02d}'][:12]}", flush=True)
    (a.out / "chain" / "sha256.json").write_text(json.dumps(sums, indent=0))


if __name__ == "__main__":
    main()
