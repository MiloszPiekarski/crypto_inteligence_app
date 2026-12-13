"""Rozliczenie sygnału po świecach (ADR-0011, E19a pkt 7; Ledger sygnałów).

Stan `active` (czeka na wejście): pierwsza świeca 1 h, która zaczyna się nie wcześniej niż
`as_of` i dotyka strefy wejścia [entry_low, entry_high], otwiera pozycję; cena wejścia =
otwarcie świecy, jeśli leży w strefie, inaczej najbliższa granica strefy (zlecenie z limitem).
Brak wejścia do `entry_valid_until` = `invalidated`.

Stan `open`: od świecy wejścia (włącznie, zachowawczo) świece po kolei: dotknięcie stopu
(także gdy ta sama świeca dotyka celu) = `closed_sl` po cenie stopu, dotknięcie celu 1 =
`closed_tp` po cenie celu; po świecy kończącej się w `close_by` = `closed_time` po zamknięciu
tej świecy. Wynik netto = zwrot logarytmiczny w kierunku transakcji − koszty (jak etykieta).
Świece z luką: rozliczenie zatrzymuje się przed luką i czeka (stan po ostatniej świecy
ciągłej); pierwsza rozpatrywana świeca musi zaczynać się w `as_of` (aktywny) albo zaraz po
ostatniej rozliczonej (recenzja, ustalenie 2).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal

from goatcash.signals._impl.barriers import HOUR_MS, ROUND_TRIP_COST, Side

Status = Literal["active", "open", "closed_tp", "closed_sl", "closed_time", "invalidated"]
CLOSED: frozenset[str] = frozenset({"closed_tp", "closed_sl", "closed_time", "invalidated"})


@dataclass(frozen=True, slots=True)
class Bar:
    ts_ms: int  # początek świecy 1 h
    open: float
    high: float
    low: float
    close: float


@dataclass(frozen=True, slots=True)
class Position:
    side: Side
    as_of_ms: int
    entry_low: float
    entry_high: float
    stop: float
    target1: float
    entry_valid_until_ms: int
    close_by_ms: int
    status: Status = "active"
    entry_ms: int | None = None
    entry_price: float | None = None
    exit_ms: int | None = None
    exit_price: float | None = None
    net: float | None = None


def _net(side: Side, entry: float, exit_: float) -> float:
    sign = 1.0 if side == "long" else -1.0
    return sign * math.log(exit_ / entry) - ROUND_TRIP_COST


def _exit(p: Position, bar: Bar) -> tuple[Status, float] | None:
    if p.side == "long":
        if bar.low <= p.stop:
            return "closed_sl", p.stop
        if bar.high >= p.target1:
            return "closed_tp", p.target1
    else:
        if bar.high >= p.stop:
            return "closed_sl", p.stop
        if bar.low <= p.target1:
            return "closed_tp", p.target1
    if bar.ts_ms + HOUR_MS >= p.close_by_ms:
        return "closed_time", bar.close
    return None


def settle(p: Position, bars: Sequence[Bar]) -> Position:
    """Nowy stan sygnału po świecach `bars` (rosnąco, ciągłe 1 h, wszystkie zamknięte)."""
    if p.status in CLOSED:
        return p
    expected = p.as_of_ms  # początek następnej świecy, której potrzebuje rozliczenie
    for bar in bars:
        if bar.ts_ms < expected:
            continue
        if bar.ts_ms != expected:
            return p  # luka: czekamy na brakujące świece
        expected += HOUR_MS
        if p.status == "active":
            if bar.ts_ms >= p.entry_valid_until_ms:
                return replace(p, status="invalidated", exit_ms=p.entry_valid_until_ms)
            if bar.low <= p.entry_high and bar.high >= p.entry_low:
                price = min(max(bar.open, p.entry_low), p.entry_high)
                p = replace(p, status="open", entry_ms=bar.ts_ms, entry_price=price)
            else:
                continue
        if p.entry_ms is not None and bar.ts_ms < p.entry_ms:
            continue
        done = _exit(p, bar)
        if done is not None:
            status, price = done
            assert p.entry_price is not None  # noqa: S101 (stan open ma cenę wejścia)
            return replace(
                p,
                status=status,
                exit_ms=bar.ts_ms + HOUR_MS,
                exit_price=price,
                net=_net(p.side, p.entry_price, price),
            )
    return p
