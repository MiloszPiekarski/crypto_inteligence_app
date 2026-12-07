# ruff: noqa: S608 (zapytania składane wyłącznie ze stałych testu, nie z danych z zewnątrz)
"""Migracja 0008 (rozszerzenie 07.12.2026, G10p): narracje i kontrargumenty do ocen
(bramka G2 `db-migration-test`, Docker).

- w górę na pustej tabeli: `body` jako `jsonb`, rola, źródło z powodem szablonu, koszt,
  unikalny klucz (ocena, rola, język);
- ograniczenia działają: druga narracja tej samej roli do oceny, nieznana rola lub źródło,
  szablon bez powodu, tekst modelu z powodem, treść niebędąca obiektem, ujemny koszt są
  odrzucane; narracja i kontrargument do jednej oceny są przyjmowane;
- usunięcie oceny usuwa jej narracje (klucz obcy z `ON DELETE CASCADE`, w dół znów bez akcji);
- w dół z danymi: jawny błąd, narracje zostają; na pustej tabeli w dół (treść znów `text`,
  bez nowych kolumn i indeksu) i z powrotem w górę bez błędów;
- w górę z danymi w `narratives` migracja odmawia (jak 0006 i 0007).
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
NEW = {"role", "source", "fallback_reason", "cost_micro_usd"}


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


def column_types(db_url: str) -> dict[str, str]:
    rows = execute(
        db_url,
        "SELECT column_name, data_type FROM information_schema.columns "
        "WHERE table_name = 'narratives'",
    )
    return {str(r[0]): str(r[1]) for r in rows}


ASSETS = "INSERT INTO assets (symbol, name) VALUES ('USDT', 'Tether'), ('BTC', 'Bitcoin')"
SEED = """
INSERT INTO assessments (public_id, asset_id, quote_asset_id, horizon, as_of, p_up, quantiles,
    regime, evidence_ids, fusion_version, method, source_agent, risk_level, risk_reasons,
    messages, disagreement, missing_agents, rules_version, templates_version)
SELECT gen_random_uuid(), b.asset_id, q.asset_id, '1d', '2026-12-07 08:00+00', 0.55, NULL,
    'range', ARRAY[1, 2]::bigint[], 'f-0000000000000000', 'fusion', NULL, 'niskie', '[]',
    '[{"id": "metoda_fuzja", "kind": "podpowiedź", "text": "t"}]',
    '{"n": 4, "spread": 0.01, "js": 0.001}', ARRAY[]::text[], 1, 1
FROM assets b, assets q WHERE b.symbol = 'BTC' AND q.symbol = 'USDT';
"""


def narrative(
    *,
    role: str = "narrator",
    source: str = "llm",
    reason: str | None = None,
    body: str = '{"headline": "h"}',
    cost: int = 120,
) -> str:
    r = "NULL" if reason is None else f"'{reason}'"
    return (
        "INSERT INTO narratives (assessment_id, language, body, model, prompt_version, "
        "validated, role, source, fallback_reason, cost_micro_usd) "
        f"SELECT assessment_id, 'pl', '{body}', 'claude-haiku-5-5', 'narrator/v1', true, "
        f"'{role}', '{source}', {r}, {cost} FROM assessments LIMIT 1"
    )


def test_0008_up_constraints_down_and_refusals(db_url: str) -> None:
    alembic(db_url, "head")
    types = column_types(db_url)
    assert set(types) >= NEW
    assert types["body"] == "jsonb"
    execute(db_url, ASSETS)
    execute(db_url, SEED)
    execute(db_url, narrative())
    execute(db_url, narrative(role="advocate", source="template", reason="brak klucza", cost=0))
    with pytest.raises(psycopg.errors.UniqueViolation):
        execute(db_url, narrative())  # ta sama ocena, rola i język
    bad = [
        narrative(role="advocate", source="ktoś"),
        narrative(role="czat"),
        narrative(role="advocate", source="template"),  # szablon bez powodu
        narrative(role="advocate", reason="brak klucza"),  # tekst modelu z powodem
        narrative(role="advocate", body='["lista"]'),
        narrative(role="advocate", body='"napis"'),
        narrative(role="advocate", cost=-1),
    ]
    for sql in bad:
        with pytest.raises(psycopg.errors.CheckViolation):
            execute(db_url, sql)
    assert len(execute(db_url, "SELECT 1 FROM narratives")) == 2

    # W dół z danymi: jawny błąd, narracje zostają.
    with pytest.raises(Exception, match="wymaga pustej tabeli"):
        alembic(db_url, "0007", down=True)
    assert len(execute(db_url, "SELECT 1 FROM narratives")) == 2
    # Usunięcie oceny usuwa jej narracje (klucz obcy z ON DELETE CASCADE).
    execute(db_url, "DELETE FROM assessments")
    assert execute(db_url, "SELECT 1 FROM narratives") == []

    alembic(db_url, "0007", down=True)
    types = column_types(db_url)
    assert not (NEW & set(types))
    assert types["body"] == "text"
    assert execute(db_url, "SELECT 1 FROM pg_indexes WHERE indexname = 'narratives_key'") == []
    assert execute(
        db_url,
        "SELECT confdeltype FROM pg_constraint WHERE conname = 'narratives_assessment_id_fkey'",
    ) == [("a",)]  # bez akcji, jak w 0001
    # W dół i z powrotem w górę na pustej tabeli: bez błędów.
    alembic(db_url, "head")
    assert set(column_types(db_url)) >= NEW
    alembic(db_url, "0007", down=True)
    # W górę z danymi w narratives (stary schemat): migracja odmawia.
    execute(db_url, SEED)
    execute(
        db_url,
        "INSERT INTO narratives (assessment_id, language, body, model, prompt_version, "
        "validated) SELECT assessment_id, 'pl', 'tekst', 'm', 'v1', true FROM assessments",
    )
    with pytest.raises(Exception, match="wymaga pustej tabeli"):
        alembic(db_url, "head")
    execute(db_url, "DELETE FROM narratives")
    alembic(db_url, "head")
