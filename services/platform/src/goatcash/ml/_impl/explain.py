"""Wyjaśnienie prognozy `ml_forecaster`: SHAP (roadmapa E8, rozszerzenie 07.12.2026, G8p2).

Wartości Shapleya dla drzew liczy LightGBM (`pred_contrib=True`, algorytm TreeSHAP
z oczekiwaniem warunkowym po pokryciu węzłów; Lundberg i in. 2018, 2020). Własność
addytywności: wartość bazowa + suma udziałów wszystkich cech = surowy wynik modelu
(decyzja R6 w roadmapie):

- **kierunek:** przestrzeń logitu modelu LightGBM **przed** kalibracją izotoniczną (kalibracja
  jest niemalejąca, więc udział podnoszący logit nie obniża `p_up`, ale udziały nie sumują się
  do prawdopodobieństwa po kalibracji: ograniczenie opisane w `metody.md`, sekcja 8);
- **mediana zwrotu 24 h (q50):** przestrzeń zwrotu logarytmicznego, wynik modelu kwantylowego
  przed korektą CQR i porządkowaniem (CQR nie zmienia q50: korekty dotyczą tylko granic
  przedziałów; porządkowanie może zamienić kolejność kwantyli, wtedy różnica jest w raporcie).

Wyjaśnienie liczone jest z tych samych wartości cech w chwili `as_of`, co prognoza (bez
zaglądania w przyszłość). Do `facts` dowodu trafia 5 cech o największym module udziału
(remis: alfabetycznie), wartość bazowa i suma udziałów pozostałych cech.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

import lightgbm as lgb
import numpy as np
import numpy.typing as npt

from goatcash.ml._impl.artifact import Artifact
from goatcash.ml._impl.models import QUANTILE_LEVELS

FloatArray = npt.NDArray[np.float64]
Target = Literal["direction", "q50"]
TARGETS: tuple[Target, ...] = ("direction", "q50")
SPACES: dict[Target, str] = {"direction": "logit", "q50": "log_return"}
FACT_PREFIX: dict[Target, str] = {"direction": "shap_dir", "q50": "shap_q50"}
TOP_K = 5


@dataclass(frozen=True, slots=True)
class Contribution:
    feature: str
    value: float  # wartość cechy w chwili as_of (NaN = brak wartości)
    contribution: float  # udział SHAP w przestrzeni wyjaśnienia


@dataclass(frozen=True, slots=True)
class Explanation:
    target: Target
    base: float  # wartość bazowa (średni wynik modelu na danych uczących, ważony pokryciem)
    output: float  # surowy wynik modelu w przestrzeni wyjaśnienia
    contributions: tuple[Contribution, ...]  # wszystkie cechy, kolejność cech artefaktu

    @property
    def space(self) -> str:
        return SPACES[self.target]

    def top(self, k: int = TOP_K) -> tuple[Contribution, ...]:
        """k cech o największym |udziale|; remis rozstrzyga nazwa cechy (determinizm)."""
        ranked = sorted(self.contributions, key=lambda c: (-abs(c.contribution), c.feature))
        return tuple(ranked[:k])

    def rest(self, k: int = TOP_K) -> float:
        """Suma udziałów cech spoza top k (base + top + rest = output)."""
        top = {c.feature for c in self.top(k)}
        return math.fsum(c.contribution for c in self.contributions if c.feature not in top)


def shap_matrix(booster: lgb.Booster, x: FloatArray) -> FloatArray:
    """Udziały SHAP (n × (liczba cech + 1)); ostatnia kolumna = wartość bazowa."""
    if x.shape[0] == 1:  # jeden wiersz na jednym wątku, jak `models._predict`
        out = booster.predict(x, pred_contrib=True, num_threads=1)  # pyright: ignore[reportUnknownMemberType]
    else:
        out = booster.predict(x, pred_contrib=True)  # pyright: ignore[reportUnknownMemberType]
    return np.asarray(out, dtype=np.float64)


def raw_output(booster: lgb.Booster, x: FloatArray) -> FloatArray:
    """Surowy wynik modelu (logit dla celu binarnego, wartość dla kwantyla)."""
    if x.shape[0] == 1:
        out = booster.predict(x, raw_score=True, num_threads=1)  # pyright: ignore[reportUnknownMemberType]
    else:
        out = booster.predict(x, raw_score=True)  # pyright: ignore[reportUnknownMemberType]
    return np.asarray(out, dtype=np.float64)


def booster_for(artifact: Artifact, target: Target) -> lgb.Booster:
    models = artifact.models
    if target == "direction":
        return models.direction.booster
    return models.quantiles.boosters[QUANTILE_LEVELS.index(0.50)]


def explain_rows(artifact: Artifact, x: FloatArray, target: Target) -> list[Explanation]:
    """Wyjaśnienia wielu wierszy cech (kolumny w kolejności `artifact.feature_names`)."""
    booster = booster_for(artifact, target)
    contrib = shap_matrix(booster, x)
    output = raw_output(booster, x)
    names: Sequence[str] = artifact.feature_names
    if contrib.shape != (x.shape[0], len(names) + 1):
        raise ValueError(f"nieoczekiwany kształt udziałów SHAP: {contrib.shape}")
    return [
        Explanation(
            target=target,
            base=float(contrib[r, -1]),
            output=float(output[r]),
            contributions=tuple(
                Contribution(n, float(x[r, j]), float(contrib[r, j])) for j, n in enumerate(names)
            ),
        )
        for r in range(x.shape[0])
    ]


def feature_row(artifact: Artifact, values: Mapping[str, float]) -> FloatArray:
    names = artifact.feature_names
    return np.array([[float(values.get(n, math.nan)) for n in names]], dtype=np.float64)


def explain(artifact: Artifact, values: Mapping[str, float]) -> dict[Target, Explanation]:
    """Wyjaśnienie kierunku i mediany dla jednego wiersza cech (jak `predict_one`)."""
    x = feature_row(artifact, values)
    return {t: explain_rows(artifact, x, t)[0] for t in TARGETS}


def shap_facts(explanations: Mapping[Target, Explanation]) -> dict[str, float | int | str]:
    """Fakty dowodu: dla każdego celu wartość bazowa, top 5 (cecha, udział, wartość cechy)
    i suma pozostałych udziałów. Brak wartości cechy (NaN) = brak klucza `_value` (JSON
    nie ma NaN). Razem najwyżej 2 × 17 kluczy (limit `facts` w Evidence v1: 50)."""
    out: dict[str, float | int | str] = {}
    for target in TARGETS:
        ex = explanations[target]
        p = FACT_PREFIX[target]
        out[f"{p}_base"] = ex.base
        out[f"{p}_rest"] = ex.rest()
        for rank, c in enumerate(ex.top(), start=1):
            out[f"{p}_{rank}_feature"] = c.feature
            out[f"{p}_{rank}_contrib"] = c.contribution
            if math.isfinite(c.value):
                out[f"{p}_{rank}_value"] = c.value
    return out
