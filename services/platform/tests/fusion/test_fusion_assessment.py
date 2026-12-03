"""Ocena aktywa: brak dowodu agenta → ocena z adnotacją, nigdy z nieaktualnym dowodem
(G9p, check `freshness`); informacja o braku porady w 100% ocen (F-37, prezentacja).

Dowód „nieaktualny” = dowód z wcześniejszej chwili niż ocena (np. agent nie zdążył albo
zwrócił błąd i w bazie został dowód sprzed godziny). Ocena go pomija: agent jest w adnotacji
„Ocena bez agenta …”, a żadna wartość oceny (kierunek, kwantyle, reżim, VaR, niezgoda,
identyfikatory dowodów) nie pochodzi z niego.
"""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
from fu_helpers import AGENTS, RULES, TEMPLATES, evidence, full_evidence, params, quantiles
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.fusion.api import (
    Assessment,
    EvidenceIn,
    FusionParams,
    build_assessment,
    fresh_evidence,
    load_templates,
    pool,
    problems,
)

NOW = 1_764_806_400_000  # 2025-12-04T00:00:00Z
HOUR = 3_600_000


def assess(
    ev: list[EvidenceIn], *, p: FusionParams | None = None, dq: str | None = "ok"
) -> Assessment:
    out = build_assessment(
        "BTC",
        NOW,
        ev,
        dq,
        params=p or params(),
        rules=RULES,
        templates=TEMPLATES,
        expected_agents=AGENTS,
    )
    assert out is not None
    return out


def texts(a: Assessment) -> list[str]:
    return [m.text for m in a.messages]


def test_full_evidence_gives_fusion_without_annotation() -> None:
    a = assess(full_evidence(NOW))
    assert a.missing_agents == ()
    assert a.p_up == pytest.approx(
        pool({"trend": 0.56, "ml_forecaster": 0.52}, {"trend": 1.0, "ml_forecaster": 0.5})
    )
    assert a.method == "fusion"
    assert a.regime == "range"
    assert len(a.evidence_ids) == len(AGENTS)
    assert a.disclaimer.startswith("To nie jest porada inwestycyjna.")
    assert "Ocena łączna łączy agentów: ml_forecaster, trend." in texts(a)


def test_stale_regime_evidence_is_not_used() -> None:
    """Reżim z dowodu sprzed godziny (panika) nie trafia do oceny: brak reżimu + adnotacja."""
    ev = [e for e in full_evidence(NOW) if e.agent != "regime"]
    ev.append(evidence("regime", NOW - HOUR, p=0.4, regime="crisis"))
    a = assess(ev)
    assert a.regime is None
    assert "regime" in a.missing_agents
    assert "regime-" + str(NOW - HOUR) not in a.evidence_ids
    codes = [r.code for r in a.risk.reasons]
    assert "panika" not in codes
    assert "rezim_brak" in codes
    assert "Ocena bez agenta regime (brak aktualnego dowodu)." in texts(a)


def test_stale_fusion_input_is_dropped_not_reused() -> None:
    ev = [e for e in full_evidence(NOW) if e.agent != "trend"]
    ev.append(evidence("trend", NOW - HOUR, p=0.99))
    a = assess(ev)
    # kierunek tylko z aktualnego ml_forecaster (trend bez składnika), nie z p = 0,99
    assert a.p_up == pytest.approx(pool({"ml_forecaster": 0.52}, {"ml_forecaster": 0.5}))
    assert "trend" in a.missing_agents


def test_no_weighted_agent_fresh_gives_no_direction() -> None:
    ev = [e for e in full_evidence(NOW) if e.agent not in ("trend", "ml_forecaster")]
    ev += [evidence("trend", NOW - HOUR, p=0.7), evidence("ml_forecaster", NOW - 2 * HOUR, p=0.6)]
    a = assess(ev)
    assert a.p_up is None
    assert any(t.startswith("Brak oceny kierunku") for t in texts(a))


def test_best_agent_method_uses_only_fresh_best() -> None:
    p = params(method="best_agent", best="ml_forecaster")
    a = assess(full_evidence(NOW), p=p)
    assert a.p_up == 0.52
    assert a.source_agent == "ml_forecaster"
    assert any(t.startswith("Ocena łączna pochodzi od agenta ml_forecaster") for t in texts(a))
    ev = [e for e in full_evidence(NOW) if e.agent != "ml_forecaster"]
    ev.append(evidence("ml_forecaster", NOW - HOUR, p=0.9))
    stale = assess(ev, p=p)
    assert stale.p_up is None
    assert "ml_forecaster" in stale.missing_agents


def test_reference_fallback_message() -> None:
    a = assess(full_evidence(NOW), p=params(method="best_agent", best="baseline_freq"))
    assert a.p_up == 0.48
    assert any(t.startswith("Żaden agent nie przewidywał kierunku") for t in texts(a))


