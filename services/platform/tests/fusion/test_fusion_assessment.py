"""Ocena aktywa: brak dowodu agenta → ocena z adnotacją, nigdy z nieaktualnym dowodem
(G9p, check `freshness`); informacja o braku porady w 100% ocen (F-37, prezentacja).

Dowód „nieaktualny” = dowód z wcześniejszej chwili niż ocena (np. agent nie zdążył albo
zwrócił błąd i w bazie został dowód sprzed godziny). Ocena go pomija: agent jest w adnotacji
„Ocena bez agenta …”, a żadna wartość oceny (kierunek, kwantyle, reżim, VaR, niezgoda,
identyfikatory dowodów) nie pochodzi z niego.
"""

from __future__ import annotations

import json
import math
from dataclasses import replace

import pytest
from fu_helpers import AGENTS, RULES, TEMPLATES, evidence, full_evidence, params, quantiles
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.fusion._impl import walkforward as wf
from goatcash.fusion.api import (
    DIRECTION_PROVEN,
    Assessment,
    EvidenceIn,
    FusionParams,
    Row,
    build_assessment,
    direction_verdict,
    edge_shown,
    fresh_evidence,
    load_templates,
    percent,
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


# ---------------------------------------------------------------- audyt E9 (04.12.2026): P2, D5


def _js_by_hand(ps: list[float]) -> float:
    def h(p: float) -> float:
        return -sum(x * math.log2(x) for x in (p, 1.0 - p) if x > 0)

    return h(sum(ps) / len(ps)) - sum(h(p) for p in ps) / len(ps)


def test_live_var_is_minus_q05_of_risk_agent() -> None:
    """P5: VaR 95% na żywo = −q05 agenta Ryzyko (ta sama definicja co progi z rozgrzewki):
    q05 −7% przy progu 5% daje `var_wysoki` z wartością 0,07; q25 (−2%) nie gra roli."""
    risky = (-0.07, -0.02, 0.0, 0.02, 0.07)
    ev = [e for e in full_evidence(NOW) if e.agent != "risk"]
    a = assess([*ev, evidence("risk", NOW, q=risky)], p=params(var=0.05))
    var = [r for r in a.risk.reasons if r.code == "var_wysoki"]
    assert len(var) == 1
    assert var[0].value == 0.07
    assert var[0].threshold == 0.05
    # odwrotnie: q05 −4% (poniżej progu), a „q25” −6%: tylko q05 decyduje
    other = (-0.04, -0.06, 0.0, 0.02, 0.07)
    calm = assess([*ev, evidence("risk", NOW, q=other)], p=params(var=0.05))
    assert "var_wysoki" not in [r.code for r in calm.risk.reasons]


def test_live_disagreement_ignores_baselines_and_matches_walk_forward() -> None:
    """P6: niezgoda na żywo bez punktów odniesienia, liczona tak samo jak w walk-forward
    (progi z rozgrzewki mają sens tylko przy tej samej definicji)."""
    ev = [
        evidence("trend", NOW, p=0.6),
        evidence("historical", NOW, p=0.4),
        evidence("baseline_50", NOW, p=0.5),
        evidence("baseline_freq", NOW, p=0.99),
        evidence("risk", NOW, q=quantiles(0.0, 0.02)),
    ]
    a = assess(ev)
    assert a.disagreement is not None
    assert a.disagreement.n == 2
    assert a.disagreement.js == pytest.approx(_js_by_hand([0.6, 0.4]), abs=1e-15)
    assert a.disagreement.spread == pytest.approx(0.1, abs=1e-15)
    row = Row("BTC", NOW, 0.0, 0, {e.agent: e.p_up for e in ev if e.p_up is not None},
              {"risk": quantiles(0.0, 0.02)}, None)  # fmt: skip
    assert wf.row_disagreement(row) == a.disagreement


@pytest.mark.parametrize(
    ("p", "near"),
    [
        (0.45, True),
        (0.55, True),
        (0.5, True),
        (0.4001, True),
        (0.5999, True),
        (0.4, False),
        (0.6, False),
        (0.3999, False),
        (0.6001, False),
    ],
)
def test_coin_flip_hint_below_owner_threshold(p: float, near: bool) -> None:
    """Podpowiedź „blisko rzutu monetą” dla p_up w przedziale otwartym (40%; 60%): decyzja
    S21 (14.12.2026), wcześniej przedział domknięty [45%; 55%]."""
    ev = [e for e in full_evidence(NOW) if e.agent != "baseline_freq"]
    a = assess(
        [*ev, evidence("baseline_freq", NOW, p=p)],
        p=params(method="best_agent", best="baseline_freq"),
    )
    assert a.p_up == p
    assert ("blisko_rzutu_moneta" in [m.id for m in a.messages]) is near


@pytest.mark.parametrize(
    ("p", "method", "source", "hints", "want"),
    [
        (None, "fusion", None, [], None),
        # reguła awaryjna z punktem odniesienia: brak przewagi przy każdym p_up
        (0.30, "best_agent", "baseline_freq", ["metoda_czestosc"], "no_edge"),
        (0.80, "best_agent", "baseline_50", [], "no_edge"),
        # fuzja bez wag (komunikat `metoda_czestosc`): brak przewagi
        (0.70, "fusion", None, ["metoda_czestosc"], "no_edge"),
        # decyzja S21: przedział otwarty (40%; 60%) to brak przewagi także przy przewadze
        # agenta; strona dopiero od 60% w którąś stronę (granice włącznie)
        (0.45, "fusion", None, [], "no_edge"),
        (0.55, "best_agent", "trend", [], "no_edge"),
        (0.5999, "fusion", None, [], "no_edge"),
        (0.4001, "best_agent", "trend", [], "no_edge"),
        (0.6, "fusion", None, [], "up"),
        # audyt 19.12.2026 (decyzja S46): reguła awaryjna z agentem bez potwierdzonej
        # przewagi na żywo (`DIRECTION_PROVEN` pusty) to brak przewagi przy każdym p_up
        (0.4, "best_agent", "trend", [], "no_edge"),
        (0.10, "best_agent", "historical", [], "no_edge"),
        (0.6001, "fusion", None, [], "up"),
        (0.3999, "best_agent", "trend", [], "no_edge"),
        (float("nan"), "fusion", None, [], "no_edge"),
        (0.90, "fusion", None, ["scenariusze"], "up"),
    ],
)
def test_direction_verdict_side_only_with_edge(
    p: float | None, method: str, source: str | None, hints: list[str], want: str | None
) -> None:
    """Decyzja właściciela 09.12.2026: strona tylko z przewagą zmierzoną w walk-forward."""
    assert direction_verdict(p, method, source, hints) == want


@given(p=st.floats(0.0, 1.0), method=st.sampled_from(["fusion", "best_agent"]),
       source=st.sampled_from([None, "trend", "baseline_freq", "baseline_50"]))  # fmt: skip
def test_direction_verdict_of_built_assessment_matches_rule(
    p: float, method: str, source: str | None
) -> None:
    """Werdykt oceny zbudowanej przez `build_assessment` = reguła z pól oceny: strona jest
    zgodna z p_up, a przy regule awaryjnej z `baseline_freq` albo z agentem spoza
    `DIRECTION_PROVEN` (decyzja S46) zawsze `no_edge`."""
    best = source or "baseline_freq"
    ev = [e for e in full_evidence(NOW) if e.agent != best]
    a = assess(
        [*ev, evidence(best, NOW, p=p)],
        p=params(method="best_agent", best=best) if method == "best_agent" else None,
    )
    got = direction_verdict(a.p_up, a.method, a.source_agent, [m.id for m in a.messages])
    if a.p_up is None:
        assert got is None
    elif (a.method == "best_agent" and best not in DIRECTION_PROVEN) or not edge_shown(a.p_up):
        assert got == "no_edge"
    else:
        assert got == ("up" if a.p_up > 0.5 else "down")


@pytest.mark.parametrize("bad", [1.5, -0.1, float("nan"), float("inf")])
def test_p_up_outside_unit_interval_rejected(bad: float) -> None:
    with pytest.raises(ValueError, match=r"p_up poza \[0, 1\]"):
        fresh_evidence([evidence("trend", NOW, p=bad)], NOW)


def test_two_missing_agents_two_annotations_and_api_shows_assessment() -> None:
    """Trzeci audyt E9 (P1, mutacja A05): przy dwóch brakujących agentach (jeden bez dowodu,
    drugi z dowodem nieaktualnym) ocena ma dwie adnotacje „Ocena bez agenta …” (po jednej na
    agenta, w kolejności nazw), `missing_agents` z obojgiem, a API pokazuje taką ocenę."""
    from datetime import UTC, datetime  # noqa: PLC0415
    from uuid import UUID  # noqa: PLC0415

    from goatcash.fusion.api import StoredAssessment, payload  # noqa: PLC0415
    from goatcash.http_api.assessment import checked_assessment  # noqa: PLC0415

    ev = [e for e in full_evidence(NOW) if e.agent not in ("trend", "regime")]
    ev.append(evidence("regime", NOW - HOUR, p=0.5, regime="range"))
    a = assess(ev)
    assert a.missing_agents == ("regime", "trend")
    notes = [m.text for m in a.messages if m.id == "brak_agenta"]
    assert notes == [
        "Ocena bez agenta regime (brak aktualnego dowodu).",
        "Ocena bez agenta trend (brak aktualnego dowodu).",
    ]
    ids = [str(UUID(int=k + 2)) for k in range(len(a.evidence_ids))]  # publiczne id dowodów
    body = payload(a, assessment_id=UUID(int=1), quote="USDT", evidence_ids=ids)
    reasons = [
        {"code": r.code, "severity": r.severity, "input": r.input, "value": r.value,
         "threshold": r.threshold}
        for r in a.risk.reasons
    ]  # fmt: skip
    shown = checked_assessment(
        StoredAssessment(body, reasons), datetime.fromtimestamp(NOW / 1000 + 60, UTC)
    )
    assert shown is not None
    assert shown.missing_agents == ["regime", "trend"]
    assert [m.text for m in shown.messages if m.id == "brak_agenta"] == notes


def test_live_quantiles_are_weighted_median_plus_conformal_offsets_by_hand() -> None:
    """Trzeci audyt E9 (D1, mutacja A06): kwantyle oceny na żywo = dolna mediana ważona
    kwantyli agentów z wagą > 0 (poziom po poziomie), potem korekta conformal [lo − Q, hi + Q]
    dla q25–q75 i q05–q95 i sortowanie. Wartości liczone ręcznie; ujemna korekta q25–q75
    (dopuszczalna w CQR) odwraca q25 i q75, więc sortowanie ma znaczenie."""
    qs = {
        "risk": (-0.06, -0.02, 0.000, 0.02, 0.05),
        "historical": (-0.05, -0.01, 0.002, 0.03, 0.04),
        "ml_forecaster": (-0.04, -0.03, -0.001, 0.01, 0.06),
    }
    ev = [e for e in full_evidence(NOW) if e.agent not in qs]
    ev += [evidence(a, NOW, p=None if a == "risk" else 0.5, q=q) for a, q in qs.items()]
    p = replace(
        params(quantile_weights={"risk": 1.0, "historical": 1.0, "ml_forecaster": 1.0}),
        quantile_offsets={"q25-q75": -0.025, "q05-q95": 0.003},
    )
    a = assess(ev, p=p)
    # mediana (równe wagi, trzech agentów = środkowa wartość): q05 −0,05 (historical),
    # q25 −0,02, q50 0,0, q75 0,02, q95 0,05 (risk); korekta: q05 −0,053, q25 −0,02 + 0,025 =
    # 0,005, q75 0,02 − 0,025 = −0,005, q95 0,053; po sortowaniu:
    expected = (-0.053, -0.005, 0.0, 0.005, 0.053)
    assert a.quantiles is not None
    assert a.quantiles == pytest.approx(expected, abs=1e-12)
    # bez agenta z wagą kwantyli: klimatologia z tą samą korektą
    clim = assess(ev, p=params(quantile_weights={"risk": 0.0}))
    assert clim.quantiles == pytest.approx((-0.052, -0.011, 0.0, 0.011, 0.052), abs=1e-12)


def test_messages_show_simple_returns_not_log_returns() -> None:
    """E12b, D13 (obserwacja O3 trzeciego audytu E9): komunikaty pokazują zwrot prosty
    exp(x) − 1, a reguły ryzyka liczą dalej na zwrotach logarytmicznych. Wartości liczone
    ręcznie: VaR 1 − exp(−0,07) = 0,067606 → „6,8%” (logarytmicznie byłoby „7,0%”), próg
    1 − exp(−0,05) = 0,048771 → „4,9%” (logarytmicznie „5,0%”)."""
    risky = (-0.07, -0.02, 0.0, 0.02, 0.07)
    ev = [e for e in full_evidence(NOW) if e.agent != "risk"]
    a = assess([*ev, evidence("risk", NOW, q=risky)], p=params(var=0.05))
    var = next(r for r in a.risk.reasons if r.code == "var_wysoki")
    assert var.value == 0.07  # reguła: zwrot logarytmiczny
    texts = [m.text for m in a.messages]
    assert any("większa niż 6,8% (VaR 95%)" in t and "nie przekraczała 4,9%" in t for t in texts), (
        texts
    )
    q = a.quantiles
    assert q is not None
    low, high = percent(math.expm1(q[0])), percent(math.expm1(q[4]))
    expected = f"w 9 na 10 przypadków mieści się między {low} a {high}."
    assert any(expected in t for t in texts), texts
    assert not any(f"między {percent(q[0])} a" in t for t in texts if q[0] != 0)
