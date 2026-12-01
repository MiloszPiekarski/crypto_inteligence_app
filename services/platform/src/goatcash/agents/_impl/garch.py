"""GARCH(1,1) i EWMA dla zwrotów godzinowych (agent Ryzyko i zmienność, roadmapa E7).

Model (średnia zero, rozkład normalny w funkcji wiarygodności, czyli QMLE):

    r_t = σ_t · z_t,   σ²_t = ω + α · r²_{t−1} + β · σ²_{t−1},   ω > 0, α, β ≥ 0, α + β < 1.

Start rekurencji jak w pakiecie `arch` (niezależny wzorzec w testach): σ²_0 = ω + (α + β) · b,
gdzie b („backcast”) to średnia ważona r² z pierwszych min(75, n) obserwacji z wagami
0,94^i (znormalizowanymi). Parametry: maksimum log-wiarygodności
L = −½ Σ (ln 2π + ln σ²_t + r²_t / σ²_t) (SLSQP ze scipy z gradientem analitycznym, start
z najlepszego punktu siatki), liczone na zwrotach podzielonych przez ich odchylenie
standardowe (stabilność numeryczna),
potem przeskalowane z powrotem (ω · s², b · s²).

Prognoza wariancji na h godzin naprzód (h ≥ 1) po ostatniej obserwacji r_n:
σ²_{n+1} = ω + α r²_n + β σ²_n, a dalej σ²_{n+h} = σ̄² + (α + β)^{h−1} (σ²_{n+1} − σ̄²),
σ̄² = ω / (1 − α − β). Wariancja zwrotu 24 h (suma 24 zwrotów godzinowych o zerowej
średniej, nieskorelowanych) = Σ_{h=1..24} σ²_{n+h}.

EWMA (RiskMetrics): σ²_t = λ σ²_{t−1} + (1 − λ) r²_{t−1}, σ²_0 = b; wariancja 24 h = 24 · σ²_{n+1}.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.optimize import (  # pyright: ignore[reportMissingTypeStubs]
    minimize,  # pyright: ignore[reportUnknownVariableType]
)
from scipy.signal import (  # pyright: ignore[reportMissingTypeStubs]
    lfilter as _lfilter,  # pyright: ignore[reportUnknownVariableType]
)

from goatcash.agents._impl.panel import FloatArray

BACKCAST_TAU = 75
BACKCAST_DECAY = 0.94
PERSISTENCE_MAX = 0.9999
MIN_OBS = 100
# Punkty startowe (α, β): jak w arch, siatka typowych wartości dla danych finansowych.
_STARTS: tuple[tuple[float, float], ...] = (
    (0.05, 0.90),
    (0.10, 0.85),
    (0.03, 0.95),
    (0.15, 0.70),
    (0.20, 0.50),
)


def lfilter(
    b: list[float], a: list[float], x: FloatArray, zi: FloatArray
) -> tuple[FloatArray, None]:
    """y_t = (Σ b_k x_{t−k} − Σ_{k≥1} a_k y_{t−k}) / a_0 ze stanem początkowym `zi` (scipy)."""
    y, _ = _lfilter(b, a, x, zi=zi)  # pyright: ignore[reportUnknownVariableType]
    return np.asarray(y, dtype=np.float64), None


def backcast(r: FloatArray) -> float:
    """Wartość startowa rekurencji: średnia ważona r² (wagi 0,94^i, pierwsze 75 obserwacji)."""
    tau = min(BACKCAST_TAU, int(r.shape[0]))
    w = BACKCAST_DECAY ** np.arange(tau)
    w = w / np.sum(w)
    return float(np.sum((r[:tau] ** 2.0) * w))


def garch_variance(
    r: FloatArray, omega: float, alpha: float, beta: float, backcast_value: float
) -> FloatArray:
    """σ²_t dla t = 0..n−1 (σ²_0 z backcastu), filtr liniowy y_t = x_t + β y_{t−1}."""
    lagged = np.empty_like(r)
    lagged[0] = backcast_value
    lagged[1:] = r[:-1] ** 2.0
    x = omega + alpha * lagged
    # y_0 = x_0 + β · b  (σ²_{−1} zastąpione backcastem, jak w arch).
    zi = np.array([beta * backcast_value])
    y, _ = lfilter([1.0], [1.0, -beta], x, zi=zi)
    return np.asarray(y, dtype=np.float64)


def garch_loglik(
    r: FloatArray, omega: float, alpha: float, beta: float, backcast_value: float
) -> float:
    s2 = garch_variance(r, omega, alpha, beta, backcast_value)
    terms: FloatArray = np.log(2.0 * math.pi) + np.log(s2) + r**2.0 / s2
    return float(-0.5 * np.sum(terms))


def garch_nll_grad(r: FloatArray, theta: FloatArray, bc: float) -> tuple[float, FloatArray]:
    """Ujemna log-wiarygodność i jej gradient względem (ω, α, β).

    Pochodne σ²_t też spełniają rekurencję liniową (filtr jak σ²):
    ∂σ²_t/∂ω = 1 + β ∂σ²_{t−1}/∂ω, ∂σ²_t/∂α = r²_{t−1} + β ∂σ²_{t−1}/∂α,
    ∂σ²_t/∂β = σ²_{t−1} + β ∂σ²_{t−1}/∂β (dla t = 0: r²_{−1} = σ²_{−1} = backcast).
    ∂(−L)/∂θ = ½ Σ (1/σ²_t − r²_t/σ⁴_t) ∂σ²_t/∂θ.
    """
    omega, alpha, beta = float(theta[0]), float(theta[1]), float(theta[2])
    s2 = garch_variance(r, omega, alpha, beta, bc)
    if not np.all(s2 > 0):
        return 1e300, np.zeros(3)
    terms: FloatArray = np.log(2.0 * math.pi) + np.log(s2) + r**2.0 / s2
    nll = float(0.5 * np.sum(terms))
    lag_r2 = np.empty_like(r)
    lag_r2[0] = bc
    lag_r2[1:] = r[:-1] ** 2.0
    lag_s2 = np.empty_like(r)
    lag_s2[0] = bc
    lag_s2[1:] = s2[:-1]
    a = [1.0, -beta]
    d_omega, _ = lfilter([1.0], a, np.ones_like(r), zi=np.array([0.0]))
    d_alpha, _ = lfilter([1.0], a, lag_r2, zi=np.array([0.0]))
    d_beta, _ = lfilter([1.0], a, lag_s2, zi=np.array([0.0]))
    w = 0.5 * (1.0 / s2 - r**2.0 / s2**2.0)
    g = np.array([np.dot(w, d_omega), np.dot(w, d_alpha), np.dot(w, d_beta)], dtype=np.float64)
    return nll, g


@dataclass(frozen=True, slots=True)
class GarchFit:
    omega: float
    alpha: float
    beta: float
    backcast: float
    loglik: float
    converged: bool
    nobs: int

    @property
    def persistence(self) -> float:
        return self.alpha + self.beta

    @property
    def stationary(self) -> bool:
        return self.omega > 0 and self.persistence < PERSISTENCE_MAX

    def variance(self, r: FloatArray) -> FloatArray:
        return garch_variance(r, self.omega, self.alpha, self.beta, self.backcast)

    def next_variance(self, r: FloatArray) -> float:
        """σ²_{n+1}: wariancja pierwszej godziny po ostatniej obserwacji."""
        s2 = self.variance(r)
        return float(self.omega + self.alpha * r[-1] ** 2.0 + self.beta * s2[-1])

    def horizon_variance(self, r: FloatArray, hours: int) -> float:
        """Σ_{h=1..hours} σ²_{n+h} (wariancja sumy zwrotów godzinowych w horyzoncie)."""
        first = self.next_variance(r)
        p = self.persistence
        if not self.stationary:
            return first * hours
        long_run = self.omega / (1.0 - p)
        powers = p ** np.arange(hours)
        return float(np.sum(long_run + powers * (first - long_run)))


def fit_garch(r: FloatArray) -> GarchFit:
    """QMLE GARCH(1,1) ze średnią zero (r: zwroty bez NaN, co najmniej 100 obserwacji)."""
    n = int(r.shape[0])
    if n < MIN_OBS or not np.all(np.isfinite(r)):
        raise ValueError("GARCH wymaga ≥ 100 skończonych obserwacji")
    scale = float(np.std(r))
    if not scale > 0:
        raise ValueError("zerowa zmienność zwrotów")
    rs = r / scale
    bc = backcast(rs)
    var = float(np.var(rs))

    def nll(theta: FloatArray) -> float:
        return garch_nll_grad(rs, theta, bc)[0]

    def grad(theta: FloatArray) -> FloatArray:
        return garch_nll_grad(rs, theta, bc)[1]

    bounds = [(1e-8 * var, 10.0 * var), (0.0, 1.0), (0.0, 1.0)]

    def persistence_room(t: FloatArray) -> float:
        return PERSISTENCE_MAX - float(t[1]) - float(t[2])

    constraints: list[dict[str, object]] = [{"type": "ineq", "fun": persistence_room}]
    # Jak w arch: start z punktu siatki o najmniejszej −L, potem jedna optymalizacja.
    starts = [np.array([var * (1.0 - a0 - b0), a0, b0]) for a0, b0 in _STARTS]
    x0 = min(starts, key=nll)
    res = minimize(  # pyright: ignore[reportUnknownVariableType]
        nll,
        x0,
        jac=grad,
        method="SLSQP",
        bounds=bounds,
        constraints=constraints,
        options={"maxiter": 500, "ftol": 1e-12},
    )
    best: tuple[float, FloatArray, bool] = (
        float(res.fun),  # pyright: ignore[reportUnknownArgumentType, reportUnknownMemberType]
        np.asarray(res.x, dtype=np.float64),  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
        bool(res.success),  # pyright: ignore[reportUnknownArgumentType, reportUnknownMemberType]
    )
    omega_s, alpha, beta = (float(v) for v in best[1])
    omega = omega_s * scale**2
    bc_r = bc * scale**2
    return GarchFit(
        omega=omega,
        alpha=alpha,
        beta=beta,
        backcast=bc_r,
        loglik=garch_loglik(r, omega, alpha, beta, bc_r),
        converged=best[2],
        nobs=n,
    )


def ewma_variance(r: FloatArray, lam: float) -> FloatArray:
    """σ²_t EWMA (RiskMetrics), σ²_0 = backcast; t = 0..n−1."""
    bc = backcast(r)
    lagged = np.empty_like(r)
    lagged[0] = bc
    lagged[1:] = r[:-1] ** 2.0
    zi = np.array([lam * bc])
    y, _ = lfilter([1.0 - lam], [1.0, -lam], lagged, zi=zi)
    return np.asarray(y, dtype=np.float64)


def ewma_next_variance(r: FloatArray, lam: float) -> float:
    s2 = ewma_variance(r, lam)
    return float(lam * s2[-1] + (1.0 - lam) * r[-1] ** 2.0)
