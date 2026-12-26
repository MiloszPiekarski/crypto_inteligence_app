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
Reason = Literal["target", "stop", "time", "invalid", "unknown", "unfilled"]
Entry = Literal["market", "limit"]
Exits = Literal["single", "scaled"]  # jeden cel albo połowa w pół drogi i stop za ceną (BA-18)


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


def _limit_fill(bars: MinuteBars, cand: Candidate, start: int, fill_minutes: int) -> int | None:
    """Pierwsza minuta okna [start, start + fill_minutes), w której cena przeszła przez limit
    po cenie odniesienia (ściśle: long `low < limit`, short `high > limit`; jak silnik M2)."""
    level = Decimal(repr(cand.reference))
    long = cand.side == "long"
    for i in range(start, min(start + fill_minutes, len(bars.ts))):
        price = float(bars.low[i]) if long else float(bars.high[i])
        if _beyond(price, level, above=not long):
            return i
    return None


def _open_position(
    bars: MinuteBars, cand: Candidate, latency_ms: int, fill_minutes: int, *, limit: bool
) -> tuple[int, float] | RLabel:
    """Minuta i cena wejścia albo etykieta bez transakcji (`unknown`, `unfilled`)."""
    start = int(np.searchsorted(bars.ts, cand.decided_ms + latency_ms, side="left"))
    if start >= len(bars.ts):
        return _none("unknown", cand)
    if not limit:
        return start, float(bars.open[start])
    filled = _limit_fill(bars, cand, start, fill_minutes)
    if filled is not None:
        return filled, cand.reference
    end = start + fill_minutes - 1
    if end >= len(bars.ts):
        return _none("unknown", cand)  # okno zlecenia poza danymi: wynik nieznany
    return RLabel("unfilled", 0, 0.0, 0, 0.0, 0.0, 0.0, 0.0, int(bars.ts[end]) + KNOWN_AFTER_MS)


def _barriers(  # noqa: PLR0913
    bars: MinuteBars, cand: Candidate, start: int, last: int, d_target: Decimal, *, limit: bool
) -> tuple[Reason, int, float]:
    """Przyczyna, minuta i cena wyjścia: stop (luka na otwarciu albo dotknięcie), cel
    (przejście przez poziom), inaczej koniec czasu po zamknięciu ostatniej minuty."""
    long = cand.side == "long"
    target = float(d_target)
    reason: Reason = "time"
    exit_i, exit_price = last, float(bars.close[last])
    for i in range(start, last + 1):
        o, h, low = float(bars.open[i]), float(bars.high[i]), float(bars.low[i])
        if limit and i == start:  # minuta wypełnienia: tylko stop, po cenie stopu
            if (low <= cand.stop) if long else (h >= cand.stop):
                reason, exit_i, exit_price = "stop", i, cand.stop
                break
            continue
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
    return reason, exit_i, exit_price


def _scaled(  # noqa: PLR0913
    bars: MinuteBars,
    cand: Candidate,
    start: int,
    last: int,
    levels: tuple[Decimal, Decimal, Decimal],
    *,
    limit: bool,
) -> tuple[Reason, int, float, int | None]:
    """Jak `_barriers`, z wyjściem na raty (BA-18): przyczyna, minuta i cena końca oraz minuta,
    w której zamknęła się połowa. `levels` = ryzyko, pierwszy cel i cel końcowy."""
    risk, first, target = levels
    long = cand.side == "long"
    sign = 1 if long else -1
    stop, part = Decimal(repr(cand.stop)), None
    for i in range(start, last + 1):
        fill_minute = limit and i == start  # tylko stop, po cenie stopu
        opened = float(bars.open[i])
        best, worst = (bars.high, bars.low) if long else (bars.low, bars.high)
        if i > start and not _beyond(opened, stop, above=long):
            return "stop", i, opened, part
        if not _beyond(float(worst[i]), stop, above=long):
            return "stop", i, float(stop), part
        if fill_minute:
            continue
        if part is None and _beyond(float(best[i]), first, above=long):
            part = i
        if _beyond(float(best[i]), target, above=long):
            return "target", i, float(target), part
        if part is not None:
            trail = Decimal(repr(float(bars.close[i]))) - sign * risk
            stop = max(stop, trail) if long else min(stop, trail)
    return "time", last, float(bars.close[last]), part


