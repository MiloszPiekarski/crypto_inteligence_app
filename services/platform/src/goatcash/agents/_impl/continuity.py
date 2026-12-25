"""Ciągłość dowodów na stagingu (bramka G7: „14 dni dowodów na staging bez luk”; E7-9).

Okno: `days` pełnych dni UTC przed granicą `until` (00:00 UTC). Oczekiwany dowód: każdy
aktywny agent × każda para uniwersum × każda pełna godzina okna (worker liczy dowody po każdej
świecy 1 h). Wyjątek strukturalny, jawny w raporcie: agent `derivatives` dla par bez kontraktu
wieczystego w bazie (brak fundingu z definicji). Luka = brak dowodu w godzinie, z dowolnego
powodu (brak świecy, DQ, błąd procesu, wyłączony agent): raport nie tłumaczy luk, tylko je
liczy i pokazuje pierwsze, a kryterium bramki to 0 luk (decyzja asystenta, zgoda ogólna
właściciela 16.12.2026: najsurowsze czytanie „bez luk”).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from goatcash.agents._impl.evidence import iso, ms_to_dt
from goatcash.marketdata.api import HOUR_MS

SHOWN_GAPS = 20


@dataclass
class AgentContinuity:
    expected: int = 0
    present: int = 0
    excluded_pairs: list[str] = field(default_factory=list[str])
    gaps: list[tuple[str, int]] = field(default_factory=list[tuple[str, int]])

    @property
    def missing(self) -> int:
        return self.expected - self.present


@dataclass(frozen=True, slots=True)
class ContinuityResult:
    start_ms: int
    end_ms: int
    agents: Mapping[str, AgentContinuity]

    @property
    def hours(self) -> int:
        return (self.end_ms - self.start_ms) // HOUR_MS

    @property
    def passed(self) -> bool:
        return all(a.missing == 0 and a.expected > 0 for a in self.agents.values())


def continuity(  # noqa: PLR0913 (wejścia raportu jawnie)
    rows: Iterable[tuple[str, str, int]],
    agents: Sequence[str],
    pairs: Sequence[str],
    *,
    start_ms: int,
    end_ms: int,
    excluded: Mapping[str, set[str]] | None = None,
) -> ContinuityResult:
    """`rows`: (agent, waluta bazowa, as_of ms) zapisanych dowodów; chwile spoza pełnej
    godziny okna są pomijane (dowód należy do godziny `as_of`)."""
    if start_ms % HOUR_MS or end_ms % HOUR_MS or end_ms <= start_ms:
        raise ValueError("okno musi być w pełnych godzinach")
    hours = range(start_ms, end_ms, HOUR_MS)
    seen: set[tuple[str, str, int]] = set()
    for agent, base, as_of in rows:
        if start_ms <= as_of < end_ms:
            seen.add((agent, base, as_of - as_of % HOUR_MS))
    out: dict[str, AgentContinuity] = {}
    for agent in agents:
        res = AgentContinuity()
        skip = (excluded or {}).get(agent, set())
        res.excluded_pairs = sorted(set(pairs) & skip)
        for base in sorted(set(pairs) - skip):
            for t in hours:
                res.expected += 1
                if (agent, base, t) in seen:
                    res.present += 1
                else:
                    res.gaps.append((base, t))
        out[agent] = res
    return ContinuityResult(start_ms, end_ms, out)


def markdown(result: ContinuityResult, days: int = 14) -> str:
    lines = [
        f"Okno: {iso(ms_to_dt(result.start_ms))} – {iso(ms_to_dt(result.end_ms))}"
        f" ({result.hours} h)",
        "",
        "| Agent | Oczekiwane | Są | Luki | Pary bez danych z definicji |",
        "| ----- | ---------- | -- | ---- | --------------------------- |",
    ]
    for name, a in sorted(result.agents.items()):
        excl = ", ".join(a.excluded_pairs) or "—"
        lines.append(f"| {name} | {a.expected} | {a.present} | {a.missing} | {excl} |")
    lines.append("")
    for name, a in sorted(result.agents.items()):
        if a.gaps:
            shown = ", ".join(f"{b} {iso(ms_to_dt(t))}" for b, t in a.gaps[:SHOWN_GAPS])
            more = f" (i {len(a.gaps) - SHOWN_GAPS} więcej)" if len(a.gaps) > SHOWN_GAPS else ""
            lines.append(f"- {name}: pierwsze luki: {shown}{more}")
    lines.append("")
    lines.append(
        f"Wynik: {days} dni bez luk"
        if result.passed
        else "Wynik: są luki (kryterium G7 niespełnione)"
    )
    return "\n".join(lines)
