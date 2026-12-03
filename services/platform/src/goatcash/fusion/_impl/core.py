"""Matematyka fuzji (roadmapa E9, ścieżka pracy, punkty 2–3; decyzje właściciela 03.12.2026).

**Rdzeń fuzji (P2):** pula logarytmiczna z wagami nieujemnymi, bez wyrazu wolnego,
    z(x) = Σ_a w_a · logit(p_a),   rdzeń = σ(z),   w_a ≥ 0,
czyli regresja logistyczna na logitach `p_up` agentów (wybranych regułą P1). Agent bez
aktualnego dowodu nie ma składnika (jak logit 0,5 = 0). Brak wyrazu wolnego i wagi ≥ 0 dają
właściwości G9p: zgodni agenci (wszyscy powyżej 0,5) → rdzeń powyżej 0,5; agent z wagą 0 nie
zmienia wyniku. Dopasowanie: minimum średniego log-loss na [0, W_MAX]^k (L-BFGS-B).

**Kalibracja (P2):** regresja izotoniczna rdzenia na osobnym fragmencie (`goatcash.ml.api.
Isotonic`, ta sama co w E8), wynik obcięty do [0,01; 0,99] (jak `ml_forecaster`). Kalibracja
jest monotoniczna, ale może przesunąć wynik przez 0,5 (częstość bazowa ≠ 0,5), więc
właściwość „ta sama strona” dotyczy rdzenia (interpretacja zapisana w karcie E9).

**Niezgoda (P6):** dla `p_up` agentów (bez punktów odniesienia) rozrzut = odchylenie
standardowe populacyjne, entropia = dywergencja Jensena-Shannona rozkładów Bernoulliego
JS = H(p̄) − (1/n) Σ H(p_i) w bitach, H(p) = −p log₂ p − (1 − p) log₂(1 − p), 0 · log 0 = 0.

**Kwantyle oceny (P6):** mediana ważona każdego z 5 kwantyli kontraktu po agentach z kwantylami
(dolna mediana ważona: najmniejsza wartość v, dla której suma wag wartości ≤ v jest ≥ połowie
sumy wag), potem korekta conformal przedziałów q25–q75 (α = 0,5) i q05–q95 (α = 0,1) jak w E8
(CQR) i porządkowanie.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
from scipy.optimize import (  # pyright: ignore[reportMissingTypeStubs]
    minimize,  # pyright: ignore[reportUnknownVariableType]
)

from goatcash.ml.api import P_MAX, P_MIN, Isotonic

FloatArray = npt.NDArray[np.float64]
Quantiles5 = tuple[float, float, float, float, float]

LOGIT_EPS = 1e-6  # p obcięte do [ε, 1 − ε] przed logitem (dowody agentów są w (0, 1))
W_MAX = 10.0
# Przedziały korekty conformal na 5 kwantylach kontraktu: (indeks dolny, górny, α).
INTERVALS: tuple[tuple[int, int, float], ...] = ((1, 3, 0.5), (0, 4, 0.1))
INTERVAL_KEYS: tuple[str, ...] = ("q25-q75", "q05-q95")


def sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def logit(p: float) -> float:
    q = min(max(p, LOGIT_EPS), 1.0 - LOGIT_EPS)
    return math.log(q / (1.0 - q))


def pool_logit(ps: Mapping[str, float], weights: Mapping[str, float]) -> float:
    """z = Σ w_a logit(p_a) po agentach z wagą, które mają `p_up` (pozostali bez składnika)."""
    return math.fsum(w * logit(ps[a]) for a, w in sorted(weights.items()) if a in ps)


def pool(ps: Mapping[str, float], weights: Mapping[str, float]) -> float:
    """Rdzeń fuzji σ(Σ w_a logit p_a); bez agentów z wagą: 0,5."""
    return sigmoid(pool_logit(ps, weights))


def fit_pool(z: FloatArray, y: npt.NDArray[np.int8]) -> tuple[float, ...]:
    """Wagi w ≥ 0 minimalizujące średni log-loss σ(z·w) (kolumny z = logity agentów)."""
    n, k = z.shape
    if n == 0 or k == 0:
        raise ValueError("pusty zbiór do dopasowania fuzji")
    s = 2.0 * y.astype(np.float64) - 1.0

    def objective(w: FloatArray) -> tuple[float, FloatArray]:
        t = s * (z @ w)
        loss = float(np.mean(np.logaddexp(0.0, -t)))
        grad = -(z.T @ (s / (1.0 + np.exp(t)))) / n
        return loss, grad

    res = minimize(  # pyright: ignore[reportUnknownVariableType]
        objective,
        np.zeros(k),
        jac=True,
        method="L-BFGS-B",
        bounds=[(0.0, W_MAX)] * k,
        options={"maxiter": 2000, "ftol": 1e-15, "gtol": 1e-12},
    )
    w: FloatArray = np.asarray(res.x, dtype=np.float64)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    return tuple(float(v) for v in np.clip(w, 0.0, W_MAX))


def mean_log_loss(z: FloatArray, y: npt.NDArray[np.int8], w: Sequence[float]) -> float:
    s = 2.0 * y.astype(np.float64) - 1.0
    return float(np.mean(np.logaddexp(0.0, -s * (z @ np.asarray(w, dtype=np.float64)))))


@dataclass(frozen=True, slots=True)
class FusionModel:
    """Rdzeń (wagi) i kalibracja izotoniczna (progi x, y); `predict` = wynik końcowy."""

    weights: Mapping[str, float]
    iso_x: tuple[float, ...]
    iso_y: tuple[float, ...]

    def core(self, ps: Mapping[str, float]) -> float:
        return pool(ps, self.weights)

    def calibrate(self, core: float) -> float:
        value = float(np.interp(core, np.asarray(self.iso_x), np.asarray(self.iso_y)))
        return min(max(value, P_MIN), P_MAX)

    def predict(self, ps: Mapping[str, float]) -> float:
        return self.calibrate(self.core(ps))


def fit_calibration(core: Sequence[float], y: Sequence[int]) -> tuple[tuple[float, ...], ...]:
    """Progi kalibracji izotonicznej (x, y) rdzenia na fragmencie kalibracji."""
    if not core:
        raise ValueError("pusty fragment kalibracji fuzji")
    iso = Isotonic.fit(np.asarray(core, dtype=np.float64), np.asarray(y, dtype=np.int8))
    return tuple(float(v) for v in iso.x), tuple(float(v) for v in iso.y)


# ---------------------------------------------------------------- niezgoda


def binary_entropy(p: float) -> float:
    return math.fsum(-v * math.log2(v) for v in (p, 1.0 - p) if v > 0.0)


@dataclass(frozen=True, slots=True)
class Disagreement:
    n: int
    spread: float  # odchylenie standardowe populacyjne p_up
    js: float  # dywergencja Jensena-Shannona (bity), 0 = pełna zgodność


def disagreement(ps: Sequence[float]) -> Disagreement | None:
    """Niezgoda co najmniej dwóch agentów; None przy mniej niż dwóch `p_up`."""
    n = len(ps)
    if n < 2:  # noqa: PLR2004 (niezgoda wymaga dwóch agentów)
        return None
    mean = math.fsum(ps) / n
    spread = math.sqrt(math.fsum((p - mean) ** 2 for p in ps) / n)
    js = binary_entropy(mean) - math.fsum(binary_entropy(p) for p in ps) / n
    return Disagreement(n, spread, max(js, 0.0))


# ---------------------------------------------------------------- kwantyle


def weighted_median(values: Sequence[float], weights: Sequence[float]) -> float:
    """Dolna mediana ważona (wagi > 0); remisy wartości bez znaczenia dla wyniku."""
    items = sorted((v, w) for v, w in zip(values, weights, strict=True) if w > 0.0)
    if not items:
        raise ValueError("mediana ważona bez dodatnich wag")
    total = math.fsum(w for _, w in items)
    acc: list[float] = []
    for v, w in items:
        acc.append(w)
        if 2.0 * math.fsum(acc) >= total:
            return v
    return items[-1][0]  # pragma: no cover (suma wag osiąga całość)


def median_quantiles(
    quantiles: Mapping[str, Quantiles5], weights: Mapping[str, float]
) -> Quantiles5 | None:
    """Mediana ważona każdego poziomu po agentach z wagą > 0, którzy mają kwantyle."""
    agents = [a for a in sorted(quantiles) if weights.get(a, 0.0) > 0.0]
    if not agents:
        return None
    w = [weights[a] for a in agents]
    out = [weighted_median([quantiles[a][i] for a in agents], w) for i in range(5)]
    return (out[0], out[1], out[2], out[3], out[4])


def apply_offsets(q: Quantiles5, offsets: Mapping[str, float]) -> Quantiles5:
    """Korekta conformal: przedział [lo − Q, hi + Q] dla q25–q75 i q05–q95, potem sortowanie."""
    out = list(q)
    for (lo, hi, _), key in zip(INTERVALS, INTERVAL_KEYS, strict=True):
        out[lo] -= offsets[key]
        out[hi] += offsets[key]
    s = sorted(out)
    return (s[0], s[1], s[2], s[3], s[4])
