"""Ukryty model Markowa z emisją normalną (agent Reżim, roadmapa E7).

Stany s ∈ {0..S−1}, macierz przejść A (A_ij = P(s_{k+1} = j | s_k = i)), emisja
o_k | s_k = j ~ N(μ_j, Σ_j) (pełna macierz kowariancji). Obserwacje brakujące (maska) nie
niosą informacji: krok filtru wykonuje tylko przejście.

- Filtr (algorytm forward, „online”): π_0 = rozkład startowy, a dalej
  α_k ∝ (α_{k−1} A) ∘ b_k, Σ_j α_k(j) = 1, gdzie b_k(j) = N(o_k; μ_j, Σ_j).
  Wynik w chwili k zależy tylko od obserwacji 0..k (brak zaglądania w przyszłość).
- Dopasowanie: algorytm Bauma-Welcha (EM) na wielu sekwencjach naraz (wymiar par),
  kilka startów z ustalonymi ziarnami, wybór największej log-wiarygodności.
- Filtr agenta zaczyna od rozkładu stacjonarnego A (okno filtru zaczyna się w środku
  historii), jak filtr Hamiltona w statsmodels (niezależny wzorzec w testach).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]
BoolArray = npt.NDArray[np.bool_]
REG_COVAR = 1e-6
_OBS_NDIM = 3  # (T, P, d)


@dataclass(frozen=True, slots=True)
class GaussianHMM:
    startprob: FloatArray  # (S,)
    transmat: FloatArray  # (S, S)
    means: FloatArray  # (S, d)
    covars: FloatArray  # (S, d, d)

    @property
    def n_states(self) -> int:
        return int(self.startprob.shape[0])

    def log_emission(self, obs: FloatArray) -> FloatArray:
        """ln N(o; μ_j, Σ_j) dla obserwacji o kształcie (..., d) → (..., S)."""
        d = int(self.means.shape[1])
        out = np.empty((*obs.shape[:-1], self.n_states))
        for j in range(self.n_states):
            chol = np.linalg.cholesky(self.covars[j])
            diff = obs - self.means[j]
            flat: FloatArray = np.asarray(diff.reshape(-1, d).T, dtype=np.float64)
            solved: FloatArray = np.asarray(np.linalg.solve(chol, flat), dtype=np.float64)
            sol = solved.T.reshape(diff.shape)
            maha: FloatArray = np.sum(sol**2, axis=-1)
            logdet = 2.0 * float(np.sum(np.log(np.diag(chol))))
            out[..., j] = -0.5 * (d * math.log(2.0 * math.pi) + logdet + maha)
        return out

    def stationary(self) -> FloatArray:
        """Rozkład stacjonarny A: π A = π, Σ π = 1 (układ równań liniowych)."""
        s = self.n_states
        system = np.vstack([self.transmat.T - np.eye(s), np.ones((1, s))])
        rhs = np.zeros(s + 1)
        rhs[-1] = 1.0
        pi, *_ = np.linalg.lstsq(system, rhs, rcond=None)
        pi = np.clip(pi, 0.0, None)
        return pi / np.sum(pi)

    def filter(
        self, obs: FloatArray, mask: BoolArray, start: FloatArray | None = None
    ) -> FloatArray:
        """Prawdopodobieństwa filtrowane P(s_k | o_0..o_k) dla jednej sekwencji (T, S)."""
        return self.filter_batch(obs[:, None, :], mask[:, None], start)[:, 0, :]

    def filter_batch(
        self, obs: FloatArray, mask: BoolArray, start: FloatArray | None = None
    ) -> FloatArray:
        """Filtr dla wielu sekwencji naraz: obs (T, P, d), mask (T, P) → (T, P, S)."""
        alpha, _ = _forward(self, obs, mask, start)
        return alpha


def _forward(
    model: GaussianHMM, obs: FloatArray, mask: BoolArray, start: FloatArray | None
) -> tuple[FloatArray, FloatArray]:
    """Forward ze skalowaniem dla (T, P, d): α (T, P, S) i ln c_k (T, P)."""
    t_len, p_len = mask.shape
    logb = model.log_emission(np.where(mask[..., None], obs, model.means[0]))
    logb = np.where(mask[..., None], logb, 0.0)
    shift = np.max(logb, axis=-1, keepdims=True)
    b = np.exp(logb - shift)
    alpha = np.empty((t_len, p_len, model.n_states))
    logc = np.empty((t_len, p_len))
    prev: FloatArray = np.broadcast_to(
        model.startprob if start is None else start, (p_len, model.n_states)
    )
    for k in range(t_len):
        pred: FloatArray = prev if k == 0 else alpha[k - 1] @ model.transmat
        a: FloatArray = pred * b[k]
        c: FloatArray = np.sum(a, axis=-1)
        alpha[k] = a / c[:, None]
        logc[k] = np.log(c) + shift[k, :, 0]
        prev = alpha[k]
    return alpha, logc


def _backward(model: GaussianHMM, b: FloatArray, scale: FloatArray) -> FloatArray:
    t_len, p_len, s = b.shape
    beta = np.empty((t_len, p_len, s))
    beta[-1] = 1.0
    for k in range(t_len - 2, -1, -1):
        beta[k] = (b[k + 1] * beta[k + 1]) @ model.transmat.T / scale[k + 1][:, None]
    return beta


def log_likelihood(model: GaussianHMM, obs: FloatArray, mask: BoolArray) -> float:
    _, logc = _forward(model, obs, mask, None)
    return float(np.sum(logc))


def _em_step(model: GaussianHMM, obs: FloatArray, mask: BoolArray) -> tuple[GaussianHMM, float]:
    t_len, p_len, d = obs.shape
    s = model.n_states
    filled = np.where(mask[..., None], obs, model.means[0])
    logb = np.where(mask[..., None], model.log_emission(filled), 0.0)
    shift = np.max(logb, axis=-1, keepdims=True)
    b = np.exp(logb - shift)
    alpha = np.empty((t_len, p_len, s))
    scale = np.empty((t_len, p_len))
    for k in range(t_len):
        pred: FloatArray = (
            np.broadcast_to(model.startprob, (p_len, s))
            if k == 0
            else alpha[k - 1] @ model.transmat
        )
        a: FloatArray = pred * b[k]
        scale[k] = np.sum(a, axis=-1)
        alpha[k] = a / scale[k][:, None]
    beta = _backward(model, b, scale)
    ab: FloatArray = alpha * beta
    gamma: FloatArray = ab / np.sum(ab, axis=-1, keepdims=True)
    xi: FloatArray = np.zeros((s, s))
    for k in range(t_len - 1):
        num: FloatArray = (
            alpha[k][:, :, None] * model.transmat[None] * (b[k + 1] * beta[k + 1])[:, None, :]
        )
        scaled: FloatArray = num / scale[k + 1][:, None, None]
        xi = xi + scaled.sum(axis=0)
    loglik = float(np.sum(np.log(scale) + shift[..., 0]))
    first: FloatArray = gamma[0]
    start_sum: FloatArray = first.sum(axis=0)
    startprob: FloatArray = start_sum / np.sum(start_sum)
    transmat: FloatArray = xi / np.sum(xi, axis=1, keepdims=True)
    w = gamma * mask[..., None]
    wsum = np.sum(w, axis=(0, 1))
    means = np.einsum("tps,tpd->sd", w, filled) / wsum[:, None]
    covars = np.empty((s, d, d))
    for j in range(s):
        diff = filled - means[j]
        cov = np.einsum("tp,tpd,tpe->de", w[..., j], diff, diff) / wsum[j]
        covars[j] = cov + REG_COVAR * np.eye(d)
    return GaussianHMM(startprob, transmat, means, covars), loglik


def _init(
    obs: FloatArray, mask: BoolArray, n_states: int, seed: int | None, means0: FloatArray | None
) -> GaussianHMM:
    """Start EM: średnie podane (`means0`) albo wylosowane z obserwacji (ziarno `seed`)."""
    points = obs[mask]
    d = int(points.shape[1])
    if means0 is not None:
        means = np.asarray(means0, dtype=np.float64).copy()
    else:
        rng = np.random.default_rng(seed)
        pick = rng.choice(points.shape[0], size=n_states, replace=False)
        means = points[np.sort(pick)].copy()
    cov = np.cov(points.T).reshape(d, d) + REG_COVAR * np.eye(d)
    transmat = np.full((n_states, n_states), 0.1 / (n_states - 1))
    np.fill_diagonal(transmat, 0.9)
    return GaussianHMM(
        np.full(n_states, 1.0 / n_states), transmat, means, np.repeat(cov[None], n_states, 0)
    )


@dataclass(frozen=True, slots=True)
class FitResult:
    model: GaussianHMM
    loglik: float
    iterations: int
    converged: bool
    logliks: tuple[float, ...]  # przebieg najlepszego startu (EM nie zmniejsza wiarygodności)


def fit_hmm(  # noqa: PLR0913 (parametry EM)
    obs: FloatArray,
    mask: BoolArray,
    n_states: int,
    *,
    seeds: tuple[int, ...] = (0, 1, 2),
    max_iter: int = 200,
    tol: float = 1e-6,
    init_means: FloatArray | None = None,
) -> FitResult:
    """Baum-Welch na sekwencjach (T, P, d) z maską obserwacji (T, P).

    Starty: `init_means` (jeśli podane, np. prototypy reżimów) i po jednym na ziarno; wynik
    = start o największej log-wiarygodności (remis: pierwszy).
    """
    if obs.ndim != _OBS_NDIM or mask.shape != obs.shape[:2]:
        raise ValueError("obs (T, P, d) i mask (T, P)")
    if int(np.sum(mask)) < 10 * n_states:
        raise ValueError("za mało obserwacji do dopasowania HMM")
    best: FitResult | None = None
    starts: list[tuple[int | None, FloatArray | None]] = [(seed, None) for seed in seeds]
    if init_means is not None:
        starts.insert(0, (None, init_means))
    for seed, means0 in starts:
        model = _init(obs, mask, n_states, seed, means0)
        history: list[float] = []
        converged = False
        for _ in range(max_iter):
            candidate, loglik = _em_step(model, obs, mask)
            history.append(loglik)
            model = candidate
            if len(history) > 1 and abs(history[-1] - history[-2]) < tol * max(1.0, abs(loglik)):
                converged = True
                break
        final = log_likelihood(model, obs, mask)
        result = FitResult(model, final, len(history), converged, (*history, final))
        if best is None or result.loglik > best.loglik:
            best = result
    if best is None:  # pragma: no cover (seeds nie są puste)
        raise ValueError("brak ziaren startowych")
    return best


def permute(model: GaussianHMM, order: list[int]) -> GaussianHMM:
    """Model z przenumerowanymi stanami: nowy stan i = stary stan order[i]."""
    idx = np.asarray(order)
    return GaussianHMM(
        model.startprob[idx],
        model.transmat[np.ix_(idx, idx)],
        model.means[idx],
        model.covars[idx],
    )
