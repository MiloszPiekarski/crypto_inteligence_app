"""F-36 w bramce G11: DSR i PBO oznaczają przeuczenie (rozmowa 06, progi uzgodnione z Mózgiem
AI 25.12.2026; funkcje z kroku M2 importowane tylko przez `goatcash.backtest.api`).

Scenariusz bramki: zestaw 20 strategii szumowych (zerowa średnia) i 5 referencyjnych
(prawdziwa przewaga) na tych samych okresach. Strategia jest przeuczona, gdy DSR < 0,95
(zasada W1, pewność 95%), przy liczbie prób = liczbie wszystkich strategii zestawu i wariancji
prób = wariancji ich Sharpe'ów. Grupa: PBO z CSCV (16 bloków) > 0,5 = przeuczona; z samym
szumem PBO jest bliskie 0,5, z dominującymi strategiami referencyjnymi bliskie 0.

Zasada 6 (wartości referencyjne liczone niezależnie): DSR ze wzoru z pracy Baileya i López de
Prado oraz PBO metodą brute force są tu zaimplementowane od nowa i porównane z funkcjami
platformy. Stałe ziarna dają wynik deterministyczny; test kalibracji na 500 ziarnach
sprawdza, że próg nie przepuszcza najlepszej strategii szumowej częściej niż ok. 5% (≤ 7%).
"""

from __future__ import annotations

import itertools
import math
from statistics import NormalDist

import numpy as np
import numpy.typing as npt
import pytest

from goatcash.backtest.api import dsr, expected_max_sharpe, moments, pbo_cscv, psr

N_NOISE = 20
N_REFERENCE = 5
T = 5000  # okresy (np. godziny); przy Sharpe 0,3 na okres margines deflacji ok. 3,5 sigma
NOISE_SD = 0.01
REFERENCE_SHARPE = (
    0.3  # Sharpe na okres strategii referencyjnych (deflacja liczy też ich wariancję)
)
DSR_THRESHOLD = 0.95  # W1: pewność 95%
PBO_THRESHOLD = 0.5
N_BLOCKS = 16
SEED = 20261225
CALIBRATION_SEEDS = 500
CALIBRATION_MAX_RATE = 0.07  # oczekiwane ok. 5% pod H0, zapas na skończoną próbę
EULER = 0.5772156649015329
NORMAL = NormalDist()


def strategies(seed: int, *, references: bool) -> npt.NDArray[np.float64]:
    """Macierz T × N zwrotów: najpierw szum, potem (opcjonalnie) strategie referencyjne."""
    rng = np.random.default_rng(seed)
    noise = rng.normal(0.0, NOISE_SD, size=(T, N_NOISE))
    if not references:
        return noise
    edge = rng.normal(REFERENCE_SHARPE * NOISE_SD, NOISE_SD, size=(T, N_REFERENCE))
    return np.hstack([noise, edge])


def flags(matrix: npt.NDArray[np.float64]) -> list[bool]:
    """`True` = strategia przeuczona (DSR < 0,95) w zestawie wszystkich kolumn."""
    stats = [moments(matrix[:, j].tolist()) for j in range(matrix.shape[1])]
    sharpes = [s for s, _, _ in stats]
    var = float(np.var(sharpes, ddof=1))
    n = matrix.shape[1]
    return [dsr(s, T, sk, ku, n, var) < DSR_THRESHOLD for s, sk, ku in stats]


# --- niezależne wartości referencyjne -------------------------------------------------------


