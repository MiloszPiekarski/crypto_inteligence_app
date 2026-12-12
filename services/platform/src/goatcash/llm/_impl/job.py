"""Zadanie narracji w workerze, po `assessment.updated` (ADR-0009 pkt 6).

Narracja nie powstaje na wejście użytkownika, tylko po zapisaniu oceny, i nie przy każdej
ocenie (worker liczy je co godzinę), tylko gdy:

- od ostatniej opisanej oceny minęły co najmniej 4 h (`EVERY_H`), albo
- zmienił się poziom ryzyka albo werdykt kierunku (`fusion.api.direction_verdict`: przewaga
  wzrostu, przewaga spadku, brak przewagi, brak oceny) względem ostatniej opisanej oceny
  (od 09.12.2026, recenzja werdyktu R5: wcześniej strona względem 50%, więc 0,56 → 0,54
  zostawiało narrację „przewaga wzrostu” przy karcie „brak przewagi”), albo
- aktywo nie ma jeszcze narracji.

Ta sama reguła (`due`) decyduje w API, czy zapisana narracja nadal opisuje bieżącą ocenę:
narracja oceny sprzed najwyżej 4 h z tym samym ryzykiem i stroną jest aktualna (recenzja C,
C7: dawna reguła „pełna godzina podzielna przez 4” i okno API 2 h dawały 404 przez połowę
czasu, a zgubiona ocena z takiej godziny wstrzymywała narrację na 4 h).

Ocena już opisana nie jest opisywana drugi raz (koszt). Błąd zadania nie zatrzymuje workera:
wywołujący loguje go i idzie dalej (ocena i dowody są już zapisane).
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Protocol

from goatcash.agents.api import Evidence
from goatcash.fusion.api import AssessmentReader, StoredAssessment, direction_verdict
from goatcash.llm._impl.narrator import NarrationInput, Narrator, RoleResult
from goatcash.llm._impl.store import Narrated

log = logging.getLogger("goatcash.llm")

EVERY_H = 4
HORIZON = "1d"
FRESH = timedelta(hours=2)  # ocena starsza niż 2 h nie jest już „bieżąca”


class NarrativeStore(Protocol):
    def save(
        self,
        asset: str,
        horizon: str,
        assessment: Narrated,
        results: Sequence[RoleResult],
        now: datetime,
    ) -> int: ...

    def last(self, asset: str, horizon: str) -> Narrated | None: ...


def narrated(s: StoredAssessment) -> Narrated:
    b = s.body
    as_of = datetime.fromisoformat(str(b["as_of"]).replace("Z", "+00:00")).astimezone(UTC)
    p = None if b.get("p_up") is None else float(b["p_up"])
    return Narrated(
        str(b["assessment_id"]),
        as_of,
        str(b["risk_level"]),
        p,
        tuple(str(x) for x in b.get("evidence_ids", ())),
        direction_verdict(
            p,
            str(b.get("method")),
            b.get("source_agent"),
            (str(m.get("id", "")) for m in b.get("messages", ())),
        ),
    )


def due(current: Narrated, last: Narrated | None) -> bool:
    """Czy ocena wymaga nowej narracji (reguła z docstringu modułu)."""
    if last is not None and last.assessment_id == current.assessment_id:
        return False
    if last is None or current.as_of - last.as_of >= timedelta(hours=EVERY_H):
        return True
    return last.risk_level != current.risk_level or last.direction != current.direction


@dataclass
class NarrationJob:
    narrator: Narrator
    store: NarrativeStore
    assessments: AssessmentReader
    evidence: Callable[[str, str], Sequence[Evidence]]
    names: Mapping[str, str]
    clock: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))

    def run(self, asset: str) -> int:
        """Narracja ostatniej oceny aktywa, jeśli potrzebna; liczba zapisanych wyników."""
        now = self.clock()
        stored = self.assessments.latest(asset, HORIZON, since=now - FRESH)
        if stored is None:
            return 0
        current = narrated(stored)
        if not due(current, self.store.last(asset, HORIZON)):
            return 0
        inp = NarrationInput(
            body=stored.body,
            risk_reasons=stored.risk_reasons,
            evidence=self.evidence(asset, HORIZON),
            asset_name=self.names.get(asset, asset),
        )
        results = [r for r in self.narrator.narrate(inp) if r is not None]
        if not results:
            log.info("narracja %s: ocena bez dowodów, pominięta", asset)
            return 0
        saved = self.store.save(asset, HORIZON, current, results, now)
        log.info(
            "narracja %s %s: %s",
            asset,
            current.as_of.isoformat(),
            ", ".join(f"{r.role}={r.source}" for r in results),
        )
        return saved


class BackgroundNarrations:
    """Narracje poza pętlą workera: jeden wątek, kolejka zadań, aktywo najwyżej raz w kolejce.

    Wywołanie modelu trwa sekundy, a worker obsługuje zdarzenia co sekundę, więc zadanie
    narracji nie może go blokować. Błąd zadania (baza, dostawca, nieoczekiwany wyjątek) jest
    logowany i liczony; ocena i dowody są już zapisane. `close` czeka na bieżące zadanie
    i porzuca oczekujące (następna ocena aktywa i tak zleci narrację).
    """

    def __init__(self, job: Callable[[str], int]) -> None:
        self._job = job
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="narracje")
        self._lock = threading.Lock()
        self._pending: set[str] = set()
        self.saved = 0
        self.errors = 0

    def submit(self, asset: str) -> bool:
        """Zleca narrację aktywa; False, gdy aktywo już czeka w kolejce."""
        with self._lock:
            if asset in self._pending:
                return False
            self._pending.add(asset)
        self._pool.submit(self._run, asset)
        return True

    def _run(self, asset: str) -> None:
        with self._lock:
            self._pending.discard(asset)
        try:
            saved = self._job(asset)
        except Exception:
            with self._lock:
                self.errors += 1
            log.exception("narracja %s: błąd (ocena zapisana, narracja pominięta)", asset)
            return
        with self._lock:
            self.saved += saved

    def close(self) -> None:
        self._pool.shutdown(wait=True, cancel_futures=True)
