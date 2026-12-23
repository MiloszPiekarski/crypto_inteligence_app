"""Kontekst decyzji strategii: dane znane w chwili decyzji i nic więcej (E11, F-23).

Silnik wczytuje świece raz przez `MarketView(as_of=koniec testu)` (jedyne wejście danych
rynkowych), ale strategii ich nie podaje: przed decyzją w chwili `t` dopisuje do bufora
kontekstu tylko świece zamknięte najpóźniej w `t` (`ts + 1 h ≤ t`), a oceny E9 tylko znane
w `t` (`known_at ≤ t` i `as_of ≤ t`). Bufor nie zawiera przyszłości, więc strategia nie ma
skąd jej wziąć (brak zaglądania w przyszłość z konstrukcji). Każde jawne żądanie danych po
`t` (świeca, widok, ocena, indeks poza prefiksem) kończy się `LookAheadError`, a silnik nie
łapie tego błędu: backtest strategii, która próbuje sięgnąć w przyszłość, kończy się błędem.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import overload

import polars as pl

from goatcash.features.api import BAR_SCHEMA, LookAheadError
from goatcash.marketdata.api import HOUR_MS

# Ocena łączna starsza niż 2 h nie jest „aktualna” (reguła API E9, drugi audyt E9 P1).
ASSESSMENT_MAX_AGE_MS = 2 * HOUR_MS


@dataclass(frozen=True, slots=True)
class Candle:
    """Świeca 1 h (`ts_ms` = początek godziny, zamknięta w `ts_ms + 1 h`)."""

    ts_ms: int
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True, slots=True)
class AssessmentPoint:
    """Ocena łączna E9 (horyzont 24 h) w backteście: chwila oceny, chwila zapisu, `p_up`."""

    as_of_ms: int
    known_at_ms: int  # `created_at` wiersza `assessments`: od kiedy ocena była znana
    p_up: float | None  # null: brak oceny kierunku (reguła awaryjna bez aktualnego dowodu)


class Prefix[T](Sequence[T]):
    """Prefiks bufora znany w chwili decyzji: długość zamrożona przy tworzeniu kontekstu.

    Indeks poza prefiksem to próba sięgnięcia po dane z przyszłości: `LookAheadError`
    (a nie `IndexError`, który strategia mogłaby przechwycić jako „brak danych”)."""

    __slots__ = ("_data", "_n")

    def __init__(self, data: list[T], n: int) -> None:
        self._data = data
        self._n = n

    def __len__(self) -> int:
        return self._n

    def __iter__(self) -> Iterator[T]:
        # bez tego `Sequence.__iter__` czytałby indeksy aż do błędu, a indeks n to
        # `LookAheadError`: iteracja po danych znanych kończy się na prefiksie
        return iter(self._data[: self._n])

    @overload
    def __getitem__(self, index: int) -> T: ...
    @overload
    def __getitem__(self, index: slice) -> list[T]: ...
    def __getitem__(self, index: int | slice) -> T | list[T]:
        if isinstance(index, slice):
            return self._data[: self._n][index]
        i = index + self._n if index < 0 else index
        if i < 0:
            raise IndexError(index)
        if i >= self._n:
            raise LookAheadError(f"indeks {index} poza danymi znanymi w chwili decyzji")
        return self._data[i]


class Tape:
    """Bufor danych ujawnianych strategii (dopisuje tylko silnik, po kolei w czasie)."""

    def __init__(self) -> None:
        self.ts: list[int] = []
        self.open: list[float] = []
        self.high: list[float] = []
        self.low: list[float] = []
        self.close: list[float] = []
        self.volume: list[float] = []
        self.assessments: list[AssessmentPoint] = []
        self.latest: AssessmentPoint | None = None  # najnowsza z ujawnionych

    def reveal(self, c: Candle) -> None:
        if self.ts and c.ts_ms <= self.ts[-1]:
            raise ValueError("świece ujawniane nie po kolei")
        self.ts.append(c.ts_ms)
        self.open.append(c.open)
        self.high.append(c.high)
        self.low.append(c.low)
        self.close.append(c.close)
        self.volume.append(c.volume)

    def reveal_assessment(self, a: AssessmentPoint) -> None:
        self.assessments.append(a)
        best = self.latest
        if best is None or (a.as_of_ms, a.known_at_ms) > (best.as_of_ms, best.known_at_ms):
            self.latest = a


class DecisionContext:
    """Dane dostępne strategii w chwili decyzji `as_of_ms` (pełna godzina)."""

    def __init__(
        self, tape: Tape, as_of_ms: int, *, in_position: bool, weight: float = 0.0
    ) -> None:
        self._tape = tape
        self.as_of_ms = as_of_ms
        self.in_position = in_position
        # udział pozycji w kapitale na zamknięciu poprzedniej świecy (ze znakiem; rebalans)
        self.weight = weight
        n = len(tape.ts)
        if n and tape.ts[-1] + HOUR_MS > as_of_ms:
            raise LookAheadError("bufor zawiera świecę zamkniętą po chwili decyzji")
        self._n = n
        self._n_assessments = len(tape.assessments)
        self._latest = tape.latest
        if self._latest is not None and max(self._latest.known_at_ms, self._latest.as_of_ms) > (
            as_of_ms
        ):
            raise LookAheadError("bufor zawiera ocenę nieznaną w chwili decyzji")
        self.ts = Prefix(tape.ts, n)
        self.open = Prefix(tape.open, n)
        self.high = Prefix(tape.high, n)
        self.low = Prefix(tape.low, n)
        self.close = Prefix(tape.close, n)
        self.volume = Prefix(tape.volume, n)

    def _check(self, as_of_ms: int | None) -> int:
        if as_of_ms is None:
            return self.as_of_ms
        if as_of_ms > self.as_of_ms:
            raise LookAheadError(f"żądanie danych z chwili {as_of_ms} po chwili decyzji")
        return as_of_ms

    def candle(self, ts_ms: int) -> Candle | None:
        """Świeca zaczynająca się w `ts_ms` (None: brak świecy, luka w danych)."""
        if ts_ms + HOUR_MS > self.as_of_ms:
            raise LookAheadError(f"świeca {ts_ms} zamyka się po chwili decyzji")
        lo, hi = 0, self._n
        ts = self._tape.ts
        while lo < hi:
            mid = (lo + hi) // 2
            if ts[mid] < ts_ms:
                lo = mid + 1
            else:
                hi = mid
        if lo < self._n and ts[lo] == ts_ms:
            t = self._tape
            return Candle(ts_ms, t.open[lo], t.high[lo], t.low[lo], t.close[lo], t.volume[lo])
        return None

    def bars(self, as_of_ms: int | None = None) -> pl.DataFrame:
        """Świece zamknięte najpóźniej w `as_of_ms` (domyślnie: chwila decyzji), kolumny
        jak `MarketView.bars` (`BAR_SCHEMA`)."""
        limit = self._check(as_of_ms)
        t = self._tape
        n = sum(1 for i in range(self._n) if t.ts[i] + HOUR_MS <= limit)
        return pl.DataFrame(
            {
                "ts": t.ts[:n],
                "open": t.open[:n],
                "high": t.high[:n],
                "low": t.low[:n],
                "close": t.close[:n],
                "volume": t.volume[:n],
            },
            schema=BAR_SCHEMA,
        )

    def assessment(self, as_of_ms: int | None = None) -> AssessmentPoint | None:
        """Najnowsza ocena znana w `as_of_ms` (domyślnie: chwila decyzji), nie starsza niż
        2 h; None, gdy takiej nie ma. Najnowsza = największe `as_of`, przy remisie później
        zapisana."""
        limit = self._check(as_of_ms)
        best: AssessmentPoint | None
        if limit == self.as_of_ms:
            # silnik ujawnia ocenę dopiero, gdy `known_at ≤ t` i `as_of ≤ t` (sprawdzone przy
            # tworzeniu kontekstu), więc najnowsza z ujawnionych jest znana w chwili decyzji
            best = self._latest
        else:
            best = None
            for a in self._tape.assessments[: self._n_assessments]:
                if a.known_at_ms > limit or a.as_of_ms > limit:
                    continue
                if best is None or (a.as_of_ms, a.known_at_ms) > (best.as_of_ms, best.known_at_ms):
                    best = a
        if best is None or limit - best.as_of_ms > ASSESSMENT_MAX_AGE_MS:
            return None
        return best