def label_r(  # noqa: PLR0913, PLR0917
    bars: MinuteBars,
    cand: Candidate,
    costs: Costs = Costs(),
    latency_ms: int = 500,
    funding: FundingRates | None = None,
    entry_mode: Entry = "market",
    fill_minutes: int = 60,
    exits: Exits = "single",
) -> RLabel:
    """`entry_mode="limit"` (decyzja M61): wejście zleceniem z limitem po cenie odniesienia
    kandydata, ważnym `fill_minutes` minut od minuty wejścia; wypełnienie po cenie limitu
    z prowizją maker, bez poślizgu. Bez wypełnienia: `unfilled` (brak transakcji, znane po
    końcu okna). W minucie wypełnienia działa już stop (dotknięcie = wyjście po stopie,
    ostrożnie: kolejność w minucie nieznana), cel dopiero od następnej minuty; limit czasu
    liczony od minuty wypełnienia.

    `exits="scaled"` (BA-18): `r_gross`, koszty i funding są sumą obu połówek, a `exit` i `reason`
    opisują koniec drugiej."""
    long = cand.side == "long"
    limit = entry_mode == "limit"
    opened = _open_position(bars, cand, latency_ms, fill_minutes, limit=limit)
    if isinstance(opened, RLabel):
        return opened
    start, entry = opened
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
    last = start + cand.max_minutes - 1
    if last >= len(bars.ts):
        return _none("unknown", cand)  # limit czasu poza danymi: wynik nieznany
    part: int | None = None
    d_first = (d_entry + d_target) / 2
    if exits == "scaled":
        levels = (abs(d_entry - d_stop), d_first, d_target)
        reason, exit_i, exit_price, part = _scaled(bars, cand, start, last, levels, limit=limit)
    else:
        reason, exit_i, exit_price = _barriers(bars, cand, start, last, d_target, limit=limit)
    move = exit_price - entry if long else entry - exit_price
    exit_fee = costs.maker if reason == "target" else costs.taker
    exit_slip = 0.0 if reason == "target" else costs.slippage
    entry_rate = costs.maker if limit else costs.taker + costs.slippage
    exit_cost = exit_price * (exit_fee + exit_slip)
    paid = _funding_pnl(bars, funding, start, exit_i, long)
    if part is not None:  # druga połowa zamknięta wcześniej, z limitem po pierwszym celu
        first = float(d_first)
        move = (move + (first - entry if long else entry - first)) / 2
        exit_cost = (exit_cost + first * costs.maker) / 2
        paid = (paid + _funding_pnl(bars, funding, start, part, long)) / 2
    cost = entry * entry_rate + exit_cost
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
        paid / risk,
    )


def label_episodes(  # noqa: PLR0913
    bars: MinuteBars,
    candidates: Sequence[Candidate],
    costs: Costs = Costs(),
    funding: FundingRates | None = None,
    *,
    entry_mode: Entry = "market",
    fill_minutes: int = 60,
    exits: Exits = "single",
) -> list[tuple[Candidate, RLabel]]:
    """Epizody (M18) z etykietami, liczone kolejno: kandydat rodziny w trakcie trwającego
    epizodu tej rodziny jest pomijany bez etykietowania (lata minut: etykietujemy tylko
    epizody). Ten sam wynik co `episodes(candidates, [label_r(...) ...])`. Niewypełniony
    limit (M61) nie jest epizodem, ale do końca okna zlecenia rodzina nie wystawia nowego."""
    busy_until: dict[str, int] = {}
    kept: list[tuple[Candidate, RLabel]] = []
    for cand in sorted(candidates, key=lambda c: c.decided_ms):
        if cand.decided_ms < busy_until.get(cand.family, -1):
            continue
        lab = label_r(
            bars,
            cand,
            costs,
            funding=funding,
            entry_mode=entry_mode,
            fill_minutes=fill_minutes,
            exits=exits,
        )
        if lab.reason == "unfilled":
            busy_until[cand.family] = lab.known_ms
            continue
        if lab.reason in {"invalid", "unknown"}:
            continue
        kept.append((cand, lab))
        busy_until[cand.family] = lab.known_ms
    return kept
