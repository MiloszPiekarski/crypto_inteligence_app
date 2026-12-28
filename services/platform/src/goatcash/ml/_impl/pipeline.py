"""Trening i ocena walk-forward (roadmapa E8, zakres 3–5 ścieżki pracy; bramka G8p).

1. Podziały (`splits.plan`): foldy z oknem rozszerzającym, purging 24 h, przerwa embarga,
   zbiór zamknięty (ostatnie 6 miesięcy), fragment kalibracji w każdym treningu.
2. Warstwa 3 strażnika wycieku na danych rozwojowych (`screen_leaks`).
3. Mała stała siatka hiperparametrów (`GRID`, 8 kombinacji): w każdym foldzie dla każdej
   kombinacji model kierunku i model kwantyli; wybór kombinacji po średnim log-loss
   (kierunek) i średnim pinball 7 kwantyli (kwantyle) na walidacji foldów. Zbiór zamknięty
   nie bierze udziału w wyborze (test G8p: zmiana danych zbioru zamkniętego nie zmienia
   wyboru).
4. Model z wybranymi parametrami uczony na danych rozwojowych → prognozy na zbiorze
   zamkniętym (jedyna ocena na nim, raport).
5. Model produkcyjny (artefakt agenta `ml_forecaster`): te same parametry, wszystkie wiersze
   z etykietą znaną w `until`.

Punkty odniesienia E8 (tymczasowe, do zastąpienia agentami E7 po G7p): stała 0,5, częstość
wzrostów w treningu i kwantyle bezwarunkowe zwrotów z treningu (klimatologia).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace

import numpy as np
import numpy.typing as npt

from goatcash.ml._impl.dataset import LEAK_AUC, Dataset, screen_leaks
from goatcash.ml._impl.metrics import log_loss, pinball
from goatcash.ml._impl.models import (
    NUM_BOOST_ROUND,
    QUANTILE_LEVELS,
    DirectionModel,
    Params,
    QuantileModel,
)
from goatcash.ml._impl.splits import Plan, SplitConfig, TrainSplit, plan

FloatArray = npt.NDArray[np.float64]

# Siatka (roadmapa E8, zakres 5 ścieżki pracy): 2 × 2 × 2 kombinacje, stała liczba drzew.
GRID: tuple[Params, ...] = tuple(
    {"num_leaves": leaves, "learning_rate": rate, "min_data_in_leaf": min_leaf}
    for leaves in (15, 63)
    for rate in (0.03, 0.1)
    for min_leaf in (200, 1000)
)
DEFAULT_SEED = 20261201
DEFAULT_THREADS = 4


@dataclass(frozen=True, slots=True)
class TrainConfig:
    split: SplitConfig = field(default_factory=SplitConfig)
    grid: tuple[Params, ...] = GRID
    seed: int = DEFAULT_SEED
    threads: int = DEFAULT_THREADS
    leak_auc: float = LEAK_AUC
    rounds: int = NUM_BOOST_ROUND


@dataclass(frozen=True, slots=True)
class Models:
    direction: DirectionModel
    quantiles: QuantileModel


@dataclass(frozen=True, slots=True)
class Predictions:
    """Prognozy dla wierszy (maska w zbiorze) i ich wyniki."""

    rows: npt.NDArray[np.bool_]
    as_of: npt.NDArray[np.int64]
    pair_idx: npt.NDArray[np.int32]
    y: npt.NDArray[np.int8]
    ret: FloatArray
    p_up: FloatArray
    quantiles: FloatArray  # n × 7 (QUANTILE_LEVELS)


@dataclass(frozen=True, slots=True)
class Reference:
    """Punkty odniesienia E8 (tymczasowe): stała 0,5, częstość wzrostów, klimatologia."""

    freq_up: float
    quantiles: FloatArray  # 7 kwantyli bezwarunkowych zwrotu z treningu


@dataclass(frozen=True, slots=True)
class FoldResult:
    index: int
    val_start_ms: int
    val_end_ms: int
    n_fit: int
    n_cal: int
    n_val: int
    log_loss: tuple[float, ...]  # na kombinację siatki
    pinball: tuple[float, ...]
    chosen: Predictions | None = None
    reference: Reference | None = None


@dataclass
class TrainResult:
    data: Dataset
    plan: Plan
    config: TrainConfig
    folds: list[FoldResult]
    direction_params: Params
    quantile_params: Params
    holdout: Predictions
    holdout_reference: Reference
    production: Models
    timings: dict[str, float] = field(default_factory=dict[str, float])

    @property
    def dataset_hash(self) -> str:
        return self.data.digest()


def fit_models(
    data: Dataset, split: TrainSplit, dir_params: Params, q_params: Params, config: TrainConfig
) -> Models:
    fit, cal = split.fit, split.cal
    if not fit.any() or not cal.any():
        raise ValueError("pusty trening albo fragment kalibracji")
    direction = DirectionModel.fit(
        data.X[fit], data.y[fit], data.X[cal], data.y[cal], dir_params,
        seed=config.seed, threads=config.threads, rounds=config.rounds,
    )  # fmt: skip
    quantiles = QuantileModel.fit(
        data.X[fit], data.ret[fit], data.X[cal], data.ret[cal], q_params,
        seed=config.seed, threads=config.threads, rounds=config.rounds,
    )  # fmt: skip
    return Models(direction, quantiles)


def predict(models: Models, data: Dataset, rows: npt.NDArray[np.bool_]) -> Predictions:
    x = data.X[rows]
    return Predictions(
        rows=rows,
        as_of=data.as_of[rows],
        pair_idx=data.pair_idx[rows],
        y=data.y[rows],
        ret=data.ret[rows],
        p_up=models.direction.p_up(x),
        quantiles=models.quantiles.predict(x),
    )


def reference(data: Dataset, split: TrainSplit) -> Reference:
    rows = split.fit | split.cal
    return Reference(
        freq_up=float(data.y[rows].mean()),
        quantiles=np.quantile(data.ret[rows], QUANTILE_LEVELS),
    )


def _argmin(values: list[float]) -> int:
    return min(range(len(values)), key=lambda i: (values[i], i))


def run(
    data: Dataset,
    config: TrainConfig | None = None,
    log: Callable[[str], None] | None = None,
) -> TrainResult:
    """Trening i ocena; `log` dostaje komunikaty postępu (fold, czas), np. do stderr."""
    config = config or TrainConfig()
    # horyzont podziałów (purging, embargo) zawsze z etykiety zbioru (E8 pełne)
    config = replace(config, split=replace(config.split, horizon_hours=data.horizon_hours))
    timings: dict[str, float] = {}
    t0 = time.perf_counter()
    splits = plan(data.as_of, data.until_ms, config.split)
    if not splits.folds:
        raise ValueError("brak foldów walidacji: za krótka historia")
    data = screen_leaks(data, splits.dev, config.leak_auc)
    if not data.feature_names:
        raise ValueError("wszystkie cechy odrzucone przez strażnika wycieku")

    folds: list[FoldResult] = []
    per_fold_preds: list[list[Predictions]] = []
    for fold in splits.folds:
        lls: list[float] = []
        pbs: list[float] = []
        preds: list[Predictions] = []
        for combo in config.grid:
            models = fit_models(data, fold.train, combo, combo, config)
            pr = predict(models, data, fold.val)
            lls.append(log_loss(pr.p_up, pr.y))
            pbs.append(pinball(pr.quantiles, pr.ret, QUANTILE_LEVELS))
            preds.append(pr)
        per_fold_preds.append(preds)
        if log:
            log(
                f"fold {fold.index + 1}/{len(splits.folds)}: uczenie {int(fold.train.fit.sum())},"
                f" walidacja {int(fold.val.sum())}, {time.perf_counter() - t0:.0f} s od startu"
            )
        folds.append(
            FoldResult(
                index=fold.index,
                val_start_ms=fold.val_start_ms,
                val_end_ms=fold.val_end_ms,
                n_fit=int(fold.train.fit.sum()),
                n_cal=int(fold.train.cal.sum()),
                n_val=int(fold.val.sum()),
                log_loss=tuple(lls),
                pinball=tuple(pbs),
                reference=reference(data, fold.train),
            )
        )
    timings["walk_forward_s"] = time.perf_counter() - t0

    mean_ll = [float(np.mean([f.log_loss[i] for f in folds])) for i in range(len(config.grid))]
    mean_pb = [float(np.mean([f.pinball[i] for f in folds])) for i in range(len(config.grid))]
    i_dir, i_q = _argmin(mean_ll), _argmin(mean_pb)
    for k, f in enumerate(folds):
        chosen_dir, chosen_q = per_fold_preds[k][i_dir], per_fold_preds[k][i_q]
        folds[k] = replace(
            f,
            chosen=Predictions(
                rows=chosen_dir.rows,
                as_of=chosen_dir.as_of,
                pair_idx=chosen_dir.pair_idx,
                y=chosen_dir.y,
                ret=chosen_dir.ret,
                p_up=chosen_dir.p_up,
                quantiles=chosen_q.quantiles,
            ),
        )
    dir_params, q_params = config.grid[i_dir], config.grid[i_q]

    t1 = time.perf_counter()
    dev_models = fit_models(data, splits.final_dev, dir_params, q_params, config)
    holdout = predict(dev_models, data, splits.holdout)
    holdout_ref = reference(data, splits.final_dev)
    production = fit_models(data, splits.production, dir_params, q_params, config)
    timings["final_s"] = time.perf_counter() - t1
    if log:
        log(f"modele końcowe: {timings['final_s']:.0f} s")
    return TrainResult(
        data=data,
        plan=splits,
        config=config,
        folds=folds,
        direction_params=dir_params,
        quantile_params=q_params,
        holdout=holdout,
        holdout_reference=holdout_ref,
        production=production,
        timings=timings,
    )


def grid_means(result: TrainResult) -> list[tuple[Mapping[str, float | int], float, float]]:
    """(kombinacja, średni log-loss, średni pinball) na walidacji foldów."""
    n = len(result.config.grid)
    return [
        (
            result.config.grid[i],
            float(np.mean([f.log_loss[i] for f in result.folds])),
            float(np.mean([f.pinball[i] for f in result.folds])),
        )
        for i in range(n)
    ]
