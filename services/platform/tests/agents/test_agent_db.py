"""Dowody i Forecast Ledger na prawdziwym Postgresie (bramka G7p, marker `db`).

Na cenie referencyjnej z kaset E4 zapisanej w `candles_ref`:
- worker po `features.ready` zapisuje dowody wszystkich agentów, każdy zgodny z Evidence v1,
  z `evidence.published` v2 w outbox (ta sama transakcja); drugie to samo zdarzenie nic nie
  dopisuje (idempotencja), inna treść pod tym samym kluczem = błąd;
- dowód odczytany z bazy = dowód policzony w pamięci z tych samych danych (bit w bit), więc
  test point-in-time i wartości referencyjne agentów dotyczą też drogi przez bazę;
- Evaluator rozlicza po horyzoncie (z zapasem 2 h) tak samo jak Ledger w pamięci; zmieniona
  treść dowodu i brak ceny po 48 h dają rozliczenie `unsettleable` z powodem; zaległe zdarzenie
  po końcu horyzontu jest pomijane (zapis prognozy tylko przed faktem).
Uruchomienie: `make agents-db-test` (Docker). Lokalnie bez Dockera: `GOATCASH_TEST_DB_URL`
(baza po `alembic upgrade head`).
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest
from ag_helpers import BTC, ETH, ROOT, H, real_series_source, spec, validate_contract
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
    EvidenceConflictError,
    EvidenceReader,
    Panel,
    PostgresEvidenceStore,
    build_agents,
    fit_regime,
    fit_trend,
    load_registry,
)
from goatcash.features.api import FEATURE_NAMES, MarketView, Pair, PostgresRefSource
from goatcash.ledger.api import Forecast, ForecastKey, LedgerReader, PostgresLedgerStore, settle

pytestmark = pytest.mark.db

PLATFORM = Path(__file__).resolve().parents[2]
PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
PAIRS = (BTC, ETH, Pair("SOL", "USDT"), Pair("DOGE", "USDT"), Pair("APT", "USDT"))
DAY = 24 * H
EVENTS = ROOT / "packages" / "contracts" / "events"


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    if url := os.environ.get("GOATCASH_TEST_DB_URL"):
        yield url
        return
    with PostgresContainer(PG_IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        cfg = Config(str(PLATFORM / "alembic.ini"))
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(cfg, "head")
        yield url


# Konto procesu ze staging (prawdziwy ensure-writer-role.sh, #155): testy zapisu łączą się nim,
# więc lista jawnych uprawnień w skrypcie musi wystarczyć prawdziwemu kodowi workera.
ACCOUNT: dict[str, str] = {}


@pytest.fixture(scope="module", autouse=True)
def worker_account(db_url: str, tmp_path_factory: pytest.TempPathFactory) -> str:
    ACCOUNT[db_url] = writer_account(db_url, tmp_path_factory.mktemp("compose"), "worker")
    return ACCOUNT[db_url]


# Agenci z dowodem bez artefaktu ML: 6 ze ścieżki pracy + 4 z E7 pełnego (mean_reversion,
# levels, baseline_persistence, baseline_vol).
N_AGENTS = 10


def _bounds() -> tuple[int, int]:
    src = real_series_source()
    ts = [b.ts_ms for p in PAIRS for b in src.ref_bars(p, close_until_ms=2**62, known_at_ms=None)]
    return min(ts), max(ts) + H


@cache
def _params() -> AgentParams:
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


def _conn(db_url: str) -> psycopg.Connection[Any]:
    """Konto goatcash_worker, nie superużytkownik."""
    return psycopg.connect(ACCOUNT[db_url], autocommit=True)


@pytest.fixture
def loaded(db_url: str) -> str:
    src = real_series_source()
    with psycopg.connect(db_url, autocommit=True) as admin, admin.transaction():
        admin.execute(
            "TRUNCATE forecast_outcomes, evidence, agents, candles_ref, event_outbox, instruments, "
            "assets RESTART IDENTITY CASCADE"
        )
        for symbol in ["USDT", *sorted(p.base for p in PAIRS)]:
            admin.execute("INSERT INTO assets (symbol, name) VALUES (%s, %s)", (symbol, symbol))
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


def _dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


def _ready(pair: Pair, as_of_ms: int) -> dict[str, Any]:
    return {
        "event_id": "019ad8b0-1c2d-7e3f-8a4b-5c6d7e8f9a0b",
        "type": "features.ready",
        "payload": {"base": pair.base, "quote": pair.quote, "as_of": _dt(as_of_ms).isoformat()},
    }


class Clock:
    def __init__(self, ms: int) -> None:
        self.ms = ms

    def __call__(self) -> int:
        return self.ms


def _worker(db_url: str, clock: Clock) -> AgentWorker:
    agent_set = build_agents(load_registry(), _params(), PAIRS)
    store = PostgresEvidenceStore(_conn(db_url))
    store.ensure_agents(load_registry())
    return AgentWorker(
        source=PostgresRefSource(_conn(db_url)),
        evidence=store,
        ledger=PostgresLedgerStore(_conn(db_url)),
        agents=agent_set,
        universe=PAIRS,
        now_ms=clock,
    )


def _reader(db_url: str) -> EvidenceReader:
    conn = psycopg.connect(db_url, autocommit=True)
    return EvidenceReader(lambda sql, params: conn.execute(sql, params).fetchall())


def _event_validator() -> Draft202012Validator:
    schemas = [json.loads(p.read_text("utf-8")) for p in EVENTS.glob("*.schema.json")]
    registry = Registry[Any]().with_resources(
        [(str(s["$id"]), Resource.from_contents(s)) for s in schemas]
    )
    schema = json.loads((EVENTS / "evidence.published.v2.schema.json").read_text("utf-8"))
    return Draft202012Validator(schema, registry=registry, format_checker=FormatChecker())


def test_worker_saves_idempotently_and_equals_memory(loaded: str) -> None:
    first, _ = _bounds()
    t = first - first % DAY + 60 * DAY
    clock = Clock(t + H)
    worker = _worker(loaded, clock)
    saved = sum(worker.on_features_ready(_ready(p, t)) for p in PAIRS)
    assert saved == N_AGENTS * len(PAIRS)  # każdy agent ma dane po 60 dniach
    again = sum(worker.on_features_ready(_ready(p, t)) for p in PAIRS)
    assert again == 0
    assert worker.stats.duplicates == saved
    with psycopg.connect(loaded, autocommit=True) as admin:
        events = admin.execute(
            "SELECT type, schema_version, payload, correlation_id FROM event_outbox "
            "WHERE type = 'evidence.published'"
        ).fetchall()
    assert len(events) == saved  # zdarzenie dokładnie przy każdym nowym dowodzie
    validator = _event_validator()
    for _type, version, payload, corr in events:
        envelope = {
            "event_id": "019ad8b0-1c2d-7e3f-8a4b-000000000001",
            "type": "evidence.published",
            "schema_version": version,
            "occurred_at": "2026-12-01T10:00:00Z",
            "producer": "worker@0.1.0",
            "correlation_id": str(corr),
            "payload": payload,
        }
        assert list(validator.iter_errors(envelope)) == []  # pyright: ignore[reportUnknownMemberType]
    memory = Panel.from_view(MarketView(real_series_source(), t), PAIRS)
    agents = {a.name: a for a in build_agents(load_registry(), _params(), PAIRS).agents}
    for pair in PAIRS:
        stored = _reader(loaded).latest(pair.base, "1d")
        assert len(stored) == N_AGENTS
        for ev in stored:
            validate_contract(ev.to_contract())
            expected = agents[ev.agent.name].evaluate(memory, pair)
            assert json.dumps(ev.content(), sort_keys=True) == json.dumps(
                expected.content(), sort_keys=True
            )


def test_conflicting_content_under_same_key_is_an_error(loaded: str) -> None:
    first, _ = _bounds()
    t = first - first % DAY + 61 * DAY
    worker = _worker(loaded, Clock(t + H))
    worker.on_features_ready(_ready(ETH, t))
    ev = _reader(loaded).latest("ETH", "1d")[0]
    changed = ev.model_copy(update={"invalidation": "inny warunek"})
    with pytest.raises(EvidenceConflictError):
        worker.evidence.save(changed, ETH, now_ms=t + H)


def test_stale_event_after_horizon_is_skipped(loaded: str) -> None:
    first, _ = _bounds()
    t = first - first % DAY + 62 * DAY
    worker = _worker(loaded, Clock(t + DAY))
    assert worker.on_features_ready(_ready(BTC, t)) == 0
    assert worker.stats.stale == 1
    assert _reader(loaded).latest("BTC", "1d") == []


def test_event_from_the_future_is_rejected(loaded: str) -> None:
    """Recenzja #165 (M5): zdarzenie z as_of w przyszłości (np. wstawione do Valkey przez inny
    proces) nie daje dowodu; granica: 5 min tolerancji rozjazdu zegarów."""
    first, _ = _bounds()
    t = first - first % DAY + 62 * DAY
    worker = _worker(loaded, Clock(t - 5 * 60_000 - 1))
    assert worker.on_features_ready(_ready(BTC, t)) == 0
    assert worker.stats.future == 1
    assert _reader(loaded).latest("BTC", "1d") == []
    on_edge = _worker(loaded, Clock(t - 5 * 60_000))
    assert on_edge.on_features_ready(_ready(BTC, t)) > 0
    assert on_edge.stats.future == 0


def test_settlement_equals_memory_ledger_and_marks_problems(loaded: str) -> None:
    first, _ = _bounds()
    t = first - first % DAY + 63 * DAY
    clock = Clock(t + H)
    worker = _worker(loaded, clock)
    for p in PAIRS:
        worker.on_features_ready(_ready(p, t))
    with psycopg.connect(loaded, autocommit=True) as admin:
        # Zmiana treści po zapisie (BTC, agent trend) i brak ceny na końcu horyzontu (SOL).
        admin.execute(
            "UPDATE evidence SET invalidation = 'zmienione' WHERE agent_id = "
            "(SELECT agent_id FROM agents WHERE name = 'trend') AND asset_id = "
            "(SELECT asset_id FROM assets WHERE symbol = 'BTC')"
        )
        admin.execute(
            "DELETE FROM candles_ref WHERE ts = %s AND asset_id = "
            "(SELECT asset_id FROM assets WHERE symbol = 'SOL')",
            (_dt(t + DAY - H),),
        )
    clock.ms = t + DAY + H  # przed zapasem 2 h: nic do rozliczenia
    assert worker.settle_due() == (0, 0)
    clock.ms = t + DAY + 3 * H
    settled, unsettleable = worker.settle_due()
    assert unsettleable == 1  # zmieniona treść; SOL czeka na cenę do 48 h
    assert settled == N_AGENTS * len(PAIRS) - 1 - N_AGENTS
    assert worker.settle_due() == (0, 0)  # rozliczenie jednorazowe
    clock.ms = t + DAY + 49 * H
    assert worker.settle_due() == (0, N_AGENTS)  # SOL po 48 h: brak ceny
    with psycopg.connect(loaded, autocommit=True) as admin:
        reasons = dict(
            cast(
                list[tuple[str, int]],
                admin.execute(
                    "SELECT reason, count(*) FROM forecast_outcomes WHERE status = 'unsettleable' "
                    "GROUP BY reason"
                ).fetchall(),
            )
        )
        statuses = dict(
            cast(
                list[tuple[str, int]],
                admin.execute("SELECT status, count(*) FROM evidence GROUP BY status").fetchall(),
            )
        )
    assert reasons == {
        "treść zmieniona po zapisie": 1,
        "brak ceny w as_of albo w as_of + horyzont": N_AGENTS,
    }
    assert statuses == {
        "settled": N_AGENTS * len(PAIRS) - N_AGENTS - 1,
        "expired": N_AGENTS + 1,
    }
    conn = psycopg.connect(loaded, autocommit=True)
    reader = LedgerReader(lambda sql, params: conn.execute(sql, params).fetchall())
    names = [s.name for s in load_registry()]
    from_db = {(s.forecast.key.agent, s.forecast.key.asset): s for s in reader.settlements(names)}
    memory = Panel.from_view(MarketView(real_series_source(), t + DAY), PAIRS)
    agents = {a.name: a for a in build_agents(load_registry(), _params(), PAIRS).agents}
    checked = 0
    for pair in PAIRS:
        hist = memory.history(pair)
        r = float(hist.forward_log_returns()[hist.index_at(t)])
        for name, agent in agents.items():
            key = (name, pair.base)
            if key not in from_db:
                continue
            ev = agent.evaluate(memory.until(t), pair)
            q = ev.quantiles
            expected = settle(
                Forecast(
                    ForecastKey(name, ev.agent.version, pair.base, "1d", t),
                    ev.content_hash(),
                    t,
                    ev.p_up,
                    None if q is None else q.as_tuple(),
                    from_db[key].forecast.regime,
                    "live",
                ),
                r,
            )
            got = from_db[key]
            assert got.realized_return == expected.realized_return
            assert got.brier == expected.brier
            assert got.log_loss == expected.log_loss
            assert got.pinball == expected.pinball
            assert got.covered_90 == expected.covered_90
            checked += 1
    assert checked == N_AGENTS * len(PAIRS) - N_AGENTS - 1
    assert reader.unsettleable("historical") == 1
    regimes = {s.forecast.regime for s in from_db.values()}
    assert regimes <= {"trend_up", "trend_down", "range", "high_volatility", "crisis"}
    assert timedelta(milliseconds=clock.ms - t) > timedelta(hours=24)


def test_first_start_recompute_per_missing_pair(
    loaded: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Pierwszy start workera: pełna historia cech dla par bez wartości, para po parze
    z heartbeatem; przerwane przeliczenie (para bez wartości) dokańczane tylko dla tej pary."""
    from goatcash.agents import __main__ as worker_cli  # noqa: PLC0415
    from goatcash.features.api import FeatureJob, PostgresFeatureStore  # noqa: PLC0415

    beat = tmp_path / "heartbeat"
    monkeypatch.setattr(worker_cli, "HEARTBEAT", beat)
    job = FeatureJob(
        PostgresFeatureStore(_conn(loaded)), PostgresRefSource(_conn(loaded)), code_version="t"
    )
    now = datetime(2030, 1, 1, tzinfo=UTC)
    now_ms = round(now.timestamp() * 1000)
    first = worker_cli.recompute_missing(job, _conn(loaded), now_ms)
    assert first > 0
    assert beat.exists()

    def count(symbol: str = "%") -> int:
        with psycopg.connect(loaded, autocommit=True) as conn:
            row = conn.execute(
                "SELECT count(*) FROM feature_values v JOIN assets b ON b.asset_id = v.asset_id "
                "WHERE v.feature_set_id = %s AND b.symbol LIKE %s",
                (job.feature_set_id, symbol),
            ).fetchone()
        return int(cast(tuple[int], row)[0])

    total, eth = count(), count("ETH")
    assert 0 < eth < total
    assert worker_cli.recompute_missing(job, _conn(loaded), now_ms) == 0  # nic do zrobienia
    with psycopg.connect(loaded, autocommit=True) as admin:
        admin.execute(
            "DELETE FROM feature_values WHERE asset_id = "
            "(SELECT asset_id FROM assets WHERE symbol = 'ETH')"
        )
    # zwraca liczbę zmienionych chwil (wiersze / 19 cech): tylko ETH liczona od nowa
    assert worker_cli.recompute_missing(job, _conn(loaded), now_ms) * len(FEATURE_NAMES) == eth
    assert count() == total


