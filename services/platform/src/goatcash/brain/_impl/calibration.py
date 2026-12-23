"""Kalibracja prawdopodobieństw (Mózg AI, krok M3, karta M3 pkt 4): izotoniczna i Venn-Abers.

- **Izotoniczna:** algorytm PAV (łączenie sąsiednich bloków łamiących monotoniczność) na
  wynikach posortowanych po ocenie; równe oceny łączone w jeden punkt (średnia ważona).
  Przewidywanie: interpolacja liniowa między punktami, poza zakresem wartość skrajna
  (jak `IsotonicRegression(out_of_bounds="clip")`; G20c: zgodność do 1e-9).
- **Venn-Abers** (indukcyjny, IVAP; Vovk i Petej 2014): dla oceny testowej s dopasowanie
  izotoniczne na kalibracji z dopisanym (s, 0) daje p0, a z dopisanym (s, 1) daje p1;
  przedział [p0, p1] ma gwarancję poprawnej kalibracji, a jedna liczba to
  p1 / (1 − p0 + p1). Szerokość [p0, p1] mówi, ile danych stoi za oceną.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]


def _blocks(x: Sequence[float], y: Sequence[float]) -> tuple[list[float], list[float], list[float]]:
    """(unikalne oceny rosnąco, dopasowane wartości, wagi) po PAV."""
    if len(x) != len(y) or not x:
        raise ValueError("oceny i wyniki niepuste, tej samej długości")
    order = sorted(range(len(x)), key=lambda i: x[i])
    xs: list[float] = []
    sums: list[float] = []
    weights: list[float] = []
    for i in order:
        if xs and x[i] == xs[-1]:
            sums[-1] += y[i]
            weights[-1] += 1.0
        else:
            xs.append(float(x[i]))
            sums.append(float(y[i]))
            weights.append(1.0)
    # PAV na blokach (sumy i wagi), potem rozwinięcie na unikalne oceny
    stack_sum: list[float] = []
    stack_w: list[float] = []
    stack_len: list[int] = []
    for s, w in zip(sums, weights, strict=True):
        stack_sum.append(s)
        stack_w.append(w)
        stack_len.append(1)
        while len(stack_sum) > 1 and stack_sum[-2] / stack_w[-2] > stack_sum[-1] / stack_w[-1]:
            s2, w2, n2 = stack_sum.pop(), stack_w.pop(), stack_len.pop()
            stack_sum[-1] += s2
            stack_w[-1] += w2
            stack_len[-1] += n2
    fitted: list[float] = []
    for s, w, n in zip(stack_sum, stack_w, stack_len, strict=True):
        fitted += [s / w] * n
    return xs, fitted, weights


@dataclass(frozen=True, slots=True)
class Isotonic:
    x: tuple[float, ...]
    y: tuple[float, ...]

    @classmethod
    def fit(cls, scores: Sequence[float], outcomes: Sequence[float]) -> Isotonic:
        xs, fitted, _ = _blocks(scores, outcomes)
        return cls(tuple(xs), tuple(fitted))

    def predict(self, scores: Sequence[float] | FloatArray) -> FloatArray:
        out: FloatArray = np.interp(np.asarray(scores, dtype=float), self.x, self.y)
        return out


def _value_at(x: Sequence[float], y: Sequence[float], s: float) -> float:
    xs, fitted, _ = _blocks(x, y)
    return fitted[xs.index(s)]


@dataclass(frozen=True, slots=True)
class VennAbersCalibrator:
    scores: tuple[float, ...]
    labels: tuple[int, ...]

    @classmethod
    def fit(cls, scores: Sequence[float], labels: Sequence[int]) -> VennAbersCalibrator:
        if any(v not in (0, 1) for v in labels):
            raise ValueError("etykiety 0 albo 1")
        return cls(tuple(float(s) for s in scores), tuple(int(v) for v in labels))

    def interval(self, score: float) -> tuple[float, float]:
        x = [*self.scores, float(score)]
        p0 = _value_at(x, [*self.labels, 0], float(score))
        p1 = _value_at(x, [*self.labels, 1], float(score))
        return p0, p1

    def probability(self, score: float) -> float:
        p0, p1 = self.interval(score)
        return p1 / (1 - p0 + p1)