def test_stale_risk_quantiles_not_used_for_var_or_quantiles() -> None:
    ev = [e for e in full_evidence(NOW) if e.agent not in ("risk", "ml_forecaster")]
    ev += [
        evidence("risk", NOW - HOUR, q=quantiles(0.0, 0.5)),
        evidence("ml_forecaster", NOW - HOUR, p=0.5, q=quantiles(0.0, 0.5)),
    ]
    a = assess(ev, p=params(quantile_weights={"risk": 1.0, "ml_forecaster": 2.0}))
    assert "var_brak" in [r.code for r in a.risk.reasons]
    assert "var_wysoki" not in [r.code for r in a.risk.reasons]
    # żaden agent z wagą kwantyli nie ma aktualnego dowodu: brak kwantyli (nie stare)
    assert a.quantiles is None


def test_no_fresh_evidence_no_assessment() -> None:
    ev = [replace(e, as_of_ms=NOW - HOUR) for e in full_evidence(NOW)]
    assert (
        build_assessment(
            "BTC",
            NOW,
            ev,
            "ok",
            params=params(),
            rules=RULES,
            templates=TEMPLATES,
            expected_agents=AGENTS,
        )
        is None
    )


def test_other_horizon_and_future_evidence_ignored() -> None:
    ev = [*full_evidence(NOW), evidence("trend", NOW + HOUR, p=0.9)]
    ev = [e for e in ev if not (e.agent == "trend" and e.as_of_ms == NOW)]
    ev.append(evidence("trend", NOW, p=0.9, horizon="1h"))
    a = assess(ev)
    assert "trend" in a.missing_agents


def test_duplicate_fresh_evidence_rejected() -> None:
    with pytest.raises(ValueError, match="dwa dowody"):
        fresh_evidence([evidence("trend", NOW, p=0.5), evidence("trend", NOW, p=0.6)], NOW)


def test_dq_status_reaches_risk_and_warning() -> None:
    a = assess(full_evidence(NOW), dq="down")
    assert a.risk.level == "wysokie"
    assert any("nieaktualne albo niedostępne (status: down)" in t for t in texts(a))


evidence_lists = st.lists(
    st.tuples(st.sampled_from(AGENTS), st.integers(-3, 0), st.floats(0.01, 0.99)),
    min_size=1,
    max_size=14,
)


def _build(items: list[tuple[str, int, float]]) -> list[EvidenceIn]:
    seen: set[tuple[str, int]] = set()
    out: list[EvidenceIn] = []
    for agent, lag, p in items:
        if (agent, lag) in seen:
            continue
        seen.add((agent, lag))
        when = NOW + lag * HOUR
        q = (
            quantiles(0.0, 0.01 + p / 20)
            if agent in ("risk", "historical", "ml_forecaster")
            else None
        )
        out.append(
            evidence(
                agent,
                when,
                p=None if agent == "risk" else p,
                q=q,
                regime=("crisis" if p > 0.9 else "range") if agent == "regime" else None,
            )
        )
    return out


@settings(max_examples=300, deadline=None)
@given(items=evidence_lists, method=st.sampled_from(["fusion", "best_agent"]))
def test_assessment_never_uses_stale_evidence(
    items: list[tuple[str, int, float]], method: str
) -> None:
    """Ocena z pełnej listy = ocena z samych aktualnych dowodów; stare id nigdy w ocenie;
    informacja o braku porady w każdej ocenie; każdy komunikat opisowy."""
    ev = _build(items)
    p = params(method=method)
    kwargs = {"params": p, "rules": RULES, "templates": TEMPLATES, "expected_agents": AGENTS}
    full = build_assessment("BTC", NOW, ev, "ok", **kwargs)  # type: ignore[arg-type]
    only_fresh = build_assessment(
        "BTC",
        NOW,
        [e for e in ev if e.as_of_ms == NOW],
        "ok",
        **kwargs,  # type: ignore[arg-type]
    )
    assert full == only_fresh
    if full is None:
        assert all(e.as_of_ms != NOW for e in ev)
        return
    stale_ids = {e.evidence_id for e in ev if e.as_of_ms != NOW}
    assert not stale_ids & set(full.evidence_ids)
    fresh_agents = {e.agent for e in ev if e.as_of_ms == NOW}
    assert set(full.missing_agents) == set(AGENTS) - fresh_agents
    assert full.disclaimer == TEMPLATES.disclaimer
    assert "nie jest porada inwestycyjna" in full.disclaimer
    assert all(problems(m.text) == [] for m in full.messages)
    assert full.p_up is None or 0.0 <= full.p_up <= 1.0


def test_params_roundtrip_and_version_tamper() -> None:
    p = params()
    back = FusionParams.loads(p.dumps())
    assert back.version == p.version
    assert back == p
    doc = json.loads(p.dumps())
    doc["weights"]["trend"] = 3.0
    with pytest.raises(ValueError, match="wersja fuzji"):
        FusionParams.loads(json.dumps(doc))
    doc = json.loads(p.dumps())
    doc["method"] = "cokolwiek"
    doc.pop("version")
    with pytest.raises(ValueError, match="nieznana metoda"):
        FusionParams.loads(json.dumps(doc))


def test_templates_loaded_once_match_module() -> None:
    assert load_templates(r.code for r in RULES.rules) == TEMPLATES
