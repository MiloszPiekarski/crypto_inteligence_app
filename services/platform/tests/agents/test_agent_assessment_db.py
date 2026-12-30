"""Oceny E9 na prawdziwym Postgresie z Timescale (bramka G9p, marker `db`).

Worker kontem `goatcash_worker` z prawdziwego `ensure-writer-role.sh` (lista uprawnień musi
wystarczyć kodowi):
- po `features.ready` dowody wszystkich agentów i ocena każdej pary z `assessment.updated` v2
  w outbox (ta sama transakcja), zgodnym ze schematem kontraktu; drugie to samo zdarzenie nie
  dubluje oceny ani zdarzenia;
- ocena wskazuje dowody z tej chwili (wiersze `evidence` z tym samym `as_of`), także przy
  duplikacie zdarzenia (wtedy już zapisane dowody o tej samej treści), nigdy dowód starszy;
- status DQ pary z bazy trafia do oceny ryzyka (DQ `down` → poziom `wysokie`);
- odczyt dla API (`PostgresAssessmentReader`) = ładunek zdarzenia (to samo źródło);
- bez przypiętych parametrów fuzji ocena nie powstaje, a dowody tak.
Uruchomienie: `make fusion-db-test` (Docker). Plik w `tests/agents`, bo korzysta z kaset E4
i pomocników agentów (`ag_helpers`).
"""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
import pytest
from ag_helpers import BTC, ETH, ROOT, H, real_series_source, spec
from alembic import command
from alembic.config import Config
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource
from staging_db_account import writer_account
from testcontainers.community.postgres import PostgresContainer

from goatcash.agents.api import (
    NORMAL_RISK,
    AgentParams,
    AgentWorker,
    Panel,
    PostgresEvidenceStore,
    build_agents,
    fit_regime,
    fit_trend,
    load_registry,
)
from goatcash.features.api import MarketView, Pair, PostgresRefSource
from goatcash.fusion.api import (
    AssessmentJob,
    FusionParams,
    PostgresAssessmentReader,
    PostgresAssessmentStore,
    Reconnecting,
    load_rules,
    load_templates,
)
from goatcash.ledger.api import PostgresLedgerStore
from goatcash.marketdata.api import pair_dq_status

SINCE = datetime(2000, 1, 1, tzinfo=UTC)  # dolna granica odczytu ocen: cała historia testu

pytestmark = pytest.mark.db

