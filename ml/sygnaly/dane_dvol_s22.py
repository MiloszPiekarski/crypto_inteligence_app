"""Pobranie dziennego DVOL (Deribit) dla S22 według `docs/praca/preregistracja-s22.md`.

`public/get_volatility_index_data` zwraca świece `[czas_ms, open, high, low, close]` od
najnowszej; przy większym zakresie podaje `continuation` (koniec następnej strony).
Zapis: `<out>/dvol_<WALUTA>.json` (posortowane rosnąco, bez powtórzeń) i `sha256.json`.

Uruchomienie: `uv run python ml/sygnaly/dane_dvol_s22.py --out data/s22`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

URL = "https://www.deribit.com/api/v2/public/get_volatility_index_data"
START = int(datetime(2021, 1, 1, tzinfo=UTC).timestamp() * 1000)
END = int(datetime(2026, 12, 17, tzinfo=UTC).timestamp() * 1000)
WALUTY = ("BTC", "ETH")


def _get(params: dict[str, Any]) -> dict[str, Any]:
    url = f"{URL}?{urllib.parse.urlencode(params)}"
    for proba in range(6):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:  # noqa: S310 (stały adres https)
                return json.loads(r.read())["result"]
        except OSError:
            if proba == 5:  # noqa: PLR2004
                raise
            time.sleep(2**proba)
    raise RuntimeError("nieosiągalne")


def dvol(cur: str, start: int = START, end: int = END) -> list[list[float]]:
    """Wszystkie świece dzienne z [start, end], rosnąco, bez powtórzeń znacznika."""
    rows: dict[int, list[float]] = {}
    hi = end
    while True:
        res = _get(
            {
                "currency": cur,
                "start_timestamp": start,
                "end_timestamp": hi,
                "resolution": "1D",
            }
        )
        for r in res.get("data", []):
            rows[int(r[0])] = [float(x) for x in r]
        cont = res.get("continuation")
        if not cont or int(cont) <= start or int(cont) >= hi:
            break
        hi = int(cont)
    return [rows[k] for k in sorted(rows)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    sums: dict[str, str] = {}
    for cur in WALUTY:
        data = dvol(cur)
        f = a.out / f"dvol_{cur}.json"
        f.write_text(json.dumps(data))
        sums[f.name] = hashlib.sha256(f.read_bytes()).hexdigest()
        first = datetime.fromtimestamp(data[0][0] / 1000, tz=UTC).date()
        last = datetime.fromtimestamp(data[-1][0] / 1000, tz=UTC).date()
        print(f"{cur}: {len(data)} świec, {first} – {last}")
    (a.out / "sha256.json").write_text(json.dumps(sums, indent=1))


if __name__ == "__main__":
    main()
