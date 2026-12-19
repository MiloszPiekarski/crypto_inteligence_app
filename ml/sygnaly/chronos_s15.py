"""Prognozy modeli bazowych szeregów czasowych do kroku S15 (decyzja S33).

Model (`--model`, np. `amazon/chronos-2`, open source, Apache-2.0, bez klucza) prognozuje
kwantyle ceny zamknięcia na 168 h naprzód z ostatnich `--ctx` świec 1 h; z prognozy bierzemy
horyzonty 24, 72 i 168 h. Point-in-time: kontekst kończy się na świecy zamkniętej przed
decyzją (06:00 UTC), jak w `kierunek_s15.py`.

Uwaga o teście: modele bazowe trenowano na publicznych szeregach (mogą zawierać ceny krypto),
więc test kierunku z ich prognoz liczymy tylko na decyzjach po dacie wydania modelu
(`--released`); wcześniejsze okresy służą tylko do wyboru progu.

Uruchamiane w osobnym środowisku (torch nie jest zależnością platformy):

    uv venv ai-env && VIRTUAL_ENV=ai-env uv pip install "chronos-forecasting>=3" polars
    ai-env/bin/python ml/sygnaly/chronos_s15.py --dane <katalog> --out chronos.parquet
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import polars as pl
import torch
from chronos import BaseChronosPipeline

HOUR = 3_600_000
DAY = 24 * HOUR
DECISION_HOUR = 6
HORIZONS = (24, 72, 168)
Q = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dane", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--model", default="amazon/chronos-2")
    ap.add_argument("--ctx", type=int, default=1024)
    ap.add_argument("--from-ms", type=int, default=1_672_531_200_000)  # 2023-01-01
    ap.add_argument("--pary", default="BTC,ETH")
    ap.add_argument("--batch", type=int, default=64)
    a = ap.parse_args()
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    pipe = BaseChronosPipeline.from_pretrained(
        a.model, device_map=device, torch_dtype=torch.float32
    )
    rows: list[dict[str, float | int | str]] = []
    for base in a.pary.split(","):
        k = json.loads((a.dane / f"bn_{base}USDT.json").read_text())
        ts = np.array([r[0] for r in k], dtype=np.int64)
        close = np.array([r[4] for r in k], dtype=np.float64)
        pos = {int(t): i for i, t in enumerate(ts)}
        todo: list[tuple[int, int]] = []
        start = a.from_ms - a.from_ms % DAY + DECISION_HOUR * HOUR
        for t in range(start, int(ts[-1]) + HOUR, DAY):
            i = pos.get(t - HOUR)  # ostatnia świeca zamknięta przed decyzją
            if i is None or i + 1 < a.ctx or ts[i - a.ctx + 1] != t - a.ctx * HOUR:
                continue  # bez pełnego, ciągłego kontekstu
            todo.append((t, i))
        t0 = time.time()
        for b in range(0, len(todo), a.batch):
            chunk = todo[b : b + a.batch]
            ctx = [torch.tensor(np.log(close[i - a.ctx + 1 : i + 1]), dtype=torch.float32)
                   for _, i in chunk]  # fmt: skip
            qs, _ = pipe.predict_quantiles(ctx, prediction_length=max(HORIZONS), quantile_levels=Q)
            for (t, i), q in zip(chunk, qs, strict=True):
                qq = q.reshape(-1, len(Q)) if q.ndim == 3 else q  # (h, q)  # noqa: PLR2004
                qq = qq.cpu().numpy().reshape(max(HORIZONS), len(Q))
                row: dict[str, float | int | str] = {"base": base, "t": t}
                last = float(np.log(close[i]))
                for h in HORIZONS:
                    for lev, v in zip(Q, qq[h - 1], strict=True):
                        row[f"q{int(lev * 100)}_{h}"] = float(v - last)  # zwrot log
                rows.append(row)
            print(base, b + len(chunk), "/", len(todo), f"{time.time() - t0:.0f}s", flush=True)
    pl.DataFrame(rows).write_parquet(a.out)
    print("zapisano", len(rows), a.out)


if __name__ == "__main__":
    main()
