"""Zbiór treningowy z cech `fs-1p` i etykiet 24 h, z hashem i strażnikiem wycieku.

Roadmapa E8, zakres 2 ścieżki pracy, z decyzją właściciela 01.12.2026 (karta E8): cechy
liczone modułem `features` (ta sama funkcja `pair_frame` co feature store i agenci E7) ze
świec `candles_ref` w `MarketView(U)`, a nie czytane z `feature_values` (na staging pustej
do E7; G5p: przeliczenie = zapis w bazie bit w bit).

Każda cecha pochodzi od dostawcy (`FeatureProvider`), który liczy ją z `MarketView` i podaje
dla każdego wiersza chwilę dostępności (`available_at`). Strażnik wycieku (G8p: cecha-pułapka
z przyszłym zwrotem wykryta i odrzucona) ma trzy warstwy, każda łapie inny rodzaj pułapki:

1. kontrola dat: `available_at > as_of` w którymkolwiek wierszu → dostawca odrzucony;
2. test obcięcia: w losowych chwilach t dostawca liczony z `MarketView(t)` musi zwrócić
   tylko wiersze `as_of ≤ t`, a wartość w t bit w bit równą wartości z pełnej historii;
3. strażnik statystyczny (`screen_leaks`, tylko na danych rozwojowych, nigdy na zbiorze
   zamkniętym): AUC pojedynczej cechy względem kierunku poza [0,2; 0,8] → cecha odrzucona
   jako podejrzana o wyciek (prawdziwe cechy rynkowe mają AUC bliskie 0,5).

Odrzucone cechy i powód trafiają do manifestu i raportu.
"""

from __future__ import annotations

import hashlib
import random
import struct
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Protocol

import numpy as np
import numpy.typing as npt
import polars as pl

from goatcash.features.api import (
    FEATURE_NAMES,
    MarketView,
    Pair,
    RefCandleSource,
    feature_set_version,
    pair_frame,
)
from goatcash.marketdata.api import HOUR_MS
from goatcash.ml._impl.labels import (
    HORIZON_HOURS,
    LABEL_DEFINITION,
    direction,
    forward_log_returns,
    label_definition,
)
from goatcash.ml._impl.metrics import auc

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]

LEAK_AUC = 0.8  # warstwa 3: |AUC − 0,5| > 0,3 → podejrzenie wycieku
MIN_CLASS_ROWS = 200  # warstwa 3 ocenia cechę dopiero przy tylu wierszach każdej klasy


class FeatureProvider(Protocol):
    """Źródło kolumn cech: liczy je z `MarketView` (jedyny dostęp do danych rynkowych)."""

    @property
    def name(self) -> str: ...

    @property
    def columns(self) -> tuple[str, ...]: ...

    def frame(self, view: MarketView, pair: Pair) -> pl.DataFrame:
        """Kolumny `as_of`, `available_at` (ms UTC) i `columns`, wiersz na godzinę."""
        ...


class FS1PProvider:
    """Cechy `fs-1p` (E5, G5p); dostępność = `data_cutoff` (ostatnia użyta świeca)."""

    name = "fs-1p"
    columns: tuple[str, ...] = FEATURE_NAMES

    def frame(self, view: MarketView, pair: Pair) -> pl.DataFrame:
        wide = pair_frame(view, pair)
        return wide.select(
            pl.col("as_of"), pl.col("data_cutoff").alias("available_at"), *self.columns
        )


FS1P = FS1PProvider()


@dataclass(frozen=True, slots=True)
class Dataset:
    """Panel wierszy (para, `as_of`) z cechami i etykietą znaną najpóźniej w `until_ms`."""

    pairs: tuple[Pair, ...]
    pair_idx: npt.NDArray[np.int32]
    as_of: IntArray
    X: FloatArray  # (n, k) NaN = brak wartości (status cechy inny niż ok)
    feature_names: tuple[str, ...]
    ret: FloatArray  # etykieta: zwrot logarytmiczny 24 h
    y: npt.NDArray[np.int8]  # etykieta: kierunek
    until_ms: int
    candles_hash: str
    fs_version: str
    rejected: Mapping[str, str] = field(default_factory=dict[str, str])
    horizon_hours: int = HORIZON_HOURS  # E8 pełne: 4, 24 albo 168

    @property
    def n(self) -> int:
        return int(self.as_of.shape[0])

    def take(self, mask: npt.NDArray[np.bool_]) -> Dataset:
        return replace(
            self,
            pair_idx=self.pair_idx[mask],
            as_of=self.as_of[mask],
            X=self.X[mask],
            ret=self.ret[mask],
            y=self.y[mask],
        )

    def drop_columns(self, names: Mapping[str, str]) -> Dataset:
        keep = [i for i, c in enumerate(self.feature_names) if c not in names]
        return replace(
            self,
            X=self.X[:, keep],
            feature_names=tuple(self.feature_names[i] for i in keep),
            rejected={**self.rejected, **names},
        )

    def digest(self) -> str:
        """SHA-256 zbioru: definicje (cechy, etykieta, wersja fs-1p), bity cech i obu etykiet."""
        h = hashlib.sha256()
        defn = (
            LABEL_DEFINITION
            if self.horizon_hours == HORIZON_HOURS
            else label_definition(self.horizon_hours)
        )
        h.update(f"{defn}|{self.fs_version}|{self.until_ms}|".encode())
        h.update(("|".join(self.feature_names) + "|").encode())
        h.update(("|".join(str(p) for p in self.pairs) + "|").encode())
        h.update(np.ascontiguousarray(self.pair_idx, dtype="<i4").tobytes())
        h.update(np.ascontiguousarray(self.as_of, dtype="<i8").tobytes())
        h.update(np.ascontiguousarray(self.X, dtype="<f8").tobytes())
        h.update(np.ascontiguousarray(self.ret, dtype="<f8").tobytes())
        h.update(np.ascontiguousarray(self.y, dtype="i1").tobytes())
        return h.hexdigest()


