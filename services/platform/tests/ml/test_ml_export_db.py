"""Eksport świec dla `ml-report.yml` na prawdziwym Postgresie z Timescale (G8p, `export-db`).

Workflow uruchamia `python -m goatcash.ml export-candles` w jednorazowym kontenerze `worker`
na staging (konto `goatcash_worker`, jak raport E7) dopiero po scaleniu E8, więc polecenie
sprawdzamy tu na bazie po `alembic upgrade head`, kontem logowania z SELECT i UPDATE na
`candles_ref` (czyli z prawem zapisu w uprawnieniach):
- sesja eksportu jest tylko do odczytu: zapis odrzucony przez sesję, nie przez brak uprawnień;
- plik Parquet daje te same świece (hash jak `data_hash` E7) co źródło w pamięci, tylko do
  granicy `--until`.
Uruchomienie: `make ml-export-db-test` (Docker). Lokalnie bez Dockera: `GOATCASH_TEST_DB_URL`.
"""

from __future__ import annotations

import os
import secrets
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from ml_helpers import PAIRS, H, synthetic_source, until
from psycopg import sql
from psycopg.conninfo import make_conninfo
from testcontainers.community.postgres import PostgresContainer

from goatcash.features.api import InMemoryRefSource, MarketView
from goatcash.ml.__main__ import main
from goatcash.ml._impl.export import connect_readonly
from goatcash.ml.api import candles_hash, parquet_source

pytestmark = pytest.mark.db

PLATFORM = Path(__file__).resolve().parents[2]
# Ten sam obraz bazy co testy bazy E4–E6 (przypięty do digestu).
PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
DAYS = 20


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


@pytest.fixture(scope="module")
def source() -> InMemoryRefSource:
    return synthetic_source(days=DAYS, beta=0.0, pairs=PAIRS[:2])


@pytest.fixture(scope="module")
def loaded(db_url: str, source: InMemoryRefSource) -> str:
    with psycopg.connect(db_url, autocommit=True) as admin, admin.transaction():
        admin.execute("TRUNCATE candles_ref, instruments, assets RESTART IDENTITY CASCADE")
        for symbol in ("USDT", *(p.base for p in source.pairs())):
            admin.execute("INSERT INTO assets (symbol, name) VALUES (%s, %s)", (symbol, symbol))
        with admin.cursor() as cur:
            cur.executemany(
                "INSERT INTO candles_ref (asset_id, quote_asset_id, timeframe, ts, open, high, "
                "low, close, volume, sources, source, ingested_at) "
                "SELECT b.asset_id, q.asset_id, '1h', %s, %s, %s, %s, %s, %s, %s, %s, %s "
                "FROM assets b, assets q WHERE b.symbol = %s AND q.symbol = %s",
                [
                    (
                        datetime.fromtimestamp(b.ts_ms / 1000, tz=UTC),
                        *(Decimal(repr(v)) for v in (b.open, b.high, b.low, b.close, b.volume)),
                        ["okx", "bybit"],
                        "median",
                        datetime.fromtimestamp(b.ingested_at_ms / 1000, tz=UTC),
                        p.base,
                        p.quote,
                    )
                    for p in source.pairs()
                    for b in source.ref_bars(p, close_until_ms=2**62, known_at_ms=None)
                ],
            )
    return db_url


@pytest.fixture(scope="module")
def account(loaded: str) -> str:
    """Konto logowania jak proces na staging (bez superużytkownika), z prawem zapisu."""
    password = secrets.token_hex(16)
    with psycopg.connect(loaded, autocommit=True) as admin:
        exists = admin.execute("SELECT 1 FROM pg_roles WHERE rolname = 'ml_export_test'").fetchone()
        if exists:  # ponowne uruchomienie na tej samej bazie (GOATCASH_TEST_DB_URL)
            admin.execute("DROP OWNED BY ml_export_test")
            admin.execute("DROP ROLE ml_export_test")
        admin.execute(
            sql.SQL("CREATE ROLE ml_export_test LOGIN PASSWORD {}").format(sql.Literal(password))
        )
        admin.execute("GRANT SELECT ON assets TO ml_export_test")
        admin.execute("GRANT SELECT, UPDATE ON candles_ref TO ml_export_test")
    return make_conninfo(loaded, user="ml_export_test", password=password)


def test_export_session_is_read_only(account: str) -> None:
    with connect_readonly(account) as conn:
        row = conn.execute(
            "SELECT current_user, current_setting('transaction_read_only')"
        ).fetchone()
        assert row == ("ml_export_test", "on")
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
            conn.execute("UPDATE candles_ref SET close = close WHERE false")


def test_export_command_matches_memory(
    account: str, source: InMemoryRefSource, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    end = until(DAYS) - 30 * H
    monkeypatch.setenv("GOATCASH_DATABASE_URL", account)
    out = tmp_path / "candles.parquet"
    iso = datetime.fromtimestamp(end / 1000, tz=UTC).isoformat()
    assert main(["export-candles", "--until", iso, "--out", str(out)]) == 0
    back = parquet_source(out)
    assert sorted(back.pairs()) == sorted(source.pairs())
    assert candles_hash(MarketView(back, end), back.pairs()) == candles_hash(
        MarketView(source, end), source.pairs()
    )
    for p in back.pairs():
        bars = back.ref_bars(p, close_until_ms=2**62, known_at_ms=None)
        assert bars[-1].ts_ms + H == end  # nic zamkniętego po --until
        mem = source.ref_bars(p, close_until_ms=end, known_at_ms=None)
        assert [b.ingested_at_ms for b in bars] == [b.ingested_at_ms for b in mem]
