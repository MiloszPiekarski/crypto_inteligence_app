"""Podziały walk-forward i etykiety bez zaglądania w przyszłość (G8p, sprawdzenie `leakage`).

Właściwości (Hypothesis, dowolne długości historii i konfiguracje):
- etykieta każdego wiersza treningu kończy się przed walidacją o co najmniej przerwę
  embarga (purging 24 h + embargo);
- uczenie kończy się przed fragmentem kalibracji z tą samą przerwą;
- zbiór zamknięty nie trafia do treningu żadnego foldu ani modelu rozwojowego,
  a walidacja foldów nie dotyka etykiet kończących się w zbiorze zamkniętym;
- zbiór ma tylko wiersze z etykietą znaną w `until` (as_of + 24 h ≤ until).
"""

from __future__ import annotations

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st
from ml_helpers import DAY, PAIRS, T0, H, synthetic_source, until

from goatcash.ml.api import (
    HORIZON_MS,
    SplitConfig,
    build_dataset,
    embargo_ms,
    floor_day,
    plan,
)


def hourly(days: int, pairs: int = 2) -> np.ndarray:
    hours = np.arange(days * 24, dtype=np.int64) * H + T0 + H
    return np.repeat(hours, pairs)


configs = st.builds(
    SplitConfig,
    holdout_days=st.integers(20, 120),
    min_train_days=st.integers(30, 200),
    val_days=st.integers(10, 90),
    embargo_frac=st.sampled_from([0.0, 0.01, 0.05]),
    cal_frac=st.sampled_from([0.1, 0.2, 0.3]),
)


@settings(max_examples=150, deadline=None)
@given(st.integers(200, 900), configs)
def test_purging_embargo_and_holdout(days: int, config: SplitConfig) -> None:
    as_of = hourly(days)
    end = T0 + days * DAY
    p = plan(as_of, end, config)
    gap = embargo_ms(int(as_of.min()), end, config.embargo_frac)
    assert p.embargo_ms == gap
    assert p.holdout_start_ms == floor_day(end - config.holdout_days * DAY)
    holdout = as_of >= p.holdout_start_ms
    assert np.array_equal(p.holdout, holdout)
    # dev: etykieta kończy się najpóźniej na początku zbioru zamkniętego
    assert np.all(as_of[p.dev] + HORIZON_MS <= p.holdout_start_ms)
    for split in [*(f.train for f in p.folds), p.final_dev]:
        trained = split.fit | split.cal
        assert not np.any(trained & holdout)
        assert not np.any(trained & ~p.dev)
    # uczenie kończy się przed kalibracją z przerwą embarga także w modelu produkcyjnym
    for split in [*(f.train for f in p.folds), p.final_dev, p.production]:
        if split.fit.any() and split.cal.any():
            assert int(as_of[split.fit].max()) + HORIZON_MS + gap <= int(as_of[split.cal].min())
    # model rozwojowy (oceniany na zbiorze zamkniętym): przerwa embarga przed zbiorem zamkniętym
    final = p.final_dev.fit | p.final_dev.cal
    if final.any():
        assert int(as_of[final].max()) + HORIZON_MS + gap <= p.holdout_start_ms
    for fold in p.folds:
        trained = fold.train.fit | fold.train.cal
        assert fold.train.fit.any()
        assert fold.train.cal.any()
        v_min = int(as_of[fold.val].min())
        assert int(as_of[trained].max()) + HORIZON_MS + gap <= v_min
        assert not np.any(fold.val & ~p.dev)
        assert v_min >= fold.val_start_ms
        assert int(as_of[fold.val].max()) < fold.val_end_ms
    # foldy rozłączne i rosnące (okno rozszerzające)
    starts = [f.val_start_ms for f in p.folds]
    assert starts == sorted(starts)
    for a, b in zip(p.folds, p.folds[1:], strict=False):
        assert a.val_end_ms <= b.val_start_ms
        assert int((a.train.fit | a.train.cal).sum()) <= int((b.train.fit | b.train.cal).sum())
    # produkcja: wszystkie wiersze z etykietą do końca danych, uczenie przed kalibracją
    prod = p.production.fit | p.production.cal
    assert np.all(as_of[prod] + HORIZON_MS <= end)


