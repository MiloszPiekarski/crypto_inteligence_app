"""Statystyka laboratorium: PSR, DSR, PBO (CSCV) i Monte Carlo transakcji (krok M2, G20b).

- **PSR** (Bailey i López de Prado 2012): prawdopodobieństwo, że prawdziwy Sharpe przekracza
  próg, z poprawką na skośność i kurtozę (kurtoza zwykła, nie nadwyżkowa; normalny = 3).
- **DSR** (Bailey i López de Prado 2014): PSR z progiem równym oczekiwanemu maksimum Sharpe'a
  z `n_trials` niezależnych prób o wariancji Sharpe'a `var_trials`; liczba prób pochodzi
  z rejestru prób (każdy przebieg ma wpis, decyzja M48).
- **PBO** metodą CSCV (Bailey, Borwein, López de Prado, Zhu 2017): macierz wyników T × N
  dzielona na S równych bloków; dla każdej kombinacji S/2 bloków w próbie najlepsza strategia
  w próbie dostaje pozycję w próbie zewnętrznej; PBO = udział kombinacji, w których jej
  pozycja jest nie lepsza od mediany (logit ≤ 0).
- **Monte Carlo** transakcji: losowa kolejność i bootstrap bloków wyników transakcji →
  rozkład maksymalnego obsunięcia (w R albo w walucie).

Wszystko na liczbach zmiennoprzecinkowych (statystyka, nie księgowość); okresy Sharpe'a
nieannualizowane (wywołujący podaje Sharpe'a na okres i liczbę okresów).
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import NormalDist

import numpy as np
import numpy.typing as npt

EULER_GAMMA = 0.5772156649015329
_N = NormalDist()


def moments(returns: Sequence[float]) -> tuple[float, float, float]:
    """(Sharpe na okres, skośność, kurtoza zwykła) próbki; odchylenie z mianownikiem n − 1
    dla Sharpe'a, momenty skośności i kurtozy z mianownikiem n (jak w pracy Baileya)."""
    x = np.asarray(returns, dtype=float)
    if x.size < 3:  # noqa: PLR2004
        raise ValueError("za mało obserwacji (co najmniej 3)")
    sd = float(x.std(ddof=1))
    if sd == 0:
        raise ValueError("zerowa zmienność")
    centered = x - x.mean()
    m2 = float((centered**2).mean())
    skew = float((centered**3).mean()) / m2**1.5
    kurt = float((centered**4).mean()) / m2**2
    return float(x.mean()) / sd, skew, kurt


def psr(sharpe: float, n_obs: int, skew: float, kurt: float, benchmark: float = 0.0) -> float:
    """Probabilistic Sharpe Ratio dla Sharpe'a na okres z `n_obs` okresów."""
    if n_obs < 2:  # noqa: PLR2004
        raise ValueError("za mało obserwacji")
    denom = 1 - skew * sharpe + (kurt - 1) / 4 * sharpe**2
    if denom <= 0:
        raise ValueError("niedodatni mianownik PSR (skrajna skośność)")
    return _N.cdf((sharpe - benchmark) * math.sqrt(n_obs - 1) / math.sqrt(denom))


def expected_max_sharpe(n_trials: int, var_trials: float) -> float:
    """Oczekiwane maksimum Sharpe'a z `n_trials` prób przy prawdziwym Sharpe'ie 0."""
    if n_trials < 1 or var_trials < 0:
        raise ValueError("liczba prób ≥ 1 i wariancja ≥ 0")
    if n_trials == 1:
        return 0.0
    z1 = _N.inv_cdf(1 - 1 / n_trials)
    z2 = _N.inv_cdf(1 - 1 / (n_trials * math.e))
    return math.sqrt(var_trials) * ((1 - EULER_GAMMA) * z1 + EULER_GAMMA * z2)


def dsr(  # noqa: PLR0913, PLR0917
    sharpe: float, n_obs: int, skew: float, kurt: float, n_trials: int, var_trials: float
) -> float:
    """Deflated Sharpe Ratio: PSR z progiem oczekiwanego maksimum z liczby prób."""
    return psr(sharpe, n_obs, skew, kurt, expected_max_sharpe(n_trials, var_trials))


