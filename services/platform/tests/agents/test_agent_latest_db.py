"""Odczyt najnowszych dowodów na Postgresie z Timescale (marker `db`, migracja 0032).

Powtórka beta10 (25.12.2026): 64% czasu zapytań api zajmował `EvidenceReader.latest`, bo
`DISTINCT ON` czytał i sortował całą historię aktywa. Dowód poprawki bez dostępu do EXPLAIN na
stagingu (ustalenie z rozmowami 01 i 02): dane syntetyczne ok. 4 tys. dowodów na parę,
(1) nowe zapytanie zwraca dokładnie to samo co dawne `DISTINCT ON` (wszystkie aktywa, z filtrem
horyzontu i bez, agent bez dowodów, dwie waluty kwotowane), (2) plan: indeks `evidence_latest`,
żadnego Seq Scan po `evidence`, z tabeli najwyżej jeden wiersz na parę (agent, horyzont).
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any, LiteralString, cast

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

from goatcash.agents.api import EvidenceReader

pytestmark = pytest.mark.db

PLATFORM = Path(__file__).resolve().parents[2]
PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
ASSETS = ("BTC", "ETH", "SOL")
AGENTS = tuple(f"agent_{i:02d}" for i in range(10))
HOURS = 420  # 10 agentów × 420 h ≈ 4200 dowodów 1d na parę, do tego 4 h i 7 d dla części

# Dawne zapytanie (przed migracją 0032), wzorzec równości wyników.
OLD_SQL: LiteralString = (
    "SELECT DISTINCT ON (a.name, e.horizon) e.public_id"
    " FROM evidence e JOIN agents a ON a.agent_id = e.agent_id"
    " JOIN assets b ON b.asset_id = e.asset_id JOIN assets q ON q.asset_id = e.quote_asset_id"
    " WHERE b.symbol = %(asset)s AND (%(horizon)s::text IS NULL OR e.horizon = %(horizon)s)"
    " ORDER BY a.name, e.horizon, e.as_of DESC"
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


@pytest.fixture(scope="module")
def loaded(db_url: str) -> str:
    with psycopg.connect(db_url, autocommit=True) as c, c.transaction():
        c.execute("TRUNCATE forecast_outcomes, evidence, agents, assets RESTART IDENTITY CASCADE")
        for symbol in ("USDT", "USDC", *ASSETS):
            c.execute("INSERT INTO assets (symbol, name) VALUES (%s, %s)", (symbol, symbol))
        for name in (*AGENTS, "agent_bez_dowodow"):
            c.execute("INSERT INTO agents (name, kind) VALUES (%s, 'test')", (name,))
        # (agent, horyzont, ile godzin, krok): 1d dla wszystkich, 4h i 7d dla części agentów
        series = [(a, "1d", HOURS, 1) for a in AGENTS]
        series += [(a, "4h", HOURS, 1) for a in AGENTS[:3]]
        series += [(a, "7d", HOURS // 24, 24) for a in AGENTS[3:5]]
        for asset in ASSETS:
            for agent, horizon, n, step in series:
                c.execute(
                    "INSERT INTO evidence (public_id, agent_id, asset_id, quote_asset_id, horizon,"
                    " as_of, data_cutoff, p_up, facts, invalidation, status, schema_version,"
                    " agent_version, model_version, content_hash)"
                    " SELECT gen_random_uuid(), a.agent_id, b.asset_id, q.asset_id, %(h)s,"
                    " t, t, 0.5 + (g %% 7) / 100.0, '{\"n\": 1}'::jsonb, 'x', 'active', 1,"
                    " '1.0.0', 'm',"
                    " repeat('a', 64)"
                    " FROM agents a, assets b, assets q,"
                    " generate_series(0, %(n)s - 1) AS g,"
                    " LATERAL (SELECT timestamptz '2026-11-01'"
                    " + make_interval(hours => g * %(s)s)) AS x(t)"
                    " WHERE a.name = %(a)s AND b.symbol = %(b)s AND q.symbol = 'USDT'",
                    {"h": horizon, "n": n, "s": step, "a": agent, "b": asset},
                )
        # druga waluta kwotowana z późniejszym dowodem: ostatni dowód wygrywa także między kwotami
        c.execute(
            "INSERT INTO evidence (public_id, agent_id, asset_id, quote_asset_id, horizon, as_of,"
            " data_cutoff, p_up, facts, invalidation, status, schema_version, agent_version,"
            " model_version, content_hash)"
            " SELECT gen_random_uuid(), a.agent_id, b.asset_id, q.asset_id, '1d',"
            " timestamptz '2026-12-31', timestamptz '2026-12-31', 0.42, '{\"n\": 1}'::jsonb,"
            " 'x', 'active',"
            " 1, '1.0.0', 'm', repeat('b', 64) FROM agents a, assets b, assets q"
            " WHERE a.name = 'agent_00' AND b.symbol = 'ETH' AND q.symbol = 'USDC'"
        )
        c.execute("ANALYZE evidence")
    return db_url


def _recording_reader(
    db_url: str, seen: list[tuple[LiteralString, dict[str, object]]]
) -> EvidenceReader:
    conn = psycopg.connect(db_url, autocommit=True)

    def rows(sql: LiteralString, params: dict[str, object]) -> list[tuple[Any, ...]]:
        seen.append((sql, params))
        return conn.execute(sql, params).fetchall()

    return EvidenceReader(rows)


def test_index_on_plain_table(loaded: str) -> None:
    """`evidence` to zwykła tabela (nie hipertabela Timescale), więc migracja 0032 tworzy jeden
    indeks, a nie indeksy na chunkach; pilnuje, żeby tak zostało (uwaga rozmowy 01 do #548)."""
    with psycopg.connect(loaded) as c:
        hyper = c.execute(
            "SELECT count(*) FROM timescaledb_information.hypertables"
            " WHERE hypertable_name = 'evidence'"
        ).fetchone()
        index = c.execute(
            "SELECT indexdef FROM pg_indexes WHERE tablename = 'evidence'"
            " AND indexname = 'evidence_latest'"
        ).fetchone()
    assert hyper == (0,)
    assert index is not None
    assert "(asset_id, agent_id, horizon, as_of DESC)" in index[0]


def test_per_pair_volume(loaded: str) -> None:
    with psycopg.connect(loaded) as c:
        counts = c.execute(
            "SELECT b.symbol, count(*) FROM evidence e JOIN assets b USING (asset_id)"
            " GROUP BY b.symbol"
        ).fetchall()
    assert len(counts) == len(ASSETS)
    assert all(n >= 4000 for _, n in counts)


@pytest.mark.parametrize("horizon", [None, "1d", "4h", "7d", "1h"])
@pytest.mark.parametrize("asset", [*ASSETS, "USDT"])
def test_latest_equals_old_distinct_on(loaded: str, asset: str, horizon: str | None) -> None:
    reader = _recording_reader(loaded, [])
    new = [str(ev.evidence_id) for ev in reader.latest(asset, horizon)]
    with psycopg.connect(loaded) as c:
        old = [str(r[0]) for r in c.execute(OLD_SQL, {"asset": asset, "horizon": horizon})]
    assert new == old
    if asset == "ETH" and horizon in (None, "1d"):
        assert new  # przypadek dwóch kwot jest w wyniku
    names = {ev.agent.name for ev in reader.latest(asset, horizon)}
    assert "agent_bez_dowodow" not in names


def _nodes(plan: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield plan
    for child in plan.get("Plans", []):
        yield from _nodes(child)


def test_plan_uses_index_without_scanning_history(loaded: str) -> None:
    seen: list[tuple[LiteralString, dict[str, object]]] = []
    reader = _recording_reader(loaded, seen)
    result = reader.latest("BTC", None)
    sql, params = seen[-1]
    with psycopg.connect(loaded) as c:
        c.execute("SET enable_seqscan = on")
        raw = c.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + sql, params).fetchone()
    assert raw is not None
    doc = cast(list[dict[str, Any]], raw[0] if isinstance(raw[0], list) else json.loads(raw[0]))
    plan: dict[str, Any] = doc[0]["Plan"]
    on_evidence = [n for n in _nodes(plan) if n.get("Relation Name") == "evidence"]
    assert on_evidence, plan
    assert all(n["Node Type"] in ("Index Scan", "Index Only Scan") for n in on_evidence), plan
    assert all(n.get("Index Name") == "evidence_latest" for n in on_evidence), plan
    # `Actual Rows` to średnia na pętlę (w PG17 zaokrąglona), więc ograniczenie zamiast sumy:
    # każde wejście w indeks oddaje najwyżej 1 wiersz (LIMIT 1), a wejść jest tyle, ile par
    # (agent, horyzont): 11 agentów × 4 horyzonty kontraktu.
    assert all(n["Actual Rows"] <= 1 for n in on_evidence), plan
    loops = sum(n["Actual Loops"] for n in on_evidence)
    assert loops <= (len(AGENTS) + 1) * 4, plan
    old_rows = len(AGENTS) * HOURS  # rząd wielkości historii aktywa, którą czytał DISTINCT ON
    assert loops * 50 < old_rows
    assert 0 < len(result) <= loops
