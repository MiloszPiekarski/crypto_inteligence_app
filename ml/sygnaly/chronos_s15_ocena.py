"""Ocena kierunku z prognoz modelu bazowego (krok S15, decyzja S33).

Pewność long = P(zwrot po H > koszty) z kwantyli prognozy (interpolacja liniowa), short =
P(zwrot < −koszty). Trafienie = zysk po kosztach przy „kup / sprzedaj po otwarciu świecy
06:00 UTC, zamknij po H” (jak etykieta `kierunek` w `kierunek_s15.py`). Próg pewności wybrany
na okresie przed wydaniem modelu, test tylko na decyzjach po dacie wydania (`--released`),
bo model mógł widzieć wcześniejsze ceny w treningu. Warunek zaliczenia jak w `kierunek_s15.py`.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import polars as pl
from scipy.stats import norm

HOUR = 3_600_000
COST = 0.003
HORIZONS = (24, 72, 168)
Q = (10, 20, 30, 40, 50, 60, 70, 80, 90)
THRESHOLDS = (0.55, 0.6, 0.65, 0.7, 0.75, 0.8)
MIN_SIGNALS = 30
MIN_HIT = 0.6


def wilson_low(k: int, n: int, z: float) -> float:
    if n == 0:
        return 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    return (c - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / d


def prob_above(qv: np.ndarray, x: float) -> np.ndarray:
    """P(zwrot > x) z kwantyli 10–90% (poza zakresem: 0,95 albo 0,05)."""
    lv = np.array(Q) / 100
    out = np.empty(qv.shape[0])
    for i, row in enumerate(qv):
        if x <= row[0]:
            out[i] = 0.95
        elif x >= row[-1]:
            out[i] = 0.05
        else:
            out[i] = 1 - float(np.interp(x, row, lv))
    return out


def stats(hit: np.ndarray, net: np.ndarray, years: np.ndarray, z: float) -> dict[str, object]:
    n = int(hit.shape[0])
    return {
        "signals": n,
        "hit": round(float(hit.mean()), 4) if n else None,
        "mean_net": round(float(net.mean()), 5) if n else None,
        "wilson_low": round(wilson_low(int(hit.sum()), n, z), 4),
        "by_year": {
            str(y): {
                "signals": int((years == y).sum()),
                "hit": round(float(hit[years == y].mean()), 4),
                "mean_net": round(float(net[years == y].mean()), 5),
            }
            for y in sorted(set(years.tolist()))
        },
    }


def main() -> None:  # noqa: PLR0915 (skrypt badawczy, jeden przebieg)
    ap = argparse.ArgumentParser()
    ap.add_argument("--dane", type=Path, required=True)
    ap.add_argument("--prognozy", type=Path, required=True)
    ap.add_argument("--released", default="2025-10-20")
    ap.add_argument("--rodzina", type=int, default=0, help="łączna liczba wariantów w S15")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    f = pl.read_parquet(a.prognozy)
    rel = int(datetime.fromisoformat(a.released).replace(tzinfo=UTC).timestamp() * 1000)
    test_from = rel - rel % (24 * HOUR) + 24 * HOUR + 6 * HOUR
    # etykiety: wejście po otwarciu świecy t, wyjście po zamknięciu świecy t + H − 1 h
    lab: dict[tuple[str, int], tuple[float, dict[int, float]]] = {}
    for base in f["base"].unique().to_list():
        k = json.loads((a.dane / f"bn_{base}USDT.json").read_text())
        op = {int(r[0]): float(r[1]) for r in k}
        cl = {int(r[0]): float(r[4]) for r in k}
        for t in f.filter(pl.col("base") == base)["t"].to_list():
            if t in op:
                lab[(base, t)] = (
                    op[t],
                    {h: cl.get(t + (h - 1) * HOUR, math.nan) for h in HORIZONS},
                )
    variants = [(h, s) for h in HORIZONS for s in ("long", "short")]
    fam = max(a.rodzina, len(variants))
    z = float(norm.ppf(1 - 0.05 / fam))
    out: dict[str, object] = {
        "model": str(a.prognozy.name),
        "released": a.released,
        "test_from": datetime.fromtimestamp(test_from / 1000, UTC).isoformat(),
        "family": fam,
        "wilson_z": round(z, 3),
        "results": [],
    }
    res = []
    for h, side in variants:
        qv = f.select([f"q{q}_{h}" for q in Q]).to_numpy()
        conf = prob_above(qv, COST) if side == "long" else 1 - prob_above(qv, -COST)
        keys = list(zip(f["base"].to_list(), f["t"].to_list(), strict=True))
        entry = np.array([lab.get(k, (math.nan, {}))[0] for k in keys])
        exit_ = np.array([lab.get(k, (math.nan, {}))[1].get(h, math.nan) for k in keys])
        sgn = 1 if side == "long" else -1
        net = sgn * (exit_ / entry - 1) - COST
        ok = np.isfinite(net)
        hit = (net > 0).astype(int)
        t = f["t"].to_numpy()
        years = np.array([datetime.fromtimestamp(v / 1000, UTC).year for v in t])
        sel = ok & (t < rel - h * HOUR)  # wynik znany przed wydaniem modelu
        tst = ok & (t >= test_from)
        best = None
        for thr in THRESHOLDS:
            m = sel & (conf >= thr)
            if m.sum() < MIN_SIGNALS or net[m].mean() <= 0:
                continue
            score = float(net[m].mean()) * math.sqrt(m.sum())
            if best is None or score > best[1]:
                best = (thr, score)
        e: dict[str, object] = {"horizon": h, "side": side,
                                "base_rate_test": round(float(hit[tst].mean()), 4),
                                "max_conf_select": round(float(conf[sel].max()), 4)}  # fmt: skip
        if best is not None:
            m_s, m_t = sel & (conf >= best[0]), tst & (conf >= best[0])
            e |= {"threshold": best[0], "selection": stats(hit[m_s], net[m_s], years[m_s], z),
                  "test": stats(hit[m_t], net[m_t], years[m_t], z)}  # fmt: skip
            tt = e["test"]
            e["passes"] = bool(
                tt["signals"] >= MIN_SIGNALS
                and tt["hit"] >= MIN_HIT
                and tt["mean_net"] > 0  # type: ignore[operator]
                and tt["wilson_low"] >= 0.5  # type: ignore[operator]  # noqa: PLR2004
                and all(v["mean_net"] > 0 for v in tt["by_year"].values())  # type: ignore[union-attr]
            )
        else:
            e |= {"threshold": None, "passes": False}
        res.append(e)
        print(
            h,
            side,
            e.get("threshold"),
            e.get("max_conf_select"),
            e.get("selection", {}).get("hit"),  # type: ignore[union-attr]
            e.get("test", {}).get("signals"),
            e.get("test", {}).get("hit"),  # type: ignore[union-attr]
            e.get("test", {}).get("mean_net"),
            e["passes"],
        )  # type: ignore[union-attr]
    out["results"] = res
    a.out.write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
