"""Narracja i kontrargument do oceny aktywa (rozszerzenie 07.12.2026, ADR-0009 pkt 6, G10p).

API tylko czyta: tekst powstaje w workerze po zapisaniu oceny (`goatcash.llm.api.NarrationJob`)
i jest zapisany w tabeli `narratives` po walidatorze liczb i nazw aktywów albo jako szablon.
Pokazujemy narrację tylko wtedy, gdy nadal opisuje bieżącą ocenę aktywa (ta sama reguła co
w workerze, `llm.api.due`: ocena sprzed najwyżej 4 h z tym samym ryzykiem i stroną; recenzja C,
C7). Treść z bazy jeszcze raz przechodzi schemat odpowiedzi i kontrolę tekstu bez danych
liczbowych (aktywa, kontrola języka E9, zwroty pewności, liczby słownie, odnośniki w tekście),
a odnośniki muszą wskazywać dowody opisanej oceny (recenzja C, C6: przejęte konto workera
nie opublikuje porady; jak ponowna kontrola komunikatów oceny E9). Zły wiersz = brak
narracji (404) i błąd w logu, nie błąd 500.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime
from functools import cache
from typing import Protocol
from uuid import UUID

import pydantic

from goatcash.http_api.assessment import DISCLAIMER
from goatcash.http_api.schemas import (
    AssetNarrative,
    CounterpointBlock,
    CounterpointContent,
    NarrativeBlock,
    NarrativeContent,
)
from goatcash.llm.api import (
    Narrated,
    StoredNarrative,
    Validator,
    due,
    safe_log,
    stored_problems,
    universe_validator,
)

log = logging.getLogger("goatcash.http_api")

HORIZON = "1d"
NOTE = (
    "Tekst opisuje ocenę policzoną przez modele platformy. Napisał go model językowy albo "
    "szablon platformy (pole `source`); każda liczba i nazwa aktywa w tekście modelu jest "
    "sprawdzana z danymi oceny przed publikacją. Odnośniki prowadzą do dowodów agentów."
)


class NarrativeReader(Protocol):
    def latest(self, asset: str, horizon: str, *, since: datetime) -> list[StoredNarrative]: ...


@cache
def validator() -> Validator:
    return universe_validator()


def problems(asset: str, quote: str, row: StoredNarrative) -> list[str]:
    """Naruszenia zapisanego tekstu: ta sama kontrola co ostatni krok zapisu w workerze
    (`llm.api.stored_problems`), więc zapisany tekst nie znika przy odczycie."""
    return stored_problems(validator(), row.body, {asset, quote}, row.evidence_ids)


def current_rows(rows: Sequence[StoredNarrative], current: Narrated) -> list[StoredNarrative]:
    """Wiersze narracji, jeśli nadal opisuje bieżącą ocenę (reguła workera `due`); inaczej
    pusta lista (narracja nieaktualna: nowa powstaje w workerze)."""
    if not rows:
        return []
    r = rows[0]
    shown = Narrated(r.assessment_id, r.as_of, r.risk_level, r.p_up, r.evidence_ids, r.direction)
    if shown.assessment_id != current.assessment_id and due(current, shown):
        return []
    return list(rows)


def build(
    asset: str, rows: Sequence[StoredNarrative], quote: str = "USDT"
) -> AssetNarrative | None:
    by_role = {r.role: r for r in rows}
    n = by_role.get("narrator")
    if n is None:
        return None
    found = [f"{r.role}: {p}" for r in by_role.values() for p in problems(asset, quote, r)]
    if found:
        # Naruszenia (rodzaj i fragment tekstu wygenerowanego z danych publicznych, bez treści
        # od użytkowników) w logu: bez nich przyczyny nie dało się ustalić (TRX 08.12.2026).
        log.error(
            "narracja %s: tekst nie przeszedł kontroli (%d naruszeń), pominięta: %s",
            asset,
            len(found),
            safe_log("; ".join(found)),
        )
        return None
    c = by_role.get("advocate")
    try:
        # Słownik zamiast argumentów: źródło z bazy przechodzi walidację `Literal` w czasie
        # wykonania (zła wartość = brak narracji, nie 500).
        narrative = NarrativeBlock.model_validate(
            {
                "source": n.source,
                "model": n.model,
                "prompt": n.prompt,
                "generated_at": n.created_at,
                "content": NarrativeContent.model_validate(n.body),
            }
        )
        counterpoint = (
            None
            if c is None
            else CounterpointBlock.model_validate(
                {
                    "source": c.source,
                    "model": c.model,
                    "prompt": c.prompt,
                    "generated_at": c.created_at,
                    "content": CounterpointContent.model_validate(c.body),
                }
            )
        )
        return AssetNarrative(
            asset=asset,
            horizon=HORIZON,
            assessment_id=UUID(n.assessment_id),
            as_of=n.as_of,
            narrative=narrative,
            counterpoint=counterpoint,
            note=NOTE,
            disclaimer=DISCLAIMER,
        )
    except (pydantic.ValidationError, ValueError) as exc:
        log.error("narracja %s: zła struktura wiersza (%s), pominięta", asset, type(exc).__name__)
        return None
