"""Kontrakt dowodów agentów (bramka G7p, F-12): Evidence v1, evidence.published v2, rejestr.

- Model `Evidence` agentów przyjmuje każdy poprawny przykład kontraktu i odrzuca każdy błędny;
  `to_contract()` odtwarza dokument; reguły spoza JSON Schema (data_cutoff ≤ as_of, kwantyle
  niemalejące, liczby skończone) blokują publikację dowodu (tabela testów E7).
- Zdarzenie `evidence.published` v2 z dowodu każdego rodzaju jest zgodne ze schematem.
- Rejestr YAML: skrót hiperparametrów zamrożony dla każdej wersji agenta (zmiana bez nowej
  wersji = błąd), cechy tylko z fs-1p.
- Agenci nie mają dostępu do bazy ani do niczego poza `MarketView` (analiza importów).
"""

from __future__ import annotations

import ast
import copy
import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from ag_helpers import ROOT, check_evidence, schema_errors
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import ValidationError
from referencing import Registry, Resource

from goatcash.agents.api import (
    AGENT_CLASSES,
    Agent,
    AgentRef,
    Evidence,
    Quantiles,
    evidence_published,
    load_registry,
    parse_registry,
)
from goatcash.features.api import FEATURE_NAMES, MarketView
from goatcash.marketdata.api import envelope

CONTRACTS = ROOT / "packages" / "contracts"
EXAMPLES = CONTRACTS / "evidence" / "examples"
EVENTS = CONTRACTS / "events"
AGENTS_SRC = ROOT / "services" / "platform" / "src" / "goatcash" / "agents"
REGISTRY_FILE = AGENTS_SRC / "config" / "agents.yaml"
# Skrót hiperparametrów każdej wydanej wersji agenta. Zmiana hiperparametrów, cech albo
# rodzaju bez nowej wersji agenta zmienia skrót i ten test pada: dowody tej samej wersji
# muszą pochodzić z tej samej metody (Ledger rozlicza je razem).
FROZEN_HASHES = {
    # trend 1.0.0 (eee601b857f578b0) zastąpiony przez 1.1.0 (E7 pełne: Kalman, Donchian,
    # momentum); dowody 1.0.0 zostają w Ledgerze pod swoją wersją.
    ("trend", "1.1.0"): "85271971d2d41492",
    ("risk", "1.0.0"): "8dbba51dd58b4570",
    ("regime", "1.0.0"): "f30d2144cf4cdc79",
    ("historical", "1.0.0"): "c23f6095684bfb6a",
    ("baseline_50", "1.0.0"): "77d50c9b4b932f2b",
    ("baseline_freq", "1.0.0"): "22b9624e0cabbf64",
    ("ml_forecaster", "0.1.0"): "82b8d5abc5da8c47",
    # baseline_persistence 1.0.0 (f083849d470b4ebe) zastąpiony przez 1.1.0: dowód neutralny
    # zamiast braku dowodu bez kierunku ostatnich 24 h (luki w raporcie ciągłości G7 30.12).
    ("baseline_persistence", "1.1.0"): "ba07df4868865426",
    ("baseline_vol", "1.0.0"): "81f74e9b7fe29e63",
    ("mean_reversion", "1.0.0"): "21b48527c4966ae2",
    ("levels", "1.0.0"): "a134a5275e6ce37a",
    ("derivatives", "1.0.0"): "cc63ed4cecca3987",
    ("ml_forecaster_4h", "0.1.0"): "8e11d74825d3b119",
    ("ml_forecaster_7d", "0.1.0"): "2cd46722fa6cb072",
}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text("utf-8"))


def _sample(**change: Any) -> Evidence:
    base: dict[str, Any] = {
        "evidence_id": UUID("019ad8b0-1c2d-7e3f-8a4b-000000000010"),
        "agent": AgentRef(name="risk", version="1.0.0"),
        "model_version": "p-0123456789abcdef-d-0123456789ab",
        "asset": "BTC",
        "horizon": "1d",
        "as_of": datetime(2026, 12, 1, 10, tzinfo=UTC),
        "data_cutoff": datetime(2026, 12, 1, 10, tzinfo=UTC),
        "p_up": None,
        "quantiles": Quantiles(q05=-0.05, q25=-0.01, q50=0.0, q75=0.01, q95=0.05),
        "regime_view": None,
        "facts": {"sigma_24h": 0.03, "model": "garch"},
        "invalidation": "Dowód traci ważność po 24 h.",
        "status": "active",
    }
    base.update(change)
    return Evidence(**base)


