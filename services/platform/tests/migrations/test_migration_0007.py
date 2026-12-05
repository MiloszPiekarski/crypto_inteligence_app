# ruff: noqa: S608 (zapytania składane wyłącznie ze stałych testu, nie z danych z zewnątrz)
"""Migracja 0007 (E9): oceny aktywów po fuzji (bramka G2 `db-migration-test`, Docker).

- w górę na pustej tabeli: para kwotowania, metoda, ryzyko z powodami, komunikaty, niezgoda,
  brakujący agenci, wersje reguł i szablonów, klucz idempotencji;
- ograniczenia działają: druga ocena z tym samym kluczem, zły poziom ryzyka, metoda bez
  zgodnego agenta reguły awaryjnej, ocena bez dowodów i bez komunikatów są odrzucane; ocena
  bez `p_up` (reguła awaryjna bez aktualnego dowodu) jest przyjmowana;
- w dół z danymi: jawny błąd, oceny zostają (decyzja właściciela po recenzji kont E9, U5);
  na pustej tabeli w dół i z powrotem w górę bez błędów;
- w górę z danymi w `assessments` migracja odmawia (para kwotowania nieznana), jak 0006.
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
NEW = {
    "quote_asset_id",
    "method",
    "source_agent",
    "risk_level",
    "risk_reasons",
    "messages",
    "disagreement",
    "missing_agents",
    "rules_version",
    "templates_version",
}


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
"""


def assessment(  # noqa: PLR0913 (pola wiersza w teście)
    *,
    asset: str = "BTC",
    as_of: str = "2026-12-03 10:00+00",
    p_up: float | None = 0.51,
    method: str = "fusion",
    source: str | None = None,
    level: str = "niskie",
    evidence: str = "ARRAY[1, 2]::bigint[]",
    messages: str = '[{"id": "metoda_fuzja", "kind": "podpowiedź", "text": "t"}]',
    version: str = "f-0000000000000000",
) -> str:
    p = "NULL" if p_up is None else repr(p_up)
    s = "NULL" if source is None else f"'{source}'"
    return (
        "INSERT INTO assessments (public_id, asset_id, quote_asset_id, horizon, as_of, p_up, "
        "quantiles, regime, evidence_ids, fusion_version, method, source_agent, risk_level, "
        "risk_reasons, messages, disagreement, missing_agents, rules_version, templates_version) "
        f"SELECT gen_random_uuid(), b.asset_id, q.asset_id, '1d', '{as_of}', {p}, NULL, 'range', "
        f"{evidence}, '{version}', '{method}', {s}, '{level}', '[]', '{messages}', "
        '\'{"n": 4, "spread": 0.01, "js": 0.001}\', ARRAY[\'historical\']::text[], 1, 1 '
        f"FROM assets b, assets q WHERE b.symbol = '{asset}' AND q.symbol = 'USDT' "
        "RETURNING assessment_id"
    )


