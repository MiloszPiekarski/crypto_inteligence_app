"""Migracja 0019 (S20): decyzje H3 w dzienniku trybu cienia (Docker).

- decyzja H3 tylko o 00:00 UTC, 168 h, koszt 0,30%, wersja `cien-2026-12-17a`, dokładnie
  long BTC i long ETH, bez modelu i bez par wykluczonych, bez nakładania (168 h);
- rozliczenie H3: wynik = średni zwrot nóg − koszt, ceny wejścia i wyjścia = świece Binance
  z `ext_klines` (01:00 otwarcie, zamknięcie świecy otwartej 168 h po decyzji), najwcześniej
  169 h po decyzji, `void` dobę później;
- H1 i H2 bez zmian (wyzwalacz z tekstu 0018);
- w dół (odmowa przy decyzjach H3) i z powrotem w górę.
Marker `migration`.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
import sqlalchemy.exc
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

from goatcash.signals._impl.shadow import Leg, Pick, ShadowDecision
from goatcash.signals._impl.shadow_store import PostgresShadowStore
from goatcash.signals._impl.store import ReconnectingConnection

pytestmark = pytest.mark.migration

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
H3 = "stablecoin_7d_s19"
V3 = "cien-2026-12-17a"
DECISION = (
    "INSERT INTO shadow_ledger (hypothesis, config_version, made_at, hold_h, cost, picks, "
    "excluded, created_at) VALUES (%(h)s, %(v)s, %(m)s::timestamptz, %(hold)s, %(c)s, "
    "%(p)s::jsonb, %(x)s::jsonb, %(m)s::timestamptz + interval '5 minutes') "
    "RETURNING decision_id"
)
UPD = "UPDATE shadow_ledger SET status = %s, net = %s, legs = %s::jsonb WHERE decision_id = %s"
MADE = "2026-01-10 00:00:00+00"
ENTRY = {"BTC": 100.0, "ETH": 50.0}
EXIT = {"BTC": 103.0, "ETH": 49.0}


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


def picks(*assets: str, side: str = "long", score: float = 0.05) -> str:
    return json.dumps([{"asset": a, "side": side, "score": score} for a in assets])


def decision(**kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "h": H3,
        "v": V3,
        "m": MADE,
        "hold": 168,
        "c": 0.003,
        "p": picks("BTC", "ETH"),
        "x": "[]",
    }
    out.update(kw)
    return out


def legs(entry: dict[str, float] = ENTRY, exit_: dict[str, float] = EXIT) -> list[dict[str, Any]]:
    return [
        {
            "asset": a,
            "side": "long",
            "entry": entry[a],
            "exit": exit_[a],
            "ret": exit_[a] / entry[a] - 1,
        }
        for a in ("BTC", "ETH")
    ]


def net(ls: list[dict[str, Any]]) -> float:
    return sum(x["ret"] for x in ls) / len(ls) - 0.003


@pytest.fixture(scope="module")
def migrated(db_url: str) -> str:
    alembic(db_url, "head")
    execute(
        db_url,
        "INSERT INTO assets (symbol, name) VALUES ('BTC', 'Bitcoin'), "
        "('ETH', 'Ethereum') ON CONFLICT DO NOTHING",
    )
    # świece Binance decyzji z 10.01.2026 00:00: 01:00 (wejście) i 17.01 00:00 (wyjście)
    for sym in ("BTC", "ETH"):
        for ts, px in (
            ("2026-01-10 01:00:00+00", ENTRY[sym]),
            ("2026-01-17 00:00:00+00", EXIT[sym]),
        ):
            execute(
                db_url,
                "INSERT INTO ext_klines (source, asset_id, quote, ts, open, high, low, close, "
                "volume, taker_buy) SELECT 'binance', asset_id, 'USDT', %s::timestamptz, %s, "
                "%s, %s, %s, 1, 0.5 FROM assets WHERE symbol = %s",
                (ts, px, px, px, px, sym),
            )
    return db_url


def test_decision_checks(migrated: str) -> None:
    for bad in (
        decision(m="2026-01-10 01:00:00+00"),  # nie 00:00 UTC
        decision(hold=24),
        decision(c=0.002),
        decision(v="cien-2026-12-16c"),
        decision(p=picks("BTC")),  # jedna noga
        decision(p=picks("BTC", "SOL")),  # nie BTC i ETH
        decision(p=picks("BTC", "ETH", side="short")),
        decision(p=picks("BTC", "ETH", score=10.0)),  # wynik poza granicami
        decision(x='["SOL"]'),  # bez par wykluczonych
    ):
        with pytest.raises((psycopg.errors.CheckViolation, psycopg.errors.RaiseException)):
            execute(migrated, DECISION, bad)
    did = execute(migrated, DECISION, decision())[0][0]
    # bez nakładania: następna decyzja H3 najwcześniej 168 h później
    with pytest.raises(psycopg.errors.RaiseException, match="nakładać"):
        execute(migrated, DECISION, decision(m="2026-01-16 00:00:00+00"))
    assert did > 0


def test_settlement_checks_prices_net_and_time(migrated: str) -> None:
    did = execute(
        migrated,
        "SELECT decision_id FROM shadow_ledger WHERE hypothesis = %s AND made_at = %s::timestamptz",
        (H3, MADE),
    )[0][0]
    good = legs()
    # rozliczenie przed 169 h po decyzji: CHECK (settled_at = now() w 2026-12 > 169 h, więc
    # sprawdzamy na decyzji z przyszłości niżej); zły wynik, zła cena, zły znak
    for st, n, ls in (
        ("hit", net(good) + 0.01, good),
        ("hit", net(good), legs(exit_={"BTC": 104.0, "ETH": 49.0})),
        ("miss", net(good), good),
    ):
        with pytest.raises((psycopg.errors.CheckViolation, psycopg.errors.RaiseException)):
            execute(migrated, UPD, (st, n, json.dumps(ls), did))
    execute(migrated, UPD, ("hit" if net(good) > 0 else "miss", net(good), json.dumps(good), did))
    row = execute(migrated, "SELECT status, net FROM shadow_ledger WHERE decision_id = %s", (did,))
    assert row[0][1] == pytest.approx((0.03 - 0.02) / 2 - 0.003)


def test_not_settled_before_exit(migrated: str) -> None:
    # decyzja sprzed 100 h: zapis w godzinie decyzji jest ustawiony ręcznie, rozliczenie teraz
    made = execute(migrated, "SELECT date_trunc('day', now() - interval '100 hours')")[0][0]
    did = execute(migrated, DECISION, decision(m=made.isoformat()))[0][0]
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(migrated, UPD, ("void", None, None, did))


def test_store_round_trip(migrated: str) -> None:
    conn = ReconnectingConnection(lambda: psycopg.connect(migrated, autocommit=True))
    store = PostgresShadowStore(conn)
    rows = store.decisions(H3)
    assert rows
    d = rows[0].decision
    assert (d.delay_h, d.hold_h, d.model_id) == (1, 168, None)
    assert d.entry_ms == d.made_ms + 3_600_000
    assert d.due_ms == d.made_ms + 169 * 3_600_000
    assert rows[0].legs
    assert rows[0].legs[0] == Leg("BTC", "long", 100.0, 103.0, 103.0 / 100.0 - 1)
    # zapis kodem: ta sama ścieżka co worker (poza godziną decyzji CHECK odrzuca)
    later = ShadowDecision(
        H3,
        V3,
        d.made_ms + 30 * 86_400_000,
        168,
        0.003,
        (Pick("BTC", "long", 0.05), Pick("ETH", "long", 0.05)),
        delay_h=1,
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        store.insert_decision(later, now_ms=later.made_ms)
    conn.close()


def test_overlap_boundaries_and_idempotent_rewrite(migrated: str) -> None:
    """Recenzja S20, D1 i D2: nakładanie także z decyzją wcześniejszą, granica 168 h
    dopuszczalna, powtórny zapis tej samej chwili kodem = False (ON CONFLICT), nie wyjątek."""
    base = "2026-03-01 00:00:00+00"
    execute(migrated, DECISION, decision(m=base))
    with pytest.raises(psycopg.errors.RaiseException, match="nakładać"):
        execute(migrated, DECISION, decision(m="2026-02-23 00:00:00+00"))  # 6 dni wcześniej
    assert execute(migrated, DECISION, decision(m="2026-03-08 00:00:00+00"))  # dokładnie 168 h
    assert execute(migrated, DECISION, decision(m="2026-02-22 00:00:00+00"))  # 168 h wcześniej
    made = execute(migrated, "SELECT extract(epoch FROM %s::timestamptz)::bigint * 1000", (base,))
    d = ShadowDecision(
        H3,
        V3,
        int(made[0][0]),
        168,
        0.003,
        (Pick("BTC", "long", 0.05), Pick("ETH", "long", 0.05)),
        delay_h=1,
    )
    execute(
        migrated,
        "ALTER TABLE shadow_ledger ALTER COLUMN created_at SET DEFAULT '2026-03-01 00:05:00+00'",
    )
    try:
        conn = ReconnectingConnection(lambda: psycopg.connect(migrated, autocommit=True))
        assert PostgresShadowStore(conn).insert_decision(d, now_ms=d.made_ms) is False
        conn.close()
    finally:
        execute(migrated, "ALTER TABLE shadow_ledger ALTER COLUMN created_at SET DEFAULT now()")


def test_void_not_before_193_hours(migrated: str) -> None:
    """Recenzja S20, D2: ogólny CHECK (termin + doba = 192 h) przepuściłby `void` po 192,5 h;
    CHECK H3 liczy od końca świecy wyjścia (169 h + doba). Wyzwalacz wyłączony, żeby ustawić
    chwilę rozliczenia wprost; CHECK-i działają dalej."""
    made = "2026-04-01 00:00:00+00"
    setv = (
        "UPDATE shadow_ledger SET status = 'void', settled_at = made_at + %s::interval "
        "WHERE decision_id = %s"
    )
    execute(migrated, "ALTER TABLE shadow_ledger DISABLE TRIGGER USER")
    try:
        did = execute(migrated, DECISION, decision(m=made))[0][0]
        with pytest.raises(psycopg.errors.CheckViolation, match="h3_settle"):
            execute(migrated, setv, ("192 hours 30 minutes", did))
        execute(migrated, setv, ("193 hours", did))
    finally:
        execute(migrated, "ALTER TABLE shadow_ledger ENABLE TRIGGER USER")


def test_trigger_text_is_0018_plus_h3_only() -> None:
    """Recenzja S20, D2: funkcja 0019 bez fragmentów H3 to dokładnie funkcja z 0018."""
    import importlib.util  # noqa: PLC0415

    path = PLATFORM / "src/goatcash/migrations/versions/v0019_shadow_h3.py"
    spec = importlib.util.spec_from_file_location("m19_test", path)
    assert spec
    assert spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    stripped = m._STAMP_19.replace(m._H3_INSERT, "").replace(m._H3_LEGS, "")
    assert stripped == m._STAMP_18
    assert m._H3_INSERT in m._STAMP_19
    assert m._H3_LEGS in m._STAMP_19


def test_h1_and_h2_unchanged(migrated: str) -> None:
    # H2 bez modelu nadal odrzucona, H1 z innym kosztem też (kontrole z 0016 i 0018)
    with pytest.raises((psycopg.errors.CheckViolation, psycopg.errors.RaiseException)):
        execute(
            migrated,
            DECISION,
            decision(
                h="short_24h_s15",
                v="cien-2026-12-16c",
                m="2026-02-10 06:00:00+00",
                hold=24,
                p=picks("BTC", side="short", score=0.6),
            ),
        )
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(
            migrated,
            DECISION,
            decision(h="momentum_ranking_7d", v="cien-2026-12-16b", m="2026-02-09 00:00:00+00"),
        )


def test_down_refuses_with_h3_then_up(migrated: str) -> None:
    with pytest.raises(sqlalchemy.exc.DBAPIError, match="H3"):
        alembic(migrated, "0018", down=True)
    execute(migrated, "ALTER TABLE shadow_ledger DISABLE TRIGGER USER")
    execute(migrated, "DELETE FROM shadow_ledger WHERE hypothesis = %s", (H3,))
    execute(migrated, "ALTER TABLE shadow_ledger ENABLE TRIGGER USER")
    alembic(migrated, "0018", down=True)
    with pytest.raises(psycopg.errors.CheckViolation):
        execute(migrated, DECISION, decision())  # H3 nieznana w 0018
    alembic(migrated, "head")
    assert execute(migrated, DECISION, decision())[0][0] > 0
