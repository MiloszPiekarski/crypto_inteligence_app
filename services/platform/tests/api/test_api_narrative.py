"""`GET /v1/assets/{id}/narrative` (rozszerzenie 07.12.2026, G10p, ADR-0009 pkt 6).

- Odpowiedź = narracja i kontrargument zapisane przez zadanie workera (`NarrationJob`
  z prawdziwym narratorem; tu bez klucza LLM, więc szablony, i z atrapą dostawcy) do
  ostatniej oceny aktywa: odnośniki prowadzą do dowodów tej oceny, pole `source` mówi, kto
  napisał tekst, `disclaimer` jak w ocenie E9.
- 404 (nigdy część narracji ani 500): nieznane aktywo, brak bieżącej oceny albo narracji,
  narracja, która nie opisuje już bieżącej oceny (reguła workera `due`: starsza o ≥ 4 h albo
  inne ryzyko lub strona; recenzja C, C7), zapisany wiersz niezgodny ze schematem (inny
  kształt treści, nieznane źródło, brak narracji przy samym kontrargumencie) i tekst, który
  nie przechodzi ponownej kontroli (porada, zwrot pewności, obce aktywo, odnośnik w tekście
  albo do dowodu spoza oceny; recenzja C, C6).
- 503: API bez magazynu narracji (brak bazy).
"""

from __future__ import annotations

import json
import random
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any, cast
from uuid import UUID

import pytest
from api_data import FUSION, START_MS, assessment_with_evidence, clock, reader
from fastapi.testclient import TestClient
from httpx import Response

from goatcash.agents.api import Evidence
from goatcash.fusion.api import InMemoryAssessmentReader, StoredAssessment
from goatcash.http_api.app import create_app
from goatcash.http_api.assessment import DISCLAIMER
from goatcash.llm.api import (
    BASELINES,
    Gateway,
    InMemoryNarrativeStore,
    MemoryGuard,
    Narrated,
    NarrationJob,
    Narrator,
    QueueProvider,
    RoleResult,
    load_config,
    narrated,
    text_completion,
    universe_validator,
)
from goatcash.marketdata.api import HOUR_MS, asset_public_id

DAY_MS = 24 * HOUR_MS
BTC = asset_public_id("BTC")
LAST_MS = START_MS + 9 * DAY_MS  # chwila ostatniej oceny (`clock()` = godzinę później)


def _case(seed: int = 1) -> tuple[StoredAssessment, list[Evidence]]:
    return assessment_with_evidence("BTC", LAST_MS, random.Random(seed), params=FUSION, dq="ok")


def _job(
    stored: StoredAssessment,
    evidence: list[Evidence],
    store: InMemoryNarrativeStore,
    provider: QueueProvider | None = None,
) -> NarrationJob:
    return NarrationJob(
        narrator=Narrator(Gateway(provider, load_config(), MemoryGuard()), universe_validator()),
        store=store,
        assessments=InMemoryAssessmentReader([stored]),
        evidence=lambda asset, horizon: evidence,
        names={"BTC": "Bitcoin"},
        clock=clock,
    )


def _client(store: Any, stored: StoredAssessment | None = None) -> TestClient:
    current = _case()[0] if stored is None else stored
    return TestClient(
        create_app(
            reader(),
            narrative_reader=store,
            assessment_reader=InMemoryAssessmentReader([current]),
            clock=clock,
        )
    )


def _get(client: TestClient, asset: UUID = BTC) -> tuple[int, Any]:
    r = cast(Response, client.get(f"/v1/assets/{asset}/narrative"))  # pyright: ignore[reportUnknownMemberType]
    return r.status_code, r.json()


def _narrated_store(seed: int = 1) -> tuple[InMemoryNarrativeStore, StoredAssessment]:
    stored, evidence = _case(seed)
    store = InMemoryNarrativeStore()
    assert _job(stored, evidence, store).run("BTC") == 2
    return store, stored


