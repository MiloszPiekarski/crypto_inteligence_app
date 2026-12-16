"""Carry z wejściem opóźnionym (krok S11, recenzja S9 W3).

Pytanie: czy przewaga carry z S8/S9 istnieje także wtedy, gdy transakcję otwiera się `delay`
godzin po decyzji (realne wypełnienie zleceń z limitem), a nie po premii z chwili decyzji?
Etykieta z premii w chwili decyzji mogła brać krótkie skoki premii, których nie da się wykonać.

Te same funkcje co produkcja (`goatcash.signals._impl.carry`: cechy, etykieta, polityka,
walk-forward z ostrożną kalibracją, strażnik); jedyna zmiana: etykieta liczona dla wejścia
w `as_of + delay` (premia przy wejściu ze świecy zamkniętej w `as_of + delay`, funding
w (wejście, wyjście], wyjście po 168 h od wejścia), cechy nadal w `as_of`. Wynik walk-forward
według lat i w ostatnich 365 dniach (kryterium świeżości S26).

Użycie: `uv run python ml/sygnaly/carry_opoznienie.py --funding f.parquet --premium p.parquet
--candles c.parquet --delays 0 1 2 --out wynik.json`.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import polars as pl

from goatcash.signals._impl import carry as cr
from goatcash.signals._impl import report as rep
from goatcash.signals._impl.governor import status
from goatcash.signals._impl.model import walk_forward


def run(
    funding: pl.DataFrame, premium: pl.DataFrame, closes: pl.DataFrame, delay_h: int, threads: int
) -> dict[str, object]:
    bases = sorted(set(closes["base"].to_list()) & set(funding["base"].to_list()))
    step = cr.DECISION_EVERY_H * cr.HOUR_MS
    ts = closes["ts"].to_numpy()
    first = int(ts.min()) // step * step + 40 * cr.DAY_MS
    last = int(ts.max()) + cr.HOUR_MS
    as_ofs = list(range(first, last + 1, step))
    panel = cr.carry_panel(bases, as_ofs, funding, premium, closes)
    shift = delay_h * cr.HOUR_MS
    lab = cr.carry_labels(bases, [t + shift for t in as_ofs], funding, premium)
    lab = lab.with_columns((pl.col("as_of") - shift).alias("as_of"))  # etykieta do chwili decyzji
    df = panel.join(lab, on=["base", "as_of"], how="left").sort("as_of", "base")
    x = df.select(cr.FEATURES).to_numpy().astype(np.float64)
    net = df["net"].to_numpy().astype(np.float64)
    known_lab = np.isfinite(net)
    y = (np.nan_to_num(net, nan=-1.0) > 0).astype(np.int8)
    as_of = df["as_of"].to_numpy().astype(np.int64)
    known = np.where(known_lab, df["known"].to_numpy(), -1).astype(np.int64)
    pair_idx = np.array([bases.index(b) for b in df["base"].to_list()], dtype=np.int64)
    exit_ms = (as_of + shift + cr.CARRY_HOURS * cr.HOUR_MS).astype(np.int64)
    valid = np.ones(as_of.shape[0], dtype=bool)
    p = walk_forward(
        x, y, as_of, known, valid, threads=threads, conservative=True, params=cr.PARAMS
    )
    ev = np.isfinite(p) & known_lab
    res = rep.summary(p[ev], y[ev], net[ev], as_of[ev], pair_idx=pair_idx[ev], exit_ms=exit_ms[ev])
    b = rep.backtest_at_threshold(res)
    sel = rep.policy_mask(p[ev], pair_idx[ev], as_of[ev], exit_ms[ev], 0.6)
    a_ev, n_ev, y_ev = as_of[ev][sel], net[ev][sel], y[ev][sel]
    years = (a_ev.astype("datetime64[ms]").astype("datetime64[Y]").astype(int) + 1970).tolist()

    def stats(m: np.ndarray) -> dict[str, float | int]:
        k = int(m.sum())
        return {
            "n": k,
            "hit_rate": round(float(y_ev[m].mean()), 4) if k else 0.0,
            "mean_net": round(float(n_ev[m].mean()), 6) if k else 0.0,
        }

    recent = stats(a_ev >= int(as_of[ev].max()) - cr.RECENT_DAYS * cr.DAY_MS)
    return {
        "delay_h": delay_h,
        "walk_forward": {
            "n": b.n,
            "hit_rate": round(b.hit_rate, 4),
            "mean_net": round(b.mean_net, 6),
            "months": b.months,
            "months_positive": b.months_positive,
            "mean_p": round(b.mean_p, 4),
        },
        "status_without_freshness": status(b, []).value,
        "by_year": {str(yr): stats(np.array(years) == yr) for yr in sorted(set(years))},
        "recent_365d": recent,
        "fresh": cr.recent_ok(recent),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--funding", type=Path, required=True)
    ap.add_argument("--premium", type=Path, required=True)
    ap.add_argument("--candles", type=Path, required=True)
    ap.add_argument("--delays", type=int, nargs="+", default=[0, 1])
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    funding = pl.read_parquet(a.funding).cast({"ts": pl.Int64})
    premium = pl.read_parquet(a.premium).cast({"ts": pl.Int64})
    closes = pl.read_parquet(a.candles).cast({"ts": pl.Int64})
    out = []
    for d in a.delays:
        r = run(funding, premium, closes, d, a.threads)
        print(json.dumps(r, ensure_ascii=False), flush=True)
        out.append(r)
    a.out.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")


if __name__ == "__main__":
    main()
