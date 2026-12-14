"""Rozliczenie sygnału po świecach (ADR-0011, E19a pkt 7; Ledger sygnałów).

Stan `active` (czeka na wejście): pierwsza świeca 1 h, która zaczyna się nie wcześniej niż
`as_of` i dotyka strefy wejścia [entry_low, entry_high], otwiera pozycję; cena wejścia =
otwarcie świecy, jeśli leży w strefie, inaczej najbliższa granica strefy (zlecenie z limitem).
Brak wejścia do `entry_valid_until` = `invalidated`.

Stan `open`: od świecy wejścia (włącznie, zachowawczo) świece po kolei: dotknięcie stopu
(także gdy ta sama świeca dotyka celu) = `closed_sl` po cenie stopu, dotknięcie celu 1 =
`closed_tp` po cenie celu (w świecy wejścia z otwarciem poza strefą cel się nie liczy, bo mógł
paść przed wejściem); po świecy kończącej się w `close_by` = `closed_time` po zamknięciu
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


def _exit(
    p: Position, bar: Bar, *, target_allowed: bool = True, gap_open: bool = True
) -> tuple[Status, float] | None:
    # Luka przez stop (otwarcie za stopem): wyjście po otwarciu, jak etykieta (audyt D8); nie
    # w świecy wejścia, bo jej otwarcie było przed wejściem (`gap_open=False`).
    if p.side == "long":
        if bar.low <= p.stop:
            return "closed_sl", min(bar.open, p.stop) if gap_open else p.stop
        if target_allowed and bar.high >= p.target1:
            return "closed_tp", p.target1
    else:
        if bar.high >= p.stop:
            return "closed_sl", max(bar.open, p.stop) if gap_open else p.stop
        if target_allowed and bar.low <= p.target1:
            return "closed_tp", p.target1
    if bar.ts_ms + HOUR_MS >= p.close_by_ms:
        return "closed_time", bar.close
    return None


STALE_MS = 24 * HOUR_MS  # doba po terminie bez kompletu świec: rozliczenie z tego, co jest


def expire(p: Position, bars: Sequence[Bar]) -> Position:
    """Sygnał nierozliczalny (luka w świecach trwa dobę po `close_by`; audyt 13.12.2026,
    ustalenie 8): bez wejścia = `invalidated`; otwarty = `closed_time` po zamknięciu ostatniej
    świecy od wejścia do `close_by` (bez niej po cenie wejścia, wynik = −koszty). Zamyka go,
    żeby nie blokował pary i limitu sygnałów w jednym kierunku."""
    if p.status in CLOSED:
        return p
    if p.status == "active" or p.entry_ms is None or p.entry_price is None:
        return replace(p, status="invalidated", exit_ms=p.entry_valid_until_ms)
    entry_ms = p.entry_ms
    known = [b for b in bars if entry_ms <= b.ts_ms and b.ts_ms + HOUR_MS <= p.close_by_ms]
    last = max(known, key=lambda b: b.ts_ms) if known else None
    price = last.close if last is not None else p.entry_price
    exit_ms = last.ts_ms + HOUR_MS if last is not None else entry_ms + HOUR_MS
    return replace(
        p,
        status="closed_time",
        exit_ms=exit_ms,
        exit_price=price,
        net=_net(p.side, p.entry_price, price),
    )


def is_live(status: str, entry_valid_until_ms: int, close_by_ms: int, now_ms: int) -> bool:
    """Sygnał do pokazania jako bieżący: aktywny w czasie ważności strefy albo otwarty przed
    `close_by` (po terminie czeka na rozliczenie i nie jest planem na teraz)."""
    if status == "active":
        return now_ms < entry_valid_until_ms
    return status == "open" and now_ms < close_by_ms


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
        # Świeca wejścia z otwarciem poza strefą: nie wiadomo, czy cel padł przed wejściem
        # (szczyt mógł być przed spadkiem do strefy), więc liczy się tylko stop (zachowawczo;
        # audyt 13.12.2026, ustalenie 3). Przy otwarciu w strefie wejście jest na otwarciu.
        in_zone = p.entry_low <= bar.open <= p.entry_high
        first = bar.ts_ms == p.entry_ms
        done = _exit(p, bar, target_allowed=not first or in_zone, gap_open=not first)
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