def candles_hash(view: MarketView, pairs: Sequence[Pair]) -> str:
    """SHA-256 świec par w widoku (czas i bity OHLCV), definicja jak `data_hash` w E7."""
    digest = hashlib.sha256()
    for pair in sorted(pairs):
        bars = view.bars(pair)
        digest.update(f"{pair.base}/{pair.quote}|{bars.height}|".encode())
        for row in bars.iter_rows():
            digest.update(struct.pack("<q5d", int(row[0]), *(float(v) for v in row[1:])))
    return digest.hexdigest()


def _close_grid(view: MarketView, pair: Pair, as_of: IntArray) -> FloatArray:
    bars = view.bars(pair)
    close = np.full(as_of.shape[0], np.nan)
    if as_of.shape[0] == 0 or bars.is_empty():
        return close
    ts = bars["ts"].to_numpy().astype(np.int64)
    idx = (ts + HOUR_MS - int(as_of[0])) // HOUR_MS
    ok = (idx >= 0) & (idx < as_of.shape[0])
    close[idx[ok]] = bars["close"].to_numpy()[ok]
    return close


def _same_bits(a: float, b: float) -> bool:
    return struct.pack("<d", a) == struct.pack("<d", b)


@dataclass
class _Guard:
    """Warstwy 1 i 2 strażnika (kontrola dat i test obcięcia)."""

    source: RefCandleSource
    samples: Sequence[tuple[Pair, int]]
    rejected: dict[str, str] = field(default_factory=dict[str, str])

    def dates(self, provider: FeatureProvider, pair: Pair, frame: pl.DataFrame) -> None:
        bad = frame.filter(pl.col("available_at") > pl.col("as_of"))
        if bad.height:
            first = int(bad["as_of"][0])
            reason = (
                f"warstwa 1 (kontrola dat): available_at > as_of w {bad.height} wierszach"
                f" ({pair}, pierwszy as_of {first})"
            )
            for c in provider.columns:
                self.rejected.setdefault(c, reason)

    def truncation(self, provider: FeatureProvider, full: Mapping[Pair, pl.DataFrame]) -> None:
        for pair, t in self.samples:
            if pair not in full:
                continue
            cut = provider.frame(MarketView(self.source, t), pair)
            late = cut.filter(pl.col("as_of") > t)
            if late.height:
                reason = (
                    f"warstwa 2 (test obcięcia): dostawca zwrócił {late.height} wierszy"
                    f" spoza MarketView({t}) ({pair})"
                )
                for c in provider.columns:
                    self.rejected.setdefault(c, reason)
                return
            row_cut = cut.filter(pl.col("as_of") == t)
            row_full = full[pair].filter(pl.col("as_of") == t)
            for c in provider.columns:
                a = float("nan") if row_cut.is_empty() else float(row_cut[c][0])
                b = float("nan") if row_full.is_empty() else float(row_full[c][0])
                if not _same_bits(a, b):
                    self.rejected.setdefault(
                        c,
                        f"warstwa 2 (test obcięcia): wartość z danych do t={t} ({pair})"
                        " ≠ wartość z pełnej historii",
                    )


