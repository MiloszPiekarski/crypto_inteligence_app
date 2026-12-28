"""Podziały walk-forward (roadmapa E8, zakres 3 ścieżki pracy, decyzje 01.12.2026).

Oś czasu: `as_of` wierszy (godziny UTC); etykieta wiersza t kończy się w t + 24 h.

- **Zbiór zamknięty** (holdout): wiersze z `as_of ≥ H`, gdzie H = 00:00 UTC dnia
  `until − holdout_days` (domyślnie 182 dni, czyli ostatnie 6 miesięcy). Wiersze rozwojowe:
  `as_of + 24 h ≤ H` (etykieta znana przed zbiorem zamkniętym; purging na granicy).
- **Purging = horyzont:** wiersz treningowy t ma etykietę kończącą się przed pierwszym
  wierszem walidacji: `t + 24 h ≤ v0 − E`.
- **Embargo jako przerwa** (decyzja właściciela 01.12.2026): przy oknie rozszerzającym trening
  zawsze poprzedza walidację, więc embargo w sensie López de Prado (wiersze po zbiorze
  testowym) nic by nie usuwało. Stosujemy je jako dodatkową przerwę E = ⌈1% długości szeregu⌉
  godzin między końcem etykiet treningu a początkiem walidacji (i fragmentu kalibracji).
- **Foldy:** walidacja w blokach `val_days` od `min_train_days` po pierwszym wierszu do H;
  trening = wszystkie wcześniejsze wiersze rozwojowe (okno rozszerzające).
- **Fragment kalibracji:** ostatnie `cal_frac` (domyślnie 20%) czasu treningu foldu; model
  uczy się na części wcześniejszej (`as_of + 24 h + E ≤ początek kalibracji`), kalibracja
  izotoniczna i korekta conformal na fragmencie kalibracji.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from goatcash.marketdata.api import HOUR_MS
from goatcash.ml._impl.labels import DAY_MS, HORIZON_MS

IntArray = npt.NDArray[np.int64]
BoolArray = npt.NDArray[np.bool_]


@dataclass(frozen=True, slots=True)
class SplitConfig:
    holdout_days: int = 182
    min_train_days: int = 365
    val_days: int = 91
    embargo_frac: float = 0.01
    cal_frac: float = 0.2
    # E8 pełne: horyzont etykiety (purging: wiersz uczący kończy się przed kalibracją
    # i walidacją o cały horyzont); `pipeline.run` ustawia go ze zbioru
    horizon_hours: int = 24


@dataclass(frozen=True, slots=True)
class TrainSplit:
    """Trening jednego modelu: część do uczenia i fragment kalibracji (maski wierszy)."""

    fit: BoolArray
    cal: BoolArray


@dataclass(frozen=True, slots=True)
class Fold:
    index: int
    val_start_ms: int
    val_end_ms: int
    train: TrainSplit
    val: BoolArray


@dataclass(frozen=True, slots=True)
class Plan:
    """Wszystkie podziały zbioru: foldy, model na danych rozwojowych, zbiór zamknięty."""

    first_ms: int
    until_ms: int
    holdout_start_ms: int
    embargo_ms: int
    dev: BoolArray
    folds: tuple[Fold, ...]
    final_dev: TrainSplit  # model oceniany na zbiorze zamkniętym (uczony tylko na dev)
    holdout: BoolArray
    production: TrainSplit  # artefakt agenta: wszystkie wiersze do until


def floor_day(ms: int) -> int:
    return ms - ms % DAY_MS


def embargo_ms(first_ms: int, until_ms: int, frac: float) -> int:
    hours = (until_ms - first_ms) // HOUR_MS
    return math.ceil(frac * hours) * HOUR_MS


def train_split(  # noqa: PLR0913 (granice podziału)
    as_of: IntArray,
    start_ms: int,
    end_ms: int,
    *,
    end_gap_ms: int,
    gap_ms: int,
    cal_frac: float,
    horizon_ms: int = HORIZON_MS,
) -> TrainSplit:
    """Wiersze z etykietą kończącą się najpóźniej w `end_ms − end_gap_ms`; uczenie/kalibracja.

    `end_ms`: początek tego, czego trening nie może dotknąć (walidacja, zbiór zamknięty albo
    koniec danych; dla końca danych `end_gap_ms = 0`). Kalibracja: `as_of ≥ c0` (ostatnie
    `cal_frac` czasu), uczenie: `as_of + 24 h + gap ≤ c0` (purging i przerwa embarga).
    """
    inside = (as_of >= start_ms) & (as_of + horizon_ms + end_gap_ms <= end_ms)
    last = int(as_of[inside].max()) if inside.any() else start_ms
    span = last - start_ms
    c0 = start_ms + (math.floor((1.0 - cal_frac) * span / HOUR_MS)) * HOUR_MS
    cal = inside & (as_of >= c0)
    fit = inside & (as_of + horizon_ms + gap_ms <= c0)
    return TrainSplit(fit=fit, cal=cal)


def plan(as_of: IntArray, until_ms: int, config: SplitConfig | None = None) -> Plan:
    config = config or SplitConfig()
    if as_of.shape[0] == 0:
        raise ValueError("pusty zbiór")
    first = int(as_of.min())
    holdout_start = floor_day(until_ms - config.holdout_days * DAY_MS)
    gap = embargo_ms(first, until_ms, config.embargo_frac)
    h = config.horizon_hours * HOUR_MS
    dev = as_of + h <= holdout_start
    folds: list[Fold] = []
    v0 = floor_day(first + config.min_train_days * DAY_MS) + DAY_MS
    while v0 < holdout_start:
        v1 = min(v0 + config.val_days * DAY_MS, holdout_start)
        val = dev & (as_of >= v0) & (as_of < v1)
        train = train_split(
            as_of, first, v0, end_gap_ms=gap, gap_ms=gap, cal_frac=config.cal_frac, horizon_ms=h
        )
        # Fold bez wierszy uczących albo kalibracji (np. długa przerwa embarga przy krótkiej
        # historii) jest pomijany: nie ma czego ocenić.
        if val.any() and train.fit.any() and train.cal.any():
            folds.append(
                Fold(index=len(folds), val_start_ms=v0, val_end_ms=v1, train=train, val=val)
            )
        v0 = v1
    return Plan(
        first_ms=first,
        until_ms=until_ms,
        holdout_start_ms=holdout_start,
        embargo_ms=gap,
        dev=dev,
        folds=tuple(folds),
        final_dev=train_split(
            as_of,
            first,
            holdout_start,
            end_gap_ms=gap,
            gap_ms=gap,
            cal_frac=config.cal_frac,
            horizon_ms=h,
        ),
        holdout=as_of >= holdout_start,
        production=train_split(
            as_of, first, until_ms, end_gap_ms=0, gap_ms=gap, cal_frac=config.cal_frac, horizon_ms=h
        ),
    )
