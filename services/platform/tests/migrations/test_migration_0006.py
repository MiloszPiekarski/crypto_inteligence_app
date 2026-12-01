# ruff: noqa: S608 (zapytania składane wyłącznie ze stałych testu, nie z danych z zewnątrz)
"""Migracja 0006 (E7): dowody agentów i Forecast Ledger (bramka G2 `db-migration-test`, Docker).

- w górę na pustych tabelach: para kwotowania, skrót treści, klucz idempotencji, rozliczenia
  bez Briera (agent z samymi kwantylami) i rozliczenia `unsettleable` z powodem;
- ograniczenia działają: drugi dowód z tym samym kluczem, zły skrót, dowód bez prognozy,
  rozliczenie `settled` bez zwrotu i `unsettleable` bez powodu są odrzucane;
- w dół z danymi: wiersze `evidence` zostają; wiersze `forecast_outcomes` spoza schematu 0005
  (`unsettleable`, bez Briera) blokują migrację w dół jawnym błędem, zamiast zniknąć;
- w górę z danymi w `evidence` migracja odmawia (para kwotowania nieznana), jak 0004.
Marker `migration`.
"""

from __future__ import annotations

import os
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
HASH = "a" * 64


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


def columns(db_url: str, table: str) -> set[str]:
    rows = execute(
        db_url, "SELECT column_name FROM information_schema.columns WHERE table_name = %s", (table,)
    )
    return {str(r[0]) for r in rows}


SEED = """
INSERT INTO assets (symbol, name) VALUES ('USDT', 'Tether'), ('BTC', 'Bitcoin'), ('ETH', 'Ether');
INSERT INTO agents (name, kind, description) VALUES ('trend', 'trend', 't'), ('risk', 'risk', 'r');
"""


def evidence(  # noqa: PLR0913 (pola wiersza w teście)
    agent: str = "trend",
    *,
    asset: str = "BTC",
    as_of: str = "2026-12-01 10:00+00",
    content_hash: str = HASH,
    p_up: float | None = 0.6,
    quantiles: str | None = None,
) -> str:
    p = "NULL" if p_up is None else repr(p_up)
    q = "NULL" if quantiles is None else f"'{quantiles}'"
    return (
        "INSERT INTO evidence (public_id, agent_id, asset_id, quote_asset_id, horizon, as_of, "
        "data_cutoff, p_up, quantiles, facts, invalidation, status, schema_version, "
        "agent_version, content_hash) SELECT gen_random_uuid(), a.agent_id, b.asset_id, "
        f"q.asset_id, '1d', '{as_of}', '{as_of}', {p}, {q}, '{{\"x\": 1}}', 'i', 'active', 1, "
        f"'1.0.0', '{content_hash}' FROM agents a, assets b, assets q "
        f"WHERE a.name = '{agent}' AND b.symbol = '{asset}' AND q.symbol = 'USDT' "
        "RETURNING evidence_id"
    )


def outcome(evidence_id: int, *, status: str = "settled", brier: str = "0.16") -> str:
    if status == "settled":
        return (
            "INSERT INTO forecast_outcomes (evidence_id, settled_at, outcome_up, realized_return, "
            f"brier, log_loss, status, regime, content_hash) VALUES ({evidence_id}, now(), true, "
            f"0.01, {brier}, 0.51, 'settled', 'range', '{HASH}')"
        )
    return (
        "INSERT INTO forecast_outcomes (evidence_id, settled_at, status, reason, content_hash) "
        f"VALUES ({evidence_id}, now(), 'unsettleable', 'brak ceny', '{HASH}')"
    )


def test_0006_up_constraints_down_and_refusals(db_url: str) -> None:
    alembic(db_url, "head")
    assert {"quote_asset_id", "content_hash"} <= columns(db_url, "evidence")
    assert {"status", "reason", "covered_90", "covered_50", "regime", "content_hash"} <= columns(
        db_url, "forecast_outcomes"
    )
    execute(db_url, SEED)
    first = int(execute(db_url, evidence())[0][0])
    # Idempotencja: ten sam klucz (agent, wersja, aktyw, kwotowanie, horyzont, as_of) odrzucony.
    with pytest.raises(psycopg.errors.UniqueViolation):
        execute(db_url, evidence())
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(db_url, evidence(as_of="2026-12-01 11:00+00", content_hash="nie-skrot"))
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(db_url, evidence(as_of="2026-12-01 12:00+00", p_up=None))
    risk = int(
        execute(
            db_url,
            evidence(
                "risk",
                p_up=None,
                quantiles='{"q05": -0.05, "q25": -0.01, "q50": 0, "q75": 0.01, "q95": 0.05}',
            ),
        )[0][0]
    )
    eth = int(execute(db_url, evidence(asset="ETH"))[0][0])
    execute(db_url, outcome(first))
    # Rozliczenie prognozy z samymi kwantylami: bez Briera i log-loss, z pokryciem.
    execute(
        db_url,
        "INSERT INTO forecast_outcomes (evidence_id, settled_at, outcome_up, realized_return, "
        "pinball, covered_90, covered_50, status, regime, content_hash) VALUES "
        f"({risk}, now(), false, -0.02, 0.004, true, false, 'settled', 'crisis', '{HASH}')",
    )
    with pytest.raises(psycopg.errors.CheckViolation):  # unsettleable bez powodu
        execute(
            db_url,
            "INSERT INTO forecast_outcomes (evidence_id, settled_at, status, content_hash) "
            f"VALUES ({eth}, now(), 'unsettleable', '{HASH}')",
        )
    with pytest.raises(psycopg.errors.CheckViolation):  # settled bez zwrotu
        execute(
            db_url,
            "INSERT INTO forecast_outcomes (evidence_id, settled_at, outcome_up, brier, log_loss, "
            f"status, content_hash) VALUES ({eth}, now(), true, 0.1, 0.1, 'settled', '{HASH}')",
        )
    execute(db_url, outcome(eth, status="unsettleable"))

    # W dół z wierszami spoza schematu 0005: jawny błąd, dane zostają.
    with pytest.raises(Exception, match="spoza schematu 0005"):
        alembic(db_url, "0005", down=True)
    assert len(execute(db_url, "SELECT 1 FROM forecast_outcomes")) == 3
    execute(db_url, f"DELETE FROM forecast_outcomes WHERE evidence_id IN ({risk}, {eth})")
    before = execute(
        db_url, "SELECT evidence_id, agent_id, asset_id, as_of, p_up FROM evidence ORDER BY 1"
    )
    alembic(db_url, "0005", down=True)
    assert "quote_asset_id" not in columns(db_url, "evidence")
    assert "status" not in columns(db_url, "forecast_outcomes")
    after = execute(
        db_url, "SELECT evidence_id, agent_id, asset_id, as_of, p_up FROM evidence ORDER BY 1"
    )
    assert after == before  # wiersze dowodów zostają
    assert execute(db_url, "SELECT evidence_id, brier FROM forecast_outcomes") == [(first, 0.16)]

    # W górę z dowodami bez pary kwotowania: migracja odmawia (jak 0004).
    with pytest.raises(Exception, match="wymaga pustych tabel"):
        alembic(db_url, "head")
    execute(db_url, "DELETE FROM forecast_outcomes; DELETE FROM evidence")
    alembic(db_url, "head")
    assert "content_hash" in columns(db_url, "evidence")