@pytest.mark.parametrize("path", sorted((EXAMPLES / "valid").glob("*.json")), ids=lambda p: p.stem)
def test_valid_contract_examples_roundtrip(path: Path) -> None:
    document = _load(path)
    model = Evidence.model_validate(document)
    assert model.to_contract() == document
    assert schema_errors(model.to_contract()) == []


@pytest.mark.parametrize(
    "path", sorted((EXAMPLES / "invalid").glob("*.json")), ids=lambda p: p.stem
)
def test_invalid_contract_examples_rejected(path: Path) -> None:
    document = _load(path)
    why = document.pop("_why")
    assert schema_errors(document), why
    with pytest.raises(ValidationError):
        Evidence.model_validate(document)


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"data_cutoff": datetime(2026, 12, 1, 11, tzinfo=UTC)}, "data_cutoff po as_of"),
        (
            {
                "quantiles": Quantiles.model_construct(
                    q05=0.0, q25=-0.01, q50=0.0, q75=0.01, q95=0.05
                )
            },
            "kwantyle malejące",
        ),
        ({"facts": {"sigma_24h": math.nan}}, "NaN w faktach"),
        ({"facts": {"sigma_24h": math.inf}}, "nieskończoność w faktach"),
        ({"facts": {"Zly": 1.0}}, "klucz faktu spoza wzorca"),
        ({"facts": {f"f{i}": 1.0 for i in range(51)}}, "51 faktów"),
        ({"p_up": None, "quantiles": None}, "bez prognozy"),
        ({"p_up": math.nan}, "p_up NaN"),
        ({"as_of": datetime(2026, 12, 1, 10)}, "czas bez strefy"),
    ],
)
def test_rules_beyond_schema_block_publication(change: dict[str, Any], why: str) -> None:
    doc = _sample().model_dump()
    doc.update(change)
    if isinstance(doc.get("quantiles"), Quantiles):
        doc["quantiles"] = doc["quantiles"].model_dump()
    with pytest.raises(ValidationError):
        Evidence.model_validate(doc)
    assert why


def test_quantiles_must_not_decrease() -> None:
    with pytest.raises(ValidationError):
        Quantiles(q05=-0.01, q25=-0.02, q50=0.0, q75=0.01, q95=0.05)
    Quantiles(q05=0.0, q25=0.0, q50=0.0, q75=0.0, q95=0.0)


def test_content_hash_ignores_id_and_status_only() -> None:
    a = _sample()
    b = _sample(evidence_id=UUID("019ad8b0-1c2d-7e3f-8a4b-000000000011"), status="settled")
    assert a.content_hash() == b.content_hash()
    assert _sample(facts={"sigma_24h": 0.0300000001, "model": "garch"}).content_hash() != (
        a.content_hash()
    )
    assert _sample(as_of=a.as_of + timedelta(hours=1)).content_hash() != a.content_hash()


def _event_validator() -> Draft202012Validator:
    resources = [
        (str(s["$id"]), Resource.from_contents(s))
        for s in (_load(p) for p in EVENTS.glob("*.schema.json"))
    ]
    schema = _load(EVENTS / "evidence.published.v2.schema.json")
    return Draft202012Validator(
        schema, registry=Registry[Any]().with_resources(resources), format_checker=FormatChecker()
    )


@pytest.mark.parametrize(
    "evidence",
    [
        _sample(),
        _sample(agent=AgentRef(name="trend", version="1.0.0"), p_up=0.61, quantiles=None),
        _sample(agent=AgentRef(name="historical", version="1.0.0"), p_up=0.4),
    ],
    ids=["tylko-kwantyle", "tylko-p_up", "oba"],
)
def test_evidence_published_v2_matches_schema(evidence: Evidence) -> None:
    event = evidence_published(evidence, correlation_id=None, now_ms=1_796_119_200_000)
    document = envelope(event, "worker@0.1.0")
    errors = [str(e.message) for e in _event_validator().iter_errors(document)]  # pyright: ignore[reportUnknownMemberType]
    assert errors == []
    assert document["schema_version"] == 2
    assert document["payload"]["evidence_id"] == str(evidence.evidence_id)
    broken = copy.deepcopy(document)
    broken["payload"]["p_up"] = None
    broken["payload"]["quantiles"] = None
    assert list(_event_validator().iter_errors(broken))  # pyright: ignore[reportUnknownMemberType]