def test_worker_publishes_ml_forecaster_from_artifact(loaded: str, tmp_path: Path) -> None:
    """E8 (lista „Po G7p”, punkt 6): worker z artefaktem modelu ML zapisuje dowód
    `ml_forecaster` (Evidence v1, model_version = identyfikator artefaktu) w tej samej
    transakcji co pozostałych agentów, równy dowodowi policzonemu w pamięci."""
    from ml_test_artifact import main as train_test_artifact  # noqa: PLC0415 (scripts/)

    from goatcash.agents.api import MlConfig, load_ml_artifact  # noqa: PLC0415
    from goatcash.ml.api import load  # noqa: PLC0415

    art_dir = tmp_path / "art"
    assert train_test_artifact(["ml_test_artifact.py", str(art_dir)]) == 0
    art_id = load(art_dir).artifact_id
    (tmp_path / "models").mkdir()
    art_dir.rename(tmp_path / "models" / art_id)
    artifact, reason = load_ml_artifact(MlConfig(art_id, None), tmp_path / "models")
    assert artifact is not None, reason
    first, _ = _bounds()
    t = first - first % DAY + 60 * DAY
    agent_set = build_agents(load_registry(), _params(), PAIRS, ml_artifact=artifact)
    store = PostgresEvidenceStore(_conn(loaded))
    store.ensure_agents(load_registry())
    worker = AgentWorker(
        source=PostgresRefSource(_conn(loaded)),
        evidence=store,
        ledger=PostgresLedgerStore(_conn(loaded)),
        agents=agent_set,
        universe=PAIRS,
        now_ms=Clock(t + H),
    )
    saved = sum(worker.on_features_ready(_ready(p, t)) for p in PAIRS)
    assert saved == (N_AGENTS + 1) * len(PAIRS)  # agenci E7 + ml_forecaster
    memory = Panel.from_view(MarketView(real_series_source(), t), PAIRS)
    ml_agent = agent_set.by_name("ml_forecaster")
    for pair in PAIRS:
        stored = {ev.agent.name: ev for ev in _reader(loaded).latest(pair.base, "1d")}
        ev = stored["ml_forecaster"]
        validate_contract(ev.to_contract())
        assert ev.model_version == art_id
        expected = ml_agent.evaluate(memory, pair)
        assert json.dumps(ev.content(), sort_keys=True) == json.dumps(
            expected.content(), sort_keys=True
        )


