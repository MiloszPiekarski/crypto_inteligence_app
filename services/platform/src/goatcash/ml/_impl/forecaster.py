"""Inferencja modelu ML na jednym wierszu cech (roadmapa E8, zakres 6 ścieżki pracy).

Rdzeń agenta `ml_forecaster`: z wartości cech `fs-1p` w chwili `as_of` (NaN = brak wartości,
status inny niż `ok`) liczy `p_up` z modelu kierunku po kalibracji izotonicznej i 7 kwantyli
zwrotu logarytmicznego 24 h po CQR. Dowód `Evidence` v1 buduje agent w module `agents`
(`MlForecasterAgent`, rejestr E7: lista „Po G7p”, punkt 2): 5 kwantyli kontraktu, q10 i q90
w `facts` razem z identyfikatorem artefaktu, hashem danych, seedem i commitem.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import cast

import numpy as np

from goatcash.ml._impl.artifact import Artifact
from goatcash.ml._impl.models import CONTRACT_LEVELS, QUANTILE_LEVELS, columns, level_key

MIN_FEATURE_SHARE = 0.5  # mniej cech z wartością = brak prognozy (np. rozgrzewka po luce)


class InsufficientDataError(ValueError):
    """Za mało cech z wartością albo wynik nieskończony: brak prognozy (jawny stan)."""


@dataclass(frozen=True, slots=True)
class Prediction:
    p_up: float
    quantiles: tuple[float, ...]  # 7 wartości, kolejność QUANTILE_LEVELS, niemalejące
    features_with_value: int
    features_total: int

    def contract_quantiles(self) -> dict[str, float]:
        """Kwantyle kontraktu `Evidence` v1 (q05, q25, q50, q75, q95)."""
        return {
            level_key(lv): self.quantiles[i]
            for lv, i in zip(CONTRACT_LEVELS, columns(CONTRACT_LEVELS), strict=True)
        }

    def level(self, lv: float) -> float:
        return self.quantiles[QUANTILE_LEVELS.index(lv)]


def predict_one(artifact: Artifact, values: Mapping[str, float]) -> Prediction:
    """Prognoza z wartości cech (klucze: nazwy cech; brak klucza albo NaN = brak wartości)."""
    names = artifact.feature_names
    x = np.array([[float(values.get(n, math.nan)) for n in names]], dtype=np.float64)
    finite = int(np.isfinite(x).sum())
    if finite < MIN_FEATURE_SHARE * len(names):
        raise InsufficientDataError(f"za mało cech z wartością ({finite} z {len(names)})")
    models = artifact.models
    p_up = float(models.direction.p_up(x)[0])
    q = tuple(float(v) for v in models.quantiles.predict(x)[0])
    if not all(math.isfinite(v) for v in (p_up, *q)):
        raise InsufficientDataError("wynik modelu nieskończony")
    return Prediction(p_up, q, finite, len(names))


def facts(artifact: Artifact, prediction: Prediction) -> dict[str, float | int | str]:
    """Fakty dowodu: przedział 80% (q10, q90) i pochodzenie modelu (narrator cytuje tylko je)."""
    m = artifact.manifest
    commit = str(m["commit"])[:12]
    return {
        "q10_ret_24h": prediction.level(0.10),
        "q90_ret_24h": prediction.level(0.90),
        "features_with_value": prediction.features_with_value,
        "features_total": prediction.features_total,
        "artifact_id": artifact.artifact_id,
        "data_hash": str(m["dataset_hash"])[:16],
        "candles_hash": str(m["candles_hash"])[:16],
        "train_until_ms": int(cast(int, m["until_ms"])),
        "seed": int(cast(int, m["seed"])),
        "commit": commit or "unknown",
        "fs_version": str(m["fs_version"]),
    }