@pytest.mark.parametrize("seed", range(10))
def test_template_narrative_links_evidence_of_the_assessment(seed: int) -> None:
    store, stored = _narrated_store(seed)
    status, body = _get(_client(store, stored))
    assert status == 200, body
    assert body["asset"] == "BTC"
    assert body["horizon"] == "1d"
    assert body["assessment_id"] == stored.body["assessment_id"]
    assert body["disclaimer"] == DISCLAIMER
    ids = {str(x) for x in stored.body["evidence_ids"]}
    n, c = body["narrative"], body["counterpoint"]
    assert (n["source"], n["model"]) == ("template", "szablon")
    assert (c["source"], c["model"]) == ("template", "szablon")
    linked = {e for d in n["content"]["drivers"] for e in d["evidence"]}
    assert linked
    assert linked <= ids
    assert set(c["content"]["evidence"]) <= ids
    assert "D1" not in json.dumps(body)  # odnośniki dla modelu zamienione na UUID dowodów


def test_model_narrative_has_llm_source_and_prompt_version() -> None:
    """Tekst z atrapy dostawcy (poprawny JSON z danych żądania): źródło `llm`, model
    i wersja promptu z konfiguracji; ten sam kształt odpowiedzi co szablon."""
    stored, evidence = _case()
    store = InMemoryNarrativeStore()
    template = InMemoryNarrativeStore()
    _job(stored, evidence, template).run("BTC")
    t = {i[3].role: i[3] for i in template.items}

    allowed = {str(x) for x in stored.body["evidence_ids"]}
    order = sorted(
        (e for e in evidence if str(e.evidence_id) in allowed and e.agent.name not in BASELINES),
        key=lambda e: e.agent.name,
    )

    def to_model(body: dict[str, Any]) -> str:
        text = json.dumps(body, ensure_ascii=False)
        for i, e in enumerate(order, 1):
            text = text.replace(str(e.evidence_id), f"D{i}")
        return text

    # Atrapa odpowiada treścią szablonu z odnośnikami D<n> (kolejność dowodów jak w danych).
    narrator_data = json.loads(to_model(dict(t["narrator"].body)))
    advocate_data = json.loads(to_model(dict(t["advocate"].body)))
    provider = QueueProvider(
        [
            text_completion(json.dumps(narrator_data, ensure_ascii=False)),
            text_completion(json.dumps(advocate_data, ensure_ascii=False)),
        ]
    )
    _job(stored, evidence, store, provider).run("BTC")
    status, body = _get(_client(store, stored))
    assert status == 200, body
    cfg = load_config()
    n, c = body["narrative"], body["counterpoint"]
    assert (n["source"], n["prompt"]) == ("llm", f"narrator/v{cfg.role('narrator').prompt_version}")
    assert (c["source"], c["prompt"]) == ("llm", f"advocate/v{cfg.role('advocate').prompt_version}")
    assert n["model"] == cfg.role("narrator").model.model
    assert len(provider.requests) == 2  # bez ponowień: odpowiedź przeszła walidator
    # Odnośniki modelu (D<n>) przemapowane na dowody tej oceny, tak jak w szablonie.
    assert n["content"] == {**t["narrator"].body}
    assert c["content"] == {**t["advocate"].body}


def test_unknown_asset_and_missing_narrative_give_404() -> None:
    store, _ = _narrated_store()
    status, body = _get(_client(store), UUID(int=1))
    assert status == 404
    assert body["status"] == 404
    status, body = _get(_client(store), asset_public_id("ETH"))
    assert (status, body["detail"]) == (404, "Brak aktualnej narracji tego aktywa.")
    status, _ = _get(_client(InMemoryNarrativeStore()))
    assert status == 404


def _shifted(
    store: InMemoryNarrativeStore, hours: float, risk: str | None = None
) -> InMemoryNarrativeStore:
    """Narracja tych samych tekstów do innej, wcześniejszej oceny (inny identyfikator)."""
    items = [
        (
            a,
            h,
            replace(
                n,
                assessment_id=str(UUID(int=7)),
                as_of=n.as_of - timedelta(hours=hours),
                risk_level=risk or n.risk_level,
            ),
            r,
            t,
        )
        for a, h, n, r, t in store.items
    ]
    return InMemoryNarrativeStore(items)


