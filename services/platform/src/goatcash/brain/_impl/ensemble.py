"""Zespół modeli kwantylowych (Mózg AI, krok M3, karta M3 pkt 3; decyzja M23).

`n_models` (domyślnie 20) zestawów LightGBM w regresji kwantylowej (poziomy 10%, 50%, 90%)
na wyniku po kosztach w R; każdy zestaw na bootstrapie okresów (losowanie bloków czasu
z powtórzeniami, `periods`) i z własnym ziarnem baggingu wierszy. Do tego osobny model
średniej (L2) na wszystkich danych. Krzyżujące się kwantyle naprawiamy sortowaniem.

- **zgodność** = liczba zestawów, których mediana prognozy wyniku po kosztach jest > 0;
- **rozrzut** = odchylenie standardowe median zestawów (niepewność modelu; próg z walidacji,
  decyzja M23).

Determinizm jak w E8 (G8p): `deterministic`, `force_col_wise`, jeden wątek, stałe ziarna.
Modele M3 dostają tylko cechy archiwalne (decyzja M15): wybór kolumn robi wywołujący.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import lightgbm as lgb
import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]
LEVELS: tuple[float, ...] = (0.10, 0.50, 0.90)
MEDIAN = LEVELS.index(0.50)


@dataclass(frozen=True, slots=True)
class EnsembleConfig:
    n_models: int = 20
    rounds: int = 200
    num_leaves: int = 15
    learning_rate: float = 0.05
    min_data_in_leaf: int = 50
    bagging_fraction: float = 0.8
    seed: int = 0


def _params(
    objective: str, cfg: EnsembleConfig, seed: int, alpha: float | None
) -> dict[str, object]:
    params: dict[str, object] = {
        "objective": objective,
        "verbose": -1,
        "deterministic": True,
        "force_col_wise": True,
        "num_threads": 1,
        "num_leaves": cfg.num_leaves,
        "learning_rate": cfg.learning_rate,
        "min_data_in_leaf": cfg.min_data_in_leaf,
        "bagging_fraction": cfg.bagging_fraction,
        "bagging_freq": 1,
        "seed": seed,
        "bagging_seed": seed + 1,
        "feature_fraction_seed": seed + 2,
        "data_random_seed": seed + 3,
    }
    if alpha is not None:
        params["alpha"] = alpha
    return params


def _train(params: dict[str, object], x: FloatArray, y: FloatArray, rounds: int) -> lgb.Booster:
    data = lgb.Dataset(x, label=y, params={"verbose": -1})
    return lgb.train(params, data, num_boost_round=rounds)  # pyright: ignore[reportUnknownMemberType, reportArgumentType]


def _predict(booster: lgb.Booster, x: FloatArray) -> FloatArray:
    return np.asarray(booster.predict(x), dtype=np.float64)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]


@dataclass(frozen=True, slots=True)
class EnsemblePrediction:
    quantiles: FloatArray  # (zestawy, n, poziomy), posortowane po poziomach
    mean: FloatArray  # (n,) model średniej

    @property
    def medians(self) -> FloatArray:
        out: FloatArray = self.quantiles[:, :, MEDIAN]
        return out

    def agreement(self) -> IntArray:
        """Liczba zestawów z medianą prognozy wyniku po kosztach > 0 (dla każdego wiersza)."""
        out: IntArray = (self.medians > 0).sum(axis=0).astype(np.int64)
        return out

    def spread(self) -> FloatArray:
        out: FloatArray = self.medians.std(axis=0)
        return out

    def band(self) -> tuple[FloatArray, FloatArray, FloatArray]:
        """Średnie po zestawach kwantyli 10%, 50%, 90% (przedział do conformal ACI)."""
        avg = self.quantiles.mean(axis=0)
        return avg[:, 0], avg[:, MEDIAN], avg[:, -1]


@dataclass(slots=True)
class QuantileEnsemble:
    config: EnsembleConfig = field(default_factory=EnsembleConfig)
    members: list[list[lgb.Booster]] = field(default_factory=list[list[lgb.Booster]])
    mean_model: lgb.Booster | None = None

    def fit(self, x: FloatArray, y: FloatArray, periods: IntArray) -> QuantileEnsemble:
        x = np.asarray(x, dtype=np.float64)
        y = np.asarray(y, dtype=np.float64)
        periods = np.asarray(periods, dtype=np.int64)
        if not (len(x) == len(y) == len(periods)) or x.ndim != 2:  # noqa: PLR2004
            raise ValueError("x (n × d), y i okresy tej samej długości")
        cfg = self.config
        rng = np.random.default_rng(cfg.seed)
        unique = np.unique(periods)
        self.members = []
        for m in range(cfg.n_models):
            chosen = rng.choice(unique, size=unique.size, replace=True)
            idx = np.concatenate([np.flatnonzero(periods == p) for p in chosen])
            seed = cfg.seed * 1_000 + m * 10
            self.members.append(
                [
                    _train(_params("quantile", cfg, seed + k, level), x[idx], y[idx], cfg.rounds)
                    for k, level in enumerate(LEVELS)
                ]
            )
        self.mean_model = _train(_params("regression", cfg, cfg.seed + 7, None), x, y, cfg.rounds)
        return self

    def predict(self, x: FloatArray) -> EnsemblePrediction:
        if self.mean_model is None or not self.members:
            raise RuntimeError("zespół niewytrenowany")
        x = np.asarray(x, dtype=np.float64)
        raw = np.stack(
            [np.stack([_predict(b, x) for b in member], axis=-1) for member in self.members]
        )
        return EnsemblePrediction(np.sort(raw, axis=-1), _predict(self.mean_model, x))
