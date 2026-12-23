"""Pamięć zdarzeń, historyczne odpowiedniki i faza reakcji (E10a-5, E10a-6; roadmapa E10a
pkt 5 i 6; bramka G10a: „brak wycieku w pamięci zdarzeń”).

Odpowiednik nowego zdarzenia to zdarzenie z pamięci tego samego typu, podobne opisem
(kosinus wektorów opisu, np. embeddingów) i najlepiej z tego samego reżimu rynku. **Brak
wycieku:** w chwili `as_of` widać tylko zdarzenia, których reakcja na danym horyzoncie była
już znana (`ts + horyzont ≤ as_of`); zdarzenie z przyszłości albo z reakcją jeszcze w toku
nie jest odpowiednikiem (replay daje ten sam wynik co działanie na żywo).

Rozkład reakcji odpowiedników (CAR na horyzoncie): mediana, rozstęp międzykwartylowy
i odsetek spadków. Faza reakcji („ile już w cenie”): ruch, który już się dokonał od
zdarzenia, podzielony przez medianę reakcji odpowiedników o tym samym znaku; bez
wystarczającej liczby odpowiedników albo przy medianie bliskiej zera wyniku nie ma (agent
publikuje wtedy tylko rozkład, bez kierunku: roadmapa E10a, test „Jakość prognoz reakcji”).
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class PastEvent:
    event_id: str
    ts_ms: int
    kind: str  # typ z taksonomii (hack, listing, regulacja, …)
    vector: tuple[float, ...]  # wektor opisu
    regime: str
    car: Mapping[int, float]  # znane CAR po horyzontach (w ms od zdarzenia)


@dataclass(frozen=True, slots=True)
class Analog:
    event: PastEvent
    similarity: float


@dataclass(frozen=True, slots=True)
class Distribution:
    n: int
    median: float
    q25: float
    q75: float
    share_down: float


MIN_ANALOGS = 5  # mniej odpowiedników = brak rozkładu (za mało, żeby mówić o typowej reakcji)
MIN_SIMILARITY = 0.5
REGIME_BONUS = 0.1  # ten sam reżim rynku podnosi podobieństwo (remis rozstrzyga reżim)
FLAT_MEDIAN = 1e-4  # mediana reakcji bliska zera: „ile w cenie” nie ma sensu


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    na = math.sqrt(math.fsum(x * x for x in a))
    nb = math.sqrt(math.fsum(x * x for x in b))
    if na == 0 or nb == 0:
        return 0.0
    return math.fsum(x * y for x, y in zip(a, b, strict=True)) / (na * nb)


@dataclass
class EventMemory:
    events: list[PastEvent] = field(default_factory=list[PastEvent])

    def add(self, event: PastEvent) -> None:
        self.events.append(event)

    def visible(self, as_of_ms: int, horizon_ms: int) -> list[PastEvent]:
        """Zdarzenia z reakcją na horyzoncie znaną w chwili `as_of_ms` (bez wycieku)."""
        return [e for e in self.events if e.ts_ms + horizon_ms <= as_of_ms and horizon_ms in e.car]

    def analogs(  # noqa: PLR0913 (wszystko po nazwie)
        self,
        *,
        kind: str,
        vector: Sequence[float],
        regime: str,
        as_of_ms: int,
        horizon_ms: int,
        limit: int = 20,
    ) -> list[Analog]:
        """Najbliższe odpowiedniki tego samego typu, od najpodobniejszego (remis: nowsze)."""
        found: list[Analog] = []
        for e in self.visible(as_of_ms, horizon_ms):
            if e.kind != kind:
                continue
            sim = cosine(vector, e.vector)
            if sim < MIN_SIMILARITY:
                continue
            found.append(Analog(e, sim + (REGIME_BONUS if e.regime == regime else 0.0)))
        found.sort(key=lambda a: (-a.similarity, -a.event.ts_ms))
        return found[:limit]


def distribution(analogs: Sequence[Analog], horizon_ms: int) -> Distribution | None:
    """Rozkład CAR odpowiedników na horyzoncie (kwartyle metodą „inclusive”)."""
    values = sorted(a.event.car[horizon_ms] for a in analogs if horizon_ms in a.event.car)
    if len(values) < MIN_ANALOGS:
        return None
    q25, q50, q75 = statistics.quantiles(values, n=4, method="inclusive")
    return Distribution(
        n=len(values),
        median=q50,
        q25=q25,
        q75=q75,
        share_down=sum(1 for v in values if v < 0) / len(values),
    )


def priced_in(realized: float, dist: Distribution | None) -> float | None:
    """Część typowej reakcji, która już się dokonała: `realized / mediana`, obcięta do
    [0, 2] (2 = ruch dwa razy większy niż typowy: przereagowanie). Ruch w przeciwną stronę
    niż typowa reakcja daje 0. Brak rozkładu albo mediana bliska zera: None."""
    if dist is None or abs(dist.median) < FLAT_MEDIAN:
        return None
    return min(max(realized / dist.median, 0.0), 2.0)