@dataclass(frozen=True, slots=True)
class PboResult:
    pbo: float
    logits: tuple[float, ...]
    combinations: int


def _sharpe_cols(block: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    sd = block.std(axis=0, ddof=1)
    mean = block.mean(axis=0)
    with np.errstate(divide="ignore", invalid="ignore"):
        out: npt.NDArray[np.float64] = np.where(
            sd > 0, mean / np.where(sd > 0, sd, 1.0), np.sign(mean) * np.inf
        )
    return out


def pbo_cscv(returns: npt.ArrayLike, n_blocks: int = 16) -> PboResult:
    """PBO metodą CSCV; `returns` to macierz T × N (okresy × konfiguracje), miara = Sharpe.

    Remis pozycji w próbie zewnętrznej rozstrzygamy średnią pozycją (ranking „średni”)."""
    matrix = np.asarray(returns, dtype=float)
    if matrix.ndim != 2 or matrix.shape[1] < 2:  # noqa: PLR2004
        raise ValueError("macierz T × N z co najmniej 2 konfiguracjami")
    if n_blocks < 2 or n_blocks % 2:  # noqa: PLR2004
        raise ValueError("parzysta liczba bloków ≥ 2")
    t, n = matrix.shape
    if t < 2 * n_blocks:
        raise ValueError("za mało okresów na bloki (co najmniej 2 na blok)")
    size = t // n_blocks
    blocks = [matrix[i * size : (i + 1) * size] for i in range(n_blocks)]
    logits: list[float] = []
    for chosen in itertools.combinations(range(n_blocks), n_blocks // 2):
        inside = np.vstack([blocks[i] for i in chosen])
        outside = np.vstack([blocks[i] for i in range(n_blocks) if i not in chosen])
        best = int(np.argmax(_sharpe_cols(inside)))
        oos = _sharpe_cols(outside)
        target = float(oos[best])
        below = float(np.count_nonzero(oos < target))
        ties = float(np.count_nonzero(oos == target)) - 1
        rank = below + 1 + ties / 2  # 1 = najgorsza, n = najlepsza
        omega = rank / (n + 1)
        logits.append(math.log(omega / (1 - omega)))
    pbo = sum(1 for v in logits if v <= 0) / len(logits)
    return PboResult(pbo, tuple(logits), len(logits))


def max_drawdown(pnl: Sequence[float]) -> float:
    """Największe obsunięcie skumulowanego wyniku (dodatnia liczba; od zera na starcie)."""
    peak = 0.0
    equity = 0.0
    worst = 0.0
    for value in pnl:
        equity += value
        peak = max(peak, equity)
        worst = max(worst, peak - equity)
    return worst


@dataclass(frozen=True, slots=True)
class MonteCarloResult:
    drawdown_p50: float
    drawdown_p95: float
    drawdown_p99: float
    observed: float


def monte_carlo_drawdown(
    trade_pnl: Sequence[float],
    *,
    runs: int = 10_000,
    block: int = 1,
    seed: int = 0,
) -> MonteCarloResult:
    """Rozkład maksymalnego obsunięcia: `block` = 1 to losowa kolejność transakcji (permutacja),
    `block` > 1 to bootstrap kolejnych bloków (zachowuje serie strat)."""
    x = np.asarray(trade_pnl, dtype=float)
    if x.size == 0 or runs < 1 or block < 1:
        raise ValueError("puste transakcje albo zła liczba przebiegów lub bloku")
    rng = np.random.default_rng(seed)
    draws = np.empty(runs)
    for r in range(runs):
        if block == 1:
            sample = rng.permutation(x)
        else:
            starts = rng.integers(0, x.size, size=math.ceil(x.size / block))
            idx = (starts[:, None] + np.arange(block)[None, :]).ravel() % x.size
            sample = x[idx[: x.size]]
        draws[r] = max_drawdown(sample.tolist())
    p50, p95, p99 = np.quantile(draws, [0.5, 0.95, 0.99])
    return MonteCarloResult(float(p50), float(p95), float(p99), max_drawdown(x.tolist()))
