"""k najbliższych sąsiadów (agent Historyczny, roadmapa E7): przegląd całej biblioteki.

Odległość euklidesowa liczona wprost (Σ (x − q)², bez rozwinięcia ‖x‖² − 2 x·q + ‖q‖², które
traci dokładność). Remisy odległości rozstrzyga klucz porządku podany przez wywołującego
(np. czas i para), więc wynik jest deterministyczny.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]


def squared_distances(library: FloatArray, query: FloatArray) -> FloatArray:
    return np.sum((library - query[None, :]) ** 2.0, axis=1)


def nearest(library: FloatArray, query: FloatArray, k: int, order_key: IntArray) -> IntArray:
    """Indeksy k najbliższych wierszy biblioteki, rosnąco po odległości, potem po kluczu."""
    if library.shape[0] == 0 or k <= 0:
        return np.empty(0, dtype=np.int64)
    d2 = squared_distances(library, query)
    ranked = np.lexsort((order_key, d2))
    return ranked[: min(k, int(library.shape[0]))].astype(np.int64)


def standardize(
    library: FloatArray, query: FloatArray
) -> tuple[FloatArray, FloatArray, npt.NDArray[np.bool_]]:
    """z-score cech statystykami biblioteki; cechy o zerowym rozrzucie są pomijane."""
    mean = np.mean(library, axis=0)
    std = np.std(library, axis=0)
    keep = std > 0
    lib = (library[:, keep] - mean[keep]) / std[keep]
    q = (query[keep] - mean[keep]) / std[keep]
    return lib, q, keep