def _samples(
    view: MarketView, pairs: Sequence[Pair], count: int, seed: int
) -> list[tuple[Pair, int]]:
    rng = random.Random(seed)  # noqa: S311 (wybór chwil testu obcięcia, nie kryptografia)
    out: list[tuple[Pair, int]] = []
    spans: list[tuple[Pair, int, int]] = []
    for pair in pairs:
        bars = view.bars(pair)
        if bars.height > HORIZON_HOURS:
            first = int(bars["ts"][0]) + HOUR_MS
            last = int(bars["ts"][-1]) + HOUR_MS
            spans.append((pair, first, last))
    if not spans:
        return out
    for _ in range(count):
        pair, first, last = spans[rng.randrange(len(spans))]
        hours = (last - first) // HOUR_MS
        out.append((pair, first + rng.randint(hours // 2, hours) * HOUR_MS))
    return out


def build_dataset(  # noqa: PLR0913 (parametry zbioru)
    source: RefCandleSource,
    until_ms: int,
    *,
    pairs: Sequence[Pair] | None = None,
    providers: Sequence[FeatureProvider] = (FS1P,),
    pit_samples: int = 12,
    seed: int = 0,
    horizon_hours: int = HORIZON_HOURS,
) -> Dataset:
    """Zbiór wierszy z etykietą znaną w `until_ms` (`as_of + horyzont ≤ until_ms`; domyślnie
    24 h, od E8 pełnego także 4 h i 7 d: `horizon_hours`).

    Warstwy 1 i 2 strażnika wycieku działają tu (bez etykiet); kolumny odrzucone nie trafiają
    do `X`, a powód jest w `Dataset.rejected`.
    """
    if until_ms % HOUR_MS:
        raise ValueError("until_ms musi być pełną godziną")
    view = MarketView(source, until_ms)
    chosen = tuple(sorted(pairs if pairs is not None else source.pairs()))
    guard = _Guard(source, _samples(view, chosen, pit_samples, seed))
    frames: dict[str, dict[Pair, pl.DataFrame]] = {}
    for provider in providers:
        per_pair: dict[Pair, pl.DataFrame] = {}
        for pair in chosen:
            frame = provider.frame(view, pair).with_columns(
                pl.col("as_of").cast(pl.Int64), pl.col("available_at").cast(pl.Int64)
            )
            guard.dates(provider, pair, frame)
            per_pair[pair] = frame
        guard.truncation(provider, per_pair)
        frames[provider.name] = per_pair
    columns = [c for p in providers for c in p.columns]
    kept = [c for c in columns if c not in guard.rejected]

    parts_idx: list[npt.NDArray[np.int32]] = []
    parts_as_of: list[IntArray] = []
    parts_x: list[FloatArray] = []
    parts_ret: list[FloatArray] = []
    for k, pair in enumerate(chosen):
        base = frames[providers[0].name][pair]
        if base.is_empty():
            continue
        as_of = base["as_of"].to_numpy().astype(np.int64)
        grid_ok = np.all(np.diff(as_of) == HOUR_MS) if as_of.shape[0] > 1 else True
        if not grid_ok:
            raise ValueError(f"{pair}: siatka godzin nieciągła")
        x = np.full((as_of.shape[0], len(kept)), np.nan)
        for provider in providers:
            frame = frames[provider.name][pair]
            joined = base.select("as_of").join(frame, on="as_of", how="left")
            for c in provider.columns:
                if c in kept:
                    x[:, kept.index(c)] = joined[c].cast(pl.Float64).fill_null(np.nan).to_numpy()
        ret = forward_log_returns(_close_grid(view, pair, as_of), horizon_hours)
        ok = np.isfinite(ret) & (as_of + horizon_hours * HOUR_MS <= until_ms)
        parts_idx.append(np.full(int(ok.sum()), k, dtype=np.int32))
        parts_as_of.append(as_of[ok])
        parts_x.append(x[ok])
        parts_ret.append(ret[ok])
    if parts_idx:
        pair_idx = np.concatenate(parts_idx)
        as_of_all = np.concatenate(parts_as_of)
        x_all = np.concatenate(parts_x)
        ret_all = np.concatenate(parts_ret)
    else:
        pair_idx = np.zeros(0, dtype=np.int32)
        as_of_all = np.zeros(0, dtype=np.int64)
        x_all = np.zeros((0, len(kept)))
        ret_all = np.zeros(0)
    order = np.lexsort((pair_idx, as_of_all))  # po czasie, potem po parze
    return Dataset(
        pairs=chosen,
        pair_idx=pair_idx[order],
        as_of=as_of_all[order],
        X=x_all[order],
        feature_names=tuple(kept),
        ret=ret_all[order],
        y=direction(ret_all[order]),
        until_ms=until_ms,
        candles_hash=candles_hash(view, chosen),
        fs_version=feature_set_version(),
        rejected=dict(guard.rejected),
        horizon_hours=horizon_hours,
    )


def screen_leaks(data: Dataset, dev: npt.NDArray[np.bool_], threshold: float = LEAK_AUC) -> Dataset:
    """Warstwa 3 strażnika: cechy z AUC poza [1 − próg; próg] na wierszach `dev` odrzucone.

    `dev` to wyłącznie dane rozwojowe (bez zbioru zamkniętego), więc strażnik nie patrzy
    na etykiety zbioru zamkniętego.
    """
    bad: dict[str, str] = {}
    y = data.y[dev]
    for j, name in enumerate(data.feature_names):
        col = data.X[dev, j]
        fin = np.isfinite(col)
        n1 = int(y[fin].sum())
        n0 = int(fin.sum()) - n1
        if min(n0, n1) < MIN_CLASS_ROWS:
            continue
        a = auc(col[fin], y[fin])
        if a > threshold or a < 1.0 - threshold:
            bad[name] = (
                f"warstwa 3 (strażnik statystyczny): AUC pojedynczej cechy {a:.3f} poza"
                f" [{1.0 - threshold:.1f}; {threshold:.1f}] na danych rozwojowych"
            )
    return data.drop_columns(bad) if bad else data
