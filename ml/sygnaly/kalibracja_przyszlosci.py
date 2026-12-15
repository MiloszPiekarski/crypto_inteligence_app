"""Sprawdzenie wykresów przyszłości i kalkulatora stopu na prawdziwych świecach (audyt
14.12.2026, W2): czy stożek ceny i szanse dotknięcia poziomów zgadzają się z tym, co potem
naprawdę się stało.

Dla każdej pary i każdej doby od 2024-01-01 (decyzja o 00:00 UTC) ta sama funkcja co API
(`goatcash.signals.api.simulate`, 2000 ostatnich świec, knoty, ziarno z chwili ostatniej
świecy) liczy stożek i szanse dotknięcia na 24 h i 168 h; potem porównanie z kolejnymi
świecami (bez nich w symulacji):

- pokrycie: odsetek przypadków, w których zamknięcie po H godzinach było między kwantylami
  5–95% (cel 90%) i 25–75% (cel 50%);
- kalibracja dotknięcia: dla każdego poziomu siatki średnia przewidziana szansa dotknięcia
  (najniższa cena ≤ cena · (1 − x), najwyższa ≥ cena · (1 + x)) i odsetek, w którym poziom
  naprawdę został dotknięty (low / high świec), osobno w dół i w górę (błąd ze znakiem);
- krzywa kalibracji: przypadki pogrupowane według przewidzianej szansy danego dnia (przedziały
  0–10%, 10–30%, …, 90–100%, poziomy i strony razem), w każdym średnia przewidziana i odsetek
  dotknięć; to sprawdza trafność szansy podanej konkretnego dnia, nie tylko średnią (recenzja
  S24, W2).

Użycie: `uv run python ml/sygnaly/kalibracja_przyszlosci.py --candles candles.parquet --out
wynik.json [--config services/platform/src/goatcash/signals/config/future_check.json]`
(świece: artefakt `ml-candles`; `--config` zapisuje podsumowanie dla API).
"""

from __future__ import annotations

import argparse
import datetime as dt
import itertools
import json
from pathlib import Path

import numpy as np
import polars as pl

from goatcash.signals.api import HOUR_MS, TOUCH_GRID, simulate

DAY = 86_400_000
START = 1_704_067_200_000  # 2024-01-01
HISTORY = 2000  # jak FUTURE_CANDLES w API
STOP_LEVELS = 0.05  # poziomy do 5%: tam, gdzie zwykle stoi stop (podsumowanie dla API)
BINS = (0.0, 0.1, 0.3, 0.5, 0.7, 0.9, 1.0 + 1e-9)


def reliability(pred: np.ndarray, hit: np.ndarray) -> list[dict[str, float | int]]:
    out: list[dict[str, float | int]] = []
    for lo, hi in itertools.pairwise(BINS):
        m = (pred >= lo) & (pred < hi)
        if m.any():
            out.append({
                "from": round(lo, 2), "to": round(min(hi, 1.0), 2), "cases": int(m.sum()),
                "predicted": round(float(pred[m].mean()), 4),
                "realized": round(float(hit[m].mean()), 4),
            })  # fmt: skip
    return out