def dsr_formula(  # noqa: PLR0913, PLR0917 (wzór z pracy, argumenty jak w pracy)
    sr: float, n_obs: int, skew: float, kurt: float, n_trials: int, var_trials: float
) -> float:
    """DSR wprost ze wzoru (Bailey, López de Prado 2014, równania 2 i 9), bez kodu platformy."""
    sr0 = math.sqrt(var_trials) * (
        (1 - EULER) * NORMAL.inv_cdf(1 - 1 / n_trials)
        + EULER * NORMAL.inv_cdf(1 - 1 / (n_trials * math.e))
    )
    z = (sr - sr0) * math.sqrt(n_obs - 1) / math.sqrt(1 - skew * sr + (kurt - 1) / 4 * sr**2)
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def pbo_brute(matrix: npt.NDArray[np.float64], n_blocks: int) -> float:
    """PBO przez pełne przeliczenie wszystkich podziałów na pętlach (bez wektoryzacji)."""
    t, n = matrix.shape
    size = t // n_blocks

    def sharpe(rows: list[int], col: int) -> float:
        xs = [float(matrix[r, col]) for r in rows]
        mean = sum(xs) / len(xs)
        sd = math.sqrt(sum((x - mean) ** 2 for x in xs) / (len(xs) - 1))
        return mean / sd

    overfit = 0
    total = 0
    for chosen in itertools.combinations(range(n_blocks), n_blocks // 2):
        ins = [r for b in chosen for r in range(b * size, (b + 1) * size)]
        out = [
            r for b in range(n_blocks) if b not in chosen for r in range(b * size, (b + 1) * size)
        ]
        best = max(range(n), key=lambda c: sharpe(ins, c))
        oos = [sharpe(out, c) for c in range(n)]
        rank = sum(v < oos[best] for v in oos) + 1 + (sum(v == oos[best] for v in oos) - 1) / 2
        omega = rank / (n + 1)
        overfit += math.log(omega / (1 - omega)) <= 0
        total += 1
    return overfit / total


def test_dsr_matches_formula_from_paper() -> None:
    matrix = strategies(SEED, references=True)
    sharpes = [moments(matrix[:, j].tolist())[0] for j in range(matrix.shape[1])]
    var = float(np.var(sharpes, ddof=1))
    for j in (0, 7, N_NOISE, N_NOISE + N_REFERENCE - 1):
        sr, sk, ku = moments(matrix[:, j].tolist())
        assert (
            abs(
                dsr(sr, T, sk, ku, matrix.shape[1], var)
                - dsr_formula(sr, T, sk, ku, matrix.shape[1], var)
            )
            < 1e-12
        )
        xs = matrix[:, j]
        mean, sd = float(xs.mean()), float(xs.std(ddof=1))
        assert abs(sr - mean / sd) < 1e-12
    assert expected_max_sharpe(1, 0.5) == 0.0
    assert psr(0.0, T, 0.0, 3.0) == pytest.approx(0.5)


def test_pbo_matches_brute_force() -> None:
    rng = np.random.default_rng(SEED)
    for n_cols, edge in ((3, 0.0), (4, 0.3), (5, 0.0)):
        matrix = rng.normal(0.0, 1.0, size=(48, n_cols))
        matrix[:, 0] += edge
        assert pbo_cscv(matrix, n_blocks=6).pbo == pytest.approx(pbo_brute(matrix, 6), abs=1e-12)


# --- scenariusz bramki ----------------------------------------------------------------------


def test_all_noise_flagged_and_no_reference_flagged() -> None:
    matrix = strategies(SEED, references=True)
    got = flags(matrix)
    noise, reference = got[:N_NOISE], got[N_NOISE:]
    assert len(noise) >= 20
    assert all(noise), f"szum nieoznaczony: {[i for i, f in enumerate(noise) if not f]}"
    assert not any(reference), (
        f"referencyjne oznaczone: {[i for i, f in enumerate(reference) if f]}"
    )


def test_pbo_flags_noise_group_and_clears_dominant_references() -> None:
    noise = strategies(SEED, references=False)
    mixed = strategies(SEED, references=True)
    noise_pbo = pbo_cscv(noise, n_blocks=N_BLOCKS).pbo
    mixed_pbo = pbo_cscv(mixed, n_blocks=N_BLOCKS).pbo
    assert noise_pbo > PBO_THRESHOLD, noise_pbo
    assert mixed_pbo < PBO_THRESHOLD, mixed_pbo


def test_calibration_best_noise_strategy_passes_rarely() -> None:
    """Pod H0 (sam szum) najlepsza strategia przechodzi próg DSR w ok. 5% zestawów; na 500
    ziarnach odsetek nie przekracza 7% (bez tego test sprawdzałby tylko wybrane ziarno)."""
    passed = 0
    for seed in range(CALIBRATION_SEEDS):
        matrix = strategies(seed, references=False)[:1000]
        means = matrix.mean(axis=0)
        sds = matrix.std(axis=0, ddof=1)
        sharpes = means / sds
        best = int(np.argmax(sharpes))
        sr, sk, ku = moments(matrix[:, best].tolist())
        var = float(np.var(sharpes, ddof=1))
        passed += dsr(sr, 1000, sk, ku, N_NOISE, var) >= DSR_THRESHOLD
    rate = passed / CALIBRATION_SEEDS
    assert rate <= CALIBRATION_MAX_RATE, rate


def test_power_across_seeds() -> None:
    """Na 200 zestawach: szum zawsze oznaczony, a strategia referencyjna fałszywie oznaczona
    w najwyżej 5% przypadków (pomiar 25.12.2026: 0 z 200 i 20 z 1000, czyli 2%)."""
    unflagged_noise = 0
    flagged_reference = 0
    for seed in range(200):
        got = flags(strategies(seed, references=True))
        unflagged_noise += not all(got[:N_NOISE])
        flagged_reference += sum(got[N_NOISE:])
    assert unflagged_noise == 0
    assert flagged_reference / (200 * N_REFERENCE) <= 0.05
