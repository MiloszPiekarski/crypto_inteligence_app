"""Czytnik ocen API na Postgresie z Timescale (marker `db`, cel `make fusion-db-test`, G9p).

Trzeci audyt E9 (D2): zapytanie czytnika ocen nie miało dolnej granicy czasu i czytało całą
historię `assessments` (pomiar audytora: ok. 1,9 s po roku pracy 20 par), więc przy limicie
5 s przegląd rynku po ok. 2 latach po cichu straciłby oceny. Teraz ostatnia ocena każdego
aktywa z okna [since, teraz + 5 min] (API: since = teraz − 2 h, reguła wieku oceny) z indeksu
`assessments_asset_as_of`. Sprawdzane:
- plan (`EXPLAIN ANALYZE`) na roku ocen 20 par co godzinę: wierszy ocen przeczytanych najwyżej
  kilkadziesiąt (kilka na aktywo), niezależnie od długości historii, bez skanu całej tabeli;
- wartości: najnowsza ocena aktywa; ocena starsza niż `since` niewidoczna (także gdy to
  ostatnia ocena aktywa); ocena z przyszłości (> 5 min) pomijana; dwie oceny z tą samą chwilą
  i różnymi wersjami fuzji → zapisana później (S04);
- opcje połączenia czytnika: tylko do odczytu, `statement_timeout` 5 s, `connect_timeout` 5 s
  (D4, test bez bazy w `test_fusion_store.py`).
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

from goatcash.fusion._impl.store import _SELECT  # pyright: ignore[reportPrivateUsage]
from goatcash.fusion.api import PostgresAssessmentReader

pytestmark = pytest.mark.db

PLATFORM = Path(__file__).resolve().parents[2]
PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
BASES = (*(f"A{k:02d}" for k in range(18)), "BTC", "SOL")  # 20 par jak na staging
HISTORY_DAYS = 365
MAX_READ = 100  # wierszy ocen w planie: kilka na aktywo (20 aktywów), nie historia


_INSERT = (
    "INSERT INTO assessments (public_id, asset_id, quote_asset_id, horizon, as_of, p_up, "
    "evidence_ids, fusion_version, method, risk_level, risk_reasons, messages, "
    "missing_agents, rules_version, templates_version) "
    "SELECT gen_random_uuid(), b.asset_id, q.asset_id, '1d', t, 0.5, '{1}', %(version)s, "
    "'fusion', 'niskie', '[]', "
    """'[{"id": "metoda_czestosc", "kind": "podpowiedź", "text": "t"}]', '{}', 1, 1 """
    "FROM assets b, assets q, generate_series(%(start)s::timestamptz, %(end)s::timestamptz, "
    "interval '1 hour') AS t WHERE q.symbol = 'USDT' AND b.symbol = ANY(%(bases)s)"
)


def _insert(
    c: psycopg.Connection[Any], bases: list[str], version: str, start: datetime, end: datetime
) -> None:
    """Oceny co godzinę w [start, end] dla aktywów `bases` (kwotowanie USDT)."""
    c.execute(_INSERT, {"bases": bases, "version": version, "start": start, "end": end})


@pytest.fixture(scope="module")
def db() -> Iterator[tuple[str, datetime]]:
    """Baza z rokiem ocen co godzinę dla 20 par; `end` = ostatnia pełna godzina (UTC)."""
    with PostgresContainer(PG_IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        with psycopg.connect(url, autocommit=True) as c:
            for s in ("USDT", *BASES):
                c.execute("INSERT INTO assets (symbol, name) VALUES (%s, %s)", (s, s))
            row = c.execute("SELECT date_trunc('hour', now())").fetchone()
            assert row is not None
            end: datetime = row[0]
            start = end - timedelta(days=HISTORY_DAYS)
            # wszystkie pary do `end`, SOL tylko do end − 3 h (oceny przestały powstawać)
            _insert(c, [b for b in BASES if b != "SOL"], "f-stara", start, end)
            _insert(c, ["SOL"], "f-stara", start, end - timedelta(hours=3))
            # BTC: druga wersja fuzji z tą samą chwilą `end`, zapisana później (S04)
            _insert(c, ["BTC"], "f-nowa", end, end)
            # A00: ocena z przyszłości (2 h, poza tolerancją 5 min) nie zasłania prawdziwej
            _insert(c, ["A00"], "f-stara", end + timedelta(hours=2), end + timedelta(hours=2))
            c.execute("ANALYZE assessments")
            c.execute("ANALYZE assets")
        yield url, end


def _assessment_rows_read(node: dict[str, Any]) -> tuple[int, list[str]]:
    """Wiersze tabeli `assessments` przeczytane w planie (zwrócone + odrzucone filtrem),
    razy liczba wykonań węzła, i rodzaje węzłów czytających tę tabelę."""
    total = 0
    kinds: list[str] = []
    if node.get("Relation Name") == "assessments":
        per_loop = (
            node.get("Actual Rows", 0)
            + node.get("Rows Removed by Filter", 0)
            + node.get("Rows Removed by Index Recheck", 0)
        )
        total += round(per_loop * node.get("Actual Loops", 1))
        kinds.append(str(node["Node Type"]))
    for child in node.get("Plans", []):
        n, k = _assessment_rows_read(child)
        total += n
        kinds += k
    return total, kinds


def test_reader_plan_reads_only_recent_assessments(db: tuple[str, datetime]) -> None:
    url, end = db
    with psycopg.connect(url, autocommit=True) as c:
        count = c.execute("SELECT count(*) FROM assessments").fetchone()
        assert count is not None
        assert count[0] >= 20 * 24 * HISTORY_DAYS  # kontrola danych: rok ocen 20 par
        for asset in (None, "BTC"):
            params: dict[str, object] = {
                "asset": asset, "horizon": "1d", "since": end - timedelta(hours=2),
            }  # fmt: skip
            row = c.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + _SELECT, params).fetchone()  # type: ignore[arg-type]
            assert row is not None
            read, kinds = _assessment_rows_read(row[0][0]["Plan"])
            assert kinds  # kontrola: węzeł tabeli ocen jest w planie
            assert "Seq Scan" not in kinds, kinds
            assert read <= MAX_READ, (asset, read, kinds)


def test_reader_values_with_lower_time_bound(db: tuple[str, datetime]) -> None:
    url, end = db
    since = end - timedelta(hours=2)
    reader = PostgresAssessmentReader.from_url(url)
    try:
        latest = reader.latest_all("1d", since=since)
        # SOL: ostatnia ocena end − 3 h, starsza niż since → niewidoczna (także w `latest`)
        assert set(latest) == set(BASES) - {"SOL"}
        assert reader.latest("SOL", "1d", since=since) is None
        older = reader.latest("SOL", "1d", since=end - timedelta(hours=4))
        assert older is not None
        assert older.body["as_of"] == _iso(end - timedelta(hours=3))
        for base in set(BASES) - {"SOL"}:
            # A00 ma ocenę z przyszłości (+2 h): pomijana, widoczna ocena z `end`
            assert latest[base].body["as_of"] == _iso(end), base
        # S04: dwie oceny BTC z chwilą `end`, różne wersje fuzji → zapisana później
        assert latest["BTC"].body["fusion_version"] == "f-nowa"
        btc = reader.latest("BTC", "1d", since=since)
        assert btc is not None
        assert btc.body["fusion_version"] == "f-nowa"
        assert latest["A01"].body["fusion_version"] == "f-stara"
        assert reader.latest("BTC", "4h", since=since) is None
    finally:
        reader.close()


def _iso(t: datetime) -> str:
    return t.astimezone(UTC).isoformat().replace("+00:00", "Z")
