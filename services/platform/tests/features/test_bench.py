"""Pomiar cyklu cech na żywo (`bench`, E5): mierzy dokładnie to, co liczy worker, bez zapisu."""

from __future__ import annotations

from typing import Any

import pytest
from fs_helpers import BTC, ETH, SOL, T0, H, gbm_bars

from goatcash.features._impl.bench import bench_cycle, bench_markdown, storage_markdown
from goatcash.features._impl.exogenous import ExoPoint, InMemoryExoSource
from goatcash.features.api import InMemoryRefSource

N = 200


def _source() -> InMemoryRefSource:
    return InMemoryRefSource(
        {
            BTC: gbm_bars(N, seed=1, price=40_000.0),
            ETH: gbm_bars(N, seed=2, price=2_500.0),
            SOL: gbm_bars(N, seed=3, price=20.0),
        }
    )


def _exo() -> InMemoryExoSource:
    funding = [ExoPoint(T0 + k * 8 * H, 0.0001, T0 + k * 8 * H) for k in range(N // 8)]
    return InMemoryExoSource(funding={ETH: {"okx": funding}}, open_interest={})


class _Clock:
    """Zegar krokowy: każde odczytanie +1 s, więc każda para „trwa” dokładnie 1 s."""

    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        self.t += 1.0
        return self.t


def test_bench_times_every_pair_of_both_sets_per_repeat() -> None:
    res = bench_cycle(_source(), _exo(), T0 + N * H, repeats=2, clock=_Clock())
    assert res.pairs == 3
    for t in (res.fs1p, res.fs1):
        assert t.passes_s == (3.0, 3.0)  # 3 pary x 1 s w każdym z 2 powtórzeń
        assert t.median_s == 3.0
        assert t.max_s == 3.0
        assert t.slowest_s == 1.0
        assert t.slowest_pair is not None


def test_bench_computes_the_same_vectors_as_the_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mierzone wywołania to `features_at` na tym samym widoku: `fs-1p` bez `exo`, `fs-1` z."""
    from goatcash.features._impl import bench  # noqa: PLC0415

    calls: list[tuple[int, str, bool]] = []
    real = bench.features_at  # pyright: ignore[reportPrivateImportUsage]

    def spy(view: Any, pair: Any, exo: Any = None) -> Any:
        calls.append((view.as_of_ms, f"{pair.base}/{pair.quote}", exo is not None))
        return real(view, pair, exo)

    monkeypatch.setattr(bench, "features_at", spy)
    as_of = T0 + N * H
    only_eth = InMemoryRefSource({ETH: gbm_bars(N, seed=2, price=2_500.0)})
    bench_cycle(only_eth, _exo(), as_of, repeats=1)
    assert calls == [(as_of, "ETH/USDT", False), (as_of, "ETH/USDT", True)]


def test_bench_rejects_zero_repeats() -> None:
    with pytest.raises(ValueError, match="repeats"):
        bench_cycle(_source(), _exo(), T0 + N * H, repeats=0)


def test_bench_markdown_lists_both_sets_and_total() -> None:
    res = bench_cycle(_source(), _exo(), T0 + N * H, repeats=1, clock=_Clock())
    md = bench_markdown(res, "2026-12-25T09:00:00+00:00")
    assert "par: 3" in md
    assert "| fs-1p | 3.000 | 3.000 |" in md
    assert "| fs-1 | 3.000 | 3.000 |" in md
    assert "mediana razem 6.000 s" in md


def test_storage_markdown_in_gigabytes() -> None:
    text = storage_markdown(12_340_000_000, 400_000_000, 13_060_000)
    assert "| cała baza | 12.34 |" in text
    assert "| `feature_values` (z indeksami) | 0.40 |" in text
    assert "13.06 mln wierszy" in text