PLATFORM = Path(__file__).resolve().parents[2]
PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
PAIRS = (BTC, ETH, Pair("SOL", "USDT"))
DAY = 24 * H
EVENTS = ROOT / "packages" / "contracts" / "events"
ACCOUNT: dict[str, str] = {}


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    if url := os.environ.get("GOATCASH_TEST_DB_URL"):
        yield url
        return
    with PostgresContainer(PG_IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        yield url


@pytest.fixture(scope="module", autouse=True)
def worker_account(db_url: str, tmp_path_factory: pytest.TempPathFactory) -> str:
    ACCOUNT[db_url] = writer_account(db_url, tmp_path_factory.mktemp("compose"), "worker")
    return ACCOUNT[db_url]


def _dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


def _bounds() -> tuple[int, int]:
    src = real_series_source()
    ts = [b.ts_ms for p in PAIRS for b in src.ref_bars(p, close_until_ms=2**62, known_at_ms=None)]
    return min(ts), max(ts) + H


def _agent_params() -> AgentParams:
    _, end = _bounds()
    panel = Panel.from_view(MarketView(real_series_source(), end), PAIRS)
    return AgentParams(
        data_hash="db",
        cutoff="db",
        code_version="db",
        trend=fit_trend(panel, spec("trend")),
        risk=NORMAL_RISK,
        regime=fit_regime(panel, spec("regime"), seeds=(0,)),
    )


@pytest.fixture(scope="module")
def agent_params() -> AgentParams:
    return _agent_params()


@pytest.fixture
def loaded(db_url: str) -> str:
    src = real_series_source()
    with psycopg.connect(db_url, autocommit=True) as admin, admin.transaction():
        admin.execute(
            "TRUNCATE assessments, forecast_outcomes, evidence, agents, candles_ref, "
            "event_outbox, dq_status, instruments, assets RESTART IDENTITY CASCADE"
        )
        for symbol in ["USDT", *sorted(p.base for p in PAIRS)]:
            admin.execute("INSERT INTO assets (symbol, name) VALUES (%s, %s)", (symbol, symbol))
        # DQ: BTC na jednej giełdzie `down` (najgorszy status pary), ETH `ok`, SOL bez wpisów
        for base, exchange, status in [("BTC", "okx", "ok"), ("BTC", "bybit", "down"),
                                       ("ETH", "okx", "ok")]:  # fmt: skip
            admin.execute(
                "INSERT INTO instruments (exchange, symbol, kind, base_asset_id, quote_asset_id) "
                "SELECT %s, %s, 'spot', b.asset_id, q.asset_id FROM assets b, assets q "
                "WHERE b.symbol = %s AND q.symbol = 'USDT'",
                (exchange, f"{base}/USDT", base),
            )
            admin.execute(
                "INSERT INTO dq_status (dataset, instrument_id, status, completeness, last_ts) "
                "SELECT 'candles_1h', i.instrument_id, %s, 1, now() FROM instruments i "
                "WHERE i.exchange = %s AND i.symbol = %s",
                (status, exchange, f"{base}/USDT"),
            )
        with admin.cursor() as cur:
            cur.executemany(
                "INSERT INTO candles_ref (asset_id, quote_asset_id, timeframe, ts, open, high, "
                "low, close, volume, sources, source, ingested_at) SELECT b.asset_id, q.asset_id, "
                "'1h', %s, %s, %s, %s, %s, %s, %s, 'median', %s FROM assets b, assets q "
                "WHERE b.symbol = %s AND q.symbol = 'USDT'",
                [
                    (
                        _dt(b.ts_ms),
                        b.open,
                        b.high,
                        b.low,
                        b.close,
                        b.volume,
                        ["okx", "bybit"],
                        _dt(b.ingested_at_ms),
                        p.base,
                    )
                    for p in PAIRS
                    for b in src.ref_bars(p, close_until_ms=2**62, known_at_ms=None)
                ],
            )
    return db_url


def _conn(db_url: str) -> psycopg.Connection[Any]:
    return psycopg.connect(ACCOUNT[db_url], autocommit=True)


def _worker(
    db_url: str, now_ms: int, agent_params: AgentParams, fusion: FusionParams | None
) -> AgentWorker:
    agent_set = build_agents(load_registry(), agent_params, PAIRS)
    store = PostgresEvidenceStore(_conn(db_url))
    store.ensure_agents(load_registry())
    dq = _conn(db_url)
    job = AssessmentJob(
        store=PostgresAssessmentStore(_conn(db_url)),
        params=fusion,
        rules=RULES,
        templates=TEMPLATES,
        dq_status=lambda base, quote: pair_dq_status(dq, base, quote),
        asset_ids=lambda base, quote: store.asset_ids(Pair(base, quote)),
        expected_agents=list(agent_set.expected()),  # jak worker (trzeci audyt E9, P1)
    )
    return AgentWorker(
        source=PostgresRefSource(_conn(db_url)),
        evidence=store,
        ledger=PostgresLedgerStore(_conn(db_url)),
        agents=agent_set,
        universe=PAIRS,
        now_ms=lambda: now_ms,
        assessments=job,
    )


def _ready(pair: Pair, as_of_ms: int) -> dict[str, Any]:
    return {
        "event_id": "019ad8b0-1c2d-7e3f-8a4b-5c6d7e8f9a0b",
        "type": "features.ready",
        "payload": {"base": pair.base, "quote": pair.quote, "as_of": _dt(as_of_ms).isoformat()},
    }


def _validator() -> Draft202012Validator:
    schemas = [json.loads(p.read_text("utf-8")) for p in EVENTS.glob("*.schema.json")]
    registry = Registry[Any]().with_resources(
        [(str(s["$id"]), Resource.from_contents(s)) for s in schemas]
    )
    schema = json.loads((EVENTS / "assessment.updated.v2.schema.json").read_text("utf-8"))
    return Draft202012Validator(schema, registry=registry, format_checker=FormatChecker())


RULES = load_rules()
TEMPLATES = load_templates(r.code for r in RULES.rules)
FUSION = FusionParams(
    data_hash="0" * 64,
    cutoff="2026-12-01T00:00:00Z",
    code_version="test",
    run="test",
    method="fusion",
    best_agent="trend",
    weights={"trend": 1.0, "regime": 0.5},
    iso_x=(0.0, 1.0),
    iso_y=(0.0, 1.0),
    quantile_weights={"risk": 1.0, "historical": 0.5},
    climatology=(-0.05, -0.01, 0.0, 0.01, 0.05),
    quantile_offsets={"q25-q75": 0.001, "q05-q95": 0.002},
    thresholds={"var_95": 0.05, "disagreement_js": 0.02},
    threshold_period="2023-01-01T00:00:00Z – 2024-01-01T00:00:00Z",
)


def _admin(db_url: str, sql: str, args: Any = None) -> list[tuple[Any, ...]]:
    with psycopg.connect(db_url, autocommit=True) as conn:
        cur = conn.execute(sql, args)  # type: ignore[arg-type]
        return cur.fetchall() if cur.description else []


def test_worker_writes_assessment_with_event_idempotently(
    loaded: str, agent_params: AgentParams
) -> None:
    first, _ = _bounds()
    t = first - first % DAY + 60 * DAY
    worker = _worker(loaded, t + H, agent_params, FUSION)
    for p in PAIRS:
        worker.on_features_ready(_ready(p, t))
    assert worker.stats.assessments == len(PAIRS)
    assert worker.stats.assessment_errors == 0
    rows = _admin(loaded, "SELECT count(*) FROM assessments")
    assert rows == [(len(PAIRS),)]
    events = _admin(
        loaded,
        "SELECT schema_version, payload, correlation_id FROM event_outbox "
        "WHERE type = 'assessment.updated' ORDER BY event_id",
    )
    assert len(events) == len(PAIRS)
    validator = _validator()
    for version, body, corr in events:
        envelope = {
            "event_id": "019ad8b0-1c2d-7e3f-8a4b-000000000001",
            "type": "assessment.updated",
            "schema_version": version,
            "occurred_at": "2026-12-03T10:00:00Z",
            "producer": "worker@0.1.0",
            "correlation_id": str(corr),
            "payload": body,
        }
        assert list(validator.iter_errors(envelope)) == []  # pyright: ignore[reportUnknownMemberType]
        assert body["fusion_version"] == FUSION.version
    # drugie to samo zdarzenie: ani nowej oceny, ani zdarzenia; ocena wskazuje te same dowody
    again = _worker(loaded, t + H, agent_params, FUSION)
    for p in PAIRS:
        again.on_features_ready(_ready(p, t))
    assert again.assessments is not None
    assert again.assessments.stats.duplicates == len(PAIRS)
    assert _admin(loaded, "SELECT count(*) FROM assessments") == [(len(PAIRS),)]
    assert len(_admin(loaded, "SELECT 1 FROM event_outbox WHERE type = 'assessment.updated'")) == 3


def test_assessment_points_only_to_evidence_of_its_moment(
    loaded: str, agent_params: AgentParams
) -> None:
    first, _ = _bounds()
    t = first - first % DAY + 61 * DAY
    _worker(loaded, t, agent_params, FUSION).on_features_ready(_ready(ETH, t - H))
    _worker(loaded, t + H, agent_params, FUSION).on_features_ready(_ready(ETH, t))
    mismatched = _admin(
        loaded,
        "SELECT a.as_of, e.as_of FROM assessments a JOIN evidence e "
        "ON e.evidence_id = ANY(a.evidence_ids) WHERE e.as_of <> a.as_of",
    )
    assert mismatched == []
    assert _admin(loaded, "SELECT count(*) FROM assessments") == [(2,)]


def test_dq_status_from_database_reaches_risk(loaded: str, agent_params: AgentParams) -> None:
    first, _ = _bounds()
    t = first - first % DAY + 62 * DAY
    worker = _worker(loaded, t + H, agent_params, FUSION)
    for p in PAIRS:
        worker.on_features_ready(_ready(p, t))
    levels = dict(
        _admin(
            loaded,
            "SELECT b.symbol, a.risk_level FROM assessments a JOIN assets b USING (asset_id)",
        )
    )
    reasons = {
        str(sym): [r["code"] for r in rs]
        for sym, rs in _admin(
            loaded,
            "SELECT b.symbol, a.risk_reasons FROM assessments a JOIN assets b USING (asset_id)",
        )
    }
    assert levels["BTC"] == "wysokie"
    assert "dq_niedostepne" in reasons["BTC"]
    assert "dq_niedostepne" not in reasons["ETH"]
    assert "dq_nieznana" in reasons["SOL"]  # brak wpisów DQ = status nieznany


def test_reader_returns_event_payload(loaded: str, agent_params: AgentParams) -> None:
    first, _ = _bounds()
    t = first - first % DAY + 63 * DAY
    worker = _worker(loaded, t + H, agent_params, FUSION)
    for p in PAIRS:
        worker.on_features_ready(_ready(p, t))
    events = {
        str(b["asset"]): b
        for (b,) in _admin(
            loaded, "SELECT payload FROM event_outbox WHERE type = 'assessment.updated'"
        )
    }
    reader = PostgresAssessmentReader.from_url(loaded)
    for p in PAIRS:
        stored = reader.latest(p.base, "1d", since=SINCE)
        assert stored is not None
        assert dict(stored.body) == events[p.base]
    assert set(reader.latest_all("1d", since=SINCE)) == {p.base for p in PAIRS}
    assert reader.latest("BTC", "4h", since=SINCE) is None
    reader.close()


def test_without_fusion_params_no_assessment_but_evidence(
    loaded: str, agent_params: AgentParams
) -> None:
    first, _ = _bounds()
    t = first - first % DAY + 64 * DAY
    worker = _worker(loaded, t + H, agent_params, None)
    saved = worker.on_features_ready(_ready(BTC, t))
    assert saved > 0
    assert _admin(loaded, "SELECT count(*) FROM assessments") == [(0,)]
    assert worker.assessments is not None
    assert worker.assessments.stats.no_params == 1


def test_future_assessment_does_not_hide_real_ones(loaded: str, agent_params: AgentParams) -> None:
    """Recenzja kont E9 (U1): ocena z przyszłym `as_of` (błąd albo przejęty worker, który nie
    ma DELETE) nie zasłania prawdziwych ocen w odczycie API."""
    first, _ = _bounds()
    t = first - first % DAY + 65 * DAY
    _worker(loaded, t + H, agent_params, FUSION).on_features_ready(_ready(BTC, t))
    with psycopg.connect(ACCOUNT[loaded], autocommit=True) as conn:  # konto goatcash_worker
        conn.execute(
            "INSERT INTO assessments (public_id, asset_id, quote_asset_id, horizon, as_of, p_up, "
            "regime, evidence_ids, fusion_version, method, risk_level, risk_reasons, messages, "
            "missing_agents, rules_version, templates_version) SELECT gen_random_uuid(), "
            "asset_id, quote_asset_id, horizon, '9999-12-31', 0.99, regime, evidence_ids, "
            "fusion_version, method, risk_level, risk_reasons, messages, missing_agents, 1, 1 "
            "FROM assessments ORDER BY assessment_id DESC LIMIT 1"
        )
    reader = PostgresAssessmentReader.from_url(loaded)
    stored = reader.latest("BTC", "1d", since=SINCE)
    assert stored is not None
    assert str(stored.body["as_of"]).startswith(_dt(t).strftime("%Y-%m-%dT%H"))
    assert reader.latest_all("1d", since=SINCE)["BTC"].body["as_of"] == stored.body["as_of"]
    reader.close()


# ---------------------------------------------------------------- audyt E9 (04.12.2026): D1, D5


class FailingSink:
    def save(self, *args: Any, **kwargs: Any) -> bool:
        raise RuntimeError("awaria zapisu oceny")


def test_assessment_error_does_not_block_worker(loaded: str, agent_params: AgentParams) -> None:
    """Błąd oceny (tu: zapisu) jest liczony i logowany, a dowody wszystkich par są zapisane
    i każde zdarzenie przetworzone (karta E9: ocena nie wstrzymuje dowodów ani Ledgera)."""
    first, _ = _bounds()
    t = first - first % DAY + 66 * DAY
    worker = _worker(loaded, t + H, agent_params, FUSION)
    assert worker.assessments is not None
    worker.assessments.store = FailingSink()
    saved = [worker.on_features_ready(_ready(p, t)) for p in PAIRS]
    assert all(n > 0 for n in saved)
    assert worker.stats.assessment_errors == len(PAIRS)
    assert worker.stats.assessments == 0
    n_ev = _admin(
        loaded, "SELECT count(DISTINCT asset_id) FROM evidence WHERE as_of = %s", (_dt(t),)
    )
    assert n_ev == [(len(PAIRS),)]


def _named(db_url: str, name: str) -> psycopg.Connection[Any]:
    return psycopg.connect(ACCOUNT[db_url], autocommit=True, application_name=name)


def test_assessment_connections_recover_after_disconnect(
    loaded: str, agent_params: AgentParams
) -> None:
    """Audyt E9 (D1): po zerwaniu połączeń zadania oceny (restart bazy, sieć) worker dalej
    zapisuje oceny (nowe połączenie i ponowienie), zamiast cicho przestać."""
    first, _ = _bounds()
    t = first - first % DAY + 67 * DAY
    worker = _worker(loaded, t + H, agent_params, FUSION)
    job = worker.assessments
    assert job is not None
    store = PostgresAssessmentStore(connect=lambda: _named(loaded, "ocena-zapis"))
    dq_db = Reconnecting(lambda: _named(loaded, "ocena-dq"))
    job.store = store
    job.dq_status = lambda base, quote: dq_db.run(lambda c: pair_dq_status(c, base, quote))
    worker.on_features_ready(_ready(BTC, t))
    assert worker.stats.assessments == 1
    killed = _admin(
        loaded,
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        "WHERE application_name IN ('ocena-zapis', 'ocena-dq')",
    )
    assert len(killed) == 2
    worker.on_features_ready(_ready(ETH, t))
    assert worker.stats.assessment_errors == 0
    assert worker.stats.assessments == 2
    assert store.db.reconnects == 1
    assert dq_db.reconnects == 1


def test_pinned_production_params_end_to_end(loaded: str, agent_params: AgentParams) -> None:
    """Konfiguracja produkcyjna (przypięte `params.json`: reguła awaryjna, `baseline_freq`)
    przez workera kontem `goatcash_worker` aż do kontroli w API (audyt E9, uwaga 2)."""
    from goatcash.fusion.api import load_params  # noqa: PLC0415
    from goatcash.http_api.assessment import checked_assessment  # noqa: PLC0415

    pinned = load_params()
    assert pinned is not None
    assert pinned.method == "best_agent"
    first, _ = _bounds()
    t = first - first % DAY + 68 * DAY
    worker = _worker(loaded, t + H, agent_params, pinned)
    for p in PAIRS:
        worker.on_features_ready(_ready(p, t))
    assert worker.stats.assessments == len(PAIRS)
    freq = dict(
        _admin(
            loaded,
            "SELECT b.symbol, e.p_up FROM evidence e "
            "JOIN agents g USING (agent_id) JOIN assets b USING (asset_id) "
            "WHERE g.name = 'baseline_freq' AND e.as_of = %s",
            (_dt(t),),
        )
    )
    reader = PostgresAssessmentReader.from_url(loaded)
    for p in PAIRS:
        stored = reader.latest(p.base, "1d", since=SINCE)
        assert stored is not None
        assert stored.body["fusion_version"] == pinned.version
        assert stored.body["method"] == "best_agent"
        assert stored.body["source_agent"] == "baseline_freq"
        assert stored.body["p_up"] == freq[p.base]
        shown = checked_assessment(stored, _dt(t + H))
        assert shown is not None, p.base
        assert shown.disclaimer.startswith("To nie jest porada inwestycyjna.")
    reader.close()


@pytest.mark.parametrize(
    ("statuses", "worst"),
    [
        (("ok", "stale"), "stale"),
        (("degraded", "stale"), "stale"),
        (("ok", "degraded"), "degraded"),
        (("stale", "down"), "down"),
        (("ok", "ok"), "ok"),
    ],
)
def test_pair_dq_status_is_worst_of_exchanges(
    loaded: str, statuses: tuple[str, str], worst: str
) -> None:
    """Audyt E9 (D5): status DQ pary = najgorszy z giełd w porządku ok < degraded < stale <
    down (nie alfabetycznie: dla ok + stale „min” dałby ok)."""
    with psycopg.connect(loaded, autocommit=True) as admin, admin.transaction():
        admin.execute(
            "INSERT INTO assets (symbol, name) VALUES ('DQX', 'DQX') ON CONFLICT DO NOTHING"
        )
        admin.execute(
            "DELETE FROM dq_status WHERE instrument_id IN (SELECT instrument_id FROM instruments "
            "WHERE symbol = 'DQX/USDT')"
        )
        admin.execute("DELETE FROM instruments WHERE symbol = 'DQX/USDT'")
        for exchange, status in zip(("okx", "bybit"), statuses, strict=True):
            admin.execute(
                "INSERT INTO instruments (exchange, symbol, kind, base_asset_id, quote_asset_id) "
                "SELECT %s, 'DQX/USDT', 'spot', b.asset_id, q.asset_id FROM assets b, assets q "
                "WHERE b.symbol = 'DQX' AND q.symbol = 'USDT'",
                (exchange,),
            )
            admin.execute(
                "INSERT INTO dq_status (dataset, instrument_id, status, completeness, last_ts) "
                "SELECT 'candles_1h', instrument_id, %s, 1, now() FROM instruments "
                "WHERE exchange = %s AND symbol = 'DQX/USDT'",
                (status, exchange),
            )
    with _conn(loaded) as conn:
        assert pair_dq_status(conn, "DQX", "USDT") == worst


def test_reader_returns_newest_assessment_regardless_of_insert_order(
    loaded: str, agent_params: AgentParams
) -> None:
    """Drugi audyt E9 (P1): „bieżąca” ocena = najnowsza `as_of`, także gdy starsza ocena
    została zapisana później (np. zaległe zdarzenie po restarcie workera)."""
    first, _ = _bounds()
    t = first - first % DAY + 69 * DAY
    _worker(loaded, t + H, agent_params, FUSION).on_features_ready(_ready(ETH, t))
    _worker(loaded, t + H, agent_params, FUSION).on_features_ready(_ready(ETH, t - H))
    order = _admin(
        loaded,
        "SELECT a.as_of FROM assessments a JOIN assets b USING (asset_id) "
        "WHERE b.symbol = 'ETH' AND a.as_of >= %s ORDER BY a.assessment_id",
        (_dt(t - H),),
    )
    assert [r[0] for r in order] == [_dt(t), _dt(t - H)]  # starsza zapisana później
    reader = PostgresAssessmentReader.from_url(loaded)
    stored = reader.latest("ETH", "1d", since=SINCE)
    assert stored is not None
    assert str(stored.body["as_of"]).startswith(_dt(t).strftime("%Y-%m-%dT%H"))
    assert reader.latest_all("1d", since=SINCE)["ETH"].body["as_of"] == stored.body["as_of"]
    reader.close()


def test_assessment_reader_has_statement_timeout_without_retry(
    loaded: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Czytnik ocen API ma w opcjach połączenia limit czasu zapytania 5 s jak czytniki E6 i E7
    i nie ponawia zapytania po jego przekroczeniu. Sprostowanie (trzeci audyt E9, D3): na
    staging konto `goatcash_api` ma `statement_timeout` 5 s na poziomie roli od E6, więc to
    ustawienie jest drugą linią obrony (gdy rola nie ma ustawienia), a nie przyczyną opóźnień
    przeglądu z 04.12.2026 (te dawał łączny czas zapytań przeglądu po kolei; teraz wspólny
    termin `PostgresReader.overview()`)."""
    from goatcash.fusion._impl import store  # noqa: PLC0415

    slow = "SELECT pg_sleep(8)::text, %(asset)s::text, %(horizon)s::text"
    monkeypatch.setattr(store, "_SELECT", slow)
    reader = PostgresAssessmentReader.from_url(loaded)
    started = time.monotonic()
    with pytest.raises(psycopg.errors.QueryCanceled):
        reader.latest("BTC", "1d", since=SINCE)
    elapsed = time.monotonic() - started
    assert 4.5 < elapsed < 7.5, elapsed  # jeden limit 5 s, bez drugiej próby
    reader.close()


def test_worker_narrates_assessment_with_worker_account(
    loaded: str, agent_params: AgentParams
) -> None:
    """Rozszerzenie 07.12.2026 (G10p, ADR-0009 pkt 6): po zapisanej ocenie worker zleca
    narrację; zadanie kontem `goatcash_worker` (prawdziwa lista uprawnień: ocena, dowody,
    `narratives`) zapisuje narrację i kontrargument (bez klucza LLM: szablony z powodem),
    drugie zlecenie tej samej oceny nic nie dodaje, a odczyt dla API daje odpowiedź zgodną
    ze schematem, z odnośnikami do dowodów tej oceny."""
    from goatcash.agents.api import PostgresAnalysisReader  # noqa: PLC0415
    from goatcash.http_api.narrative import build, problems  # noqa: PLC0415
    from goatcash.llm.api import (  # noqa: PLC0415
        Gateway,
        MemoryGuard,
        NarrationJob,
        Narrator,
        PostgresNarrativeStore,
        load_config,
        universe_validator,
    )

    first, _ = _bounds()
    t = first - first % DAY + 69 * DAY
    worker = _worker(loaded, t + H, agent_params, FUSION)
    store = PostgresNarrativeStore(lambda: _conn(loaded))
    job = NarrationJob(
        narrator=Narrator(Gateway(None, load_config(), MemoryGuard()), universe_validator()),
        store=store,
        assessments=PostgresAssessmentReader(lambda: _conn(loaded)),
        evidence=PostgresAnalysisReader(lambda: _conn(loaded)).latest_evidence,
        names={"BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana"},
        clock=lambda: _dt(t + H),
    )
    worker.narrations = job.run
    for p in PAIRS:
        worker.on_features_ready(_ready(p, t))
    assert worker.stats.assessments == len(PAIRS)
    assert worker.stats.narrations == len(PAIRS)
    rows = _admin(
        loaded,
        "SELECT role, source, model, fallback_reason IS NOT NULL, cost_micro_usd "
        "FROM narratives ORDER BY assessment_id, role",
    )
    assert len(rows) == 2 * len(PAIRS)
    assert {r[0] for r in rows} == {"narrator", "advocate"}
    assert {(r[1], r[2], r[3], r[4]) for r in rows} == {("template", "szablon", True, 0)}
    assert job.run("BTC") == 0  # ta sama ocena: bez drugiej narracji
    assert _admin(loaded, "SELECT count(*) FROM narratives") == [(2 * len(PAIRS),)]

    since = _dt(t - H)
    read = PostgresNarrativeStore(lambda: _conn(loaded)).latest("BTC", "1d", since=since)
    assert sorted(r.role for r in read) == ["advocate", "narrator"]
    assert [p for r in read for p in problems("BTC", "USDT", r)] == []
    out = build("BTC", read)
    assert out is not None
    assessment = PostgresAssessmentReader(lambda: _conn(loaded)).latest("BTC", "1d", since=since)
    assert assessment is not None
    assert str(out.assessment_id) == assessment.body["assessment_id"]
    ids = {str(x) for x in assessment.body["evidence_ids"]}
    linked = {str(e) for d in out.narrative.content.drivers for e in d.evidence}
    assert linked
    assert linked <= ids
    assert out.counterpoint is not None
    assert {str(e) for e in out.counterpoint.content.evidence} <= ids


REPORT_CONNECTIONS = 3  # raporty obok workera tym samym kontem: agents-report 2, ml-report 1


def _ping(conn: psycopg.Connection[Any]) -> object:
    return conn.execute("SELECT 1").fetchone()


def _worker_role_connections(db_url: str, expected: int, timeout_s: float = 10) -> int:
    """Liczba połączeń konta worker; czeka na `expected`, bo backend zamkniętego połączenia
    znika z `pg_stat_activity` z opóźnieniem (recenzja R2)."""
    deadline = time.monotonic() + timeout_s
    while True:
        rows = _admin(
            db_url,
            "SELECT count(*) FROM pg_stat_activity WHERE usename = 'goatcash_worker' "
            "AND datname = current_database()",
        )
        count = int(rows[0][0])
        if count == expected or time.monotonic() > deadline:
            return count
        time.sleep(0.05)


# CONNECTION LIMIT wszystkich kont (ensure-api-role.sh, ensure-writer-role.sh): suma musi się
# zmieścić w max_connections z compose.yaml staging (od drugiego procesu api, E15 N3, 28.12.2026,
# nie domyślne 100 obrazu) minus połączenia zastrzeżone obrazu (ten sam digest co PG_IMAGE).
ROLE_LIMITS = {
    "api": 34,
    "ingest": 10,
    "worker": 20,
    "users": 10,
    "panel": 10,
    "alerts": 10,  # E13 (rozmowa 08): zadanie alertów w workerze, konto goatcash_alerts
    "learning": 3,  # E11a (rozmowa 06): proces uczenia, konto goatcash_learning
    "brain": 4,  # E21a i E21b: pętla mózgu, prośby właściciela, `replay` i polecenie `owner`
    "news": 2,  # E21b (BA6): analityk newsów, jedno połączenie na przebieg
    "desk": 6,  # E21b (BA8): ekran Mózgu AI w API; 3 na każdy z 2 procesów api
}


def test_worker_narrates_within_role_connection_limit(
    loaded: str, agent_params: AgentParams, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lekcje 08.12.2026: na staging każda narracja kończyła się błędem w odczycie dowodów,
    bo proces worker otwierał 11. połączenie przy `CONNECTION LIMIT 10` konta
    `goatcash_worker`, a test narracji wyżej nie używał okablowania procesu.

    Prawdziwe okablowanie (`wire_worker`) kontem z prawdziwego `ensure-writer-role.sh`:
    po otwarciu wszystkich połączeń procesu (także leniwych: status DQ, zapis ocen i trzy
    połączenia narracji w wątku w tle) narracja powstaje, procesowi wystarcza
    `WORKER_DB_CONNECTIONS` połączeń, a obok niego mieszczą się raporty tym samym kontem.
    Leniwe połączenia oceny (status DQ, zapis ocen) test otwiera wprost, tak jak robi to
    pierwsza ocena w procesie; nowe leniwe połączenie procesu trzeba dopisać tutaj
    i w `WORKER_DB_CONNECTIONS` (recenzja R3)."""
    import gc  # noqa: PLC0415

    from goatcash.agents import __main__ as worker_cli  # noqa: PLC0415

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)  # szablony, bez Valkey i modelu
    first, _ = _bounds()
    t = first - first % DAY + 69 * DAY
    seed = _worker(loaded, t + H, agent_params, FUSION)  # oceny do narracji (jak test wyżej)
    for p in PAIRS:
        seed.on_features_ready(_ready(p, t))
    assert seed.stats.assessments == len(PAIRS)
    del seed
    gc.collect()  # połączenia pomocniczego workera testu zamknięte
    assert _worker_role_connections(loaded, 0) == 0

    w = worker_cli.wire_worker(ACCOUNT[loaded], "redis://127.0.0.1:1", now_ms=lambda: t + H)
    try:
        job = w.agent_worker.assessments
        assert job.dq_status("BTC", "USDT") == "down"  # leniwe połączenie statusu DQ
        job.store.db.run(_ping)  # leniwe połączenie zapisu ocen
        assert w.signals.store.unsettled() == []  # leniwe połączenie Ledgera sygnałów (E19a)
        assert w.notifications.claim(1, t + H) == []  # leniwe połączenie kolejki (E19c)
        assert w.carry is not None
        w.carry.store.open()  # leniwe połączenie dziennika carry (S9)
        w.carry.data.series("funding", ["BTC"], 0, 1)  # leniwe połączenie danych carry (S9)
        assert w.shadow is not None  # tryb cienia (S16) na połączeniu dziennika sygnałów
        assert w.shadow.store.decisions("momentum_ranking_7d") == []
        assert w.narrations.submit("BTC")
        deadline = time.monotonic() + 60
        while w.narrations.saved + w.narrations.errors == 0 and time.monotonic() < deadline:
            time.sleep(0.1)
        assert w.narrations.errors == 0
        assert w.narrations.saved == 2  # narracja i kontrargument (szablony)
        n = worker_cli.WORKER_DB_CONNECTIONS
        assert _worker_role_connections(loaded, n) == n
        limit = _admin(
            loaded, "SELECT rolconnlimit FROM pg_roles WHERE rolname = 'goatcash_worker'"
        )[0][0]
        assert limit == ROLE_LIMITS["worker"]
        assert limit > worker_cli.WORKER_DB_CONNECTIONS + REPORT_CONNECTIONS
        ((reserved,),) = _admin(
            loaded, "SELECT current_setting('superuser_reserved_connections')::int"
        )
        compose = (ROOT / "infra/compose/staging/compose.yaml").read_text(encoding="utf-8")
        found = re.findall(r"^\s*- max_connections=(\d+)$", compose, re.MULTILINE)
        assert len(found) == 1
        assert sum(ROLE_LIMITS.values()) < int(found[0]) - reserved
        reports = [_conn(loaded) for _ in range(REPORT_CONNECTIONS)]  # raporty obok workera
        for conn in reports:
            assert conn.execute("SELECT 1").fetchone() == (1,)
            conn.close()
    finally:
        w.narrations.close()