def _storage_row(md: str, table: str) -> list[str]:
    line = next(x for x in md.splitlines() if x.startswith(f"| {table} |"))
    return [c.strip() for c in line.strip("|").split("|")]


def test_storage_report_read_only_worker_account_equals_catalog(loaded: str) -> None:
    """Sekcja „Rozmiar danych” raportu (pomiar po przeliczeniu cech, E7): konto
    goatcash_worker w sesji tylko do odczytu (jak `agents-report.yml`) czyta rozmiary bez
    błędu uprawnień; „Razem” = rozmiar policzony niezależnie kontem administratora; na
    Timescale po kompresji chunków `candles_ref` kolumny przed i po kompresji są wypełnione."""
    from goatcash.agents.__main__ import STORAGE_TABLES, storage_markdown  # noqa: PLC0415

    with psycopg.connect(loaded, autocommit=True) as admin:
        timescale = (
            admin.execute("SELECT 1 FROM pg_extension WHERE extname = 'timescaledb'").fetchone()
            is not None
        )
        if timescale:
            admin.execute(
                "SELECT compress_chunk(c, if_not_compressed => true) "
                "FROM show_chunks('public.candles_ref'::regclass) c"
            )
        expected: dict[str, int] = {}
        for table in STORAGE_TABLES:
            hyper = (
                timescale
                and admin.execute(
                    "SELECT 1 FROM timescaledb_information.hypertables "
                    "WHERE hypertable_schema = 'public' AND hypertable_name = %s",
                    (table,),
                ).fetchone()
                is not None
            )
            if hyper:
                # niezależnie: suma relacji chunków, ich danych kompresji i samej hypertable
                row = admin.execute(
                    "SELECT coalesce(sum(pg_total_relation_size(r)), 0) FROM ("
                    "SELECT format('%%I.%%I', chunk_schema, chunk_name)::regclass AS r "
                    "FROM timescaledb_information.chunks WHERE hypertable_schema = 'public' "
                    "AND hypertable_name = %s "
                    "UNION ALL SELECT c.oid::regclass FROM pg_class c "
                    "JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "JOIN timescaledb_information.chunks ch ON n.nspname = ch.chunk_schema "
                    "AND c.relname = ch.chunk_name || '_compressed' "
                    "WHERE ch.hypertable_schema = 'public' AND ch.hypertable_name = %s "
                    "UNION ALL SELECT %s::regclass) x",
                    (table, table, f"public.{table}"),
                ).fetchone()
            else:
                row = admin.execute(
                    "SELECT pg_total_relation_size(%s::regclass)", (f"public.{table}",)
                ).fetchone()
            assert row is not None
            expected[table] = int(row[0])
    try:
        url = ACCOUNT[loaded]
        with psycopg.connect(
            url, autocommit=True, options="-c default_transaction_read_only=on"
        ) as conn:
            md = storage_markdown(conn)
        for table in STORAGE_TABLES:
            cells = _storage_row(md, table)
            assert float(cells[2].replace(" ", "")) == pytest.approx(
                expected[table] / 1_048_576, abs=0.05
            ), table
        assert "Cała baza:" in md
        if timescale:
            cells = _storage_row(md, "candles_ref")
            assert cells[3] != "–"
            assert cells[4] != "–"
            done, total = cells[5].split(" z ")
            assert int(done) == int(total) > 0
    finally:
        if timescale:
            with psycopg.connect(loaded, autocommit=True) as admin:
                admin.execute(
                    "SELECT decompress_chunk(c, if_compressed => true) "
                    "FROM show_chunks('public.candles_ref'::regclass) c"
                )
