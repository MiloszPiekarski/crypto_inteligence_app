"""Pomiar czasu cyklu cech na żywo (`fs-1p` i `fs-1`) bez zapisu (E5, wydajność na A1).

Worker po `candle.closed` liczy cechy każdej pary w chwili `as_of` (`features_at`) i zapisuje
je w jednej transakcji. Pomiar powtarza tylko część liczącą: ten sam widok rynku, te same
źródła (świece z `candles_ref`, serie spoza świec), bez zapisu i bez zdarzeń, więc nadaje się
do uruchomienia obok działającego workera w sesji tylko do odczytu.
"""

from __future__ import annotations

import statistics
import time
from collections.abc import Callable
from dataclasses import dataclass

from goatcash.features._impl.exogenous import ExoSource
from goatcash.features._impl.service import features_at
from goatcash.features._impl.types import Pair
from goatcash.features._impl.view import MarketView, RefCandleSource


@dataclass(frozen=True)
class SetTiming:
    """Czasy jednego zbioru: suma po parach w każdym powtórzeniu i najwolniejsza para."""

    passes_s: tuple[float, ...]
    slowest_pair: Pair | None
    slowest_s: float

    @property
    def median_s(self) -> float:
        return statistics.median(self.passes_s)

    @property
    def max_s(self) -> float:
        return max(self.passes_s)


@dataclass(frozen=True)
class BenchResult:
    as_of_ms: int
    pairs: int
    fs1p: SetTiming
    fs1: SetTiming


def bench_cycle(
    source: RefCandleSource,
    exo: ExoSource,
    as_of_ms: int,
    *,
    repeats: int = 3,
    clock: Callable[[], float] = time.perf_counter,
) -> BenchResult:
    """Czas cyklu na żywo w chwili `as_of_ms` dla wszystkich par źródła: `fs-1p` (sam worker
    przed #518) i `fs-1` (dodatkowo od #518), `repeats` powtórzeń, każde na świeżym widoku."""
    if repeats < 1:
        raise ValueError("repeats musi być ≥ 1")
    pairs = list(source.pairs())

    def time_set(set_exo: ExoSource | None) -> SetTiming:
        passes: list[float] = []
        slowest: tuple[float, Pair | None] = (0.0, None)
        for _ in range(repeats):
            view = MarketView(source, as_of_ms)
            total = 0.0
            for pair in pairs:
                t0 = clock()
                features_at(view, pair, set_exo)
                dt = clock() - t0
                total += dt
                if dt > slowest[0]:
                    slowest = (dt, pair)
            passes.append(total)
        return SetTiming(passes_s=tuple(passes), slowest_pair=slowest[1], slowest_s=slowest[0])

    return BenchResult(as_of_ms=as_of_ms, pairs=len(pairs), fs1p=time_set(None), fs1=time_set(exo))


def _pair(p: Pair | None) -> str:
    return "–" if p is None else f"{p.base}/{p.quote}"


def bench_markdown(result: BenchResult, as_of_iso: str) -> str:
    """Tabela wyniku do logu i zakładki Summary."""
    rows = [
        f"Cykl cech na żywo, chwila {as_of_iso}, par: {result.pairs}, "
        f"powtórzeń: {len(result.fs1p.passes_s)} (bez zapisu)",
        "",
        "| zbiór | mediana cyklu [s] | najdłuższy cykl [s] | najwolniejsza para [s] |",
        "| --- | ---: | ---: | --- |",
    ]
    for name, t in (("fs-1p", result.fs1p), ("fs-1", result.fs1)):
        rows.append(
            f"| {name} | {t.median_s:.3f} | {t.max_s:.3f} | "
            f"{_pair(t.slowest_pair)} {t.slowest_s:.3f} |"
        )
    both = result.fs1p.median_s + result.fs1.median_s
    rows += ["", f"Worker od #518 liczy oba zbiory: mediana razem {both:.3f} s na cykl."]
    return "\n".join(rows)


# Rozmiar bazy przed ciężkim zapisem (np. pełna historia nowej wersji zbioru): sama baza
# i tabela cech z indeksami i chunkami; tylko odczyt katalogu, bez skanu danych.
STORAGE_SQL = (
    "SELECT pg_database_size(current_database()), hypertable_size('feature_values'), "
    "approximate_row_count('feature_values')"
)


def storage_markdown(database_bytes: int, features_bytes: int, features_rows: int) -> str:
    """Rozmiar bazy i `feature_values` (do Summary obok `df` wolumenu)."""
    gb = 1e9
    return "\n".join(
        [
            "| baza | rozmiar [GB] |",
            "| --- | ---: |",
            f"| cała baza | {database_bytes / gb:.2f} |",
            f"| `feature_values` (z indeksami) | {features_bytes / gb:.2f} |",
            "",
            f"`feature_values`: ok. {features_rows / 1e6:.2f} mln wierszy (przybliżenie).",
        ]
    )