def summary(v: dict[str, object], start: str, end: str, pairs: int) -> dict[str, object]:
    """Podsumowanie dla API: pokrycie pasm, średni błąd szans dotknięcia na poziomach do 5%
    i największe zaniżenie szansy dotknięcia w dół i w górę (zrealizowana − przewidziana)."""
    touch = [t for t in v["touch"] if t["level"] <= STOP_LEVELS]  # type: ignore[index, union-attr]
    errs = [abs(t[f"{s}_predicted"] - t[f"{s}_realized"]) for t in touch for s in ("down", "up")]
    return {
        "cases": v["n"],
        "pairs": pairs,
        "coverage_90": v["coverage_90"],
        "coverage_50": v["coverage_50"],
        "touch_mean_abs_error": round(sum(errs) / len(errs), 4),
        "down_underestimate_max": round(
            max(0.0, *(t["down_realized"] - t["down_predicted"] for t in touch)), 4
        ),
        "up_underestimate_max": round(
            max(0.0, *(t["up_realized"] - t["up_predicted"] for t in touch)), 4
        ),
        # rzadkie ruchy: przypadki z przewidzianą szansą poniżej 10% (grube ogony)
        "rare_predicted": v["reliability"][0]["predicted"],  # type: ignore[index]
        "rare_realized": v["reliability"][0]["realized"],  # type: ignore[index]
        "period": {"from": start, "to": end},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candles", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--config", type=Path)
    a = ap.parse_args()
    c = pl.read_parquet(a.candles).cast({"ts": pl.Int64}).sort("base", "ts")
    out: dict[str, object] = {}
    for hours in (24, 168):
        inside90: list[bool] = []
        inside50: list[bool] = []
        pred_dn: list[list[float]] = []
        pred_up: list[list[float]] = []
        hit_dn: list[list[bool]] = []
        hit_up: list[list[bool]] = []
        for (_base,), g in c.group_by("base", maintain_order=True):
            ts = g["ts"].to_numpy()
            cl, hi, lo = (g[k].to_numpy() for k in ("close", "high", "low"))
            pos = {int(t): i for i, t in enumerate(ts)}
            for t in range(START, int(ts[-1]) - hours * HOUR_MS, DAY):
                last = pos.get(t - HOUR_MS)  # świeca zamknięta w chwili t
                if last is None or last < HISTORY:
                    continue
                end = last + hours
                if end >= ts.shape[0] or ts[end] != ts[last] + hours * HOUR_MS:
                    continue  # luka w przyszłych świecach: przypadek pominięty
                sl = slice(last - HISTORY + 1, last + 1)
                try:
                    f = simulate(
                        cl[sl].tolist(),
                        hours,
                        seed=int(ts[last]) // HOUR_MS,
                        ts_ms=ts[sl].tolist(),
                        highs=hi[sl].tolist(),
                        lows=lo[sl].tolist(),
                    )
                except ValueError:
                    continue
                price = float(cl[last])
                final = float(cl[end])
                q = f.quantiles
                inside90.append(q[0][-1] <= final <= q[4][-1])
                inside50.append(q[1][-1] <= final <= q[3][-1])
                fut_lo = float(lo[last + 1 : end + 1].min())
                fut_hi = float(hi[last + 1 : end + 1].max())
                pred_dn.append(list(f.touch_down))
                pred_up.append(list(f.touch_up))
                hit_dn.append([fut_lo <= price * (1 - x) for x in TOUCH_GRID])
                hit_up.append([fut_hi >= price * (1 + x) for x in TOUCH_GRID])
        pd_, pu = np.array(pred_dn), np.array(pred_up)
        hd, hu = np.array(hit_dn), np.array(hit_up)
        pred_all = np.concatenate([pd_.ravel(), pu.ravel()])
        hit_all = np.concatenate([hd.ravel(), hu.ravel()]).astype(np.float64)
        out[f"{hours}h"] = {
            "reliability": reliability(pred_all, hit_all),
            "n": len(inside90),
            "coverage_90": round(float(np.mean(inside90)), 4),
            "coverage_50": round(float(np.mean(inside50)), 4),
            "touch": [
                {
                    "level": x,
                    "down_predicted": round(float(pd_[:, i].mean()), 4),
                    "down_realized": round(float(hd[:, i].mean()), 4),
                    "up_predicted": round(float(pu[:, i].mean()), 4),
                    "up_realized": round(float(hu[:, i].mean()), 4),
                }
                for i, x in enumerate(TOUCH_GRID)
            ],
        }
        print(hours, json.dumps(out[f"{hours}h"])[:600], flush=True)
    a.out.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    if a.config is not None:
        last = dt.datetime.fromtimestamp(int(c["ts"].max()) / 1000, dt.UTC).date().isoformat()
        pairs = int(c["base"].n_unique())
        cfg = {
            "source": "ml/sygnaly/kalibracja_przyszlosci.py (świece staging, decyzja co dobę "
            "o 00:00 UTC; pełny wynik: docs/praca/raport-sygnaly/kalibracja-przyszlosci.json)",
            "horizons": {
                h[:-1]: summary(v, "2024-01-01", last, pairs)  # type: ignore[arg-type]
                for h, v in out.items()
            },
        }
        a.config.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    main()
