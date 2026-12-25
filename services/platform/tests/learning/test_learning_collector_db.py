"""Proces uczenia E11a na Postgresie kontem `goatcash_learning` z prawdziwego
`ensure-writer-role.sh learning` (G11a: konto bez zapisu poza `trade_outcomes`; F-24).

- rola z migracji 0030 dostaje logowanie, a lista uprawnień skryptu wystarcza prawdziwemu
  kodowi (`collect_once`): rozliczone sygnały → `trade_outcomes`, idempotentnie, bez sygnałów
  bez wejścia i otwartych;
- reżim liczony ze świec zamkniętych przed decyzją (świeca po decyzji nie zmienia wyniku);
- konto nie zmienia ani nie usuwa wyników, nie pisze do sygnałów, tabel bota i danych
  użytkowników, nie widzi e-maili.
Marker `db`.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from staging_db_account import account_url, deploy_dir, run_writer_role
from testcontainers.community.postgres import PostgresContainer

from goatcash.learning.api import collect_once

pytestmark = pytest.mark.db

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
PASSWORD = uuid.uuid4().hex
AS_OF = datetime(2026, 12, 20, 12, tzinfo=UTC)


def admin(db_url: str, sql: str, params: Any = None) -> list[tuple[Any, ...]]:
    with psycopg.connect(db_url, autocommit=True) as conn:
        cur = conn.execute(sql, params)  # type: ignore[arg-type]
        return cur.fetchall() if cur.description else []


@pytest.fixture(scope="module")
def urls(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[str, str]]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        before = os.environ.get("GOATCASH_DATABASE_URL")
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        try:
            command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        finally:  # bez wycieku zmiennej do innych testów sesji (recenzja, drobne 8)
            if before is None:
                del os.environ["GOATCASH_DATABASE_URL"]
            else:
                os.environ["GOATCASH_DATABASE_URL"] = before
        # rola z 0030 była grupowa: członek nadany przed skryptem traci członkostwo (recenzja,
        # drobne 5), inaczej dziedziczyłby odczyt sygnałów
        admin(url, "CREATE ROLE learning_member_probe LOGIN IN ROLE goatcash_learning")
        work = deploy_dir(tmp_path_factory.mktemp("learning-role"))
        res = run_writer_role(url, work, "learning", PASSWORD)
        assert res.returncode == 0, res.stdout + res.stderr
        _seed(url)
        yield url, account_url(url, "learning", PASSWORD)


def _signal(db_url: str, side: str, as_of: datetime, status: str, net: float | None) -> None:
    long = side == "long"
    levels = (97.0, 99.0, 100.5, 103.0, 106.0) if long else (103.0, 99.5, 101.0, 97.0, 94.0)
    stop, lo, hi, t1, t2 = levels
    # CHECK signals_settlement: wejście tylko w sygnale otwartym i zamkniętym (recenzja B1)
    entry = as_of + timedelta(hours=1) if status not in ("active", "invalidated") else None
    exit_at = as_of + timedelta(hours=8) if status not in ("active", "open") else None
    admin(
        db_url,
        """
        INSERT INTO signals (public_id, asset_id, quote_asset_id, side, signal_type,
            model_version, type_status, as_of, price, entry_low, entry_high, stop, target1,
            target2, entry_valid_until, close_by, confidence, expected_net, status, entry_at,
            entry_price, exit_at, exit_price, net, created_at)
        SELECT %s, a.asset_id, q.asset_id, %s, 'H24_k1.5', 'm1', 'testowy', %s, 100, %s, %s,
               %s, %s, %s, %s + interval '6 hours', %s + interval '24 hours', 0.66, 0.004, %s,
               %s, CASE WHEN %s::timestamptz IS NULL THEN NULL ELSE 100 END, %s,
               CASE WHEN %s::timestamptz IS NULL THEN NULL ELSE 101 END, %s, %s
        FROM assets a, assets q WHERE a.symbol = 'BTC' AND q.symbol = 'USDT'
        """,
        (
            uuid.uuid4(), side, as_of, lo, hi, stop, t1, t2, as_of, as_of, status,
            entry, entry, exit_at, exit_at, net, as_of,
        ),
    )  # fmt: skip


def _seed(db_url: str) -> None:
    admin(db_url, "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin'), ('USDT', 'T')")
    # 300 świec 1 h rosnących do decyzji: reżim wzrostowy
    admin(
        db_url,
        """
        INSERT INTO candles_ref (asset_id, quote_asset_id, timeframe, ts, open, high, low,
                                 close, volume, sources)
        SELECT a.asset_id, q.asset_id, '1h', %s - (300 - g) * interval '1 hour',
               100 + g, 101 + g, 99 + g, 100 + g, 1, ARRAY['test']
        FROM assets a, assets q, generate_series(0, 299) g
        WHERE a.symbol = 'BTC' AND q.symbol = 'USDT'
        """,
        (AS_OF,),
    )
    # świeca otwarta w chwili decyzji z krachem: nie może zmienić reżimu
    admin(
        db_url,
        """
        INSERT INTO candles_ref (asset_id, quote_asset_id, timeframe, ts, open, high, low,
                                 close, volume, sources)
        SELECT a.asset_id, q.asset_id, '1h', %s, 1, 1, 1, 1, 1, ARRAY['test']
        FROM assets a, assets q WHERE a.symbol = 'BTC' AND q.symbol = 'USDT'
        """,
        (AS_OF,),
    )
    _signal(db_url, "long", AS_OF, "closed_tp", 0.021)
    _signal(db_url, "short", AS_OF, "closed_sl", -0.018)
    _signal(db_url, "long", AS_OF + timedelta(hours=1), "closed_time", 0.001)
    _signal(db_url, "long", AS_OF + timedelta(hours=2), "invalidated", None)
    _signal(db_url, "long", AS_OF + timedelta(hours=3), "open", None)
    _signal(db_url, "long", AS_OF + timedelta(hours=4), "active", None)


def test_collects_settled_signals_once_with_learning_account(urls: tuple[str, str]) -> None:
    db_url, learning_url = urls
    with psycopg.connect(learning_url) as conn:
        assert collect_once(conn) == 3
        assert collect_once(conn) == 0  # idempotentnie: drugi obieg nic nie dopisuje
    rows = admin(
        db_url,
        "SELECT source, strategy_id, pair, side, decision_at, label, net_return, regime, "
        "features ? 'confidence' FROM trade_outcomes ORDER BY decision_at, side",
    )
    assert [(r[3], r[5], r[6]) for r in rows] == [
        ("long", 1, 0.021),
        ("short", -1, -0.018),
        ("long", 0, 0.001),
    ]
    assert {(r[0], r[1], r[2]) for r in rows} == {("signal_ledger", "e19.h24_k1.5", "BTC/USDT")}
    assert rows[0][4] == AS_OF
    # reżim z 300 rosnących świec zamkniętych przed decyzją; krach w świecy decyzji bez wpływu
    assert rows[0][7] == "wzrostowy"
    assert all(r[8] for r in rows)


def test_learning_account_cannot_rewrite_or_reach_other_tables(urls: tuple[str, str]) -> None:
    _, learning_url = urls
    with psycopg.connect(learning_url, autocommit=True) as conn:
        for sql in (
            "UPDATE trade_outcomes SET net_return = 1",
            "DELETE FROM trade_outcomes",
            "UPDATE signals SET net = 1",
            "INSERT INTO candles_ref (asset_id, quote_asset_id, timeframe, ts, open, high, low, "
            "close, volume, sources) VALUES (1, 2, '1h', now(), 1, 1, 1, 1, 1, '{}')",
            'SELECT email FROM "user"',
            "SELECT * FROM bot.bot_configs",
            "INSERT INTO bot.order_intents DEFAULT VALUES",
            "SELECT name FROM assets",
            "CREATE TABLE public.learning_probe (x int)",
        ):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(sql)  # type: ignore[arg-type]
        # created_at ustawia baza (konto nie ma INSERT tej kolumny)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "INSERT INTO trade_outcomes (source, strategy_id, pair, side, decision_at, "
                "exit_at, regime, net_return, label, created_at) VALUES ('paper', 'x', "
                "'BTC/USDT', 'long', now(), now(), 'boczny', 0, 0, now())"
            )


def test_learning_role_is_login_without_privileged_attributes(urls: tuple[str, str]) -> None:
    db_url, _ = urls
    assert admin(
        db_url,
        "SELECT rolcanlogin, rolsuper, rolcreaterole, rolcreatedb, rolbypassrls, "
        "rolconnlimit FROM pg_roles WHERE rolname = 'goatcash_learning'",
    ) == [(True, False, False, False, False, 3)]
    assert admin(
        db_url,
        "SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid IN (m.member, m.roleid) "
        "WHERE r.rolname = 'goatcash_learning'",
    ) == [(0,)]
