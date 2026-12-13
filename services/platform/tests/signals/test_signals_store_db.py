"""Ledger sygnałów na Postgresie (E19a, pkt 7; testy.md 3b, G19a): 200 rozliczeń = niezależne
przeliczenie, podwójny zapis = jeden wiersz, zapis po fakcie odrzucony, odczyt dla API."""

from __future__ import annotations

import math
import os
import random
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

from goatcash.signals.api import (
    HOUR_MS,
    ROUND_TRIP_COST,
    BarrierSpec,
    LateWriteError,
    Plan,
    PostgresSignalReader,
    PostgresSignalStore,
    SignalJob,
    StoredSignal,
    from_plan,
    load_types,
    make_plan,
)

pytestmark = pytest.mark.db

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
T0 = 1_765_000_000_000 // HOUR_MS * HOUR_MS
BASES = [f"S{i:02d}" for i in range(20)]
N = 200
BARS = 40


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute("INSERT INTO assets (symbol, name) VALUES ('USDT', 'Tether')")
            for b in BASES:
                conn.execute("INSERT INTO assets (symbol, name) VALUES (%s, %s)", (b, b))
            # zegar testu: sygnały z chwilą decyzji w przeszłości zapisane „w tej chwili”
            # (produkcyjnie created_at = now() i CHECK zapisu przed faktem, migracja 0010)
            conn.execute(
                "CREATE FUNCTION test_clock() RETURNS trigger LANGUAGE plpgsql AS "
                "$$ BEGIN NEW.created_at := NEW.as_of; RETURN NEW; END $$"
            )
            conn.execute(
                "CREATE TRIGGER a_test_clock BEFORE INSERT ON signals "
                "FOR EACH ROW EXECUTE FUNCTION test_clock()"
            )
        yield url


def _dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, UTC)


def reference(
    s: StoredSignal, bars: list[tuple[int, float, float, float, float]]
) -> tuple[str, float | None]:
    """Niezależne przeliczenie (czysty Python, bez `settle`): wejście w strefie po otwarciu
    przyciętym do strefy, potem stop przed celem, koniec czasu na zamknięciu ostatniej świecy."""
    entry = None
    first = False
    for ts, o, h, lo, c in bars:
        if entry is None:
            if ts >= s.entry_valid_until_ms:
                return "invalidated", None
            if lo <= s.entry_high and h >= s.entry_low:
                entry = min(max(o, s.entry_low), s.entry_high)
                first = not (s.entry_low <= o <= s.entry_high)  # wejście w trakcie świecy
            else:
                continue
        else:
            first = False
        sign = 1 if s.side == "long" else -1
        stop_hit = lo <= s.stop if s.side == "long" else h >= s.stop
        tp_hit = (h >= s.target1 if s.side == "long" else lo <= s.target1) and not first
        if stop_hit:
            return "closed_sl", sign * math.log(s.stop / entry) - ROUND_TRIP_COST
        if tp_hit:
            return "closed_tp", sign * math.log(s.target1 / entry) - ROUND_TRIP_COST
        if ts + HOUR_MS >= s.close_by_ms:
            return "closed_time", sign * math.log(c / entry) - ROUND_TRIP_COST
    return ("open" if entry is not None else "active"), None


def test_200_settlements_equal_independent_recalculation(db_url: str) -> None:
    rng = random.Random(20261213)
    store = PostgresSignalStore.from_url(db_url)
    expected: dict[str, tuple[str, float | None]] = {}
    candles: list[tuple[str, int, float, float, float, float]] = []
    for i in range(N):
        base = BASES[i % len(BASES)]
        as_of = T0 + (i // len(BASES)) * 60 * HOUR_MS
        side = "long" if rng.random() < 0.5 else "short"
        plan = None
        while not isinstance(plan, Plan):  # losowanie aż do planu (EV > 0 po kosztach)
            plan = make_plan(
                f"{base}/USDT", side, BarrierSpec(rng.choice([6, 12, 24]), rng.choice([0.5, 1.0])),
                as_of_ms=as_of, price=100.0, sigma_h=rng.uniform(0.005, 0.03),
                confidence=rng.uniform(0.6, 0.95),
            )  # fmt: skip
        s = from_plan(plan, quote="USDT", model_version="t", type_status="testowy", now_ms=as_of)
        assert store.insert(s, now_ms=as_of)
        price = 100.0
        bars: list[tuple[int, float, float, float, float]] = []
        for j in range(BARS):
            o = price
            c = o * math.exp(rng.gauss(0, 0.012))
            h, lo = (
                max(o, c) * math.exp(abs(rng.gauss(0, 0.006))),
                min(o, c) * math.exp(-abs(rng.gauss(0, 0.006))),
            )
            bars.append((as_of + j * HOUR_MS, o, h, lo, c))
            price = c
        candles += [(base, *b) for b in bars]
        expected[s.public_id] = reference(s, bars)
    with psycopg.connect(db_url, autocommit=True) as conn, conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO candles_ref (asset_id, quote_asset_id, timeframe, ts, open, high, low, "
            "close, volume, sources) SELECT a.asset_id, q.asset_id, '1h', %s, %s, %s, %s, %s, 1, "
            "ARRAY['okx'] FROM assets a, assets q WHERE a.symbol = %s AND q.symbol = 'USDT' "
            "ON CONFLICT DO NOTHING",
            [(_dt(ts), o, h, lo, c, base) for base, ts, o, h, lo, c in candles],
        )
    job = SignalJob(store, load_types(), None, quote="USDT")
    now = T0 + 11 * 60 * HOUR_MS
    job.run(now)
    rows = {r.public_id: r for r in PostgresSignalReader.from_url(db_url).history(500)}
    assert len(rows) == N
    for pid, (status, net) in expected.items():
        assert rows[pid].status == status, pid
        if net is None:
            assert rows[pid].net is None
        else:
            assert rows[pid].net is not None
            assert abs((rows[pid].net or 0) - net) < 1e-12
    assert job.run(now).settled == 0  # drugi przebieg: bez zmian
    assert sum(1 for s, _ in expected.values() if s.startswith("closed")) > 100


def test_double_write_is_one_row_and_late_write_rejected(db_url: str) -> None:
    store = PostgresSignalStore.from_url(db_url)
    as_of = T0 + 5000 * HOUR_MS
    plan = make_plan(
        "S00/USDT", "long", BarrierSpec(24, 1.0), as_of_ms=as_of, price=100.0, sigma_h=0.01,
        confidence=0.7,
    )  # fmt: skip
    assert isinstance(plan, Plan)
    s = from_plan(plan, quote="USDT", model_version="t", type_status="testowy", now_ms=as_of)
    assert store.insert(s, now_ms=as_of + 10)
    assert not store.insert(s, now_ms=as_of + 20)
    with psycopg.connect(db_url, autocommit=True) as conn:
        assert conn.execute(
            "SELECT count(*) FROM signals WHERE as_of = %s", (_dt(as_of),)
        ).fetchone() == (1,)
    with pytest.raises(LateWriteError):
        store.insert(s, now_ms=as_of + 2 * HOUR_MS)
    reader = PostgresSignalReader.from_url(db_url)
    assert reader.current()[0].public_id == s.public_id  # najnowszy aktywny
