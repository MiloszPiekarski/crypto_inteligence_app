"""Publiczny interfejs modułu events (E10a, rozmowa 05 ścieżki produktu, bramka G10a).

Dane newsów i katalog zdarzeń z reakcją cen dostarcza Mózg AI (M5, moduł `news`); ten moduł
liczy na nich weryfikację, event study, odpowiedniki i fazę reakcji. Modele językowe nie
wydają tu żadnych rekomendacji (ADR-0011 pkt 5)."""

from __future__ import annotations

from goatcash.events._impl.card import (
    MIN_PROBABILITY,
    NO_EDGE,
    Assessment,
    EventCard,
    EventFacts,
    Scenario,
    event_card,
    invalidated,
    scenario,
)
from goatcash.events._impl.exposure import ExposureMap, load_exposure, parse_exposure
from goatcash.events._impl.memory import (
    FLAT_MEDIAN,
    MIN_ANALOGS,
    MIN_SIMILARITY,
    REGIME_BONUS,
    Analog,
    Distribution,
    EventMemory,
    PastEvent,
    cosine,
    distribution,
    priced_in,
)
from goatcash.events._impl.person import (
    CATEGORY_TEXT,
    GENERIC_ORG,
    Card,
    Caution,
    PersonCategory,
    PersonEvent,
    SourceInfo,
    SourceRef,
    cited_sources,
    organization_name,
    person_card,
    registered,
    valid_url,
)
from goatcash.events._impl.reaction import (
    MIN_EVALUATED,
    MIN_HISTORY,
    Evaluation,
    Forecast,
    Outcome,
    brier,
    continuation,
    ece,
    evaluate,
    walk_forward,
)
from goatcash.events._impl.study import (
    MIN_ESTIMATION,
    Bar,
    MarketModel,
    Study,
    event_study,
    fit_market_model,
    log_returns,
)
from goatcash.events._impl.verifier import (
    CREDIBLE_LOWER,
    NEW_DOMAIN_DAYS,
    Credibility,
    Report,
    Sources,
    Status,
    counts,
    suspicious,
    verify,
)


def universe_exposure() -> ExposureMap:
    """Mapa powiązań z aktywami uniwersum (20 baz)."""
    from goatcash.marketdata.api import load_universe  # noqa: PLC0415

    return load_exposure([a.symbol for a in load_universe().bases])


__all__ = [
    "CATEGORY_TEXT",
    "CREDIBLE_LOWER",
    "FLAT_MEDIAN",
    "GENERIC_ORG",
    "MIN_ANALOGS",
    "MIN_ESTIMATION",
    "MIN_EVALUATED",
    "MIN_HISTORY",
    "MIN_PROBABILITY",
    "MIN_SIMILARITY",
    "NEW_DOMAIN_DAYS",
    "NO_EDGE",
    "REGIME_BONUS",
    "Analog",
    "Assessment",
    "Bar",
    "Card",
    "Caution",
    "Credibility",
    "Distribution",
    "Evaluation",
    "EventCard",
    "EventFacts",
    "EventMemory",
    "ExposureMap",
    "Forecast",
    "MarketModel",
    "Outcome",
    "PastEvent",
    "PersonCategory",
    "PersonEvent",
    "Report",
    "Scenario",
    "SourceInfo",
    "SourceRef",
    "Sources",
    "Status",
    "Study",
    "brier",
    "cited_sources",
    "continuation",
    "cosine",
    "counts",
    "distribution",
    "ece",
    "evaluate",
    "event_card",
    "event_study",
    "fit_market_model",
    "invalidated",
    "load_exposure",
    "log_returns",
    "organization_name",
    "parse_exposure",
    "person_card",
    "priced_in",
    "registered",
    "scenario",
    "suspicious",
    "universe_exposure",
    "valid_url",
    "verify",
    "walk_forward",
]
