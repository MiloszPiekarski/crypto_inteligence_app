"""Migracja 0026 (S26b): dziennik kontraktów z datą wygaśnięcia `quarterly_ledger` (Docker).

- wpis zapisany najpóźniej 2 h po cenach i przed wygaśnięciem, tylko jako otwarty;
- jeden wpis na kontrakt;
- rozliczenie: wynik z cenami wyjścia albo `void` bez cen, chwila rozliczenia z bazy (po
  wygaśnięciu); po rozliczeniu bez zmian; treść wpisu się nie zmienia;
- rozliczenie sprawdza baza (audyt 21.12.2026, W1): ceny wyjścia i wynik z `futures_basis`
  (podane przez workera są ignorowane), liniowy i odwrotny wzór; `void` tylko bez świecy wyjścia
  i dopiero 48 h po wygaśnięciu;
- w dół i znów w górę.
Marker `migration`.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

pytestmark = pytest.mark.migration

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
INSERT = (
    "INSERT INTO quarterly_ledger (exchange, contract, base, contract_type, expiry_at, as_of, "
    "spot, future, days, locked, annual, cost, status, created_at) VALUES ('binance', %(k)s, "
    "'BTC', 'linear', %(e)s, %(a)s, 100000, 103000, 60, 0.0273, 0.166, 0.0027, %(st)s, %(c)s) "
    "RETURNING entry_id"
)
SETTLE = (
    "UPDATE quarterly_ledger SET status = %(st)s, spot_exit = %(s)s, future_exit = %(f)s, "
    "realized = %(r)s WHERE entry_id = %(id)s"
)


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        yield pg.get_connection_url()


def alembic(db_url: str, target: str, *, down: bool = False) -> None:
    cfg = Config(str(PLATFORM / "alembic.ini"))
    os.environ["GOATCASH_DATABASE_URL"] = db_url.replace("postgresql://", "postgresql+psycopg://")
    (command.downgrade if down else command.upgrade)(cfg, target)


def execute(db_url: str, sql: str, params: Any = None) -> list[tuple[Any, ...]]:
    with psycopg.connect(db_url, autocommit=True) as conn:
        cur = conn.execute(sql, params)  # type: ignore[arg-type]
        return cur.fetchall() if cur.description else []


BASIS = (
    "INSERT INTO futures_basis (exchange, contract, asset_id, quote_asset_id, expiry, ts, spot, "
    "future, source) SELECT %(x)s, %(k)s, a.asset_id, q.asset_id, %(e)s, "
    "%(e)s::timestamptz - interval '1 hour', %(s)s, %(f)s, 'test' FROM assets a, assets q "
    "WHERE a.symbol = 'BTC' AND q.symbol = 'USDT'"
)


@pytest.fixture(scope="module")
def migrated(db_url: str) -> str:
    alembic(db_url, "0026")
    execute(
        db_url, "INSERT INTO assets (symbol, name) VALUES ('USDT', 'Tether'), ('BTC', 'Bitcoin')"
    )
    return db_url


def exit_candle(  # noqa: PLR0913 (świeca wyjścia z pełnym kluczem)
    db: str, contract: str, *, spot: float, future: float,
    expiry: str = "2026-03-02 08:00+00", exchange: str = "binance",
) -> None:  # fmt: skip
    execute(db, BASIS, {"x": exchange, "k": contract, "e": expiry, "s": spot, "f": future})


def insert(
    db: str, contract: str, *, created: str = "2026-01-01 01:10+00",
    expiry: str = "2026-03-02 08:00+00", status: str = "open",
) -> int:  # fmt: skip
    args = {"k": contract, "e": expiry, "a": "2026-01-01 01:00+00", "c": created, "st": status}
    return int(execute(db, INSERT, args)[0][0])


def test_entry_written_before_fact(migrated: str) -> None:
    insert(migrated, "BTCUSDT_260302")
    with pytest.raises(psycopg.errors.UniqueViolation):
        insert(migrated, "BTCUSDT_260302")
    with pytest.raises(psycopg.errors.CheckViolation):  # zapis 3 h po cenach
        insert(migrated, "ETHUSDT_260302", created="2026-01-01 04:00+00")
    with pytest.raises(psycopg.errors.CheckViolation):  # zapis przed cenami
        insert(migrated, "ETHUSDT_260303", created="2026-01-01 00:30+00")
    with pytest.raises(psycopg.errors.CheckViolation):  # wygaśnięcie przed cenami
        insert(migrated, "ETHUSDT_260304", expiry="2026-01-01 00:00+00")
    with pytest.raises(psycopg.errors.RaiseException):  # zapis od razu rozliczony
        insert(migrated, "ETHUSDT_260305", status="void")


def test_settlement_once_and_content_frozen(migrated: str) -> None:
    i = insert(migrated, "SOLUSDT_260302")
    with pytest.raises(psycopg.errors.RaiseException):  # treść wpisu się nie zmienia
        execute(migrated, "UPDATE quarterly_ledger SET locked = 0.5 WHERE entry_id = %s", (i,))
    with pytest.raises(psycopg.errors.RaiseException):  # wynik bez świecy wyjścia w bazie
        execute(migrated, SETTLE, {"st": "settled", "s": 1.0, "f": 1.0, "r": 0.02, "id": i})
    exit_candle(migrated, "SOLUSDT_260302", spot=110000, future=110050)
    with pytest.raises(psycopg.errors.RaiseException):  # void, choć ceny wyjścia są
        execute(migrated, SETTLE, {"st": "void", "s": None, "f": None, "r": None, "id": i})
    # worker podaje zmyślony wynik i ceny: baza bierze swoje z `futures_basis`
    execute(migrated, SETTLE, {"st": "settled", "s": 1.0, "f": 1.0, "r": 0.5, "id": i})
    row = execute(
        migrated,
        "SELECT status, spot_exit, future_exit, realized, settled_at >= expiry_at "
        "FROM quarterly_ledger WHERE entry_id = %s",
        (i,),
    )
    # (110000 − 100000 + 103000 − 110050) / 100000 − 0,0027 = 0,0295 − 0,0027
    assert row[0][:3] == ("settled", 110000.0, 110050.0)
    assert row[0][3] == pytest.approx(0.0268, abs=1e-12)
    assert row[0][4] is True
    with pytest.raises(psycopg.errors.RaiseException):  # rozliczony się nie zmienia
        execute(migrated, SETTLE, {"st": "void", "s": None, "f": None, "r": None, "id": i})
    j = insert(migrated, "ADAUSDT_260302")
    with pytest.raises(psycopg.errors.CheckViolation):  # void z wynikiem
        execute(migrated, SETTLE, {"st": "void", "s": 1.0, "f": 1.0, "r": 0.01, "id": j})
    execute(migrated, SETTLE, {"st": "void", "s": None, "f": None, "r": None, "id": j})
    k = insert(migrated, "XRPUSDT_270302", expiry="2027-03-02 08:00+00")
    with pytest.raises(psycopg.errors.RaiseException):  # rozliczenie przed wygaśnięciem
        execute(migrated, SETTLE, {"st": "void", "s": None, "f": None, "r": None, "id": k})
    # wygasł godzinę temu, cen jeszcze nie ma: void dopiero po 48 h (ingest może je dopisać)
    hour_ago = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    m = insert(migrated, "DOTUSDT_261221", expiry=hour_ago)
    with pytest.raises(psycopg.errors.RaiseException):
        execute(migrated, SETTLE, {"st": "void", "s": None, "f": None, "r": None, "id": m})


def test_inverse_contract_settles_with_s24_formula(migrated: str) -> None:
    """Kontrakt odwrotny Deribit (audyt W2): F_wej / S_wej · S_wyj / F_wyj − 1 − koszty."""
    i = int(
        execute(
            migrated,
            "INSERT INTO quarterly_ledger (exchange, contract, base, contract_type, expiry_at, "
            "as_of, spot, future, days, locked, annual, cost, status, created_at) VALUES "
            "('deribit', 'BTC-27MAR26', 'BTC', 'inverse', '2026-03-27 08:00+00', "
            "'2026-01-01 01:00+00', 100000, 103000, 85, 0.0273, 0.117, 0.0027, 'open', "
            "'2026-01-01 01:10+00') RETURNING entry_id",
        )[0][0]
    )
    exit_candle(
        migrated, "BTC-27MAR26", spot=110000, future=110050, expiry="2026-03-27 08:00+00",
        exchange="deribit",
    )  # fmt: skip
    execute(migrated, SETTLE, {"st": "settled", "s": None, "f": None, "r": None, "id": i})
    got = execute(migrated, "SELECT realized FROM quarterly_ledger WHERE entry_id = %s", (i,))
    assert got[0][0] == pytest.approx(1.03 * 110000 / 110050 - 1 - 0.0027, abs=1e-12)


def test_down_and_up(migrated: str) -> None:
    alembic(migrated, "0025", down=True)
    assert execute(migrated, "SELECT to_regclass('quarterly_ledger')") == [(None,)]
    alembic(migrated, "0026")
    assert execute(migrated, "SELECT count(*) FROM quarterly_ledger") == [(0,)]