def test_registry_hashes_frozen_per_version() -> None:
    specs = load_registry()
    assert {(s.name, s.version): s.hyperparameters_hash for s in specs} == FROZEN_HASHES
    assert {s.kind for s in specs} == set(AGENT_CLASSES)
    for s in specs:
        assert set(s.required_features) <= set(FEATURE_NAMES)
        assert s.horizons == (
            ("1d",) if s.name not in {"ml_forecaster_4h", "ml_forecaster_7d"} else (s.name[-2:],)
        )
        assert s.description


def test_registry_rejects_hyperparameter_change_without_new_hash() -> None:
    text = REGISTRY_FILE.read_text("utf-8")
    changed = text.replace("      k: 50\n", "      k: 51\n")
    assert changed != text
    with pytest.raises(ValueError, match="skrót hiperparametrów"):
        parse_registry(changed)
    bad_feature = text.replace("[ret_log_24h, vol_realized_24h]", "[ret_log_24h, open_interest]")
    assert bad_feature != text
    with pytest.raises(ValueError, match="spoza fs-1p"):
        parse_registry(bad_feature)


# Moduły, przez które agent mógłby sięgnąć do danych z pominięciem MarketView.
FORBIDDEN = ("psycopg", "sqlalchemy", "redis", "httpx", "requests", "ccxt", "socket", "urllib")
FORBIDDEN_GOATCASH = (
    "goatcash.marketdata._impl",
    "goatcash.features._impl",
    "goatcash.http_api",
    "goatcash.ledger._impl.pgstore",
    "goatcash.agents._impl.pgstore",
    "goatcash.agents._impl.reader",
    "goatcash.agents._impl.worker",
)
# Infrastruktura (E7, PR 2): zapis dowodów i Ledgera w Postgresie, odczyt dla API, worker
# z konsumentami strumieni. Te pliki mają dostęp do bazy; agent i obliczenia (wszystko inne
# w pakiecie) nie, i nie importują infrastruktury (sprawdza FORBIDDEN_GOATCASH).
INFRASTRUCTURE = {"pgstore.py", "reader.py", "worker.py", "__main__.py", "api.py"}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text("utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_agents_have_no_data_access_beside_marketview() -> None:
    files = sorted(p for p in AGENTS_SRC.rglob("*.py") if p.name not in INFRASTRUCTURE)
    assert {p.name for p in files} >= {"agents.py", "garch.py", "hmm.py", "knn.py", "panel.py"}
    present = {p.name for p in AGENTS_SRC.rglob("*.py")}
    assert present >= INFRASTRUCTURE, "wyjątek dla pliku, którego nie ma"
    for path in files:
        for name in _imports(path):
            top = name.split(".")[0]
            assert top not in FORBIDDEN, f"{path.name}: import {name}"
            assert not name.startswith(FORBIDDEN_GOATCASH), f"{path.name}: import {name}"
    # Jedyny wejściowy kanał danych agenta: run(view: MarketView, pair).
    import inspect  # noqa: PLC0415

    params = inspect.signature(Agent.run).parameters
    assert params["view"].annotation in (MarketView, "MarketView")


def test_check_evidence_helper_uses_contract_schema() -> None:
    good = _sample()
    assert check_evidence(good) is good
    doc = good.to_contract()
    doc["regime_view"] = "bull"
    assert schema_errors(doc)


def test_packaged_schema_is_contract_copy() -> None:
    """Worker waliduje dowody kopią schematu z pakietu (obraz nie ma `packages/`); kopia ma
    być bajt w bajt plikiem kontraktu, a walidator ma odrzucać przykłady nieprawidłowe."""
    from goatcash.agents.api import EvidenceContractError, schema_text, validate_evidence  # noqa: PLC0415

    source = (CONTRACTS / "evidence" / "evidence.v1.schema.json").read_text("utf-8")
    assert schema_text() == source
    for path in sorted((EXAMPLES / "valid").glob("*.json")):
        validate_evidence(_load(path))
    for path in sorted((EXAMPLES / "invalid").glob("*.json")):
        with pytest.raises(EvidenceContractError):
            validate_evidence(_load(path))


def test_reader_horizons_match_contract_enum() -> None:
    """`EvidenceReader.latest` pyta o każdy horyzont z listy (LATERAL, migracja 0035), więc lista
    musi być dokładnie enumem `horizon` kontraktu Evidence v1: brak horyzontu = zgubiony dowód."""
    from goatcash.agents._impl.evidence import EVIDENCE_HORIZONS  # noqa: PLC0415

    schema = json.loads((CONTRACTS / "evidence" / "evidence.v1.schema.json").read_text("utf-8"))
    assert list(EVIDENCE_HORIZONS) == schema["properties"]["horizon"]["enum"]
