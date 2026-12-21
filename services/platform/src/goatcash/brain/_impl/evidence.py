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
from statistics import NormalDist

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]
_NORMAL = NormalDist()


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


# Decyzja M53: rodzinny próg błędu dowodu α = 0,005 (Holm po podzbiorach rodzina × reżim ×
# koszyk). Przy α = 0,05 (samo W1) symulacja zasady 8 dawała ok. 1% przebiegów szumu z fałszywą
# kartą A/B; przy 0,005: 0/300, a przewaga +0,3 R przy n = 500 wykrywana w ok. 94%. Warunek W1
# (5. percentyl > 0) jest przez to spełniony z naddatkiem.
FAMILY_ALPHA = 0.005


@dataclass(frozen=True, slots=True)
class FamilyEvidence:
    n: int
    mean_r: float
    shrunk_r: float
    sd_boot: float  # odchylenie średniej z bootstrapu stacjonarnego (autokorelacja, grube ogony)
    p_value: float  # jednostronna, hipoteza „średnia ≤ 0” (przybliżenie normalne)
    level: float  # poziom po korekcie Holma
    lower_r: float  # dolna granica na poziomie `level` (A/B tylko, gdy > 0)


def families_evidence(  # noqa: PLR0913
    series: Sequence[Sequence[float]],
    *,
    alpha: float = FAMILY_ALPHA,
    block: float = 10.0,
    reps: int = 2_000,
    seed: int = 0,
    prior_n: float = 30.0,
) -> list[FamilyEvidence]:
    """Dowód dla m podzbiorów naraz (M17): odchylenie średniej z bootstrapu stacjonarnego,
    wartość p i dolna granica z przybliżenia normalnego (kwantyl empiryczny przy poziomach
    rzędu 0,001 wymagałby setek tysięcy prób), poziomy Holma."""
    stats: list[tuple[float, float, float]] = []
    for i, s in enumerate(series):
        boot = stationary_bootstrap_means(s, block=block, reps=reps, seed=seed + i)
        mean = math.fsum(s) / len(s)
        sd = float(boot.std(ddof=1))
        p = (0.0 if mean > 0 else 1.0) if sd == 0 else 1 - _NORMAL.cdf(mean / sd)
        stats.append((mean, sd, p))
    levels = holm_levels([p for *_, p in stats], alpha)
    return [
        FamilyEvidence(
            n=len(s),
            mean_r=mean,
            shrunk_r=shrunk_mean(s, prior_n),
            sd_boot=sd,
            p_value=p,
            level=lv,
            lower_r=mean - _NORMAL.inv_cdf(1 - lv) * sd,
        )
        for s, (mean, sd, p), lv in zip(series, stats, levels, strict=True)
    ]


def difference_lower_bound(  # noqa: PLR0913
    values: Sequence[float],
    chosen: Sequence[bool],
    *,
    alpha: float = FAMILY_ALPHA,
    block: float = 10.0,
    reps: int = 2_000,
    seed: int = 0,
) -> tuple[float, float, float]:
    """(różnica średnich „wybrane − wszystkie”, odchylenie z bootstrapu, dolna granica) dla
    G20c („z ML − bez ML”). Te same próby bootstrapu stacjonarnego dla obu średnich (pary),
    dolna granica z przybliżenia normalnego na poziomie `alpha`."""
    x = np.asarray(values, dtype=float)
    m = np.asarray(chosen, dtype=bool)
    n = x.size
    if n == 0 or m.size != n or not m.any():
        raise ValueError("puste wyniki albo brak wybranych")
    rng = np.random.default_rng(seed)
    p = 1.0 / block
    starts = rng.integers(0, n, size=(reps, n))
    new_block = rng.random(size=(reps, n)) < p
    new_block[:, 0] = True
    idx = np.empty((reps, n), dtype=np.int64)
    idx[:, 0] = starts[:, 0]
    for t in range(1, n):
        idx[:, t] = np.where(new_block[:, t], starts[:, t], (idx[:, t - 1] + 1) % n)
    xs, ms = x[idx], m[idx]
    counts = ms.sum(axis=1)
    sel = np.where(counts > 0, (xs * ms).sum(axis=1) / np.maximum(counts, 1), np.nan)
    diffs = sel - xs.mean(axis=1)
    diffs = diffs[~np.isnan(diffs)]
    diff = float(x[m].mean() - x.mean())
    sd = float(diffs.std(ddof=1))
    return diff, sd, diff - _NORMAL.inv_cdf(1 - alpha) * sd
