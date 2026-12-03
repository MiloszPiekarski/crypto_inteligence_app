"""Przepływ danych w `run` bez zaglądania w przyszłość (G8p, `leakage`; audyt E8, P1).

Modele LightGBM są tu zastąpione atrapami, które zapisują, na jakich wierszach je uczono
i dla jakich wierszy prognozują. Dzięki temu każda warstwa ochrony ma osobny test, który
pada po jej osłabieniu, niezależnie od innych warstw (lekcja E7):

- wybór hiperparametrów tylko po walidacji foldów: atrapy są zbudowane tak, że na walidacji
  wygrywa kombinacja 0, a na zbiorze zamkniętym kombinacja 1 (wybór „po zbiorze zamkniętym”
  dałby 1);
- zbiór zamknięty oceniany modelem uczonym na danych rozwojowych (`final_dev`), nie modelem
  produkcyjnym, który widział zbiór zamknięty;
- punkty odniesienia (częstość wzrostów, klimatologia) tylko z wierszy treningu;
- warstwa 3 strażnika wycieku (`screen_leaks`) tylko na wierszach rozwojowych.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
import pytest
from ml_helpers import PAIRS, SMALL, synthetic_source, until

from goatcash.ml._impl import pipeline
from goatcash.ml.api import (
    QUANTILE_LEVELS,
    Dataset,
    Predictions,
    TrainConfig,
    TrainResult,
    TrainSplit,
    build_dataset,
    log_loss,
    pinball,
    plan,
    screen_leaks,
)

DAYS = 300
BoolArray = npt.NDArray[np.bool_]


@dataclass(frozen=True)
class Fake:
    """Atrapa modeli: numer wywołania `fit_models`, kombinacje i maski treningu."""

    call: int
    dir_combo: int
    q_combo: int
    fit: BoolArray
    cal: BoolArray


@dataclass
class Spy:
    fits: list[Fake]
    predictions: list[tuple[Fake, BoolArray]]
    screened: list[BoolArray]


def _good(on: BoolArray, y: npt.NDArray[np.int8]) -> npt.NDArray[np.float64]:
    """Prognoza trafna (0,9 / 0,1) tam, gdzie `on`, chybiona (0,1 / 0,9) gdzie indziej."""
    hit = np.where(y == 1, 0.9, 0.1)
    return np.where(on, hit, 1.0 - hit)


@pytest.fixture(scope="module")
def data() -> Dataset:
    return build_dataset(synthetic_source(days=DAYS, beta=0.0, pairs=PAIRS[:2]), until(DAYS))


@pytest.fixture(scope="module")
def flow(data: Dataset) -> tuple[TrainResult, Spy]:
    config: TrainConfig = SMALL
    holdout_start = plan(data.as_of, data.until_ms, config.split).holdout_start_ms
    spy = Spy([], [], [])
    real_screen = screen_leaks

    def fit_models(
        d: Dataset, split: TrainSplit, dir_p: object, q_p: object, cfg: TrainConfig
    ) -> Fake:
        fake = Fake(len(spy.fits), cfg.grid.index(dir_p), cfg.grid.index(q_p), split.fit, split.cal)  # pyright: ignore[reportArgumentType]
        spy.fits.append(fake)
        return fake

    def predict(models: Fake, d: Dataset, rows: BoolArray) -> Predictions:
        spy.predictions.append((models, rows))
        y, ret, as_of = d.y[rows], d.ret[rows], d.as_of[rows]
        before = as_of < holdout_start
        # kombinacja 0: trafna przed zbiorem zamkniętym, chybiona w nim; kombinacja 1 odwrotnie
        p = _good(before if models.dir_combo == 0 else ~before, y)
        q_good = before if models.q_combo == 0 else ~before
        q = np.tile(ret[:, None], (1, len(QUANTILE_LEVELS)))
        q = np.where(q_good[:, None], q, q + 1.0)
        return Predictions(
            rows=rows, as_of=as_of, pair_idx=d.pair_idx[rows], y=y, ret=ret, p_up=p, quantiles=q
        )

    def spy_screen(d: Dataset, dev: BoolArray, threshold: float = 0.8) -> Dataset:
        spy.screened.append(dev.copy())
        return real_screen(d, dev, threshold)

    mp = pytest.MonkeyPatch()
    mp.setattr(pipeline, "fit_models", fit_models)
    mp.setattr(pipeline, "predict", predict)
    mp.setattr(pipeline, "screen_leaks", spy_screen)
    try:
        result = pipeline.run(data, config)
    finally:
        mp.undo()
    return result, spy


def test_selection_uses_validation_only(flow: tuple[TrainResult, Spy]) -> None:
    result, spy = flow
    grid = result.config.grid
    # na zbiorze zamkniętym wygrałaby kombinacja 1 (atrapy), więc ten test ma sens
    holdout = result.plan.holdout
    y_h = result.data.y[holdout]
    n_h = y_h.shape[0]
    by_holdout = [log_loss(_good(np.full(n_h, i == 1), y_h), y_h) for i in range(len(grid))]
    assert int(np.argmin(by_holdout)) == 1
    # wzorzec: argmin średniej po foldach, liczony z prognoz walidacji (nie z wyników `run`)
    val_ll: list[list[float]] = [[] for _ in grid]
    val_pb: list[list[float]] = [[] for _ in grid]
    for fake, rows in spy.predictions:
        if fake.dir_combo != fake.q_combo or (rows & holdout).any():
            continue
        if fake.call >= len(result.folds) * len(grid):
            continue
        y, ret, as_of = result.data.y[rows], result.data.ret[rows], result.data.as_of[rows]
        before = as_of < result.plan.holdout_start_ms
        assert before.all()
        p = _good(before if fake.dir_combo == 0 else ~before, y)
        q = np.tile(ret[:, None], (1, len(QUANTILE_LEVELS)))
        if fake.q_combo == 1:
            q = q + 1.0
        val_ll[fake.dir_combo].append(log_loss(p, y))
        val_pb[fake.q_combo].append(pinball(q, ret, QUANTILE_LEVELS))
    assert all(len(v) == len(result.folds) for v in val_ll)
    assert result.direction_params == grid[int(np.argmin([np.mean(v) for v in val_ll]))] == grid[0]
    assert result.quantile_params == grid[int(np.argmin([np.mean(v) for v in val_pb]))] == grid[0]


def test_holdout_scored_by_model_trained_on_development_rows(
    flow: tuple[TrainResult, Spy],
) -> None:
    result, spy = flow
    p = result.plan
    on_holdout = [(fake, rows) for fake, rows in spy.predictions if np.array_equal(rows, p.holdout)]
    assert len(on_holdout) == 1
    fake, _ = on_holdout[0]
    # model oceniany na zbiorze zamkniętym = uczony na `final_dev` (bez zbioru zamkniętego)
    assert np.array_equal(fake.fit, p.final_dev.fit)
    assert np.array_equal(fake.cal, p.final_dev.cal)
    assert not ((fake.fit | fake.cal) & p.holdout).any()
    assert (fake.dir_combo, fake.q_combo) == (0, 0)
    # model produkcyjny (artefakt) jest osobny i nie prognozuje zbioru zamkniętego w raporcie
    prod = [f for f in spy.fits if np.array_equal(f.fit, p.production.fit)]
    assert len(prod) == 1
    assert prod[0].call != fake.call
    assert result.production is prod[0]  # pyright: ignore[reportUnnecessaryComparison]


def test_references_from_training_rows_only(flow: tuple[TrainResult, Spy]) -> None:
    result, _ = flow
    d, p = result.data, result.plan
    rows = p.final_dev.fit | p.final_dev.cal
    assert result.holdout_reference.freq_up == float(np.mean(d.y[rows]))
    assert np.array_equal(
        result.holdout_reference.quantiles, np.quantile(d.ret[rows], QUANTILE_LEVELS)
    )
    # z całego zbioru (z przyszłością) wyszłoby co innego: test nie jest pusty
    assert result.holdout_reference.freq_up != float(np.mean(d.y))
    for fold, f in zip(result.folds, p.folds, strict=True):
        assert fold.reference is not None
        train = f.train.fit | f.train.cal
        assert fold.reference.freq_up == float(np.mean(d.y[train]))
        assert np.array_equal(fold.reference.quantiles, np.quantile(d.ret[train], QUANTILE_LEVELS))


def test_leak_screen_sees_development_rows_only(flow: tuple[TrainResult, Spy]) -> None:
    result, spy = flow
    assert len(spy.screened) == 1
    mask = spy.screened[0]
    assert np.array_equal(mask, result.plan.dev)
    assert not (mask & result.plan.holdout).any()