def test_fold_without_training_rows_is_skipped() -> None:
    # Przypadek znaleziony przez Hypothesis: przerwa embarga (5% z 600 dni = 30 dni) równa
    # minimalnemu treningowi zostawia pierwszy fold bez wierszy uczących.
    config = SplitConfig(
        holdout_days=20, min_train_days=30, val_days=10, embargo_frac=0.05, cal_frac=0.1
    )
    p = plan(hourly(600), T0 + 600 * DAY, config)
    assert p.folds
    assert all(f.train.fit.any() and f.train.cal.any() for f in p.folds)
    assert [f.index for f in p.folds] == list(range(len(p.folds)))


def test_embargo_is_one_percent_of_history() -> None:
    first, end = T0, T0 + 1000 * DAY  # 24 000 h → 240 h
    assert embargo_ms(first, end, 0.01) == 240 * H
    # ⌈1%⌉: zaokrąglenie w górę (24 001 h → 240,01 → 241 h; audyt E8, M01)
    assert embargo_ms(first, end + H, 0.01) == 241 * H
    assert embargo_ms(first, first + 150 * H, 0.01) == 2 * H


def test_default_split_matches_owner_decisions() -> None:
    # Karta E8: zbiór zamknięty = ostatnie 6 miesięcy (182 dni), embargo 1% (decyzja 6),
    # pierwszy trening ≥ 365 dni, walidacja co 91 dni, kalibracja = ostatnie 20% treningu
    # (`metody.md`, sekcja 5). Zmiana wartości domyślnej to zmiana decyzji (audyt E8, M02, M03).
    c = SplitConfig()
    assert (c.holdout_days, c.min_train_days, c.val_days, c.embargo_frac, c.cal_frac) == (
        182,
        365,
        91,
        0.01,
        0.2,
    )


def test_dataset_has_only_labels_known_at_until() -> None:
    src = synthetic_source(days=40, beta=0.0, pairs=PAIRS[:2])
    end = until(40) - 5 * H
    data = build_dataset(src, end)
    assert data.n > 0
    assert int(data.as_of.max()) + HORIZON_MS <= end
    # wiersz tuż przed granicą (etykieta jeszcze nieznana) nie trafia do zbioru
    assert end - H not in set(data.as_of.tolist())
    assert end - HORIZON_MS in set(data.as_of.tolist())


def test_label_is_future_close_ratio_from_view() -> None:
    src = synthetic_source(days=30, beta=0.0, pairs=PAIRS[:1])
    data = build_dataset(src, until(30))
    bars = {
        b.ts_ms + H: b.close
        for b in src.ref_bars(PAIRS[0], close_until_ms=until(30), known_at_ms=None)
    }
    for i in range(0, data.n, 97):
        t = int(data.as_of[i])
        assert data.ret[i] == np.log(bars[t + HORIZON_MS] / bars[t])
        assert data.y[i] == int(data.ret[i] > 0)


def test_changing_future_candles_does_not_change_past_rows() -> None:
    # Brak zaglądania w przyszłość: zmiana świec po chwili T nie zmienia cech wierszy z
    # as_of ≤ T ani etykiet wierszy z as_of + 24 h ≤ T.
    pairs = PAIRS[:2]
    src = synthetic_source(days=40, beta=0.3, pairs=pairs)
    cut = T0 + 25 * DAY
    changed = {
        p: [
            b
            if b.ts_ms + H <= cut
            else type(b)(
                b.ts_ms,
                b.open * 1.5,
                b.high * 1.5,
                b.low * 1.5,
                b.close * 1.5,
                b.volume,
                b.ingested_at_ms,
            )
            for b in src.ref_bars(p, close_until_ms=until(40), known_at_ms=None)
        ]
        for p in pairs
    }
    from goatcash.features.api import InMemoryRefSource  # noqa: PLC0415

    a = build_dataset(src, until(40))
    b = build_dataset(InMemoryRefSource(changed), until(40))
    past = a.as_of + HORIZON_MS <= cut
    assert np.array_equal(a.as_of, b.as_of)
    assert np.array_equal(a.X[a.as_of <= cut], b.X[b.as_of <= cut], equal_nan=True)
    assert np.array_equal(a.ret[past], b.ret[past])
    assert not np.array_equal(a.ret[~past], b.ret[~past])
