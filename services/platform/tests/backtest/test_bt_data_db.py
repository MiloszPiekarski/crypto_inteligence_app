"""Dane backtestu w Postgresie z Timescale (marker `db`, cel `make backtest-db-test`, G11p).

- `PostgresBacktestData` = dane w pamięci: świece pary od dolnej granicy (`since`) do końca
  testu, oceny 24 h pary z `as_of` w [since, until] zapisane najpóźniej w `until` (bez ocen
  innego horyzontu, innej pary i zapisanych po końcu testu);
- wynik backtestu z bazy = wynik z pamięci (te same transakcje i kapitał), także strategia
  oceny E9;
- plan zapytania o świece na hypertable z wieloma fragmentami: Timescale pomija fragmenty
  spoza [since, until] (lekcja E9: stałe granice czasu i test liczby fragmentów);
- konto tylko do odczytu (jak `goatcash_api`, plus SELECT na wersjach świec) czyta dane;
- odtworzenie z `known_at` czyta wersje świec (`candles_ref_versions`): świeca poprawiona po
  `known_at` ma starą wartość, a nie lukę (uwaga rozmowy 03, #407; rozmowa 06).
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from bt_helpers import H, random_bars
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from testcontainers.community.postgres import PostgresContainer

from goatcash.backtest.api import (
    CANDLES_SQL,
    AssessmentPoint,
    AssessmentThreshold,
    BacktestTimeoutError,
    BuyAndHold,
    EmaCross,
    InMemoryAssessmentSource,
    InMemoryBacktestData,
    PostgresBacktestData,
    StrategyConfig,
    history_start_ms,
    run_backtest,
)
from goatcash.features.api import InMemoryRefSource, Pair

pytestmark = pytest.mark.db

PLATFORM = Path(__file__).resolve().parents[2]
PG_IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
START = datetime(2026, 1, 5, tzinfo=UTC)  # poniedziałek
T0 = round(START.timestamp() * 1000)
DAYS = 140  # ok. 20 tygodniowych fragmentów
BTC, ETH = Pair("BTC", "USDT"), Pair("ETH", "USDT")
BTC_USDC = Pair("BTC", "USDC")  # te same godziny, inne ceny: nie może trafić do BTC/USDT
BARS = {
    BTC: random_bars(11, DAYS * 24, start_ms=T0, gaps=(500, 501, 1700)),
    ETH: random_bars(12, DAYS * 24, start_ms=T0),
    BTC_USDC: random_bars(13, DAYS * 24, start_ms=T0),
}
ROLE, PASSWORD = "goatcash_bt_test", "bt-test-haslo"


def _dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


def points(pair: Pair) -> list[AssessmentPoint]:
    """Oceny co godzinę od dnia 10 do 120, zapis 5 min po `as_of`; co 7. godzina zapisana
    z opóźnieniem 3 h; `p_up` null co 13. godzinę."""
    out: list[AssessmentPoint] = []
    shift = 0.0 if pair == BTC else 0.03
    for i in range(10 * 24, 120 * 24):
        t = T0 + i * H
        known = t + (3 * H if i % 7 == 0 else 300_000)
        p = None if i % 13 == 0 else 0.42 + shift + 0.2 * ((i // 30) % 2)
        out.append(AssessmentPoint(t, known, p))
    if pair == BTC:  # ocena z as_of daleko po zapisie: poza zakresem [since, until] po as_of
        out.append(AssessmentPoint(T0 + 125 * 24 * H, T0 + 11 * 24 * H, 0.7))
    return out


# Te same chwile dla BTC/USDC: inna para (inne kwotowanie), nie może trafić do BTC/USDT.
OTHER_QUOTE = [AssessmentPoint(p.as_of_ms, p.known_at_ms, 0.9) for p in points(BTC)[:500]]


EXTRA_1H = [AssessmentPoint(T0 + i * H, T0 + i * H + 60_000, 0.99) for i in range(300, 400)]


@pytest.fixture(scope="module")
def db() -> Iterator[tuple[str, str]]:
    """Baza po migracjach z danymi; zwraca (adres administratora, adres konta tylko SELECT)."""
    with PostgresContainer(PG_IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        with psycopg.connect(url, autocommit=True) as c:
            for s in ("USDT", "USDC", "BTC", "ETH"):
                c.execute("INSERT INTO assets (symbol, name) VALUES (%s, %s)", (s, s))
            ids = {str(s): int(i) for i, s in c.execute("SELECT asset_id, symbol FROM assets")}
            for pair, bars in BARS.items():
                with (
                    c.cursor() as cur,
                    cur.copy(
                        "COPY candles_ref (asset_id, quote_asset_id, timeframe, ts, open, high, "
                        "low, close, volume, sources, source, ingested_at) FROM STDIN"
                    ) as cp,
                ):
                    for b in bars:
                        cp.write_row((ids[pair.base], ids[pair.quote], "1h", _dt(b.ts_ms),
                                      repr(b.open), repr(b.high), repr(b.low), repr(b.close),
                                      repr(b.volume), ["okx"], "median",
                                      _dt(b.ingested_at_ms)))  # fmt: skip
                if pair == BTC_USDC:
                    continue  # oceny BTC/USDC: OTHER_QUOTE niżej
                rows = [(p, "1d", pair.quote) for p in points(pair)]
                if pair == BTC:
                    rows += [(p, "1h", "USDT") for p in EXTRA_1H]  # inny horyzont: pomijany
                    rows += [(p, "1d", "USDC") for p in OTHER_QUOTE]  # inna para: pomijana
                for p, horizon, quote in rows:
                    c.execute(
                        "INSERT INTO assessments (public_id, asset_id, quote_asset_id, horizon, "
                        "as_of, p_up, evidence_ids, fusion_version, created_at, method, "
                        "risk_level, risk_reasons, messages, missing_agents, rules_version, "
                        "templates_version) VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, "
                        "'{1}', 'fusion-1', %s, 'fusion', 'niskie', '[]', "
                        """'[{"id": "x"}]', '{}', 1, 1)""",
                        (ids[pair.base], ids[quote], horizon, _dt(p.as_of_ms), p.p_up,
                         _dt(p.known_at_ms)),
                    )  # fmt: skip
            c.execute("ANALYZE candles_ref")
            c.execute(
                f"CREATE ROLE {ROLE} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                f"NOREPLICATION NOBYPASSRLS PASSWORD '{PASSWORD}'"
            )
            c.execute(
                f"GRANT SELECT ON assets, candles_ref, candles_ref_versions, assessments TO {ROLE}"
            )  # wersje: odtworzenie z `known_at` (konto testu, nie `goatcash_api`)
            c.execute(f"ALTER ROLE {ROLE} SET default_transaction_read_only = on")
        params = conninfo_to_dict(url)
        params.update(user=ROLE, password=PASSWORD)
        yield url, make_conninfo(**params)  # pyright: ignore[reportArgumentType]


MEMORY = InMemoryBacktestData(
    InMemoryRefSource(BARS),
    InMemoryAssessmentSource(
        {BTC: [*points(BTC)], ETH: points(ETH)}  # EXTRA_1H to horyzont 1h: nie w pamięci
    ),
)


def _ranges() -> list[tuple[int, int, int]]:
    """(since, close_until, known_until) dla kilku zakresów, także na krawędziach danych."""
    return [
        (T0, T0 + DAYS * 24 * H, T0 + DAYS * 24 * H),
        (T0 + 30 * 24 * H, T0 + 50 * 24 * H, T0 + 50 * 24 * H),
        (T0 + 499 * H, T0 + 503 * H, T0 + 503 * H),  # przez lukę
        (T0 - 10 * 24 * H, T0 + 5 * H, T0 + 5 * H),
        (T0 + 119 * 24 * H, T0 + 121 * 24 * H, T0 + 121 * 24 * H),
        (T0 + 9 * 24 * H, T0 + 12 * 24 * H, T0 + 12 * 24 * H),  # po zapisie oceny z dnia 125
    ]


def test_postgres_data_equals_memory(db: tuple[str, str]) -> None:
    pg = PostgresBacktestData.from_url(db[1])
    try:
        for since, until, known in _ranges():
            usdc = pg.candles(since_ms=since).ref_bars(
                BTC_USDC, close_until_ms=until, known_at_ms=None
            )
            assert usdc == [b for b in BARS[BTC_USDC] if since <= b.ts_ms and b.ts_ms + H <= until]
            for pair in (BTC, ETH):
                got = pg.candles(since_ms=since).ref_bars(
                    pair, close_until_ms=until, known_at_ms=None
                )
                want = [
                    b
                    for b in MEMORY.candles(since_ms=since).ref_bars(
                        pair, close_until_ms=until, known_at_ms=None
                    )
                    if b.ts_ms >= since
                ]
                assert got == want, (pair, since, until)
                assert all(b.ts_ms >= since and b.ts_ms + H <= until for b in got)
                pts = pg.assessment_points(pair, since_ms=since, known_until_ms=known)
                expected = [
                    p
                    for p in points(pair)
                    if since <= p.as_of_ms <= known and p.known_at_ms <= known
                ]
                assert list(pts) == expected, (pair, since, known)
                assert expected or since > T0 + 120 * 24 * H or until <= T0 + 10 * 24 * H
                assert (
                    MEMORY.assessment_points(pair, since_ms=since, known_until_ms=known) == expected
                )
        late = pg.assessment_points(BTC, since_ms=T0, known_until_ms=T0 + 246 * H)
        # 245 zapisana 3 h po as_of (245 % 7 == 0), 246 zapisana 5 min po końcu: obie pominięte
        assert [(p.as_of_ms - T0) // H for p in late] == [240, 241, 242, 243, 244]
        known_at = pg.candles(since_ms=T0).ref_bars(
            BTC, close_until_ms=T0 + 50 * H, known_at_ms=T0 + 10 * H
        )
        assert [b.ts_ms for b in known_at] == [T0 + i * H for i in range(10)]
    finally:
        pg.close()


@pytest.mark.parametrize(
    "cfg",
    [
        BuyAndHold(),
        EmaCross(fast=5, slow=20, stop_loss=0.02, take_profit=0.03),
        AssessmentThreshold(),
    ],
    ids=["buy_and_hold", "ema_cross_sl_tp", "assessment_threshold"],
)
def test_backtest_on_postgres_equals_memory(db: tuple[str, str], cfg: StrategyConfig) -> None:
    pg = PostgresBacktestData.from_url(db[1])
    start, end = T0 + 15 * 24 * H, T0 + 110 * 24 * H
    try:
        results = [
            run_backtest(
                data.candles(since_ms=history_start_ms(cfg, start)),
                BTC,
                start_ms=start,
                end_ms=end,
                strategy=cfg,
                assessments=data,
            )
            for data in (pg, MEMORY)
        ]
    finally:
        pg.close()
    a, b = results
    assert a.run == b.run
    assert a.benchmark == b.benchmark
    assert (a.bars, a.missing_bars, a.history_bars) == (b.bars, b.missing_bars, b.history_bars)
    assert a.missing_bars == 3  # luki 500, 501 i 1700 (godziny od T0) w zakresie od 360
    assert a.run.trades


def _plan_chunks(node: dict[str, Any]) -> list[str]:
    out: list[str] = []
    if str(node.get("Relation Name", "")).startswith("_hyper"):
        out.append(str(node["Relation Name"]))
    for child in node.get("Plans", []):
        out += _plan_chunks(child)
    return out


def test_candles_query_skips_chunks_outside_range(db: tuple[str, str]) -> None:
    with psycopg.connect(db[0], autocommit=True) as c:
        total = c.execute(
            "SELECT count(*) FROM timescaledb_information.chunks "
            "WHERE hypertable_name = 'candles_ref'"
        ).fetchone()
        assert total is not None
        assert total[0] >= 15  # kontrola danych: wiele fragmentów
        since = T0 + 70 * 24 * H
        params: dict[str, object] = {
            "base": "BTC",
            "quote": "USDT",
            "since": _dt(since),
            "last_ts": _dt(since + 10 * 24 * H),
        }
        row = c.execute(
            "EXPLAIN (ANALYZE, FORMAT JSON) " + CANDLES_SQL,  # pyright: ignore[reportArgumentType]
            params,  # type: ignore[arg-type]
        ).fetchone()
        assert row is not None
        chunks = _plan_chunks(row[0][0]["Plan"])
        assert 1 <= len(chunks) <= 3, chunks  # 10 dni: najwyżej 3 tygodniowe fragmenty


def test_known_at_replays_candle_versions(db: tuple[str, str]) -> None:
    """Świeca poprawiona po `known_at`: replay widzi wersję sprzed poprawki (zapytanie po
    bieżącym `candles_ref` z `ingested_at ≤ known_at` dawało lukę), bez `known_at` i po
    poprawce widać nową wartość; czyta konto tylko do odczytu jak `goatcash_api`."""
    sol = Pair("SOL", "USDT")
    # Świece z ostatnich dni (poza polityką kompresji 90 dni: zapis do skompresowanego
    # fragmentu nie jest tu sprawdzany; recenzja, D3).
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    s0 = round(now.timestamp() * 1000) - 48 * H
    with psycopg.connect(db[0], autocommit=True) as c:
        c.execute("INSERT INTO assets (symbol, name) VALUES ('SOL', 'SOL')")
        ids = {str(s): int(i) for i, s in c.execute("SELECT asset_id, symbol FROM assets")}
        for i in range(5):
            ts = s0 + i * H
            c.execute(
                "INSERT INTO candles_ref (asset_id, quote_asset_id, timeframe, ts, open, high, "
                "low, close, volume, sources, source, ingested_at) "
                "VALUES (%s, %s, '1h', %s, 10, 12, 9, 11, 5, '{okx}', 'median', %s)",
                (ids["SOL"], ids["USDT"], _dt(ts), _dt(ts + H + 60_000)),
            )
        # poprawka świecy 2 zapisana 10 h po jej zamknięciu
        c.execute(
            "UPDATE candles_ref SET close = 11.5, high = 12.5, ingested_at = %s "
            "WHERE asset_id = %s AND quote_asset_id = %s AND ts = %s",
            (_dt(s0 + 13 * H), ids["SOL"], ids["USDT"], _dt(s0 + 2 * H)),
        )
    data = PostgresBacktestData.from_url(db[1])
    try:

        def closes(known_at_ms: int | None, since_ms: int = s0) -> list[tuple[int, float]]:
            bars = data.candles(since_ms=since_ms).ref_bars(
                sol, close_until_ms=s0 + 5 * H, known_at_ms=known_at_ms
            )
            return [((b.ts_ms - s0) // H, b.close) for b in bars]

        before = closes(s0 + 8 * H)  # wszystkie 5 świec zapisane, poprawka jeszcze nie
        assert before == [(0, 11.0), (1, 11.0), (2, 11.0), (3, 11.0), (4, 11.0)]
        after = [(0, 11.0), (1, 11.0), (2, 11.5), (3, 11.0), (4, 11.0)]
        assert closes(s0 + 13 * H) == after
        assert closes(None) == after
        # świeca jeszcze niezapisana w `known_at` nie istnieje w widoku
        assert closes(s0 + 3 * H + 60_000) == [(0, 11.0), (1, 11.0), (2, 11.0)]
        # dolna granica `since` działa także w odtworzeniu (recenzja, D1)
        assert closes(s0 + 8 * H, since_ms=s0 + 2 * H) == [(2, 11.0), (3, 11.0), (4, 11.0)]
        # na pełnych danych fikstury (luki 500, 501, 1700) oba zapytania dają to samo (D2)
        late = T0 + (DAYS + 10) * 24 * H
        for pair in (BTC, ETH):
            src = data.candles(since_ms=T0)
            until = T0 + DAYS * 24 * H
            assert src.ref_bars(pair, close_until_ms=until, known_at_ms=late) == src.ref_bars(
                pair, close_until_ms=until, known_at_ms=None
            )
    finally:
        data.close()


def test_api_account_reads_but_cannot_write(db: tuple[str, str]) -> None:
    with psycopg.connect(db[1], autocommit=True) as c:
        assert c.execute("SHOW default_transaction_read_only").fetchone() == ("on",)
        with pytest.raises(psycopg.errors.Error):
            c.execute("DELETE FROM assessments")
    data = PostgresBacktestData.from_url(db[1])
    try:
        assert data.candles(since_ms=T0).ref_bars(BTC, close_until_ms=T0 + 3 * H, known_at_ms=None)
    finally:
        data.close()


def test_queries_are_not_prepared(db: tuple[str, str]) -> None:
    """Drugi audyt E11, U11: wspólna sesja wykonuje zapytanie o świece wiele razy, a psycopg
    domyślnie przygotowuje je po 5 wykonaniach; plan ogólny przygotowanego zapytania nie
    pomija fragmentów spoza zakresu. Połączenie backtestu nie przygotowuje zapytań."""
    data = PostgresBacktestData.from_url(db[1])
    try:
        for i in range(8):
            since = T0 + i * 24 * H
            assert data.candles(since_ms=since).ref_bars(
                BTC, close_until_ms=since + 5 * H, known_at_ms=None
            )
        assert data.rows("SELECT count(*) FROM pg_prepared_statements", {}) == [(0,)]
    finally:
        data.close()


def test_statement_timeout_is_set(db: tuple[str, str]) -> None:
    data = PostgresBacktestData.from_url(db[1])
    try:
        assert data.rows("SHOW statement_timeout", {}) == [("5s",)]
        assert data.rows("SHOW default_transaction_read_only", {}) == [("on",)]
    finally:
        data.close()


def test_deadline_shortens_query_on_read_only_account(db: tuple[str, str]) -> None:
    """Audyt E11, P2: limit backtestu skraca zapytanie na koncie tylko do odczytu (bez
    czekania 5 s), potem sesja wraca do 5 s i połączenie dalej działa."""
    data = PostgresBacktestData.from_url(db[1])
    try:
        limited = data.until(time.monotonic() + 0.3)
        began = time.monotonic()
        with pytest.raises(BacktestTimeoutError):
            limited.rows("SELECT pg_sleep(2)", {})
        assert time.monotonic() - began < 1.5
        assert data.rows("SHOW statement_timeout", {}) == [("5s",)]
        shown = data.until(time.monotonic() + 3).rows("SHOW statement_timeout", {})[0][0]
        assert shown.endswith("ms"), shown
        assert 2000 < int(shown[:-2]) <= 3000, shown
        assert data.rows("SHOW statement_timeout", {}) == [("5s",)]
    finally:
        data.close()
