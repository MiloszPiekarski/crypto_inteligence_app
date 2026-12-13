"""Migracja 0010 (ADR-0011, E19a): Ledger sygnałów transakcyjnych (`db-migration-test`, Docker).

- warunek właściciela w bazie: sygnał z pewnością < 0,60 albo oczekiwanym wynikiem ≤ 0
  jest odrzucany;
- poziomy w kolejności strony (long: stop < strefa ≤ cel 1 < cel 2; short odwrotnie);
- rozliczenie spójne ze statusem (otwarty ma wejście, zamknięty ma wejście, wyjście i wynik,
  unieważniony ma wyjście bez wyniku);
- klucz idempotencji (aktyw, kwotowanie, typ, strona, as_of);
- w dół i z powrotem w górę bez błędów.
Marker `migration`.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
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


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    if url := os.environ.get("GOATCASH_TEST_MIGRATION_DB_URL"):  # pusta baza, tylko lokalnie
        yield url
        return
    with PostgresContainer(IMAGE, driver=None) as pg:
        yield pg.get_connection_url()


def alembic(db_url: str, target: str, *, down: bool = False) -> None:
    cfg = Config(str(PLATFORM / "alembic.ini"))
    os.environ["GOATCASH_DATABASE_URL"] = db_url.replace("postgresql://", "postgresql+psycopg://")
    if down:
        command.downgrade(cfg, target)
    else:
        command.upgrade(cfg, target)


def execute(db_url: str, sql: str, params: Any = None) -> list[tuple[Any, ...]]:
    with psycopg.connect(db_url, autocommit=True) as conn:
        cur = conn.execute(sql, params)  # type: ignore[arg-type]
        return cur.fetchall() if cur.description else []


@pytest.fixture(scope="module")
def migrated(db_url: str) -> str:
    alembic(db_url, "0010")
    execute(
        db_url, "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin'), ('USDT', 'Tether')"
    )
    return db_url


def row(**kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "public_id": uuid.uuid4(),
        "side": "long",
        "signal_type": "H24_k1",
        "as_of": "2026-12-13T12:00:00Z",
        "price": 100.0,
        "entry_low": 99.0,
        "entry_high": 100.0,
        "stop": 95.0,
        "target1": 105.0,
        "target2": 107.5,
        "confidence": 0.62,
        "expected_net": 0.01,
        "status": "active",
        "entry_at": None,
        "exit_at": None,
        "net": None,
        "created_at": None,  # None = chwila decyzji (zapis przed faktem)
    }
    base.update(kw)
    return base


INSERT = """
INSERT INTO signals (public_id, asset_id, quote_asset_id, side, signal_type, model_version,
    type_status, as_of, price, entry_low, entry_high, stop, target1, target2,
    entry_valid_until, close_by, confidence, expected_net, status, entry_at, exit_at, net,
    created_at)
SELECT %(public_id)s, b.asset_id, q.asset_id, %(side)s, %(signal_type)s, 'm-1', 'testowy',
    %(as_of)s::timestamptz, %(price)s, %(entry_low)s, %(entry_high)s, %(stop)s, %(target1)s,
    %(target2)s, %(as_of)s::timestamptz + interval '4 hours',
    %(as_of)s::timestamptz + interval '25 hours', %(confidence)s, %(expected_net)s, %(status)s,
    %(entry_at)s, %(exit_at)s, %(net)s,
    coalesce(%(created_at)s::timestamptz, %(as_of)s::timestamptz)
FROM assets b, assets q WHERE b.symbol = 'BTC' AND q.symbol = 'USDT'
"""


def test_valid_signal_inserted_and_duplicate_key_rejected(migrated: str) -> None:
    execute(migrated, INSERT, row(as_of="2026-12-13T01:00:00Z"))
    with pytest.raises(psycopg.errors.UniqueViolation):
        execute(migrated, INSERT, row(as_of="2026-12-13T01:00:00Z"))


@pytest.mark.parametrize(
    "bad",
    [
        {"confidence": 0.59},  # warunek właściciela: bez wyników „około 50%”
        {"confidence": 0.5},
        {"expected_net": 0.0},
        {"expected_net": -0.01},
        {"stop": 99.5},  # long: stop wewnątrz strefy
        {"side": "short"},  # poziomy long przy stronie short
        {"target2": 104.0},  # cel 2 bliżej niż cel 1
        {"signal_type": "dowolny"},
        {"status": "open"},  # otwarty bez wejścia
        {"status": "closed_tp", "entry_at": "2026-12-13T13:00:00Z"},  # zamknięty bez wyniku
        {"status": "invalidated", "exit_at": "2026-12-13T16:00:00Z", "net": 0.01},
        # recenzja, ustalenie 4: NaN w PostgreSQL jest większe od każdej liczby
        # audyt 13.12.2026, ustalenie 9: zapis po fakcie (2 h po decyzji) i z przeszłości
        {"created_at": "2026-12-13T04:00:01Z"},
        {"created_at": "2026-12-13T01:59:59Z"},
        {"expected_net": float("nan")},
        {"price": float("nan")},
        {"target2": float("inf")},
        {
            "status": "closed_tp",
            "entry_at": "2026-12-13T13:00:00Z",
            "exit_at": "2026-12-13T14:00:00Z",
            "net": float("nan"),
        },
    ],
)
def test_constraints_reject_bad_signals(migrated: str, bad: dict[str, Any]) -> None:
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(migrated, INSERT, row(as_of="2026-12-13T02:00:00Z", **bad))


def test_settled_states_accepted(migrated: str) -> None:
    execute(
        migrated,
        INSERT,
        row(
            as_of="2026-12-13T03:00:00Z",
            status="closed_tp",
            entry_at="2026-12-13T04:00:00Z",
            exit_at="2026-12-13T06:00:00Z",
            net=0.047,
        ),
    )
    execute(
        migrated,
        INSERT,
        row(as_of="2026-12-13T04:00:00Z", status="invalidated", exit_at="2026-12-13T08:00:00Z"),
    )
    short = row(
        as_of="2026-12-13T05:00:00Z",
        side="short",
        entry_low=100.0,
        entry_high=101.0,
        stop=105.0,
        target1=95.0,
        target2=92.5,
    )
    execute(migrated, INSERT, short)
    assert execute(migrated, "SELECT count(*) FROM signals")[0][0] == 4


def test_closed_signal_is_immutable(migrated: str) -> None:
    """Ustalenie 9: rozliczenie zamkniętego sygnału nie do przepisania (wyzwalacz), otwarty
    zamyka się normalnie."""
    pid = uuid.uuid4()
    execute(migrated, INSERT, row(public_id=pid, as_of="2026-12-13T07:00:00Z"))
    execute(
        migrated,
        "UPDATE signals SET status = 'closed_sl', entry_at = as_of, exit_at = as_of + "
        "interval '2 hours', net = -0.05 WHERE public_id = %s",
        (pid,),
    )
    with pytest.raises(psycopg.errors.RaiseException, match="niezmienne"):
        execute(migrated, "UPDATE signals SET net = 0.5 WHERE public_id = %s", (pid,))


def test_down_and_up_again(db_url: str, migrated: str) -> None:
    alembic(migrated, "0009", down=True)
    assert execute(db_url, "SELECT to_regclass('public.signals')")[0][0] is None
    alembic(db_url, "0010")
    assert execute(db_url, "SELECT count(*) FROM signals")[0][0] == 0
