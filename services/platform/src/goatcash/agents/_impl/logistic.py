"""Regresja logistyczna (agent Trend, roadmapa E7: `p_up` przez kalibrowaną regresję).

Cechy standaryzowane (średnia i odchylenie z danych dopasowania), potem
p = σ(b + w · z), σ(x) = 1 / (1 + e^{−x}). Dopasowanie: scikit-learn (L-BFGS) minimalizuje
½ ‖w‖² + C · Σ log-loss (wyraz wolny b bez kary). Prognoza liczona tutaj z zapisanych
parametrów (bez obiektu scikit-learn), więc parametry da się zapisać w JSON i odtworzyć.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
from sklearn.linear_model import LogisticRegression  # pyright: ignore[reportMissingTypeStubs]

FloatArray = npt.NDArray[np.float64]
MIN_SAMPLES = 10


@dataclass(frozen=True, slots=True)
class LogisticModel:
    mean: tuple[float, ...]
    scale: tuple[float, ...]
    coef: tuple[float, ...]
    intercept: float
    n: int

    def logit(self, x: FloatArray) -> float:
        z = (x - np.asarray(self.mean)) / np.asarray(self.scale)
        return float(self.intercept + np.dot(np.asarray(self.coef), z))

    def predict(self, x: FloatArray) -> float:
        return sigmoid(self.logit(x))


def sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def fit_logistic(x: FloatArray, y: npt.NDArray[np.bool_], c: float) -> LogisticModel:
    if x.shape[0] != y.shape[0] or x.shape[0] < MIN_SAMPLES:
        raise ValueError("za mało danych do regresji logistycznej")
    if bool(np.all(y)) or not bool(np.any(y)):
        raise ValueError("etykiety jednej klasy")
    mean = np.mean(x, axis=0)
    scale = np.std(x, axis=0)
    scale = np.where(scale > 0, scale, 1.0)
    z = (x - mean) / scale
    model = LogisticRegression(C=c, solver="lbfgs", max_iter=1000, tol=1e-10)
    model.fit(z, y.astype(np.int64))  # pyright: ignore[reportUnknownMemberType]
    coef = np.asarray(model.coef_, dtype=np.float64)[0]  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    intercept = float(np.asarray(model.intercept_, dtype=np.float64)[0])  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    return LogisticModel(
        mean=tuple(float(v) for v in mean),
        scale=tuple(float(v) for v in scale),
        coef=tuple(float(v) for v in coef),
        intercept=intercept,
        n=int(x.shape[0]),
    )