def test_narrative_of_earlier_assessment_is_shown_within_rule() -> None:
    """Ocena sprzed 3 h z tym samym ryzykiem i stroną: narracja nadal aktualna (recenzja C,
    C7: dawniej okno 2 h dawało 404 przez połowę czasu)."""
    store, stored = _narrated_store()
    status, body = _get(_client(_shifted(store, 3), stored))
    assert status == 200, body
    assert body["assessment_id"] == str(UUID(int=7))


@pytest.mark.parametrize(("hours", "risk"), [(4, None), (5, None), (1, "zmienione")])
def test_outdated_narrative_gives_404(hours: float, risk: str | None) -> None:
    """Narracja oceny starszej o ≥ 4 h albo z innym poziomem ryzyka nie jest pokazywana."""
    store, stored = _narrated_store()
    status, _ = _get(_client(_shifted(store, hours, risk), stored))
    assert status == 404


def test_no_current_assessment_gives_404() -> None:
    store, stored = _narrated_store()
    old = replace(stored, body={**stored.body, "as_of": "2020-01-01T00:00:00Z"})
    status, _ = _get(_client(store, old))
    assert status == 404


# Teksty, które przejęte konto workera mogłoby zapisać (recenzja C, C6).
TEXTS = {
    "porada": "Kup BTC teraz.",
    "pewność": "Wzrost jest zagwarantowany.",
    "obce aktywo": "Ethereum zachowuje się podobnie.",
    "odnośnik w tekście": "Zobacz dowód D1.",
    "nieznany ticker": "PEPE rośnie szybciej.",
}


@pytest.mark.parametrize(
    "change",
    [
        "treść narracji",
        "treść kontrargumentu",
        "źródło",
        "tylko kontrargument",
        "zły UUID",
        "porada",
        "pewność",
        "obce aktywo",
        "odnośnik w tekście",
        "dowód spoza oceny",
        "nieznany ticker",
    ],
)
def test_broken_stored_row_gives_404_not_500(change: str) -> None:
    store, stored = _narrated_store()
    items: list[tuple[str, str, Narrated, RoleResult, datetime]] = []
    for a, h, narr, result, t in store.items:
        n, r = narr, result
        if change == "treść narracji" and r.role == "narrator":
            r = replace(r, body={**r.body, "headline": None})
        elif change == "treść kontrargumentu" and r.role == "advocate":
            r = replace(r, body={"argument": "x", "evidence": [], "porada": "kup"})
        elif change == "źródło" and r.role == "narrator":
            r = replace(r, source="ktoś")
        elif change == "tylko kontrargument" and r.role == "narrator":
            continue
        elif change == "zły UUID":
            n = replace(n, assessment_id="nie-uuid")
        elif r.role == "narrator" and change in TEXTS:
            r = replace(r, body={**r.body, "summary": TEXTS[change]})
        elif change == "dowód spoza oceny" and r.role == "advocate":
            r = replace(r, body={**r.body, "evidence": [str(UUID(int=99))]})
        items.append((a, h, n, r, t))
    status, body = _get(_client(InMemoryNarrativeStore(items), stored))
    assert status == 404, body


def test_no_narrative_store_gives_503(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOATCASH_DATABASE_URL", raising=False)
    client = TestClient(create_app(reader(), clock=clock))
    status, body = _get(client)
    assert (status, body["detail"]) == (503, "Narracje nie są skonfigurowane.")


def test_narrated_matches_stored_assessment() -> None:
    stored, _ = _case()
    n = narrated(stored)
    assert n.assessment_id == stored.body["assessment_id"]
    assert n.as_of == datetime.fromisoformat(str(stored.body["as_of"]).replace("Z", "+00:00"))
