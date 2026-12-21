"""Dowód historyczny okazji i conformal ACI (Mózg AI, krok M3, karta M3 pkt 4).

- **Shrinkage** średniego wyniku w R podobnych sygnałów (ta sama rodzina, reżim i kwintyl
  prognozy, M18) do zera: model normalny z priorem N(0, σ²/k), średnia a posteriori =
  Σx / (n + k). Mało sygnałów = wynik blisko zera, nie losowa skrajność.
- **Dolna granica** z bootstrapu stacjonarnego (Politis i Romano 1994; bloki o średniej
  długości `block`, zawijanie): `alpha`-kwantyl średnich bootstrapowych. Przy wielu rodzinach
  korekta Holma: rodzina o i-tej najmniejszej wartości p dostaje poziom alpha / (m − i + 1).
- **Zasada W1 (ADR-0012):** karta A/B tylko przy dolnej granicy oczekiwanego wyniku po
  kosztach > 0 (5. percentyl, czyli pewność przewagi ≥ 95%); tu liczymy tę granicę.
- **ACI** (Gibbs i Candès 2021) na wynikach kwantylowych (CQR): wynik niezgodności
  E = max(dół − y, y − góra); przedział = [dół − q, góra + q], q = kwantyl E z okna
  kalibracji na poziomie 1 − α_t; po każdym **rozliczonym** wyniku α_{t+1} = α_t + gamma (α − błąd),
  wynik nierozliczony nie zmienia niczego (G20c: ACI nie używa nierozliczonych wyników).
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]


def shrunk_mean(values: Sequence[float], prior_n: float = 30.0) -> float:
    """Średnia a posteriori przy priorze N(0, σ²/prior_n): Σx / (n + prior_n)."""
    if prior_n < 0:
        raise ValueError("prior_n ≥ 0")
    n = len(values)
    if n == 0:
        return 0.0
    return math.fsum(values) / (n + prior_n)


def stationary_bootstrap_means(
    values: Sequence[float], *, block: float = 10.0, reps: int = 10_000, seed: int = 0
) -> FloatArray:
    """Średnie z `reps` prób bootstrapu stacjonarnego (zawijanie na końcu serii)."""
    x = np.asarray(values, dtype=float)
    n = x.size
    if n == 0 or reps < 1 or block < 1:
        raise ValueError("pusta seria albo zły parametr")
    rng = np.random.default_rng(seed)
    p = 1.0 / block
    starts = rng.integers(0, n, size=(reps, n))
    new_block = rng.random(size=(reps, n)) < p
    new_block[:, 0] = True
    idx = np.empty((reps, n), dtype=np.int64)
    idx[:, 0] = starts[:, 0]
    for t in range(1, n):
        idx[:, t] = np.where(new_block[:, t], starts[:, t], (idx[:, t - 1] + 1) % n)
    means: FloatArray = x[idx].mean(axis=1)
    return means


def lower_bound(
    values: Sequence[float],
    *,
    alpha: float = 0.05,
    block: float = 10.0,
    reps: int = 10_000,
    seed: int = 0,
) -> float:
    """`alpha`-kwantyl średnich bootstrapu stacjonarnego (dolna granica średniego wyniku)."""
    if not 0 < alpha < 1:
        raise ValueError("alpha w (0, 1)")
    means = stationary_bootstrap_means(values, block=block, reps=reps, seed=seed)
    return float(np.quantile(means, alpha))


def bootstrap_p_value(means: FloatArray) -> float:
    """Jednostronna wartość p hipotezy „średnia ≤ 0”: udział średnich bootstrapowych ≤ 0."""
    return float(np.mean(means <= 0))


def holm_levels(p_values: Sequence[float], alpha: float = 0.05) -> list[float]:
    """Poziom Holma dla każdej hipotezy (w kolejności wejścia): alpha / (m − ranga + 1),
    ranga po rosnącej wartości p (remis: kolejność wejścia)."""
    m = len(p_values)
    order = sorted(range(m), key=lambda i: (p_values[i], i))
    levels = [0.0] * m
    for rank, i in enumerate(order, start=1):
        levels[i] = alpha / (m - rank + 1)
    return levels


def holm_reject(p_values: Sequence[float], alpha: float = 0.05) -> list[bool]:
    """Procedura krokowa Holma: odrzucamy po kolei, dopóki p ≤ alpha / (m − i + 1)."""
    m = len(p_values)
    order = sorted(range(m), key=lambda i: (p_values[i], i))
    reject = [False] * m
    for rank, i in enumerate(order, start=1):
        if p_values[i] <= alpha / (m - rank + 1):
            reject[i] = True
        else:
            break
    return reject


@dataclass(slots=True)
class AdaptiveConformal:
    """ACI dla przedziałów kwantylowych; `window` ostatnich rozliczonych wyników niezgodności."""

    alpha: float = 0.2
    gamma: float = 0.005
    window: int = 2_000
    alpha_t: float = field(init=False)
    scores: deque[float] = field(init=False)

    def __post_init__(self) -> None:
        if not 0 < self.alpha < 1 or self.gamma < 0 or self.window < 1:
            raise ValueError("alpha w (0, 1), gamma ≥ 0, okno ≥ 1")
        self.alpha_t = self.alpha
        self.scores = deque(maxlen=self.window)

    def calibrate(self, lows: Sequence[float], highs: Sequence[float], ys: Sequence[float]) -> None:
        for lo, hi, y in zip(lows, highs, ys, strict=True):
            self.scores.append(max(lo - y, y - hi))

    def _q(self) -> float:
        n = len(self.scores)
        if n == 0:
            return math.inf
        level = min(max(1 - self.alpha_t, 0.0), 1.0)
        k = math.ceil((n + 1) * level)
        if k > n:
            return math.inf
        if k < 1:
            return -math.inf
        return float(np.sort(np.asarray(self.scores))[k - 1])

    def interval(self, low: float, high: float) -> tuple[float, float]:
        q = self._q()
        return low - q, high + q

    def settle(self, low: float, high: float, y: float) -> bool:
        """Rozliczony wynik: aktualizacja α_t (na przedziale wydanym przed wynikiem) i okna;
        zwraca, czy y był w przedziale."""
        lo, hi = self.interval(low, high)
        covered = lo <= y <= hi
        self.alpha_t += self.gamma * (self.alpha - (0.0 if covered else 1.0))
        self.scores.append(max(low - y, y - high))
        return covered
