"""Publiczny interfejs modułu events (E10a, rozmowa 05 ścieżki produktu, bramka G10a).

Dane newsów i katalog zdarzeń z reakcją cen dostarcza Mózg AI (M5, moduł `news`); ten moduł
liczy na nich weryfikację, event study, odpowiedniki i fazę reakcji. Modele językowe nie
wydają tu żadnych rekomendacji (ADR-0011 pkt 5)."""

from __future__ import annotations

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
    SourceRef,
    organization_name,
    person_card,
)
from goatcash.events._impl.reaction import (
    Evaluation,
    Forecast,
    Outcome,
    brier,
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
    "MIN_SIMILARITY",
    "NEW_DOMAIN_DAYS",
    "REGIME_BONUS",
    "Analog",
    "Bar",
    "Card",
    "Caution",
    "Credibility",
    "Distribution",
    "Evaluation",
    "EventMemory",
    "ExposureMap",
    "Forecast",
    "MarketModel",
    "Outcome",
    "PastEvent",
    "PersonCategory",
    "PersonEvent",
    "Report",
    "SourceRef",
    "Sources",
    "Status",
    "Study",
    "brier",
    "cosine",
    "counts",
    "distribution",
    "ece",
    "evaluate",
    "event_study",
    "fit_market_model",
    "load_exposure",
    "log_returns",
    "organization_name",
    "parse_exposure",
    "person_card",
    "priced_in",
    "suspicious",
    "universe_exposure",
    "verify",
    "walk_forward",
]
