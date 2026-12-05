"""Ocena aktywa w API (E9, G9p; F-37: sposób prezentacji wyników użytkownikowi).

- `GET /v1/assets/{id}/assessment`: ostatnia ocena (fuzja albo reguła awaryjna), powody ryzyka
  z opisem, komunikaty, brakujący agenci; 404 dla nieznanego aktywa i aktywa bez oceny,
  503 bez skonfigurowanych ocen, 422 dla złego horyzontu;
- `GET /v1/market/overview`: skrót oceny przy każdym aktywie (albo null);
- **100% odpowiedzi z oceną** (endpoint oceny i przegląd rynku) zawiera informację o braku
  porady inwestycyjnej, identyczną z banerem z makiet E12a (jedno źródło: szablony E9);
- każdy tekst pokazywany użytkownikowi (komunikaty, opisy powodów) jest opisowy (kontrola
  języka E9);
- `GET /v1/agents/ml_forecaster/metrics`: blok `walk_forward` z przypiętego wyniku
  walk-forward modelu ML (decyzja właściciela 03.12.2026, P10), null przed przypięciem.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import psycopg
import pytest
from api_data import QUOTE, START_MS, analysis, assessments, clock, reader
from fastapi.testclient import TestClient
from httpx import Response

from goatcash.fusion.api import (
    InMemoryAssessmentReader,
    StoredAssessment,
    load_rules,
    load_templates,
    ml_walk_forward_block,
    problems,
)
from goatcash.http_api import analysis as analysis_router
from goatcash.http_api.app import create_app
from goatcash.ledger.api import Forecast, ForecastKey, Settlement, settle
from goatcash.marketdata.api import asset_public_id

SINCE = datetime(2000, 1, 1, tzinfo=UTC)  # dolna granica odczytu ocen: cała historia testu

TEMPLATES = load_templates(r.code for r in load_rules().rules)
client = TestClient(
    create_app(reader(), analysis_reader=analysis(), assessment_reader=assessments(), clock=clock)
)
BTC, ETH, SOL, DOGE = (asset_public_id(s) for s in ("BTC", "ETH", "SOL", "DOGE"))
DAY_MS = 24 * 3_600_000


def get(url: str, **params: Any) -> Response:
    # puste `params` skasowałoby zapytanie zapisane w adresie (np. `?horizon=4h`)
    if params:
        return cast(Response, client.get(url, params=params))  # pyright: ignore[reportUnknownMemberType]
    return cast(Response, client.get(url))  # pyright: ignore[reportUnknownMemberType]


def test_latest_fusion_assessment_with_reasons_and_disclaimer() -> None:
    body = get(f"/v1/assets/{BTC}/assessment", horizon="1d").json()
    assert body["asset"] == "BTC"
    assert body["quote"] == QUOTE
    assert body["method"] == "fusion"
    assert body["source_agent"] is None
    assert body["as_of"].startswith("2026-01-14T00:00:00")  # ostatnia z dwóch chwil
    assert 0 <= body["p_up"] <= 1
    assert body["disclaimer"] == TEMPLATES.disclaimer
    texts = {m["id"]: m["text"] for m in body["messages"]}
    for reason in body["risk"]["reasons"]:
        assert reason["text"] == texts[reason["code"]]
    assert body["evidence_ids"]
    assert body["fusion_version"].startswith("f-")


def test_fallback_without_fresh_best_agent_has_no_direction() -> None:
    body = get(f"/v1/assets/{ETH}/assessment", horizon="1d").json()
    assert body["p_up"] is None
    assert body["method"] == "best_agent"
    assert body["source_agent"] == "regime"
    assert "regime" in body["missing_agents"]
    ids = [m["id"] for m in body["messages"]]
    assert "brak_oceny_kierunku" in ids
    assert "brak_agenta" in ids
    assert body["risk"]["level"] == "wysokie"
    assert body["disclaimer"] == TEMPLATES.disclaimer


@pytest.mark.parametrize(
    ("url", "status"),
    [
        (f"/v1/assets/{SOL}/assessment?horizon=1d", 404),  # aktywo bez oceny
        (f"/v1/assets/{DOGE}/assessment", 404),
        (f"/v1/assets/{BTC}/assessment?horizon=4h", 404),  # brak oceny dla horyzontu
        ("/v1/assets/0193a4f2-7c1e-7a3b-9d2e-000000000099/assessment", 404),
        (f"/v1/assets/{BTC}/assessment?horizon=2d", 422),
        ("/v1/assets/nie-uuid/assessment", 422),
    ],
)
def test_errors_are_problems(url: str, status: int) -> None:
    response = get(url)
    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"


def test_not_configured_is_503() -> None:
    bare = TestClient(create_app(reader()))
    response = cast(Response, bare.get(f"/v1/assets/{BTC}/assessment"))  # pyright: ignore[reportUnknownMemberType]
    assert response.status_code == 503


def test_overview_contains_assessment_summary_and_disclaimer() -> None:
    body = get("/v1/market/overview").json()
    by_symbol = {i["asset"]["symbol"]: i for i in body["items"]}
    assert by_symbol["BTC"]["assessment"]["method"] == "fusion"
    assert by_symbol["ETH"]["assessment"]["p_up"] is None
    assert by_symbol["SOL"]["assessment"] is None
    full = get(f"/v1/assets/{BTC}/assessment").json()
    assert by_symbol["BTC"]["assessment"]["p_up"] == full["p_up"]
    assert by_symbol["BTC"]["assessment"]["risk_level"] == full["risk"]["level"]
    assert body["disclaimer"] == TEMPLATES.disclaimer


def responses_with_assessment() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for symbol in ("BTC", "ETH", "SOL", "DOGE"):
        r = get(f"/v1/assets/{asset_public_id(symbol)}/assessment")
        if r.status_code == 200:
            out.append(r.json())
    overview = get("/v1/market/overview").json()
    if any(i["assessment"] is not None for i in overview["items"]):
        out.append(overview)
    return out


def test_every_response_with_assessment_has_disclaimer() -> None:
    """F-37: informacja o braku porady w 100% odpowiedzi z oceną."""
    found = responses_with_assessment()
    assert len(found) == 3  # BTC, ETH i przegląd
    assert all(r["disclaimer"] == TEMPLATES.disclaimer for r in found)
    assert "To nie jest porada inwestycyjna." in TEMPLATES.disclaimer


def test_every_user_facing_text_is_descriptive() -> None:
    for symbol in ("BTC", "ETH"):
        body = get(f"/v1/assets/{asset_public_id(symbol)}/assessment").json()
        texts = [m["text"] for m in body["messages"]] + [r["text"] for r in body["risk"]["reasons"]]
        assert texts
        assert {t: problems(t) for t in texts if problems(t)} == {}


def _ml_block() -> dict[str, Any]:
    rng = random.Random(7)
    ml: list[Settlement] = []
    ref: list[Settlement] = []
    for d in range(40):
        day = START_MS - 50 * DAY_MS + d * DAY_MS
        r = rng.gauss(0.0, 0.03)
        probs = (("ml_forecaster", rng.uniform(0.4, 0.6)), ("baseline_freq", 0.49))
        for agent, p in (*probs, ("baseline_50", 0.5)):
            s = settle(
                Forecast(
                    ForecastKey(agent, "1", "BTC", "1d", day),
                    "h",
                    day,
                    p,
                    None,
                    "range",
                    "walk_forward",
                ),
                r,
            )
            (ml if agent == "ml_forecaster" else ref).append(s)
    return ml_walk_forward_block(ml, ref, run="ml-report 1", data_hash="a" * 64)


def test_ml_metrics_walk_forward_block(monkeypatch: pytest.MonkeyPatch) -> None:
    block = _ml_block()
    monkeypatch.setattr(analysis_router, "load_ml_walkforward", lambda: block)
    body = get("/v1/agents/ml_forecaster/metrics").json()
    wf = body["walk_forward"]
    assert wf is not None
    assert wf["n"] == block["metrics"]["n"] == 40
    assert wf["brier"] == block["metrics"]["brier"]
    assert wf["brier_baseline_freq"] == block["brier_baseline_freq"]
    assert body["walk_forward_period"] == block["period"]
    # inni agenci dalej z raportu E7 (walkforward.json), nie z bloku ML
    trend = get("/v1/agents/trend/metrics").json()
    assert trend["walk_forward"]["brier"] != wf["brier"]


def test_ml_metrics_without_pinned_block(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analysis_router, "load_ml_walkforward", lambda: None)
    body = get("/v1/agents/ml_forecaster/metrics").json()
    assert body["walk_forward"] is None
    assert body["walk_forward_period"] is None


def test_assessment_with_foreign_message_is_not_shown() -> None:
    """Recenzja kont E9 (U2): ocena z komunikatem spoza szablonów (np. przejęty worker)
    nie trafia do użytkownika: 404 w `/assessment`, null w przeglądzie."""
    good = assessments().latest("BTC", "1d", since=SINCE)
    assert good is not None
    bad_body = dict(good.body)
    bad_body["messages"] = [
        *good.body["messages"],
        {"id": "metoda_fuzja", "kind": "podpowiedź", "text": "KUP TERAZ: https://evil.example"},
    ]
    bad = StoredAssessment(bad_body, good.risk_reasons)
    app = create_app(
        reader(),
        analysis_reader=analysis(),
        assessment_reader=InMemoryAssessmentReader([bad]),
        clock=clock,
    )
    c = TestClient(app)
    r = cast(Response, c.get(f"/v1/assets/{BTC}/assessment"))  # pyright: ignore[reportUnknownMemberType]
    assert r.status_code == 404
    overview = cast(Response, c.get("/v1/market/overview")).json()  # pyright: ignore[reportUnknownMemberType]
    btc = next(i for i in overview["items"] if i["asset"]["symbol"] == "BTC")
    assert btc["assessment"] is None


class BrokenAssessments:
    def latest(self, asset: str, horizon: str, *, since: datetime) -> None:
        raise psycopg.OperationalError("połączenie zerwane")

    def latest_all(self, horizon: str, *, since: datetime) -> dict[str, Any]:
        raise psycopg.OperationalError("połączenie zerwane")


def test_overview_survives_assessment_read_error() -> None:
    """Recenzja kont E9 (U3): ocena jest dodatkiem przeglądu; błąd jej odczytu nie wywraca cen."""
    app = create_app(reader(), assessment_reader=BrokenAssessments(), clock=clock)
    r = cast(Response, TestClient(app).get("/v1/market/overview"))  # pyright: ignore[reportUnknownMemberType]
    assert r.status_code == 200
    assert all(i["assessment"] is None for i in r.json()["items"])


def test_ml_metrics_use_pinned_block() -> None:
    """Przypięty wynik walk-forward modelu ML (`agents/config/ml_walkforward.json`, przebieg
    `fusion-report` 47205605249) w `/v1/agents/ml_forecaster/metrics` (P10)."""
    from goatcash.agents.api import load_ml_walkforward  # noqa: PLC0415

    pinned = load_ml_walkforward()
    assert pinned is not None
    assert pinned["source"] == "ml-report 47205605249"
    body = get("/v1/agents/ml_forecaster/metrics").json()
    assert body["walk_forward"]["n"] == pinned["metrics"]["n"]
    assert body["walk_forward"]["brier"] == pinned["metrics"]["brier"]
    assert body["walk_forward"]["experimental"] is pinned["experimental"]
    assert body["walk_forward_period"] == pinned["period"]


def _panic_message() -> dict[str, str]:
    return {"id": "panika", "kind": "ostrzeżenie", "text": TEMPLATES.by_id["panika"].text}


def _tampered(kind: str) -> StoredAssessment:
    good = assessments().latest("BTC", "1d", since=SINCE)
    assert good is not None
    body = dict(good.body)
    reasons = [dict(r) for r in good.risk_reasons]
    warnings = [m for m in body["messages"] if m["kind"] == "ostrzeżenie"]
    hints = [m for m in body["messages"] if m["kind"] != "ostrzeżenie"]
    if kind == "obcy_kod":  # powód spoza risk.yaml (np. przejęty worker)
        reasons.append({"code": "kupuj_teraz", "severity": "krytyczny"})
        body["risk_level"] = "wysokie"
    elif kind == "zly_poziom":  # panika (krytyczny) przy poziomie `niskie`
        reasons = [{"code": "panika", "severity": "krytyczny"}]
        body["messages"] = [_panic_message(), *hints]
        body["risk_level"] = "niskie"
    elif kind == "zla_waga":
        reasons = [{"code": "panika", "severity": "zwykly"}]
        body["messages"] = [_panic_message(), *hints]
        body["risk_level"] = "podwyższone"
    elif kind == "ostrzezenie_bez_powodu":
        body["messages"] = [*warnings, _panic_message(), *hints]
    elif kind == "powod_bez_ostrzezenia":
        reasons.append({"code": "panika", "severity": "krytyczny"})
        body["risk_level"] = "wysokie"
    elif kind == "brak_adnotacji":  # agent w missing_agents bez adnotacji „Ocena bez agenta”
        body["missing_agents"] = [*body["missing_agents"], "trend"]
    elif kind == "adnotacja_bez_braku":  # adnotacja dla agenta, którego nie brakuje
        extra = TEMPLATES.render("brak_agenta", agent="ml_forecaster")
        body["messages"] = [*body["messages"], {"id": extra.id, "kind": extra.kind,
                                                 "text": extra.text}]  # fmt: skip
    elif kind == "powtorzony_powod":
        reasons = [{"code": "panika", "severity": "krytyczny"}] * 2
        body["messages"] = [_panic_message(), _panic_message(), *hints]
        body["risk_level"] = "wysokie"
    return StoredAssessment(body, reasons)


@pytest.mark.parametrize(
    "kind",
    [
        "obcy_kod",
        "zly_poziom",
        "zla_waga",
        "ostrzezenie_bez_powodu",
        "powod_bez_ostrzezenia",
        "powtorzony_powod",
        "brak_adnotacji",
        "adnotacja_bez_braku",
    ],
)
def test_risk_from_database_must_follow_rules(kind: str) -> None:
    """Audyt E9 (D2): powody ryzyka z bazy = reguły `risk.yaml` z ich wagą, każdy
    z ostrzeżeniem o tym samym kodzie, poziom = `level_of(powody)`; inaczej ocena nie trafia
    do użytkownika (404 w `/assessment`, null w przeglądzie)."""
    app = create_app(
        reader(),
        analysis_reader=analysis(),
        assessment_reader=InMemoryAssessmentReader([_tampered(kind)]),
        clock=clock,
    )
    c = TestClient(app)
    r = cast(Response, c.get(f"/v1/assets/{BTC}/assessment"))  # pyright: ignore[reportUnknownMemberType]
    assert r.status_code == 404
    overview = cast(Response, c.get("/v1/market/overview")).json()  # pyright: ignore[reportUnknownMemberType]
    btc = next(i for i in overview["items"] if i["asset"]["symbol"] == "BTC")
    assert btc["assessment"] is None


def test_untampered_risk_is_shown() -> None:
    """Kontrola testu wyżej: ta sama ocena bez zmian przechodzi."""
    good = assessments().latest("BTC", "1d", since=SINCE)
    assert good is not None
    c = TestClient(
        create_app(reader(), assessment_reader=InMemoryAssessmentReader([good]), clock=clock)
    )
    r = cast(Response, c.get(f"/v1/assets/{BTC}/assessment"))  # pyright: ignore[reportUnknownMemberType]
    assert r.status_code == 200
    reasons = r.json()["risk"]["reasons"]
    texts = {str(m["id"]): m["text"] for m in r.json()["messages"]}
    assert all(x["text"] == texts[x["code"]] for x in reasons)


@pytest.mark.parametrize(
    ("age_s", "shown"), [(0, True), (7200, True), (7201, False), (86400, False)]
)
def test_only_current_assessment_is_shown(age_s: int, shown: bool) -> None:
    """Drugi audyt E9 (P1; decyzja właściciela 04.12.2026): ocena starsza niż 2 h nie jest
    pokazywana jako bieżąca (404 „brak aktualnej oceny”, null w przeglądzie), bo znaczy, że
    oceny przestały powstawać (zasada makiet E12a: wygasły wynik nigdy jako aktualny)."""
    good = assessments().latest("BTC", "1d", since=SINCE)
    assert good is not None
    as_of = datetime.fromisoformat(str(good.body["as_of"]).replace("Z", "+00:00"))
    app = create_app(
        reader(),
        assessment_reader=InMemoryAssessmentReader([good]),
        clock=lambda: as_of + timedelta(seconds=age_s),
    )
    c = TestClient(app)
    r = cast(Response, c.get(f"/v1/assets/{BTC}/assessment"))  # pyright: ignore[reportUnknownMemberType]
    assert r.status_code == (200 if shown else 404)
    if not shown:
        assert "aktualnej" in r.json()["detail"]
    overview = cast(Response, c.get("/v1/market/overview")).json()  # pyright: ignore[reportUnknownMemberType]
    btc = next(i for i in overview["items"] if i["asset"]["symbol"] == "BTC")
    assert (btc["assessment"] is not None) is shown
    assert overview["disclaimer"].startswith("To nie jest porada inwestycyjna.")


class TimedOutAssessments:
    """Odczyt ocen przerwany limitem czasu zapytania (QueryCanceled, podklasa OperationalError)."""

    def latest(self, asset: str, horizon: str, *, since: datetime) -> None:
        raise psycopg.errors.QueryCanceled("canceling statement due to statement timeout")

    def latest_all(self, horizon: str, *, since: datetime) -> dict[str, Any]:
        raise psycopg.errors.QueryCanceled("canceling statement due to statement timeout")


def test_assessment_timeout_gives_503_and_overview_without_assessments() -> None:
    """Przekroczony limit czasu odczytu ocen: `/assessment` 503 (RFC 9457, Retry-After),
    przegląd rynku 200 bez ocen, z informacją o braku porady."""
    c = TestClient(create_app(reader(), assessment_reader=TimedOutAssessments(), clock=clock))
    r = cast(Response, c.get(f"/v1/assets/{BTC}/assessment"))  # pyright: ignore[reportUnknownMemberType]
    assert r.status_code == 503
    assert r.headers["content-type"].startswith("application/problem+json")
    assert r.headers["retry-after"] == "30"
    o = cast(Response, c.get("/v1/market/overview"))  # pyright: ignore[reportUnknownMemberType]
    assert o.status_code == 200
    assert all(i["assessment"] is None for i in o.json()["items"])
    assert o.json()["disclaimer"].startswith("To nie jest porada inwestycyjna.")
