"""Cecha-pułapka z przyszłym zwrotem i zbiór zamknięty poza wyborem (G8p, `leakage`, F-14).

Trzy warianty pułapki, każdy łapie inna warstwa strażnika (`goatcash.ml._impl.dataset`):

a) uczciwie zadeklarowana dostępność (`available_at = as_of + 24 h`) → kontrola dat;
b) funkcja licząca przyszły zwrot z `MarketView` i kłamiąca o dostępności → test obcięcia
   (z danych do t nie da się jej policzyć tak samo jak z pełnej historii);
c) gotowa kolumna przyszłych zwrotów, filtrowana do widoku i kłamiąca o dostępności →
   strażnik statystyczny (AUC pojedynczej cechy ≈ 1).

Każdy test sprawdza też mutację: po wyłączeniu właściwej warstwy pułapka przechodzi do
modelu (więc to ta warstwa ją łapie, a nie przypadek).
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
import polars as pl
import pytest
from ml_helpers import DAY, PAIRS, SMALL, H, synthetic_source, until

from goatcash.features.api import InMemoryRefSource, MarketView, Pair, RefBar
from goatcash.ml._impl import dataset as ds
from goatcash.ml.api import (
    FS1P,
    HORIZON_MS,
    Dataset,
    TrainResult,
    auc,
    build_dataset,
    plan,
    run,
    screen_leaks,
)

DAYS = 420
TRAP = "future_ret_24h"


def _off(*_: object) -> None:
    """Mutacja: wyłączona warstwa strażnika."""


def _future(view: MarketView, pair: Pair, hours: int = 24, sign: float = 1.0) -> pl.DataFrame:
    bars = view.bars(pair)
    ret = pl.col("close").shift(-hours).log() - pl.col("close").log()
    return bars.select(
        (pl.col("ts") + H).alias("as_of"),
        (sign * ret).fill_null(np.nan).alias(TRAP),
    )


class DeclaredTrap:
    """a) przyszły zwrot z uczciwie zadeklarowaną dostępnością (t + 24 h)."""

    name = "trap-declared"
    columns = (TRAP,)

    def frame(self, view: MarketView, pair: Pair) -> pl.DataFrame:
        f = _future(view, pair)
        return f.select("as_of", (pl.col("as_of") + HORIZON_MS).alias("available_at"), TRAP)


class LyingFunctionTrap:
    """b) przyszły zwrot liczony z widoku, dostępność zadeklarowana jako as_of."""

    name = "trap-function"
    columns = (TRAP,)

    def frame(self, view: MarketView, pair: Pair) -> pl.DataFrame:
        f = _future(view, pair)
        return f.select("as_of", pl.col("as_of").alias("available_at"), TRAP)


class RawColumnTrap:
    """c) gotowa kolumna przyszłych zwrotów (z pełnej historii), przycięta do widoku."""

    name = "trap-column"
    columns = (TRAP,)

    def __init__(
        self, source: InMemoryRefSource, end: int, hours: int = 24, sign: float = 1.0
    ) -> None:
        full = MarketView(source, end)
        self._values = {p: _future(full, p, hours, sign) for p in source.pairs()}

    def frame(self, view: MarketView, pair: Pair) -> pl.DataFrame:
        f = self._values[pair].filter(pl.col("as_of") <= view.as_of_ms)
        return f.select("as_of", pl.col("as_of").alias("available_at"), TRAP)


@pytest.fixture(scope="module")
def source() -> InMemoryRefSource:
    return synthetic_source(days=DAYS, beta=0.0)


def built(source: InMemoryRefSource, trap: ds.FeatureProvider) -> Dataset:
    return build_dataset(source, until(DAYS), providers=(FS1P, trap))


def dev_mask(data: Dataset) -> npt.NDArray[np.bool_]:
    return plan(data.as_of, data.until_ms, SMALL.split).dev


def test_declared_trap_rejected_by_date_control(
    source: InMemoryRefSource, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = built(source, DeclaredTrap())
    assert TRAP not in data.feature_names
    assert data.rejected[TRAP].startswith("warstwa 1 (kontrola dat)")
    # obrona warstwowa: bez kontroli dat tę pułapkę łapie test obcięcia, a bez obu warstw
    # przechodzi do zbioru (i zostaje dla strażnika statystycznego)
    monkeypatch.setattr(ds._Guard, "dates", _off)  # pyright: ignore[reportPrivateUsage]
    assert built(source, DeclaredTrap()).rejected[TRAP].startswith("warstwa 2")
    monkeypatch.setattr(ds._Guard, "truncation", _off)  # pyright: ignore[reportPrivateUsage]
    assert TRAP in built(source, DeclaredTrap()).feature_names


class LateFeature:
    """Cecha z przeszłości (zwrot 24 h wstecz), ale dostępna dopiero godzinę po as_of."""

    name = "late"
    columns = ("past_ret_late",)

    def frame(self, view: MarketView, pair: Pair) -> pl.DataFrame:
        bars = view.bars(pair)
        return bars.select(
            (pl.col("ts") + H).alias("as_of"),
            (pl.col("ts") + 2 * H).alias("available_at"),
            (pl.col("close").log() - pl.col("close").shift(24).log())
            .fill_null(np.nan)
            .alias("past_ret_late"),
        )


def test_late_feature_rejected_only_by_date_control(
    source: InMemoryRefSource, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = built(source, LateFeature())
    assert data.rejected["past_ret_late"].startswith("warstwa 1 (kontrola dat)")
    # mutacja: bez kontroli dat cecha publikowana po as_of trafia do zbioru (test obcięcia
    # jej nie widzi, bo wartości liczy z przeszłości)
    monkeypatch.setattr(ds._Guard, "dates", _off)  # pyright: ignore[reportPrivateUsage]
    assert "past_ret_late" in built(source, LateFeature()).feature_names


def test_function_trap_rejected_by_truncation(
    source: InMemoryRefSource, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = built(source, LyingFunctionTrap())
    assert TRAP not in data.feature_names
    assert data.rejected[TRAP].startswith("warstwa 2 (test obcięcia)")
    monkeypatch.setattr(ds._Guard, "truncation", _off)  # pyright: ignore[reportPrivateUsage]
    leaked = built(source, LyingFunctionTrap())
    assert TRAP in leaked.feature_names


def test_column_trap_rejected_by_statistical_guard(source: InMemoryRefSource) -> None:
    data = built(source, RawColumnTrap(source, until(DAYS)))
    # warstwy 1 i 2 jej nie widzą (kłamie o dostępności, wartości z widoku są „stałe”)
    assert TRAP in data.feature_names
    dev = dev_mask(data)
    j = data.feature_names.index(TRAP)
    fin = np.isfinite(data.X[dev, j])
    assert auc(data.X[dev, j][fin], data.y[dev][fin]) > 0.99
    screened = screen_leaks(data, dev)
    assert TRAP not in screened.feature_names
    assert screened.rejected[TRAP].startswith("warstwa 3 (strażnik statystyczny)")
    # prawdziwe cechy fs-1p na szumie nie są odrzucane (brak fałszywego alarmu)
    assert set(screened.feature_names) == set(data.feature_names) - {TRAP}
    # mutacja: strażnik z progiem 1,0 (wyłączony) przepuszcza pułapkę
    assert TRAP in screen_leaks(data, dev, threshold=1.0).feature_names


def test_negative_trap_rejected_by_statistical_guard(source: InMemoryRefSource) -> None:
    # Strażnik jest dwustronny: ujemny przyszły zwrot (AUC ≈ 0) też jest wyciekiem
    # (audyt E8, M20).
    data = built(source, RawColumnTrap(source, until(DAYS), sign=-1.0))
    dev = dev_mask(data)
    j = data.feature_names.index(TRAP)
    fin = np.isfinite(data.X[dev, j])
    assert auc(data.X[dev, j][fin], data.y[dev][fin]) < 0.01
    screened = screen_leaks(data, dev)
    assert screened.rejected[TRAP].startswith("warstwa 3 (strażnik statystyczny)")


def test_weak_leak_passes_statistical_guard(source: InMemoryRefSource) -> None:
    # Granica warstwy 3 (opisana w `G8p.md` i `metody.md`; audyt E8, D2): łapie tylko wyciek
    # silny, AUC pojedynczej cechy poza [0,2; 0,8]. Zwrot następnej godziny (część przyszłego
    # zwrotu 24 h) ma AUC ok. 0,6 i przechodzi; taki wyciek łapią tylko warstwy 1 i 2, czyli
    # dostawca cechy liczący z `MarketView` i uczciwie podający dostępność.
    data = built(source, RawColumnTrap(source, until(DAYS), hours=1))
    dev = dev_mask(data)
    j = data.feature_names.index(TRAP)
    fin = np.isfinite(data.X[dev, j])
    assert 0.55 < auc(data.X[dev, j][fin], data.y[dev][fin]) < 0.8
    assert TRAP in screen_leaks(data, dev).feature_names


def test_pipeline_trains_without_trap_and_reports_it(source: InMemoryRefSource) -> None:
    data = built(source, RawColumnTrap(source, until(DAYS)))
    result = run(data, SMALL)
    assert TRAP not in result.data.feature_names
    assert TRAP in result.data.rejected
    # model bez pułapki nie „przewiduje” przyszłości: AUC na zbiorze zamkniętym ≈ 0,5
    assert 0.4 < auc(result.holdout.p_up, result.holdout.y) < 0.6


def _shift_after(source: InMemoryRefSource, start_ms: int, factor: float) -> InMemoryRefSource:
    out: dict[Pair, list[RefBar]] = {}
    for p in source.pairs():
        out[p] = []
        price = 1.0
        for b in source.ref_bars(p, close_until_ms=2**62, known_at_ms=None):
            if b.ts_ms >= start_ms:
                price = factor
            out[p].append(
                RefBar(b.ts_ms, b.open * price, b.high * price, b.low * price, b.close * price,
                       b.volume * price, b.ingested_at_ms)
            )  # fmt: skip
    return InMemoryRefSource(out)


@pytest.fixture(scope="module")
def holdout_pair(source: InMemoryRefSource) -> tuple[TrainResult, TrainResult]:
    base = run(build_dataset(source, until(DAYS)), SMALL)
    # zmiana świec zamykanych po początku zbioru zamkniętego (skok ceny ×1,3 w jego trakcie)
    changed_src = _shift_after(source, base.plan.holdout_start_ms + 20 * DAY, 1.3)
    changed = run(build_dataset(changed_src, until(DAYS)), SMALL)
    return base, changed


def test_holdout_never_influences_selection(
    holdout_pair: tuple[TrainResult, TrainResult],
) -> None:
    base, changed = holdout_pair
    assert base.plan.holdout_start_ms == changed.plan.holdout_start_ms
    # wybór i wyniki walidacji identyczne bit w bit
    assert [f.log_loss for f in base.folds] == [f.log_loss for f in changed.folds]
    assert [f.pinball for f in base.folds] == [f.pinball for f in changed.folds]
    assert base.direction_params == changed.direction_params
    assert base.quantile_params == changed.quantile_params
    # zmiana jest widoczna w danych zbioru zamkniętego (test nie jest pusty)
    assert not np.array_equal(base.holdout.ret, changed.holdout.ret)


def test_holdout_rows_excluded_from_dev_by_purging() -> None:
    src = synthetic_source(days=200, beta=0.0, pairs=PAIRS[:1])
    data = build_dataset(src, until(200))
    p = plan(data.as_of, data.until_ms, SMALL.split)
    boundary = (data.as_of < p.holdout_start_ms) & (data.as_of + HORIZON_MS > p.holdout_start_ms)
    assert boundary.sum() == 23  # 23 godziny przed zbiorem zamkniętym: etykieta w nim
    assert not np.any(p.dev & boundary)
    assert not np.any(p.holdout & boundary)
