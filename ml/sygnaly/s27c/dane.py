"""Świece 1 h Binance spot (20 par, pobrane publicznym API data-api.binance.vision w kroku S27b)
-> jeden plik npz na parę w s27c/dane/. Tylko odczyt JSON (dane = dane, nie kod)."""

import json
import sys
from pathlib import Path

import numpy as np

HOUR_MS = 3_600_000

SRC = Path(sys.argv[1])
DST = Path(sys.argv[2])
DST.mkdir(parents=True, exist_ok=True)
PAIRS = (
    "BTC",
    "ETH",
    "SOL",
    "XRP",
    "DOGE",
    "ADA",
    "LTC",
    "LINK",
    "DOT",
    "AVAX",
    "TRX",
    "BCH",
    "ATOM",
    "XLM",
    "UNI",
    "ETC",
    "FIL",
    "NEAR",
    "AAVE",
    "APT",
)
for p in PAIRS:
    rows = json.loads((SRC / f"bn_{p}.json").read_text())
    a = np.array([[float(x) for x in r[:5]] for r in rows], dtype=np.float64)
    ts = a[:, 0].astype(np.int64)
    order = np.argsort(ts)
    a = a[order]
    ts = ts[order]
    keep = np.concatenate([[True], np.diff(ts) > 0])
    a = a[keep]
    ts = ts[keep]
    gaps = int((np.diff(ts) != HOUR_MS).sum())
    np.savez(DST / f"{p}.npz", ts=ts, o=a[:, 1], h=a[:, 2], l=a[:, 3], c=a[:, 4])
    print(
        p, len(ts), "gaps", gaps, np.datetime64(int(ts[0]), "ms"), np.datetime64(int(ts[-1]), "ms")
    )
