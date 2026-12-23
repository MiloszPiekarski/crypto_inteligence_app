"""Etykieta potrójnej bariery w R na świecach 1 min (Mózg AI, krok M3, karta M3 pkt 2).

Uogólnienie `signals/_impl/barriers.py` (E19) w nowym pliku: zamiast barier w σ stop = 1 R
(odległość wejścia od stopu kandydata), cel = `target_r` R (asymetryczny, z rodziny), limit
czasu w minutach, koszty w R. Te same zasady co silnik minutowy M2 (`backtest`):

- wejście: otwarcie pierwszej minuty zaczynającej się nie wcześniej niż `decided_ms +
  latency_ms` (chwila decyzji = chwila poznania świecy, archiwum t + 65 s, M44);
- bariery sprawdzane od minuty wejścia (otwarcie minuty to pierwsza cena po wejściu);
- stop: otwarcie za stopem (luka) = wyjście po otwarciu, dotknięcie = wyjście po stopie;
- cel: cena musi przejść przez cel (limit, kolejka), wyjście po celu z prowizją maker;
- świeca z obiema barierami = stop;
- koniec czasu: wyjście po zamknięciu ostatniej minuty limitu;
- koszty: prowizja taker na wejściu i na wyjściu stopem albo czasem, maker na celu, plus
  poślizg `slippage` (ułamek ceny) na stronach taker; w R = koszt / ryzyko na jednostkę.

Funding (decyzja M57): rozliczenia w chwilach `ts` z przedziału (początek minuty wejścia,
początek minuty wyjścia] trafiają do wyniku po cenie otwarcia minuty rozliczenia; long płaci
dodatnią stawkę, short ją dostaje (`funding_r`, wchodzi do `r_net`).

Etykieta jest znana po poznaniu minuty wyjścia (`known_ms` = jej początek + 65 s): trening
może jej użyć tylko, gdy `known_ms` ≤ początek okna walidacji (decyzja M17).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

import numpy as np
import numpy.typing as npt

MINUTE_MS = 60_000
KNOWN_AFTER_MS = MINUTE_MS + 5_000  # decyzja M44
FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]
Side = Literal["long", "short"]
Reason = Literal["target", "stop", "time", "invalid", "unknown"]


@dataclass(frozen=True, slots=True)
class Candidate:
    """Kandydat skanera: kierunek, stop i parametry rodziny (skaner nie decyduje)."""

    family: str
    side: Side
    decided_ms: int  # chwila poznania danych, na których skaner go zgłosił
    reference: float  # cena odniesienia skanera (zamknięcie minuty decyzji)
    stop: float
    target_r: float
    max_minutes: int


@dataclass(frozen=True, slots=True)
class Costs:
    taker: float = 0.0005
    maker: float = 0.0002
    slippage: float = 0.0003  # na stronę taker (ułamek ceny)


@dataclass(frozen=True, slots=True)
class RLabel:
    reason: Reason
    entry_ms: int
    entry: float
    exit_ms: int
    exit: float
    risk: float  # |wejście − stop| na jednostkę
    r_gross: float
    cost_r: float
    known_ms: int
    funding_r: float = 0.0  # funding w R (dodatni = przychód pozycji), M57

    @property
    def r_net(self) -> float:
        return self.r_gross - self.cost_r + self.funding_r


@dataclass(frozen=True, slots=True)
class FundingRates:
    """Rozliczenia fundingu jednej pary: chwila rozliczenia (ms) i stawka (ułamek), rosnąco."""

    ts: IntArray
    rate: FloatArray

    def __post_init__(self) -> None:
        if len(self.ts) != len(self.rate):
            raise ValueError("chwile i stawki fundingu różnej długości")
        if len(self.ts) > 1 and not bool(np.all(np.diff(self.ts) > 0)):
            raise ValueError("rozliczenia fundingu nieposortowane albo z powtórzeniem")


@dataclass(frozen=True, slots=True)
class MinuteBars:
    """Kolumny świec jednej pary, posortowane po `ts`, bez powtórzeń."""

    ts: IntArray
    open: FloatArray
    high: FloatArray
    low: FloatArray
    close: FloatArray

    def __post_init__(self) -> None:
        n = len(self.ts)
        if any(len(a) != n for a in (self.open, self.high, self.low, self.close)):
            raise ValueError("kolumny świec różnej długości")
        if n > 1 and not bool(np.all(np.diff(self.ts) > 0)):
            raise ValueError("świece nieposortowane albo z powtórzeniem")


def _beyond(price: float, level: Decimal, *, above: bool) -> bool:
    """Czy cena przeszła przez poziom (ściśle). Daleko od granicy porównanie float; przy
    granicy dokładne (Decimal z zapisu ceny), żeby błąd zaokrąglenia nie dał wypełnienia."""
    lv = float(level)
    if abs(price - lv) > 1e-9 * abs(lv):
        return price > lv if above else price < lv
    exact = Decimal(repr(price))
    return exact > level if above else exact < level


def _none(reason: Reason, cand: Candidate) -> RLabel:
    return RLabel(reason, 0, 0.0, 0, 0.0, 0.0, 0.0, 0.0, cand.decided_ms)


def _funding_pnl(
    bars: MinuteBars, funding: FundingRates | None, start: int, exit_i: int, long: bool
) -> float:
    """Funding na jednostkę za rozliczenia w (ts[start], ts[exit_i]] (M57)."""
    if funding is None or not len(funding.ts):
        return 0.0
    lo = int(np.searchsorted(funding.ts, int(bars.ts[start]), side="right"))
    hi = int(np.searchsorted(funding.ts, int(bars.ts[exit_i]), side="right"))
    total = 0.0
    for j in range(lo, hi):
        t, rate = int(funding.ts[j]), float(funding.rate[j])
        k = min(int(np.searchsorted(bars.ts, t, side="left")), len(bars.ts) - 1)
        total += (-rate if long else rate) * float(bars.open[k])
    return total


def label_r(
    bars: MinuteBars,
    cand: Candidate,
    costs: Costs = Costs(),
    latency_ms: int = 500,
    funding: FundingRates | None = None,
) -> RLabel:
    long = cand.side == "long"
    start = int(np.searchsorted(bars.ts, cand.decided_ms + latency_ms, side="left"))
    if start >= len(bars.ts):
        return _none("unknown", cand)
    entry = float(bars.open[start])
    risk = entry - cand.stop if long else cand.stop - entry
    if risk <= 0 or cand.target_r <= 0:
        return _none("invalid", cand)  # stop już przekroczony przy wejściu
    # cel dokładnie (Decimal z zapisu cen): float dawał np. 97,02000000000001 i „przejście”
    # przez cel przy dołku równym celowi (Hypothesis, zgodność z silnikiem M2)
    d_entry, d_stop, d_r = (
        Decimal(repr(entry)),
        Decimal(repr(cand.stop)),
        Decimal(repr(cand.target_r)),
    )
    d_target = d_entry + d_r * (d_entry - d_stop) if long else d_entry - d_r * (d_stop - d_entry)
    target = float(d_target)
    last = start + cand.max_minutes - 1
    if last >= len(bars.ts):
        return _none("unknown", cand)  # limit czasu poza danymi: wynik nieznany
    reason: Reason = "time"
    exit_i, exit_price = last, float(bars.close[last])
    for i in range(start, last + 1):
        o, h, low = float(bars.open[i]), float(bars.high[i]), float(bars.low[i])
        if long:
            if i > start and o <= cand.stop:
                reason, exit_i, exit_price = "stop", i, o
                break
            if low <= cand.stop:
                reason, exit_i, exit_price = "stop", i, cand.stop
                break
            if _beyond(h, d_target, above=True):
                reason, exit_i, exit_price = "target", i, target
                break
        else:
            if i > start and o >= cand.stop:
                reason, exit_i, exit_price = "stop", i, o
                break
            if h >= cand.stop:
                reason, exit_i, exit_price = "stop", i, cand.stop
                break
            if _beyond(low, d_target, above=False):
                reason, exit_i, exit_price = "target", i, target
                break
    move = exit_price - entry if long else entry - exit_price
    exit_fee = costs.maker if reason == "target" else costs.taker
    exit_slip = 0.0 if reason == "target" else costs.slippage
    cost = entry * (costs.taker + costs.slippage) + exit_price * (exit_fee + exit_slip)
    exit_ms = int(bars.ts[exit_i])
    return RLabel(
        reason,
        int(bars.ts[start]),
        entry,
        exit_ms,
        exit_price,
        risk,
        move / risk,
        cost / risk,
        exit_ms + KNOWN_AFTER_MS,
        _funding_pnl(bars, funding, start, exit_i, long) / risk,
    )


def label_episodes(
    bars: MinuteBars,
    candidates: Sequence[Candidate],
    costs: Costs = Costs(),
    funding: FundingRates | None = None,
) -> list[tuple[Candidate, RLabel]]:
    """Epizody (M18) z etykietami, liczone kolejno: kandydat rodziny w trakcie trwającego
    epizodu tej rodziny jest pomijany bez etykietowania (lata minut: etykietujemy tylko
    epizody). Ten sam wynik co `episodes(candidates, [label_r(...) ...])`."""
    busy_until: dict[str, int] = {}
    kept: list[tuple[Candidate, RLabel]] = []
    for cand in sorted(candidates, key=lambda c: c.decided_ms):
        if cand.decided_ms < busy_until.get(cand.family, -1):
            continue
        lab = label_r(bars, cand, costs, funding=funding)
        if lab.reason in {"invalid", "unknown"}:
            continue
        kept.append((cand, lab))
        busy_until[cand.family] = lab.known_ms
    return kept
