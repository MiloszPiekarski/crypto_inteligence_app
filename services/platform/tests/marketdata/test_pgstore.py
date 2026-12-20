"""marketdata na prawdziwym Postgresie (Timescale) i Valkey (bramka G4p, marker `db`).

Ten sam scenariusz co `test_ingest.py` (atrapy giełd, luki giełdy, nasze i błędna świeca)
na `PostgresStore` z rolą `goatcash_app` (uprawnienia z migracji) i na `InMemoryStore`:
wynik (świece, ceny referencyjne, zdarzenia DQ, raport) musi być identyczny. Przekaźnik
publikuje `candle.closed` do Valkey; zdarzenia ze strumienia przechodzą schemat kontraktu.
Uruchomienie: `make marketdata-db-test` (Docker).
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterator
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest
import redis
from alembic import command
from alembic.config import Config
from md_helpers import FakeSource, gbm_series, mirror
from staging_db_account import writer_account
from test_gaps_refprice_events import validator
from test_ingest import NOW, START, scenario
from test_resilience import START as RESILIENCE_START
from test_resilience import ingest as resilience_ingest
from testcontainers.community.postgres import PostgresContainer
from testcontainers.community.redis import RedisContainer

from goatcash.marketdata._impl.events import STREAM
from goatcash.marketdata._impl.runtime import connect, report_rows
from goatcash.marketdata._impl.store import Checkpoint, CommitBatch
from goatcash.marketdata.api import (
    HOUR_MS,
    InMemoryStore,
    MarketStore,
    PostgresStore,
    TimeRange,
    instrument_report,
    relay_outbox,
)

pytestmark = pytest.mark.db

H = HOUR_MS
PLATFORM = Path(__file__).resolve().parents[2]
# Te same obrazy co test migracji (G2) i Compose staging (G3), przypięte do digestu.
PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
VALKEY_IMAGE = (
    "valkey/valkey:9.0.8-alpine"
    "@sha256:139d21c97b1a956e42e29b1e4ede4752a6ff52d1a0db9ef0ff4954a570f23976"
)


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
# więc lista jawnych uprawnień w skrypcie musi wystarczyć prawdziwemu kodowi ingestu.
ACCOUNT: dict[str, str] = {}


@pytest.fixture(scope="module", autouse=True)
def ingest_account(db_url: str, tmp_path_factory: pytest.TempPathFactory) -> str:
    ACCOUNT[db_url] = writer_account(db_url, tmp_path_factory.mktemp("compose"), "ingest")
    return ACCOUNT[db_url]


@pytest.fixture(scope="module")
def valkey() -> Iterator[redis.Redis]:
    if url := os.environ.get("GOATCASH_TEST_VALKEY_URL"):
        yield redis.Redis.from_url(url, decode_responses=True)  # pyright: ignore[reportUnknownMemberType]
        return
    with RedisContainer(VALKEY_IMAGE) as container:
        client = container.get_client(decode_responses=True)
        yield client


@pytest.fixture
def store(db_url: str) -> Iterator[PostgresStore]:
    with psycopg.connect(db_url, autocommit=True) as admin:
        admin.execute(
            "TRUNCATE candles, candles_ref, candles_ref_versions, dq_events, event_outbox, "
            "ingest_checkpoints, instruments, assets RESTART IDENTITY CASCADE"
        )
    conn = connect(ACCOUNT[db_url])  # konto goatcash_ingest, nie superużytkownik
    yield PostgresStore(conn)
    conn.close()


def dump_memory(mem: InMemoryStore) -> dict[str, Any]:
    return {
        "candles": sorted(
            (ex, sym, ts, str(c.open), str(c.high), str(c.low), str(c.close), str(c.volume))
            for (ex, sym, ts), c in mem.candles.items()
        ),
        "refs": sorted(
            (r.base, r.quote, r.ts_ms, str(r.close), r.sources, r.source) for r in mem.refs.values()
        ),
        "events": sorted((e.exchange, e.ts_ms, e.kind, e.decision) for e in mem.dq_events),
    }


def dump_pg(db_url: str) -> dict[str, Any]:
    def norm(value: Any) -> str:
        return format(value.normalize(), "f") if hasattr(value, "normalize") else str(value)

    with psycopg.connect(db_url, autocommit=True) as conn:
        candles = conn.execute(
            "SELECT i.exchange, i.symbol, c.ts, c.open, c.high, c.low, c.close, c.volume "
            "FROM candles c JOIN instruments i USING (instrument_id)"
        ).fetchall()
        refs = conn.execute(
            "SELECT b.symbol, q.symbol, r.ts, r.close, r.sources, r.source FROM candles_ref r "
            "JOIN assets b ON b.asset_id = r.asset_id "
            "JOIN assets q ON q.asset_id = r.quote_asset_id"
        ).fetchall()
        events = conn.execute(
            "SELECT i.exchange, e.ts, e.kind, e.decision FROM dq_events e "
            "JOIN instruments i USING (instrument_id)"
        ).fetchall()
    return {
        "candles": sorted(
            (ex, sym, ms(ts), *(norm(v) for v in (o, h, lo, c, v_)))
            for ex, sym, ts, o, h, lo, c, v_ in candles
        ),
        "refs": sorted((b, q, ms(ts), norm(c), tuple(s), src) for b, q, ts, c, s, src in refs),
        "events": sorted((ex, ms(ts), k, d) for ex, ts, k, d in events),
    }


def ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def fix(text: str) -> str:
    return format(Decimal(text).normalize(), "f")


def normalized_memory(mem: InMemoryStore) -> dict[str, Any]:
    d = dump_memory(mem)
    d["candles"] = sorted((*row[:3], *(fix(v) for v in row[3:])) for row in d["candles"])
    d["refs"] = sorted((*row[:3], fix(row[3]), *row[4:]) for row in d["refs"])
    return d


def run_scenario(target: MarketStore, delete: Callable[[int], None]) -> None:
    ing, _, _ = scenario(target)
    ing.backfill_pair("BTC-USDT")
    for ts in (START + 100 * H, START + 101 * H, START + 1400 * H):
        delete(ts)
    ing.repair_gaps("BTC-USDT", "okx")
    ing.repair_gaps("BTC-USDT", "bybit")


def test_postgres_matches_memory_and_report_is_complete(store: PostgresStore, db_url: str) -> None:
    mem = InMemoryStore()

    def delete_mem(ts: int) -> None:
        del mem.candles[("okx", "BTC-USDT", ts)]

    run_scenario(mem, delete_mem)

    def delete_pg(ts: int) -> None:
        with psycopg.connect(db_url, autocommit=True) as admin:
            admin.execute(
                "DELETE FROM candles WHERE ts = to_timestamp(%s / 1000.0) AND instrument_id = "
                "(SELECT instrument_id FROM instruments "
                "WHERE exchange = 'okx' AND symbol = 'BTC-USDT')",
                (ts,),
            )

    run_scenario(store, delete_pg)
    assert dump_pg(db_url) == normalized_memory(mem)
    for ex in ("okx", "bybit"):
        assert instrument_report(store, ex, "BTC-USDT", NOW) == instrument_report(
            mem, ex, "BTC-USDT", NOW
        )
        assert instrument_report(store, ex, "BTC-USDT", NOW).unexplained == ()


def test_resume_from_checkpoint_in_postgres(store: PostgresStore, db_url: str) -> None:
    okx = gbm_series(2000, seed=5, t0=RESILIENCE_START)
    bybit = mirror(okx, exchange="bybit", seed=6)
    # obie giełdy niedostępne w tym samym oknie: przerwanie i wznowienie od punktu kontrolnego
    failing = FakeSource("okx", okx, fail_on_call=lambda n: n == 3)
    failing_b = FakeSource("bybit", bybit, fail_on_call=lambda n: n == 3)
    with pytest.raises(Exception, match="awaria testowa"):
        resilience_ingest(store, failing, failing_b).backfill_pair("BTC-USDT")  # pyright: ignore[reportArgumentType]
    resilience_ingest(store, FakeSource("okx", okx), FakeSource("bybit", bybit)).backfill_pair(
        "BTC-USDT"
    )  # pyright: ignore[reportArgumentType]
    with psycopg.connect(db_url, autocommit=True) as conn:
        (count,) = conn.execute("SELECT count(*) FROM candles").fetchone() or (0,)
        (dups,) = conn.execute(
            "SELECT count(*) FROM dq_events WHERE kind = 'duplicate'"
        ).fetchone() or (0,)
    assert count == 4000
    assert dups == 0


def test_relay_to_valkey_and_events_match_contract(
    store: PostgresStore, valkey: redis.Redis
) -> None:
    ing, _, _ = scenario(store)
    ing.backfill_pair("BTC-USDT")
    valkey.delete(STREAM)
    published = relay_outbox(store, valkey, producer="ingest@0.1.0")  # pyright: ignore[reportArgumentType]
    assert published > 0
    assert store.unpublished(10) == []
    entries = cast(list[tuple[str, dict[str, str]]], valkey.xrange(STREAM))
    assert len(entries) == published
    v = validator()
    for _, fields in entries:
        v.validate(json.loads(fields["event"]))  # pyright: ignore[reportUnknownMemberType]


def test_report_with_readonly_session_matches_memory(store: PostgresStore, db_url: str) -> None:
    mem = InMemoryStore()
    run_scenario(mem, lambda ts: None)
    run_scenario(store, lambda ts: None)
    universe = scenario()[0].universe
    readonly = PostgresStore(connect(ACCOUNT[db_url], read_only=True))
    pg_rows = report_rows(readonly, universe, NOW)
    assert pg_rows == report_rows(mem, universe, NOW)
    assert all(r.unexplained == 0 for r in pg_rows)
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        readonly.commit(CommitBatch(checkpoint=Checkpoint("x", "BTC-USDT", START)))


def test_sample_and_hourly_reads_for_verification(store: PostgresStore, db_url: str) -> None:
    """E4-10/E4-11: losowa próbka świec (powtarzalna dla tego samego ziarna) i odczyt 1 h
    z bazy sesją tylko do odczytu."""
    ing, _, _ = scenario(store)
    ing.backfill_pair("BTC-USDT")
    readonly = PostgresStore(connect(db_url, read_only=True))
    first = readonly.sample_candles(50, seed=7, before_ms=NOW)
    again = readonly.sample_candles(50, seed=7, before_ms=NOW)
    assert len(first) == 50
    assert [(c.exchange, c.ts_ms) for c in first] == [(c.exchange, c.ts_ms) for c in again]
    assert all(c.ts_ms < NOW for c in first)
    hourly = readonly.hourly("okx", "BTC-USDT", TimeRange(START, START + 24 * HOUR_MS))
    assert [c.ts_ms for c in hourly] == [START + i * HOUR_MS for i in range(24)]
