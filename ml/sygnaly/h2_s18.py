"""Krok S18: kontrola kodu produkcyjnego H2 (`goatcash.signals._impl.h2`) na danych S15.

Dwie rzeczy, obie na plikach pobranych skryptem `dane_s15.py`:

1. **Zgodność cech** (`--zgodnosc`): te same przypadki liczone kodem eksperymentu S15
   (`kierunek_s15.cases`) i kodem produkcyjnym (`h2.features_at`); raport: liczba porównań,
   największa różnica i liczba niezgodności (NaN = NaN).
2. **Walk-forward protokołu z trybu cienia** (domyślnie): model na każdy miesiąc od 2023 r.
   funkcją produkcyjną `fit_month` (wejście godzinę po decyzji, pełne okna), sygnały przy
   pewności ≥ progu z preregistracji, wynik po dniach (dzień trafiony, gdy średni wynik
   sygnałów dnia > 0) w okresie wyboru (2023–2024) i testu (od 2025), oraz przebieg testu
   SPRT na dniach testu. Liczby są informacją o tym, czego się spodziewać; nie zmieniają
   parametrów preregistracji (zapisanych przed ich policzeniem).

Uruchomienie: `uv run python ml/sygnaly/h2_s18.py --dane <katalog S15> --out <plik.json>`.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from goatcash.signals._impl import h2

HERE = Path(__file__).resolve().parent
PAIRS = ("AAVE,ADA,APT,ATOM,AVAX,BCH,BTC,DOGE,DOT,ETC,ETH,FIL,LINK,LTC,NEAR,SOL,TRX,UNI,XLM,"
         "XRP")  # fmt: skip
SELECT_FROM = "2023-01-01"
TEST_FROM = "2025-01-01"


def ms(iso: str) -> int:
    return int(datetime.fromisoformat(iso).replace(tzinfo=UTC).timestamp() * 1000)


def s15() -> Any:
    spec = importlib.util.spec_from_file_location("kierunek_s15", HERE / "kierunek_s15.py")
    assert spec is not None  # noqa: S101 (skrypt badawczy)
    assert spec.loader is not None  # noqa: S101
    mod = importlib.util.module_from_spec(spec)
    sys.modules["kierunek_s15"] = mod
    spec.loader.exec_module(mod)
    return mod


def klines(dane: Path, base: str) -> h2.Klines:
    rows = json.loads((dane / f"bn_{base}USDT.json").read_text())
    return h2.Klines.of(rows)


def coinbase(dane: Path, base: str) -> h2.Klines | None:
    p = dane / f"cb_{base}-USD.json"
    if not p.exists():
        return None
    rows = json.loads(p.read_text())  # [czas s, low, high, open, close, volume]
    return h2.Klines.of([[int(r[0]) * 1000, r[3], r[2], r[1], r[4], r[5], math.nan]
                         for r in rows])  # fmt: skip


def daily(dane: Path) -> dict[tuple[str, str, str], dict[int, float]]:
    """Pliki S15 w kształcie `ext_daily` (te same nazwy serii co ingest S17)."""
    out: dict[tuple[str, str, str], dict[int, float]] = {}
    for a in ("btc", "eth"):
        for r in json.loads((dane / f"cm_{a}.json").read_text()):
            day = ms(r["time"][:10])
            for m in h2.CM_METRICS:
                v = r.get(m)
                if v not in (None, ""):
                    x = float(v)
                    if math.isfinite(x):
                        out.setdefault(("coinmetrics", m, a.upper()), {})[day] = x
    for r in json.loads((dane / "fng.json").read_text())["data"]:
        out.setdefault(("alternative", "fng", ""), {})[int(r["timestamp"]) * 1000] = float(
            r["value"]
        )
    for r in json.loads((dane / "stable.json").read_text()):
        out.setdefault(("defillama", "stable_usd", ""), {})[int(r["date"]) * 1000] = float(
            r["totalCirculatingUSD"]["peggedUSD"]
        )
    return out


def context(dane: Path) -> tuple[list[h2.PairData], h2.DailyContext]:
    d = daily(dane)
    btc = klines(dane, "BTC")
    cb = coinbase(dane, "BTC")
    assert cb is not None  # noqa: S101
    ctx = h2.daily_context(btc, cb, d)
    pairs = [h2.PairData.of(b, klines(dane, b), coinbase(dane, b)) for b in PAIRS.split(",")]
    return pairs, ctx


def zgodnosc(dane: Path, pairs: list[h2.PairData], ctx: h2.DailyContext) -> dict[str, Any]:
    k = s15()
    dd = k.market_daily(dane).join(k.btc_market(dane), on="day", how="full", coalesce=True)
    worst = 0.0
    compared = mismatched = missing = 0
    for p in pairs:
        ref = k.cases(dane, p.base, dd)
        for r in ref.iter_rows(named=True):
            f = h2.features_at(p, int(r["t"]), ctx)
            if f is None:
                missing += 1  # luka w 744 świecach: produkcja bez decyzji (S15 liczyła)
                continue
            for name in h2.FEATURES:
                a, b = r[name], f[name]
                a = math.nan if a is None else float(a)
                compared += 1
                if math.isnan(a) and math.isnan(b):
                    continue
                if math.isnan(a) != math.isnan(b):
                    mismatched += 1
                    continue
                diff = abs(a - b) / max(1.0, abs(a))
                worst = max(worst, diff)
                if diff > 1e-9:  # noqa: PLR2004
                    mismatched += 1
    return {"compared": compared, "mismatched": mismatched, "max_rel_diff": worst,
            "s15_cases_without_full_window": missing}  # fmt: skip


def wilson_low(k: int, n: int, z: float = 1.96) -> float:
    if n == 0:
        return 0.0
    p = k / n
    d = 1 + z * z / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / d


def day_stats(t: np.ndarray, hit: np.ndarray, net: np.ndarray) -> dict[str, Any]:
    days = np.unique(t)
    win = np.array([net[t == d].mean() > 0 for d in days])
    return {
        "signals": int(t.shape[0]),
        "hit_pairs": round(float(hit.mean()), 4) if t.size else None,
        "mean_net": round(float(net.mean()), 5) if t.size else None,
        "days": int(days.shape[0]),
        "days_hit": int(win.sum()),
        "days_hit_rate": round(float(win.mean()), 4) if days.size else None,
        "days_wilson_low": round(wilson_low(int(win.sum()), int(days.shape[0])), 4),
        "day_mean_net": round(float(np.mean([net[t == d].mean() for d in days])), 5)
        if days.size else None,
    }  # fmt: skip


def sprt_path(t: np.ndarray, net: np.ndarray) -> dict[str, Any]:
    up, lo = math.log(0.95 / 0.025), math.log(0.05 / 0.975)
    hs, ms_ = math.log(0.6 / 0.5), math.log(0.4 / 0.5)
    s = 0.0
    for i, d in enumerate(np.unique(t)):
        s += hs if net[t == d].mean() > 0 else ms_
        if s >= up:
            return {"status": "potwierdzona", "after_days": i + 1, "llr": round(s, 3)}
        if s <= lo:
            return {"status": "odrzucona", "after_days": i + 1, "llr": round(s, 3)}
    return {"status": "obserwacja", "after_days": int(np.unique(t).shape[0]), "llr": round(s, 3)}


def backtest(pairs: list[h2.PairData], ctx: h2.DailyContext, thr: float) -> dict[str, Any]:
    end = max(int(p.kl.ts[-1]) for p in pairs) + h2.HOUR_MS
    cases = h2.training_cases(pairs, ctx, end)
    p = np.full(cases.t.shape[0], np.nan)
    m = h2.month_start(ms(SELECT_FROM))
    months = 0
    while m < end:
        nxt = h2.month_start(m + 32 * h2.DAY_MS)
        te = np.where((cases.t >= m) & (cases.t < nxt))[0]
        model = h2.fit_month(cases, m)
        if model is not None and te.size:
            p[te] = model.predict(cases.x[te])
            months += 1
        m = nxt
    sig = p >= thr
    sel = sig & (cases.t >= ms(SELECT_FROM)) & (cases.t < ms(TEST_FROM))
    tst = sig & (cases.t >= ms(TEST_FROM))
    base = cases.t >= ms(TEST_FROM)
    return {
        "threshold": thr,
        "months": months,
        "cases": int(cases.t.shape[0]),
        "base_rate_test": round(float(cases.y[base].mean()), 4),
        "selection": day_stats(cases.t[sel], cases.y[sel], cases.net[sel]),
        "test": day_stats(cases.t[tst], cases.y[tst], cases.net[tst]),
        "test_sprt": sprt_path(cases.t[tst], cases.net[tst]),
        "test_to": datetime.fromtimestamp(int(cases.t.max()) / 1000, UTC).date().isoformat(),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dane", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--zgodnosc", action="store_true")
    ap.add_argument("--prog", type=float, default=0.55)
    a = ap.parse_args()
    pairs, ctx = context(a.dane)
    out = zgodnosc(a.dane, pairs, ctx) if a.zgodnosc else backtest(pairs, ctx, a.prog)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    a.out.write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
