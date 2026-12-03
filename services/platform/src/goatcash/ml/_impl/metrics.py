"""Metryki oceny modelu (roadmapa E8, zakres 7 ścieżki pracy: raport walk-forward).

Definicje jak w Forecast Ledger E7 (`goatcash.ledger`), żeby wyniki modelu i agentów były
porównywalne: Brier, log-loss z obcięciem ε = 1e-15 (−ln max(p, ε), −ln max(1 − p, ε)),
ECE na 10 koszykach o równej szerokości ([0; 0,1), …, [0,9; 1]), pinball
L_τ(r, q) = max(τ (r − q), (τ − 1)(r − q)), pokrycie przedziału domkniętego [lo, hi].
Do tego AUC (pole pod krzywą ROC) ze statystyki Manna-Whitneya z rangami średnimi przy
remisach. Brier, log-loss i ECE liczą funkcje Ledgera (`goatcash.ledger.api`, jedno źródło
definicji z E7; lista „Po G7p”, punkt 3); tu zostają AUC, pinball dla dowolnych poziomów
(model ma 7 kwantyli, Ledger zna 5 kontraktu) i pokrycie dowolnego przedziału.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
import numpy.typing as npt
from scipy.stats import (  # pyright: ignore[reportMissingTypeStubs]
    rankdata,  # pyright: ignore[reportUnknownVariableType]
)

from goatcash.ledger import api as ledger
from goatcash.ledger.api import ECE_EDGES, EXPERIMENTAL_ECE, LOG_LOSS_EPS, CalibrationBin

__all__ = [
    "BRIER_MARGIN",
    "ECE_EDGES",
    "EXPERIMENTAL_ECE",
    "LOG_LOSS_EPS",
    "CalibrationBin",
    "auc",
    "brier",
    "brier_advantage",
    "coverage",
    "ece",
    "ece_bins",
    "log_loss",
    "pinball",
]

FloatArray = npt.NDArray[np.float64]
# Różnica Briera mniejsza niż próg to „bez różnicy” (audyt E8, D4): w ścieżce pracy nie ma
# testu istotności (Diebold-Mariano: ścieżka produktu), a różnice rzędu 1e-4 przy N ok. 3600
# prognoz to szum. Próg nie jest testem istotności, tylko zabezpieczeniem przed ogłaszaniem
# przewagi z różnicy na czwartym miejscu po przecinku.
BRIER_MARGIN = 0.001


def _as_float(x: Sequence[float] | FloatArray) -> FloatArray:
    return np.asarray(x, dtype=np.float64)


def auc(scores: Sequence[float] | FloatArray, y: Sequence[int] | npt.NDArray[np.int8]) -> float:
    """AUC = P(s⁺ > s⁻) + ½ P(s⁺ = s⁻) (Mann-Whitney, rangi średnie); NaN bez obu klas."""
    s = _as_float(scores)
    labels = np.asarray(y, dtype=np.int64)
    n1 = int(labels.sum())
    n0 = int(labels.shape[0] - n1)
    if n1 == 0 or n0 == 0:
        return math.nan
    ranks = np.asarray(rankdata(s, method="average"), dtype=np.float64)  # pyright: ignore[reportUnknownArgumentType]
    r1 = math.fsum(ranks[labels == 1].tolist())
    return (r1 - n1 * (n1 + 1) / 2) / (n1 * n0)


def brier(p: FloatArray, y: npt.NDArray[np.int8]) -> float:
    """Średni Brier; wartość pojedynczej prognozy z Ledgera E7 (`ledger.brier`)."""
    terms = [ledger.brier(a, b) for a, b in zip(p.tolist(), y.tolist(), strict=True)]
    return math.fsum(terms) / len(terms)


def log_loss(p: FloatArray, y: npt.NDArray[np.int8]) -> float:
    """Średni log-loss; wartość pojedynczej prognozy z Ledgera E7 (`ledger.log_loss`, ε)."""
    terms = [ledger.log_loss(a, b) for a, b in zip(p.tolist(), y.tolist(), strict=True)]
    return math.fsum(terms) / len(terms)


def ece_bins(p: FloatArray) -> npt.NDArray[np.int64]:
    """Numer koszyka = liczba progów 0,1 … 0,9, które p osiąga (jak `ece_bin` w E7)."""
    return np.searchsorted(np.asarray(ECE_EDGES), p, side="right").astype(np.int64)


def ece(p: FloatArray, y: npt.NDArray[np.int8]) -> tuple[float, tuple[CalibrationBin, ...]]:
    """ECE = Σ_b (n_b / N) · |ȳ_b − p̄_b| i tabela koszyków: `ledger.ece` z E7."""
    return ledger.ece(p.tolist(), [int(v) for v in y.tolist()])


def pinball(q: FloatArray, r: FloatArray, levels: Sequence[float]) -> float:
    """Średnia strat kwantylowych po wierszach i poziomach (`q`: macierz n × len(levels))."""
    tau = np.asarray(levels, dtype=np.float64)[None, :]
    diff = r[:, None] - q
    losses = np.maximum(tau * diff, (tau - 1.0) * diff)
    return math.fsum(losses.ravel().tolist()) / losses.size


def coverage(lo: FloatArray, hi: FloatArray, r: FloatArray) -> float:
    """Odsetek wyników w przedziale domkniętym [lo, hi]."""
    inside = (r >= lo) & (r <= hi)
    return float(inside.sum()) / r.shape[0]


def brier_advantage(model: float, reference: float, margin: float = BRIER_MARGIN) -> bool:
    """Przewaga modelu tylko przy Brierze niższym od punktu odniesienia o co najmniej `margin`."""
    return math.isfinite(model) and math.isfinite(reference) and reference - model >= margin