def test_0007_up_constraints_down_and_refusals(db_url: str) -> None:
    alembic(db_url, "head")
    assert columns(db_url, "assessments") >= NEW
    execute(db_url, SEED)
    first = int(execute(db_url, assessment())[0][0])
    # Idempotencja: ten sam klucz (aktyw, kwotowanie, horyzont, as_of, wersja fuzji).
    with pytest.raises(psycopg.errors.UniqueViolation):
        execute(db_url, assessment())
    execute(db_url, assessment(version="f-1111111111111111"))  # inna wersja fuzji: osobna ocena
    bad = [
        assessment(as_of="2026-12-03 11:00+00", level="średnie"),
        assessment(as_of="2026-12-03 11:00+00", method="best_agent"),  # bez agenta
        assessment(as_of="2026-12-03 11:00+00", source="trend"),  # fuzja z agentem
        assessment(as_of="2026-12-03 11:00+00", method="hedge", source="trend"),
        assessment(as_of="2026-12-03 11:00+00", evidence="ARRAY[]::bigint[]"),
        assessment(as_of="2026-12-03 11:00+00", messages="[]"),
        assessment(as_of="2026-12-03 11:00+00", p_up=1.5),
    ]
    # kwantyle bez kluczy kontraktu (recenzja kont E9, U3)
    bad.append(
        assessment(as_of="2026-12-03 11:00+00").replace(
            "'1d', '2026-12-03 11:00+00', 0.51, NULL,", "'1d', '2026-12-03 11:00+00', 0.51, '{}',"
        )
    )
    assert "'{}'," in bad[-1]
    # bez każdego z pięciu kluczy kontraktu po kolei (trzeci audyt E9, mutacja G04: CHECK
    # tylko na q05 i q95 przechodził, bo test miał jedynie przypadek `{}`)
    keys = ("q05", "q25", "q50", "q75", "q95")

    def with_quantiles(as_of: str, present: tuple[str, ...]) -> str:
        doc = "{" + ", ".join(f'"{k}": 0.0' for k in present) + "}"
        old = f"'1d', '{as_of}', 0.51, NULL,"
        sql = assessment(as_of=as_of).replace(old, f"'1d', '{as_of}', 0.51, '{doc}',")
        assert doc in sql
        return sql

    bad += [with_quantiles("2026-12-03 11:00+00", tuple(k for k in keys if k != m)) for m in keys]
    # kontrola: komplet kluczy jest przyjmowany
    full = with_quantiles("2026-12-03 12:00+00", keys)
    assert execute(db_url, full)
    execute(db_url, "DELETE FROM assessments WHERE as_of = '2026-12-03 12:00+00'")
    for sql in bad:
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(db_url, sql)
    # Reguła awaryjna bez aktualnego dowodu najlepszego agenta: ocena bez p_up jest przyjmowana.
    no_p = int(
        execute(
            db_url,
            assessment(
                asset="ETH", p_up=None, method="best_agent", source="ml_forecaster", level="wysokie"
            ),
        )[0][0]
    )

    # W dół z danymi: jawny błąd, dane zostają (decyzja właściciela po recenzji E9, U5).
    with pytest.raises(Exception, match="w dół wymaga pustej tabeli"):
        alembic(db_url, "0006", down=True)
    assert len(execute(db_url, "SELECT 1 FROM assessments")) == 3
    assert no_p > first
    execute(db_url, "DELETE FROM assessments")
    alembic(db_url, "0006", down=True)
    assert not (NEW & columns(db_url, "assessments"))
    # schemat 0006 przywrócony w całości (audyt E9, D5): p_up znów NOT NULL, bez ograniczeń
    # i indeksu 0007
    assert execute(
        db_url,
        "SELECT is_nullable FROM information_schema.columns "
        "WHERE table_name = 'assessments' AND column_name = 'p_up'",
    ) == [("NO",)]
    assert (
        execute(
            db_url,
            "SELECT conname FROM pg_constraint WHERE conrelid = 'assessments'::regclass "
            "AND conname IN ('assessments_horizon', 'assessments_evidence', "
            "'assessments_source', 'assessments_quantiles')",
        )
        == []
    )
    assert execute(db_url, "SELECT 1 FROM pg_indexes WHERE indexname = 'assessments_key'") == []
    # W dół i z powrotem w górę na pustej tabeli: bez błędów.
    alembic(db_url, "head")
    assert columns(db_url, "assessments") >= NEW
    alembic(db_url, "0006", down=True)
    execute(
        db_url,
        "INSERT INTO assessments (public_id, asset_id, horizon, as_of, p_up, evidence_ids, "
        "fusion_version) SELECT gen_random_uuid(), asset_id, '1d', now(), 0.5, ARRAY[1], 'f' "
        "FROM assets WHERE symbol = 'BTC'",
    )

    # W górę z ocenami bez pary kwotowania: migracja odmawia.
    with pytest.raises(Exception, match="wymaga pustej tabeli"):
        alembic(db_url, "head")
    execute(db_url, "DELETE FROM assessments")
    alembic(db_url, "head")
    assert columns(db_url, "assessments") >= NEW
