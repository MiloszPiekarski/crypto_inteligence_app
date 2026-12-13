"""Strateg: plan transakcji z pewności modelu i zmienności (ADR-0011, E19a, pkt 5; S7, S9–S11).

Sygnał powstaje tylko, gdy skalibrowana szansa „cel przed stopem” ≥ `MIN_CONFIDENCE` (0,60,
warunek właściciela: bez wyników „około 50%”) i oczekiwany wynik po kosztach > 0.

Oczekiwany wynik (zachowawczo: wszystko, co nie jest celem, liczone jak stop):
    EV = p · d − (1 − p) · d − koszty,   d = k · σ · √H (odległość barier w zwrocie log).
Cel 2 = wejście · e^(±1,5 · d). Strefa wejścia: cena decyzji · e^(∓w) … cena decyzji,
gdzie w = min(0,25 · σ · √4, d / 10) (long: poniżej ceny; short: powyżej); strefa nigdy
nie sięga stopu (przypadek znaleziony testem właściwości: krótki horyzont i małe k).
Sygnał bez wejścia przez 4 h jest unieważniony; „zamknij najpóźniej” = T + H (wejście od
świecy zaczynającej się w T, jak w etykiecie: wyjście na zamknięciu świecy T + H; recenzja,
ustalenie 1).
Wielkość pozycji (tryb początkujący, spot, bez dźwigni): kapitał · ryzyko / (wejście − stop)
w jednostkach waluty, obcięta do kapitału / wejście.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from goatcash.signals._impl.barriers import (
    HOUR_MS,
    ROUND_TRIP_COST,
    BarrierSpec,
    Side,
    barrier_prices,
)

OWNER_FLOOR = 0.60  # warunek właściciela 13.12.2026 (ADR-0011 pkt 2): nigdy niżej
MIN_CONFIDENCE = OWNER_FLOOR
TARGET2_MULT = 1.5
ENTRY_ZONE_SIGMA = 0.25
# Strefa najwyżej 10% drogi do stopu: pewność modelu dotyczy wejścia po cenie decyzji, a im
# głębiej w strefie, tym bliżej stop i dalej cel (recenzja, ustalenie 6).
ENTRY_ZONE_MAX_SHARE = 0.1
ENTRY_VALID_HOURS = 4
MAX_SAME_SIDE = 3  # decyzja S10
if MIN_CONFIDENCE < OWNER_FLOOR:  # pragma: no cover (strażnik progu właściciela)
    raise RuntimeError("MIN_CONFIDENCE poniżej 0,60 jest niedozwolone (ADR-0011)")


@dataclass(frozen=True, slots=True)
class Plan:
    pair: str
    side: Side
    spec: BarrierSpec
    as_of_ms: int
    price: float  # cena zamknięcia w chwili decyzji
    entry_low: float
    entry_high: float
    stop: float
    target1: float
    target2: float
    entry_valid_until_ms: int
    close_by_ms: int
    confidence: float
    expected_net: float  # zwrot log po kosztach, zachowawczo

    def __post_init__(self) -> None:
        """Warunek właściciela i kolejność poziomów pilnowane przez sam obiekt (recenzja,
        ustalenie 3): żaden `Plan` nie istnieje z pewnością < 0,60 albo wynikiem ≤ 0."""
        levels = (
            self.price,
            self.entry_low,
            self.entry_high,
            self.stop,
            self.target1,
            self.target2,
        )
        numbers = (*levels, self.confidence, self.expected_net)
        if not all(math.isfinite(x) for x in numbers) or min(levels) <= 0:
            raise ValueError("plan z wartością nieskończoną, NaN albo ceną ≤ 0")
        if not (OWNER_FLOOR <= self.confidence <= 1.0) or self.expected_net <= 0:
            raise ValueError("plan z pewnością < 0,60 albo oczekiwanym wynikiem ≤ 0")
        if self.side == "long":
            ordered = self.stop < self.entry_low <= self.entry_high <= self.target1 < self.target2
        else:
            ordered = self.target2 < self.target1 <= self.entry_low <= self.entry_high < self.stop
        if not ordered:
            raise ValueError("poziomy planu w złej kolejności")


@dataclass(frozen=True, slots=True)
class Rejected:
    pair: str
    side: Side
    reason: str


def expected_net(confidence: float, distance: float) -> float:
    return confidence * distance - (1.0 - confidence) * distance - ROUND_TRIP_COST


def make_plan(  # noqa: PLR0913 (dane decyzji)
    pair: str,
    side: Side,
    spec: BarrierSpec,
    *,
    as_of_ms: int,
    price: float,
    sigma_h: float,
    confidence: float,
    min_confidence: float = MIN_CONFIDENCE,
) -> Plan | Rejected:
    """Plan albo powód odrzucenia. Bariery liczone od ceny decyzji (wejście ≈ otwarcie
    następnej świecy = zamknięcie bieżącej)."""
    if min_confidence < OWNER_FLOOR:
        raise ValueError("próg pewności poniżej 0,60 jest niedozwolony")
    if not (math.isfinite(price) and price > 0 and math.isfinite(sigma_h) and sigma_h > 0):
        return Rejected(pair, side, "brak danych")
    if not (math.isfinite(confidence) and 0.0 <= confidence <= 1.0):
        return Rejected(pair, side, "brak pewności")
    if confidence < min_confidence:
        return Rejected(pair, side, "pewność poniżej progu")
    distance = spec.k * sigma_h * math.sqrt(spec.hours)
    ev = expected_net(confidence, distance)
    if ev <= 0:
        return Rejected(pair, side, "oczekiwany wynik po kosztach ≤ 0")
    target1, stop = barrier_prices(price, sigma_h, spec, side)
    sign = 1.0 if side == "long" else -1.0
    target2 = price * math.exp(sign * TARGET2_MULT * distance)
    width = min(ENTRY_ZONE_SIGMA * sigma_h * math.sqrt(4), ENTRY_ZONE_MAX_SHARE * distance)
    zone = price * math.exp(-sign * width)
    entry_low, entry_high = (zone, price) if side == "long" else (price, zone)
    return Plan(
        pair=pair,
        side=side,
        spec=spec,
        as_of_ms=as_of_ms,
        price=price,
        entry_low=entry_low,
        entry_high=entry_high,
        stop=stop,
        target1=target1,
        target2=target2,
        entry_valid_until_ms=as_of_ms + ENTRY_VALID_HOURS * HOUR_MS,
        close_by_ms=as_of_ms + spec.hours * HOUR_MS,
        confidence=confidence,
        expected_net=ev,
    )


def worst_entry(plan: Plan) -> float:
    """Krawędź strefy najdalsza od stopu nie jest najgorsza: najgorsze jest wejście najbliżej
    ceny decyzji po złej stronie, czyli dla long górna, dla short dolna granica strefy (tam
    strata na stopie jest największa; audyt 13.12.2026, ustalenie 4)."""
    return plan.entry_high if plan.side == "long" else plan.entry_low


def position_size(capital: float, risk: float, entry: float, stop: float) -> float:
    """Ilość waluty, przy której strata na stopie razem z kosztami (prowizja i poślizg obu stron)
    wynosi ryzyko · kapitał; bez dźwigni (≤ kapitał / wejście). `entry`: najgorsze wejście
    (`worst_entry`)."""
    if not (capital > 0 and 0 < risk <= 1 and entry > 0 and stop > 0 and entry != stop):
        raise ValueError("nieprawidłowe dane pozycji")
    qty = capital * risk / (abs(entry - stop) + entry * ROUND_TRIP_COST)
    return min(qty, capital / entry)


def select(
    plans: Iterable[Plan], busy_pairs: Sequence[str] = (), busy_sides: Sequence[str] = ()
) -> list[Plan]:
    """Wybór sygnałów (S9, S10): jedna transakcja na parę (pary z otwartym sygnałem pominięte),
    najwyżej `MAX_SAME_SIDE` w tym samym kierunku razem z sygnałami już aktywnymi i otwartymi
    (`busy_sides`: ich strony); pierwszeństwo: wyższa pewność, potem wyższy oczekiwany wynik,
    potem para (porządek deterministyczny)."""
    chosen: list[Plan] = []
    taken = set(busy_pairs)
    per_side = {"long": 0, "short": 0}
    for side in busy_sides:
        per_side[side] = per_side.get(side, 0) + 1
    for p in sorted(plans, key=lambda x: (-x.confidence, -x.expected_net, x.pair, x.side)):
        if p.pair in taken or per_side[p.side] >= MAX_SAME_SIDE:
            continue
        chosen.append(p)
        taken.add(p.pair)
        per_side[p.side] += 1
    return chosen
