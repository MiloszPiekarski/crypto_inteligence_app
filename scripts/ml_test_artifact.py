"""Mały artefakt `ml_forecaster` do testu Compose staging (E8, `make compose-staging-test`).

`python scripts/ml_test_artifact.py KATALOG`: trening na syntetycznych świecach (3 pary, 400 dni,
lekka konfiguracja: 1 kombinacja siatki, 40 drzew), zapis artefaktu w KATALOG i identyfikator
na stdout. Test Compose instaluje go `install-model.sh` w prawdziwym obrazie (weryfikacja
`python -m goatcash.agents ml-check`: LightGBM z libgomp, SHA-256 plików, identyfikator).
Nie jest to model do użytku: dane syntetyczne, tylko sprawdzenie ścieżki instalacji.
"""

from __future__ import annotations

import math
import random
import sys
from pathlib import Path

from goatcash.features.api import InMemoryRefSource, Pair, RefBar
from goatcash.ml.api import GRID, SplitConfig, TrainConfig, build_dataset, run, save

HOUR = 3_600_000
T0 = 1_672_531_200_000  # 2023-01-01T00:00:00Z
DAYS = 400


def bars(seed: int) -> list[RefBar]:
    rng = random.Random(seed)  # noqa: S311 (dane syntetyczne testu, nie kryptografia)
    out: list[RefBar] = []
    close = 100.0
    for t in range(DAYS * 24):
        open_ = close
        close = open_ * math.exp(rng.gauss(0.0, 0.01))
        ts = T0 + t * HOUR
        high = max(open_, close) * (1 + abs(rng.gauss(0, 0.003)))
        low = min(open_, close) * (1 - abs(rng.gauss(0, 0.003)))
        out.append(RefBar(ts, open_, high, low, close, rng.uniform(10, 1000), ts + HOUR))
    return out


def main(argv: list[str]) -> int:
    out = Path(argv[1])
    source = InMemoryRefSource(
        {Pair(b, "USDT"): bars(k) for k, b in enumerate(("BTC", "ETH", "SOL"))}
    )
    config = TrainConfig(
        split=SplitConfig(holdout_days=60, min_train_days=120, val_days=60),
        grid=GRID[:1],
        threads=2,
        rounds=40,
    )
    result = run(build_dataset(source, T0 + DAYS * 24 * HOUR), config)
    print(save(result, out, commit="compose-test").manifest_sha256)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
