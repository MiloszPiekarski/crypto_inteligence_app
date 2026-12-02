"""Sensowność modelu (G8p, `signal-noise`): pełny potok od świec (cechy fs-1p, etykiety 24 h,
strażnik wycieku, walk-forward z purgingiem i embargiem, kalibracja), ocena poza próbą.

- Sygnał (momentum 24 h, `ml_helpers.momentum_bars`, β = 0,6): AUC > 0,6.
- Szum (błądzenie losowe, β = 0): AUC w [0,45; 0,55].

AUC liczone na wszystkich prognozach poza próbą (walidacja foldów wybranej kombinacji
i zbiór zamknięty), osobno też na samym zbiorze zamkniętym (sygnał). Trzy niezależne serie
(ziarna) dla każdego przypadku; wartości wypisane w logu bramki.
"""

from __future__ import annotations

import numpy as np
import pytest
from ml_helpers import SMALL, synthetic_source, until

from goatcash.ml.api import TrainResult, auc, build_dataset, run

DAYS = 420
SEEDS = (1, 2, 3)


def oos(result: TrainResult) -> tuple[np.ndarray, np.ndarray]:
    p = [result.holdout.p_up]
    y = [result.holdout.y]
    for f in result.folds:
        assert f.chosen is not None
        p.append(f.chosen.p_up)
        y.append(f.chosen.y)
    return np.concatenate(p), np.concatenate(y)


def trained(beta: float, seed: int) -> TrainResult:
    return run(build_dataset(synthetic_source(days=DAYS, beta=beta, seed=seed), until(DAYS)), SMALL)


@pytest.mark.parametrize("seed", SEEDS)
def test_signal_auc_above_0_6(seed: int) -> None:
    result = trained(0.6, seed)
    p, y = oos(result)
    value = auc(p, y)
    hold = auc(result.holdout.p_up, result.holdout.y)
    print(
        f"sygnał, ziarno {seed}: AUC poza próbą {value:.4f} (N={y.size}),"
        f" zbiór zamknięty {hold:.4f}"
    )
    assert value > 0.6
    assert hold > 0.6


@pytest.mark.parametrize("seed", SEEDS)
def test_noise_auc_near_half(seed: int) -> None:
    result = trained(0.0, seed)
    p, y = oos(result)
    value = auc(p, y)
    print(f"szum, ziarno {seed}: AUC poza próbą {value:.4f} (N={y.size})")
    assert 0.45 <= value <= 0.55
