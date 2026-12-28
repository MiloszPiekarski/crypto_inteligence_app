"""Filtr Kalmana „uczciwej wartości” i estymator procesu Ornsteina-Uhlenbecka (E7 pełne).

**Filtr Kalmana (model poziomu lokalnego, agent Trend):** stan x_t (logarytm uczciwej ceny)
błądzi losowo, obserwacja y_t = ln close_t ma szum:

    x_t = x_{t−1} + w_t,  w_t ~ N(0, Q);   y_t = x_t + v_t,  v_t ~ N(0, R).

Predykcja: x⁻ = x̂_{t−1}, P⁻ = P_{t−1} + Q. Aktualizacja: K = P⁻ / (P⁻ + R),
x̂_t = x⁻ + K (y_t − x⁻), P_t = (1 − K) P⁻ (roadmapa E7, „Modele ilościowe”). Wzmocnienie
zależy tylko od stosunku λ = Q / R, więc filtr liczymy w jednostkach R = 1; przy braku świecy
(NaN) jest tylko predykcja. Start: x̂ = pierwsza obserwacja, P = R (rozproszony start
skraca się do jednej obserwacji). Filtr jest przyczynowy: wartość w wierszu t zależy tylko od
wierszy ≤ t, więc panel obcięty do t daje te same liczby (test point-in-time).

**Ornstein-Uhlenbeck (agent Mean Reversion):** dyskretny OU to AR(1):
y_{t+1} = a + b y_t + e_t, b = e^{−κ}, μ = a / (1 − b), półokres ln 2 / κ. Estymacja MNK
(regresja y_{t+1} na y_t na parach kolejnych godzin bez luk), statystyka t = (b − 1) / se(b)
(test Dickeya-Fullera bez trendu; wartość krytyczna z hiperparametrów agenta).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from goatcash.agents._impl.panel import FloatArray


@dataclass(frozen=True, slots=True)
class KalmanPath:
    """Wynik filtru dla całego szeregu (NaN przed pierwszą obserwacją i w lukach)."""

    level: FloatArray  # x̂_t (logarytm uczciwej ceny po aktualizacji)
    gain: FloatArray  # K_t (NaN w lukach: brak aktualizacji)
    variance: FloatArray  # P_t w jednostkach R


def local_level_filter(y: FloatArray, q_over_r: float) -> KalmanPath:
    """Filtr Kalmana poziomu lokalnego na szeregu y (NaN = brak obserwacji)."""
    if not q_over_r > 0:
        raise ValueError("Q / R musi być dodatnie")
    n = int(y.shape[0])
    level = np.full(n, math.nan)
    gain = np.full(n, math.nan)
    variance = np.full(n, math.nan)
    x = math.nan
    p = math.nan
    values = y.tolist()
    for t in range(n):
        obs = values[t]
        finite = math.isfinite(obs)
        if math.isnan(x):  # jeszcze bez stanu
            if finite:
                x, p = obs, 1.0
                level[t], gain[t], variance[t] = x, 1.0, p
            continue
        p_prior = p + q_over_r
        if not finite:
            p = p_prior
            level[t], variance[t] = x, p
            continue
        k = p_prior / (p_prior + 1.0)
        x += k * (obs - x)
        p = (1.0 - k) * p_prior
        level[t], gain[t], variance[t] = x, k, p
    return KalmanPath(level, gain, variance)


def steady_state_gain(q_over_r: float) -> float:
    """Graniczne wzmocnienie K (rozwiązanie P = (P + λ) / (P + λ + 1), R = 1)."""
    lam = q_over_r
    p_prior = (lam + math.sqrt(lam * lam + 4.0 * lam)) / 2.0
    return p_prior / (p_prior + 1.0)


@dataclass(frozen=True, slots=True)
class OuFit:
    a: float
    b: float
    se_b: float
    sigma_e: float  # odchylenie reszt AR(1) (na godzinę)
    n: int

    @property
    def kappa(self) -> float:
        """Szybkość powrotu na godzinę (−ln b; inf, gdy b ≤ 0; ≤ 0, gdy b ≥ 1)."""
        return math.inf if self.b <= 0 else -math.log(self.b)

    @property
    def half_life(self) -> float:
        """Półokres w godzinach (inf, gdy brak powrotu)."""
        k = self.kappa
        return math.log(2.0) / k if k > 0 else math.inf

    @property
    def mean(self) -> float:
        return self.a / (1.0 - self.b) if self.b != 1.0 else math.nan

    @property
    def t_stat(self) -> float:
        return (self.b - 1.0) / self.se_b if self.se_b > 0 else math.nan

    def forecast(self, y: float, steps: int) -> tuple[float, float]:
        """(oczekiwana zmiana y w `steps` krokach, odchylenie y_{t+steps} | y_t)."""
        bs = self.b**steps
        change = (self.mean - y) * (1.0 - bs)
        var = self.sigma_e**2 * (1.0 - bs * bs) / (1.0 - self.b * self.b)
        return change, math.sqrt(var)


def fit_ou(y: FloatArray) -> OuFit:
    """AR(1) MNK na parach (y_t, y_{t+1}) obu skończonych (luka przerywa parę)."""
    x0, x1 = y[:-1], y[1:]
    ok = np.isfinite(x0) & np.isfinite(x1)
    x0, x1 = x0[ok], x1[ok]
    n = int(x0.shape[0])
    if n < 3:  # noqa: PLR2004 (MNK z dwoma parametrami i wariancją reszt)
        raise ValueError("za mało par do AR(1)")
    m0 = float(np.mean(x0))
    m1 = float(np.mean(x1))
    d0 = x0 - m0
    sxx = float(np.dot(d0, d0))
    if not sxx > 0:
        raise ValueError("stały szereg")
    b = float(np.dot(d0, x1 - m1)) / sxx
    a = m1 - b * m0
    resid = x1 - a - b * x0
    s2 = float(np.dot(resid, resid)) / (n - 2)
    return OuFit(a=a, b=b, se_b=math.sqrt(s2 / sxx), sigma_e=math.sqrt(s2), n=n)
