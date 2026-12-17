"""Pobranie danych S21 wersja 2 (decyzja S40): transakcje opcji Deribit z okien wejścia.

Według `docs/praca/preregistracja-s21.md`, sekcja „Wersja 2”: dla każdego piątku F
(2024-11-22 … 2026-12-04) i aktywa (BTC, ETH) wszystkie transakcje opcji z okna
[F 08:00, F 09:00) UTC z darmowego API historycznego Deribit (`include_old=true`).
Zapis: `<out>/trades/<AKTYWO>/<F>.json` i `<out>/trades/sha256.json`. Ceny dostawy:
`dane_opcje_s21.py` (plik `delivery.json`), skopiowany obok.

Uruchomienie:
`uv run python ml/sygnaly/dane_opcje_s21v2.py --out data/s21v2 --delivery data/s21/delivery.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import time
import urllib.request
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

API = "https://history.deribit.com/api/v2/public/get_last_trades_by_currency_and_time"
FIRST = date(2024, 11, 22)
LAST = date(2026, 12, 4)
WINDOW_S = 3600
UA = {"User-Agent": "goatcash-research/1.0"}


def fridays() -> list[date]:
    out: list[date] = []
    d = FIRST
    while d <= LAST:
        out.append(d)
        d += timedelta(days=7)
    return out


def window_ms(f: date) -> tuple[int, int]:
    st = int(datetime(f.year, f.month, f.day, 8, tzinfo=UTC).timestamp()) * 1000
    return st, st + WINDOW_S * 1000 - 1


def _get(url: str) -> dict[str, Any]:
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers=UA)  # noqa: S310 (stały adres API)
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310
                return json.load(r)["result"]
        except (OSError, KeyError):
            if attempt == 5:  # noqa: PLR2004
                raise
            time.sleep(10 * (attempt + 1))
    raise RuntimeError  # pragma: no cover


def page(cur: str, st: int, en: int) -> dict[str, Any]:
    return _get(
        f"{API}?currency={cur}&kind=option&start_timestamp={st}&end_timestamp={en}"
        "&count=1000&include_old=true&sorting=asc"
    )


def trades(cur: str, st: int, en: int) -> list[dict[str, Any]]:
    """Wszystkie transakcje okna. Kolejna strona zaczyna się od czasu ostatniej transakcji
    (nie +1 ms), bo w tej samej milisekundzie może być więcej transakcji niż mieści strona;
    powtórzenia usuwa `trade_id` (recenzja S21, pkt 4)."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    while True:
        r = page(cur, st, en)
        new = [t for t in r["trades"] if str(t["trade_id"]) not in seen]
        seen.update(str(t["trade_id"]) for t in new)
        out += new
        if r["has_more"] and not new:
            msg = f"{cur}: cała strona w jednej milisekundzie ({st}); zwiększ count"
            raise RuntimeError(msg)
        if not r["has_more"] or not new:
            return sorted(out, key=lambda t: (int(t["timestamp"]), int(t["trade_seq"])))
        st = int(r["trades"][-1]["timestamp"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--delivery", type=Path, required=True)
    a = ap.parse_args()
    sums: dict[str, str] = {}
    for cur in ("BTC", "ETH"):
        d = a.out / "trades" / cur
        d.mkdir(parents=True, exist_ok=True)
        for f in fridays():
            p = d / f"{f.isoformat()}.json"
            if not p.exists():
                t = trades(cur, *window_ms(f))
                tmp = p.with_suffix(".tmp")
                tmp.write_text(json.dumps(t, separators=(",", ":")))
                tmp.replace(p)
                time.sleep(0.3)
            sums[f"{cur}/{f.isoformat()}"] = hashlib.sha256(p.read_bytes()).hexdigest()
            print(cur, f, len(json.loads(p.read_text())), flush=True)
    (a.out / "trades" / "sha256.json").write_text(json.dumps(sums, indent=1))
    shutil.copy(a.delivery, a.out / "delivery.json")


if __name__ == "__main__":
    main()
