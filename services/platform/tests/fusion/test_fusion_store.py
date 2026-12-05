"""Zadanie oceny w workerze i format zapisu bez bazy (E9; logika sprawdzona też poza Dockerem,
lekcja E5; droga przez Postgresa: `test_fusion_db.py`).

- ładunek `assessment.updated` v2 z oceny jest zgodny ze schematem kontraktu (oceny z fuzji,
  z reguły awaryjnej, bez kierunku, bez kwantyli i bez niezgody);
- wiersz z bazy (`row_to_stored`) daje ten sam ładunek co zdarzenie;
- zadanie oceny: bez parametrów fuzji oceny nie ma (licznik), bez aktualnych dowodów też,
  duplikat jest liczony osobno, poziomy ryzyka zliczane; identyfikator korelacji jako UUID;
- czytnik w pamięci zwraca ostatnią ocenę aktywa i horyzontu;
- brak `config/params.json` = brak parametrów (stan przed przypięciem).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fu_helpers import AGENTS, RULES, TEMPLATES, evidence, full_evidence, params
from hypothesis import given, settings
from hypothesis import strategies as st
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from goatcash.fusion.api import (
    Assessment,
    AssessmentJob,
    InMemoryAssessmentReader,
    StoredAssessment,
    assessment_updated,
    build_assessment,
    load_params,
    payload,
    row_to_stored,
)

ROOT = Path(__file__).resolve().parents[4]
EVENTS = ROOT / "packages/contracts/events"
SINCE = datetime(2000, 1, 1, tzinfo=UTC)  # dolna granica odczytu ocen: cała historia testu
NOW = 1_764_806_400_000
ID = UUID("0193a4f2-7c1e-7a3b-9d2e-000000000020")


def validator() -> Draft202012Validator:
    schemas = [json.loads(p.read_text("utf-8")) for p in EVENTS.glob("*.schema.json")]
    registry = Registry[Any]().with_resources(
        [(str(s["$id"]), Resource.from_contents(s)) for s in schemas]
    )
    schema = json.loads((EVENTS / "assessment.updated.v2.schema.json").read_text("utf-8"))
    return Draft202012Validator(schema, registry=registry, format_checker=FormatChecker())


V = validator()


def envelope(body: Mapping[str, Any]) -> dict[str, Any]:
    event = assessment_updated(body, correlation_id=ID, now_ms=NOW)
    return {
        "event_id": str(event.event_id),
        "type": event.type,
        "schema_version": event.schema_version,
        "occurred_at": event.occurred_at.isoformat().replace("+00:00", "Z"),
        "producer": "worker@0.1.0",
        "correlation_id": str(event.correlation_id),
        "payload": dict(event.payload),
    }


def make(ev: list[Any], **kw: Any) -> Assessment:
    a = build_assessment(
        "BTC",
        NOW,
        ev,
        kw.pop("dq", "ok"),
        params=params(**kw),
        rules=RULES,
        templates=TEMPLATES,
        expected_agents=AGENTS,
    )
    assert a is not None
    return a


def uuids(a: Assessment) -> list[str]:
    return [str(UUID(int=i + 1)) for i in range(len(a.evidence_ids))]


@settings(max_examples=150, deadline=None)
@given(
    agents=st.sets(st.sampled_from(AGENTS), min_size=1),
    method=st.sampled_from(["fusion", "best_agent"]),
    dq=st.sampled_from(["ok", "degraded", "down", None]),
)
def test_payload_conforms_to_contract(agents: set[str], method: str, dq: str | None) -> None:
    ev = [e for e in full_evidence(NOW) if e.agent in agents]
    a = make(ev, method=method, dq=dq)
    body = payload(a, assessment_id=ID, quote="USDT", evidence_ids=uuids(a))
    assert list(V.iter_errors(envelope(body))) == []  # pyright: ignore[reportUnknownMemberType]
    assert body["source_agent"] == (a.source_agent if method == "best_agent" else None)


def test_row_from_database_equals_event_payload() -> None:
    a = make(full_evidence(NOW))
    ids = uuids(a)
    body = payload(a, assessment_id=ID, quote="USDT", evidence_ids=ids)
    reasons = [{"code": r.code, "severity": r.severity} for r in a.risk.reasons]
    row = (
        ID,
        "BTC",
        "USDT",
        "1d",
        datetime.fromtimestamp(NOW / 1000, UTC),
        a.p_up,
        a.method,
        None,
        body["quantiles"],
        a.regime,
        a.risk.level,
        reasons,
        body["messages"],
        body["disagreement"],
        list(a.missing_agents),
        a.fusion_version,
        a.risk.rules_version,
        a.templates_version,
        [UUID(i) for i in ids],
    )
    stored = row_to_stored(row)
    assert dict(stored.body) == body
    assert stored.risk_reasons == reasons


class Sink:
    def __init__(self, result: bool = True) -> None:
        self.result = result
        self.calls: list[dict[str, Any]] = []

    def save(self, a: Assessment, **kw: Any) -> bool:
        self.calls.append({"a": a, **kw})
        return self.result


def job(sink: Sink, *, with_params: bool = True) -> AssessmentJob:
    return AssessmentJob(
        store=sink,
        params=params() if with_params else None,
        rules=RULES,
        templates=TEMPLATES,
        dq_status=lambda base, quote: "ok",
        asset_ids=lambda base, quote: (1, 2),
        expected_agents=AGENTS,
    )


def rows() -> dict[str, int]:
    return {e.evidence_id: i for i, e in enumerate(full_evidence(NOW))}


def test_job_saves_and_counts() -> None:
    sink = Sink()
    j = job(sink)
    a = j.run("BTC", "USDT", NOW, full_evidence(NOW), rows(), correlation_id=str(ID), now_ms=NOW)
    assert a is not None
    assert j.stats.saved == 1
    assert j.stats.by_level == {a.risk.level: 1}
    call = sink.calls[0]
    assert call["correlation_id"] == ID
    assert call["asset_ids"] == (1, 2)
    assert call["quote"] == "USDT"


def test_job_without_params_or_evidence_makes_nothing() -> None:
    sink = Sink()
    j = job(sink, with_params=False)
    assert j.run("BTC", "USDT", NOW, full_evidence(NOW), rows(), now_ms=NOW) is None
    assert j.stats.no_params == 1
    j2 = job(sink)
    stale = [evidence("trend", NOW - 3_600_000, p=0.6)]
    assert j2.run("BTC", "USDT", NOW, stale, {}, now_ms=NOW) is None
    assert j2.stats.no_evidence == 1
    assert sink.calls == []


def test_job_counts_duplicates() -> None:
    j = job(Sink(result=False))
    j.run("BTC", "USDT", NOW, full_evidence(NOW), rows(), correlation_id=ID, now_ms=NOW)
    assert j.stats.duplicates == 1
    assert j.stats.saved == 0


def test_memory_reader_returns_latest() -> None:
    a = make(full_evidence(NOW))
    old = dict(payload(a, assessment_id=ID, quote="USDT", evidence_ids=uuids(a)))
    new = {**old, "as_of": "2025-12-05T00:00:00Z"}
    other = {**old, "horizon": "4h", "as_of": "2025-12-06T00:00:00Z"}
    reader = InMemoryAssessmentReader([StoredAssessment(old), StoredAssessment(new),
                                       StoredAssessment(other)])  # fmt: skip
    found = reader.latest("BTC", "1d", since=SINCE)
    assert found is not None
    assert found.body["as_of"] == "2025-12-05T00:00:00Z"
    assert reader.latest("ETH", "1d", since=SINCE) is None
    assert set(reader.latest_all("1d", since=SINCE)) == {"BTC"}


def test_params_absent_before_pinning(monkeypatch: pytest.MonkeyPatch) -> None:
    from goatcash.fusion._impl import store  # noqa: PLC0415

    class Missing:
        def joinpath(self, _: str) -> Any:
            return self

        def is_file(self) -> bool:
            return False

    def fake_files(_: str) -> Missing:
        return Missing()

    monkeypatch.setattr(store, "files", fake_files)
    assert load_params() is None


def test_bad_row_is_skipped_not_raised() -> None:
    """Recenzja kont E9 (U3): wiersz o złej strukturze nie wywraca odczytu."""
    from goatcash.fusion._impl.store import parse_row  # noqa: PLC0415

    a = make(full_evidence(NOW))
    when = datetime.fromtimestamp(NOW / 1000, UTC)
    msg = [{"id": "x", "kind": "podpowiedź", "text": "t"}]
    good: tuple[Any, ...] = (
        *(ID, "BTC", "USDT", "1d", when, a.p_up, a.method, None, None, a.regime, a.risk.level),
        *([], msg, None, [], a.fusion_version, 1, 1, [UUID(int=1)]),
    )
    assert parse_row(good) is not None
    assert parse_row((*good[:8], {}, *good[9:])) is None  # kwantyle bez kluczy
    assert parse_row((*good[:11], [1], *good[12:])) is None  # powód nie jest obiektem


def test_pinned_params_are_consistent() -> None:
    """Parametry przypięte z przebiegu `fusion-report` (decyzja właściciela 03.12.2026):
    wersja = skrót treści (sprawdzany przy wczytaniu), metoda i progi z raportu."""
    p = load_params()
    assert p is not None
    assert p.version == "f-a5ec2c6470f1e695"
    assert p.method == "best_agent"
    assert p.best_agent == "baseline_freq"
    assert dict(p.weights) == {}
    assert p.run == "ml-report 47205605249"
    assert len(p.data_hash) == 64
    assert p.cutoff.endswith("Z")
    assert 0 < p.thresholds["var_95"] < 1
    assert 0 < p.thresholds["disagreement_js"] < 1
    assert p.quantile_weights["historical"] == 0.0


def test_assessment_reader_connection_options(monkeypatch: pytest.MonkeyPatch) -> None:
    """Trzeci audyt E9 (D4): czytnik ocen łączy się z limitem `connect_timeout` 5 s (jak
    czytniki rynku, analizy i backtestu), w sesji tylko do odczytu z `statement_timeout` 5 s."""
    import psycopg  # noqa: PLC0415

    from goatcash.fusion._impl import store  # noqa: PLC0415

    seen: dict[str, object] = {}

    class Conn:
        closed = False

        def execute(self, *_: object) -> Conn:
            return self

        def fetchall(self) -> list[tuple[object, ...]]:
            return []

    def fake_connect(dsn: str, **kwargs: object) -> Conn:
        seen["dsn"] = dsn
        seen.update(kwargs)
        return Conn()

    monkeypatch.setattr(psycopg, "connect", fake_connect)
    reader = store.PostgresAssessmentReader.from_url("postgresql+psycopg://u@h/db")
    assert reader.latest("BTC", "1d", since=SINCE) is None
    assert seen["dsn"] == "postgresql://u@h/db"
    assert seen["autocommit"] is True
    assert seen["connect_timeout"] == 5
    options = str(seen["options"])
    assert "-c default_transaction_read_only=on" in options
    assert "-c statement_timeout=5000" in options
