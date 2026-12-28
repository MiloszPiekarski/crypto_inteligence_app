"""Panel danych agentów: świece i cechy `fs-1p` par z `MarketView`, jako tablice numpy.

Agent widzi dane wyłącznie przez `MarketView` (roadmapa E7, zakres 1): `Panel.from_view`
czyta świece (`view.bars`) i liczy cechy tą samą funkcją co E5 (`pair_frame`), więc wiersz
panelu w chwili t zależy tylko od danych zamkniętych najpóźniej w t (G5p: cechy z danych
obciętych do t = cechy z pełnego przeliczenia, bit w bit).

Wiersz i panelu pary to chwila `as_of_i = first_as_of + i · 1 h` (świeca `ts = as_of_i − 1 h`
zamknięta); siatka jest ciągła od pierwszej świecy pary, brak świecy = `close` NaN, cechy
NaN (status inny niż `ok`). `Panel.until(t)` obcina panel do wierszy `as_of ≤ t`: to samo,
co panel zbudowany z `MarketView(t)` (test point-in-time agentów, bramka G7p), więc kalibracja
walk-forward liczy panel raz i obcina go dla kolejnych chwil zamiast czytać dane od nowa.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt

from goatcash.features.api import (
    FEATURE_NAMES,
    MarketView,
    Pair,
    floor_hour,
    pair_frame,
    status_column,
)
from goatcash.marketdata.api import HOUR_MS

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]
HORIZON_HOURS = 24
HORIZON_MS = HORIZON_HOURS * HOUR_MS
DAY_MS = 24 * HOUR_MS
FEATURE_INDEX: dict[str, int] = {name: i for i, name in enumerate(FEATURE_NAMES)}


class InsufficientDataError(ValueError):
    """Za mało danych, żeby agent wydał dowód (brak świecy w `as_of`, rozgrzewka cech itp.)."""


@dataclass(frozen=True, slots=True)
class PairHistory:
    """Historia jednej pary na ciągłej siatce godzin (wiersz i: `as_of = first_as_of + i h`)."""

    pair: Pair
    first_as_of_ms: int
    close: FloatArray  # zamknięcie świecy kończącej się w as_of; NaN: brak świecy
    features: FloatArray  # (n, 19) w kolejności FEATURE_NAMES; NaN, gdy status ≠ ok
    data_cutoff_ms: IntArray  # zamknięcie ostatniej świecy do as_of; -1: brak
    # E7 pełne (agent Levels, Data Quality): maksimum, minimum i wolumen tej samej świecy co
    # `close` (NaN: brak świecy); puste tablice = panel bez tych kolumn (zbudowany ręcznie).
    high: FloatArray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    low: FloatArray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    volume: FloatArray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    # E7 pełne (agent Derivatives): funding (średnia giełd, ostatnia stawka znana w as_of)
    # i open interest w walucie bazowej (suma giełd) na tej samej siatce; puste = bez danych
    # derywatów (`derivatives.attach_derivatives` je dokłada).
    funding: FloatArray = field(default_factory=lambda: np.empty(0, dtype=np.float64))
    open_interest: FloatArray = field(default_factory=lambda: np.empty(0, dtype=np.float64))

    @property
    def n(self) -> int:
        return int(self.close.shape[0])

    def as_of_ms(self, i: int) -> int:
        return self.first_as_of_ms + i * HOUR_MS

    def as_of_array(self) -> IntArray:
        return self.first_as_of_ms + np.arange(self.n, dtype=np.int64) * HOUR_MS

    def last_index(self, t_ms: int) -> int:
        """Indeks ostatniego wiersza z `as_of ≤ t` (−1: brak takiego wiersza)."""
        if self.n == 0 or t_ms < self.first_as_of_ms:
            return -1
        return min(self.n - 1, (t_ms - self.first_as_of_ms) // HOUR_MS)

    def index_at(self, as_of_ms: int) -> int:
        """Indeks wiersza dokładnie w `as_of` (−1, gdy poza siatką albo niewyrównany)."""
        if (as_of_ms - self.first_as_of_ms) % HOUR_MS:
            return -1
        i = (as_of_ms - self.first_as_of_ms) // HOUR_MS
        return int(i) if 0 <= i < self.n else -1

    def until(self, t_ms: int) -> PairHistory:
        end = self.last_index(t_ms) + 1
        return PairHistory(
            self.pair,
            self.first_as_of_ms,
            self.close[:end],
            self.features[:end],
            self.data_cutoff_ms[:end],
            self.high[:end],
            self.low[:end],
            self.volume[:end],
            self.funding[:end],
            self.open_interest[:end],
        )

    def feature(self, name: str) -> FloatArray:
        return self.features[:, FEATURE_INDEX[name]]

    def forward_log_returns(self, steps: int = HORIZON_HOURS) -> FloatArray:
        """r_i = ln(close_{i+steps} / close_i): zwrot w horyzoncie od wiersza i (NaN: brak).

        Wartość istnieje tylko dla wierszy, których horyzont zamknął się w panelu, czyli
        `as_of_i + horyzont ≤` ostatnie `as_of` panelu (dla panelu obciętego do t: znana w t).
        """
        out = np.full(self.n, math.nan)
        if self.n > steps:
            out[: self.n - steps] = np.log(self.close[steps:] / self.close[: self.n - steps])
        return out

    def hourly_log_returns(self) -> FloatArray:
        """r_i = ln(close_i / close_{i−1}) (NaN, gdy brak którejś świecy; r_0 = NaN)."""
        out = np.full(self.n, math.nan)
        if self.n > 1:
            out[1:] = np.log(self.close[1:] / self.close[:-1])
        return out


def _empty(pair: Pair) -> PairHistory:
    return PairHistory(
        pair,
        0,
        np.empty(0, dtype=np.float64),
        np.empty((0, len(FEATURE_NAMES)), dtype=np.float64),
        np.empty(0, dtype=np.int64),
    )


def pair_history(view: MarketView, pair: Pair) -> PairHistory:
    """Historia pary w widoku: świece z `view.bars`, cechy z `pair_frame` (kod E5)."""
    frame = pair_frame(view, pair)
    if frame.is_empty():
        return _empty(pair)
    bars = view.bars(pair)
    as_of = frame["as_of"].to_numpy().astype(np.int64)
    first = int(as_of[0])
    n = int(as_of.shape[0])
    if not np.array_equal(as_of, first + np.arange(n, dtype=np.int64) * HOUR_MS):
        raise ValueError(f"{pair}: siatka cech nie jest ciągła")
    idx = (bars["ts"].to_numpy().astype(np.int64) + HOUR_MS - first) // HOUR_MS
    cols: dict[str, FloatArray] = {}
    for col in ("close", "high", "low", "volume"):
        arr = np.full(n, math.nan)
        arr[idx] = bars[col].to_numpy().astype(np.float64)
        cols[col] = arr
    close = cols["close"]
    features = np.full((n, len(FEATURE_NAMES)), math.nan)
    for j, name in enumerate(FEATURE_NAMES):
        ok = (frame[status_column(name)] == "ok").to_numpy()
        values = frame[name].to_numpy().astype(np.float64)
        features[:, j] = np.where(ok, values, math.nan)
    cutoff = frame["data_cutoff"].fill_null(-1).to_numpy().astype(np.int64)
    return PairHistory(
        pair, first, close, features, cutoff, cols["high"], cols["low"], cols["volume"]
    )


@dataclass(frozen=True, slots=True)
class Panel:
    """Historie par znane w chwili `as_of_ms` (wiersze z `as_of ≤ as_of_ms`)."""

    as_of_ms: int
    histories: Mapping[Pair, PairHistory]

    @classmethod
    def from_view(cls, view: MarketView, pairs: Iterable[Pair]) -> Panel:
        return cls(view.as_of_ms, {p: pair_history(view, p) for p in sorted(set(pairs))})

    def until(self, t_ms: int) -> Panel:
        if t_ms > self.as_of_ms:
            raise ValueError("panel nie zna danych po swoim as_of")
        return Panel(t_ms, {p: h.until(t_ms) for p, h in self.histories.items()})

    def history(self, pair: Pair) -> PairHistory:
        try:
            return self.histories[pair]
        except KeyError as exc:
            raise InsufficientDataError(f"{pair}: para spoza panelu") from exc

    def current(self, pair: Pair) -> tuple[PairHistory, int]:
        """Historia pary i indeks wiersza w `as_of` (świeca zamknięta w `floor(as_of)`).

        Agent wydaje dowód tylko wtedy, gdy ostatnia godzina ma świecę: brak świecy w as_of
        (luka, opóźnienie ingestu, para już nienotowana) = brak dowodu, nie stary dowód.
        """
        hist = self.history(pair)
        i = hist.index_at(floor_hour(self.as_of_ms))
        if i < 0 or not math.isfinite(float(hist.close[i])):
            raise InsufficientDataError(f"{pair}: brak świecy zamkniętej w as_of")
        return hist, i


def require_unique_bases(pairs: Sequence[Pair]) -> None:
    """Jedna para na aktyw bazowy: kontrakt Evidence v1 i klucz Ledgera mają aktyw bez
    kwotowania, więc dwie pary z tym samym aktywem (np. BTC/USDT i BTC/USDC) by się nadpisały
    (uwaga recenzji automatycznej do PR E7; w ścieżce pracy jedno kwotowanie, decyzja D5)."""
    bases = [p.base for p in pairs]
    if len(set(bases)) != len(bases):
        raise ValueError(f"pary z tym samym aktywem bazowym: {sorted(pairs)}")
