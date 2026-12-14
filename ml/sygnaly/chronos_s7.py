"""Cechy z modelu bazowego szeregów czasowych Chronos-Bolt (krok S7, decyzja S22).

Model `amazon/chronos-bolt-small` (open source, bez klucza) prognozuje kwantyle ceny
zamknięcia na podstawie samej historii pary. Cechy point-in-time: kontekst kończy się na
świecy zamkniętej w chwili `as_of`, prognoza dotyczy przyszłości od `as_of`.

Uruchamiane w osobnym środowisku (torch nie jest zależnością platformy):

    uv venv chronos-env && VIRTUAL_ENV=chronos-env uv pip install chronos-forecasting polars
    chronos-env/bin/python ml/sygnaly/chronos_s7.py --klines dane/klines.parquet \
        --out dane/chronos.parquet

Wynik: `base`, `as_of` i dla horyzontu 24 h (kontekst 1 h, 512 świec) oraz 168 h (kontekst
4 h, 512 świec 4-godzinnych): mediana prognozowanego zwrotu logarytmicznego, rozpiętość
kwantyli 10–90% i położenie zera w rozkładzie (przybliżona szansa wzrostu z kwantyli).
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import polars as pl
import torch
from chronos import BaseChronosPipeline

HOUR_MS = 3_600_000
CTX = 512
STEP_HOURS = 4
START = 1_640_995_200_000 + 60 * 86_400_000  # 2022-03-02: pełny kontekst 4 h od 2022-01
Q = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]


def p_up(q: np.ndarray) -> np.ndarray:
    """Przybliżona szansa zwrotu > 0 z kwantyli (interpolacja liniowa położenia zera)."""
    levels = np.array(Q)
    out = np.empty(q.shape[0])
    for i, row in enumerate(q):
        out[i] = 1.0 - float(np.interp(0.0, row, levels, left=0.0, right=1.0))
    return out


def run(pipe: BaseChronosPipeline, ctx: list[np.ndarray], h: int) -> np.ndarray:
    batch = torch.tensor(np.stack(ctx), dtype=torch.float32)
    qs, _ = pipe.predict_quantiles(batch, prediction_length=h, quantile_levels=Q)
    return qs[:, -1, :].numpy()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--klines", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--model", default="amazon/chronos-bolt-small")
    ap.add_argument("--batch", type=int, default=512)
    a = ap.parse_args()
    pipe = BaseChronosPipeline.from_pretrained(a.model, device_map="cpu", torch_dtype=torch.float32)
    k = pl.read_parquet(a.klines).select("base", "ts", "close").sort("base", "ts")
    rows: list[dict[str, float | int | str]] = []
    t0 = time.time()
    for (base,), g in k.group_by("base", maintain_order=True):
        ts = g["ts"].to_numpy()
        lc = np.log(g["close"].to_numpy())
        # siatka 1 h z przeniesieniem ostatniej ceny przez luki (luki są rzadkie i krótkie)
        grid = np.arange(ts[0], ts[-1] + HOUR_MS, HOUR_MS)
        idx = np.searchsorted(ts, grid, side="right") - 1
        lg = lc[idx]
        as_of = grid + HOUR_MS
        pos = np.nonzero((as_of % (STEP_HOURS * HOUR_MS) == 0) & (as_of >= START))[0]
        pos = pos[pos >= CTX * STEP_HOURS]
        for s in range(0, pos.shape[0], a.batch):
            chunk = pos[s : s + a.batch]
            c1 = [np.exp(lg[i - CTX + 1 : i + 1] - lg[i]) for i in chunk]
            c4 = [np.exp(lg[i - CTX * STEP_HOURS + STEP_HOURS : i + 1 : STEP_HOURS] - lg[i])
                  for i in chunk]  # fmt: skip
            q24 = np.log(run(pipe, c1, 24))
            q168 = np.log(run(pipe, c4, 168 // STEP_HOURS))
            for j, i in enumerate(chunk):
                rows.append({
                    "base": base, "as_of": int(as_of[i]),
                    "chr_med_24h": float(q24[j, 4]), "chr_spread_24h": float(q24[j, 8] - q24[j, 0]),
                    "chr_med_168h": float(q168[j, 4]),
                    "chr_spread_168h": float(q168[j, 8] - q168[j, 0]),
                })  # fmt: skip
            pu24, pu168 = p_up(q24), p_up(q168)
            for j in range(chunk.shape[0]):
                rows[-chunk.shape[0] + j]["chr_pup_24h"] = float(pu24[j])
                rows[-chunk.shape[0] + j]["chr_pup_168h"] = float(pu168[j])
        print(f"{base}: {pos.shape[0]} prognoz ({time.time() - t0:.0f} s)", flush=True)
    pl.DataFrame(rows).write_parquet(a.out)


if __name__ == "__main__":
    main()
