"""Detektor nowości (Mózg AI, krok M3, karta M3 pkt 4): czy sytuacja jest znana modelom.

Dwa składniki, każdy z połową budżetu fałszywych alarmów `false_rate` (próg = kwantyl na
danych treningowych), sytuacja jest nowa, gdy którykolwiek przekroczy próg:

- Isolation Forest (scikit-learn): nietypowe kombinacje cech;
- maksimum odpornego z-score po cechach (mediana i MAD z treningu): skrajna wartość jednej
  cechy. Sam Isolation Forest w 8 wymiarach wykrywał przesunięcie o 5σ w jednej cesze tylko
  w ok. 12% przypadków (drzewo rzadko losuje tę cechę), a G20c wymaga ≥ 95% (decyzja M52).

Karta decyzji pokazuje „znana sytuacja: tak / nie”; nowa sytuacja nie dostaje klasy A
(tabela klas w konfiguracji, M3 pkt 5).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt
from sklearn.ensemble import IsolationForest  # pyright: ignore[reportMissingTypeStubs]

FloatArray = npt.NDArray[np.float64]
MAD_TO_SIGMA = 1.4826


@dataclass(slots=True)
class NoveltyDetector:
    false_rate: float = 0.02
    trees: int = 200
    seed: int = 0
    threshold: float = field(init=False, default=0.0)
    z_threshold: float = field(init=False, default=0.0)
    _forest: IsolationForest | None = field(init=False, default=None)
    _median: FloatArray | None = field(init=False, default=None)
    _scale: FloatArray | None = field(init=False, default=None)

    def _max_z(self, x: FloatArray) -> FloatArray:
        assert self._median is not None  # noqa: S101
        assert self._scale is not None  # noqa: S101
        z: FloatArray = np.abs((x - self._median) / self._scale).max(axis=1)
        return z

    def fit(self, features: FloatArray) -> NoveltyDetector:
        x = np.asarray(features, dtype=float)
        if x.ndim != 2 or x.shape[0] < 10:  # noqa: PLR2004
            raise ValueError("macierz cech n × d z n ≥ 10")
        forest = IsolationForest(n_estimators=self.trees, random_state=self.seed)
        forest.fit(x)  # pyright: ignore[reportUnknownMemberType]
        scores = self._scores(forest, x)
        half = self.false_rate / 2
        self.threshold = float(np.quantile(scores, half))
        self._forest = forest
        self._median = np.median(x, axis=0)
        mad = np.median(np.abs(x - self._median), axis=0) * MAD_TO_SIGMA
        self._scale = np.where(mad > 0, mad, 1.0)
        self.z_threshold = float(np.quantile(self._max_z(x), 1 - half))
        return self

    def is_novel(self, features: FloatArray) -> npt.NDArray[np.bool_]:
        if self._forest is None:
            raise RuntimeError("detektor niewytrenowany")
        x = np.asarray(features, dtype=float)
        scores = self._scores(self._forest, x)
        out: npt.NDArray[np.bool_] = (scores < self.threshold) | (self._max_z(x) > self.z_threshold)
        return out

    @staticmethod
    def _scores(forest: IsolationForest, x: FloatArray) -> FloatArray:
        raw = forest.score_samples(x)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        return np.asarray(raw, dtype=np.float64)  # pyright: ignore[reportUnknownArgumentType]
