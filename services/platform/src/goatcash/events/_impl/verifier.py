"""Weryfikator zdarzeń i uczona wiarygodność źródeł (E10a-2, E10a-8; roadmapa E10a pkt 2
i „Uzupełnienia agenta”; bramka G10a: „0 fałszywych zdarzeń potwierdzonych”).

**Wiarygodność źródła** to rozkład beta `Beta(a, b)` aktualizowany po każdym rozstrzygniętym
zdarzeniu: potwierdzone → `a += 1`, zdementowane → `b += 1` (start `Beta(1, 1)`). Do decyzji
liczy się **dolna granica** (kwantyl 5% z przybliżenia normalnego, obcięty do [0, 1]), nie
średnia: nowe źródło z jednym trafieniem nie jest od razu „wiarygodne”.

**Status zdarzenia** (najostrzejsza reguła wygrywa):

1. `denied` (zdementowane): dementi źródła oficjalnego albo wiarygodnego.
2. `confirmed` (potwierdzone): komunikat oficjalny albo co najmniej dwa **niezależne**
   wiarygodne źródła (różni właściciele: dwa konta jednej redakcji to jedno źródło).
3. inaczej `unconfirmed`.

Źródło nie liczy się do potwierdzenia, gdy ma oznaki przejęcia konta: link do domeny
młodszej niż `NEW_DOMAIN_DAYS` dni albo flaga nietypowego stylu (wynik zewnętrznego
detektora). Zasada wobec osób: zdarzenie o konkretnej osobie wymaga dwóch niezależnych
wiarygodnych źródeł także przy komunikacie „oficjalnym” (sama osoba albo firma nie
potwierdza zarzutów wobec siebie). Niepotwierdzone zdarzenie nigdy nie daje sygnału.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

Status = Literal["unconfirmed", "confirmed", "denied"]

CREDIBLE_LOWER = 0.6  # dolna granica wiarygodności, od której źródło potwierdza
NEW_DOMAIN_DAYS = 30
Z_05 = 1.6448536269514722  # kwantyl 95% rozkładu normalnego


@dataclass(frozen=True, slots=True)
class Credibility:
    a: float = 1.0
    b: float = 1.0

    @property
    def mean(self) -> float:
        return self.a / (self.a + self.b)

    @property
    def lower(self) -> float:
        """Kwantyl 5% (przybliżenie normalne rozkładu beta), obcięty do [0, 1]."""
        n = self.a + self.b
        var = self.a * self.b / (n * n * (n + 1))
        return min(max(self.mean - Z_05 * math.sqrt(var), 0.0), 1.0)

    def updated(self, *, confirmed: bool) -> Credibility:
        return Credibility(self.a + 1, self.b) if confirmed else Credibility(self.a, self.b + 1)


@dataclass
class Sources:
    """Wiarygodność źródeł (stan uczony z historii rozstrzygnięć)."""

    known: dict[str, Credibility] = field(default_factory=dict[str, Credibility])

    def of(self, source: str) -> Credibility:
        return self.known.get(source, Credibility())

    def resolve(self, source: str, *, confirmed: bool) -> None:
        self.known[source] = self.of(source).updated(confirmed=confirmed)

    def ranking(self) -> list[str]:
        return sorted(self.known, key=lambda s: (-self.known[s].mean, s))


@dataclass(frozen=True, slots=True)
class Report:
    """Jedna wiadomość o zdarzeniu."""

    source: str
    owner: str  # właściciel źródła (redakcja, firma): niezależność liczona po właścicielu
    official: bool = False  # oficjalny komunikat podmiotu, którego zdarzenie dotyczy
    denial: bool = False  # dementi
    link_domain_age_days: int | None = None  # wiek domeny linku w wiadomości (None: bez linku)
    style_anomaly: bool = False  # nietypowy styl konta (detektor zewnętrzny)


def suspicious(r: Report) -> bool:
    """Oznaki przejętego konta: link do nowej domeny albo nietypowy styl."""
    new_domain = r.link_domain_age_days is not None and r.link_domain_age_days < NEW_DOMAIN_DAYS
    return new_domain or r.style_anomaly


def verify(reports: Sequence[Report], sources: Sources, *, about_person: bool = False) -> Status:
    """Status zdarzenia z wiadomości (reguły w nagłówku modułu)."""
    trusted = [r for r in reports if not suspicious(r)]

    def credible(r: Report) -> bool:
        return sources.of(r.source).lower >= CREDIBLE_LOWER

    if any(r.denial and (r.official or credible(r)) for r in trusted):
        return "denied"
    claims = [r for r in trusted if not r.denial]
    owners = {r.owner for r in claims if credible(r)}
    if len(owners) >= 2:  # noqa: PLR2004
        return "confirmed"
    if not about_person and any(r.official for r in claims):
        return "confirmed"
    return "unconfirmed"


def counts(statuses: Mapping[str, Status]) -> dict[Status, int]:
    out: dict[Status, int] = {"unconfirmed": 0, "confirmed": 0, "denied": 0}
    for s in statuses.values():
        out[s] += 1
    return out
