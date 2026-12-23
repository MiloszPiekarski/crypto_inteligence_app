"""Alerty na Postgresie (E13; karta E13 „Testy”: dokładnie raz, pytest + testcontainers; G13).

- podwójne zdarzenie i powtórzony przebieg po restarcie: jedno zdarzenie, jeden wiersz na
  (zdarzenie, kanał), tylko kanały zweryfikowane i niewyłączone;
- dwa workery naraz przejmują rozłączne wiersze; restart workera w trakcie wysyłki (przejęte,
  bez wyniku): wiersz wraca po dzierżawie, wysłany raz;
- 5 kolejnych nieudanych = kanał wyłączony z powodem; sukces zeruje licznik; nowy alert nie
  tworzy wiersza dla wyłączonego kanału;
- reguła usunięta w trakcie przebiegu nie wywraca zapisu; zła reguła w bazie jest pomijana.
Marker `db`.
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

from goatcash.alerts.api import (
    CHANNEL_MAX_FAILURES,
    Channel,
    Message,
    PermanentError,
    PostgresAlertStore,
    RuleState,
    Snapshot,
    deliver_alerts,
    run_rules,
)

pytestmark = pytest.mark.db

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
T0 = 1_766_000_000_000
LEASE = 120_000


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        yield url


def sql(db_url: str, q: str, params: Any = None) -> list[tuple[Any, ...]]:
    with psycopg.connect(db_url, autocommit=True) as conn:
        cur = conn.execute(q, params)  # type: ignore[arg-type]
        return cur.fetchall() if cur.description else []


def make_user(db_url: str, *, language: str | None = None) -> str:
    uid = f"u-{uuid.uuid4().hex[:12]}"
    sql(
        db_url,
        'INSERT INTO "user" (id, name, email) VALUES (%s, %s, %s)',
        (uid, uid, f"{uid}@x.pl"),
    )
    if language:
        sql(
            db_url,
            "INSERT INTO profiles (user_id, public_id, language) VALUES (%s, %s, %s)",
            (uid, uuid.uuid4(), language),
        )
    return uid


def asset_id(db_url: str, symbol: str) -> int:
    sql(
        db_url,
        "INSERT INTO assets (symbol, name) VALUES (%s, %s) ON CONFLICT (symbol) DO NOTHING",
        (symbol, symbol),
    )
    return int(sql(db_url, "SELECT asset_id FROM assets WHERE symbol = %s", (symbol,))[0][0])


def make_rule(db_url: str, uid: str, symbol: str, condition: str) -> int:
    rows = sql(
        db_url,
        "INSERT INTO alert_rules (public_id, user_id, asset_id, condition, cooldown) "
        "VALUES (%s, %s, %s, %s, interval '1 minute') RETURNING alert_rule_id",
        (uuid.uuid4(), uid, asset_id(db_url, symbol), condition),
    )
    return int(rows[0][0])


def make_channel(db_url: str, uid: str, kind: str, address: str, *, verified: bool = True) -> int:
    rows = sql(
        db_url,
        "INSERT INTO notification_channels (public_id, user_id, kind, address, verified) "
        "VALUES (%s, %s, %s, %s, %s) RETURNING channel_id",
        (uuid.uuid4(), uid, kind, address, verified),
    )
    return int(rows[0][0])


def store(db_url: str) -> PostgresAlertStore:
    return PostgresAlertStore(lambda: psycopg.connect(db_url))


def regime_snaps(symbol: str, n: int) -> list[Snapshot]:
    out = [Snapshot(symbol, T0, regime="range")]
    out += [
        Snapshot(symbol, T0 + (i + 1) * 120_000, regime="crisis" if i % 2 == 0 else "range")
        for i in range(n)
    ]
    return out


def test_record_is_idempotent_and_fans_out_to_verified_channels(db_url: str) -> None:
    uid = make_user(db_url, language="en")
    rid = make_rule(db_url, uid, "AAA", '{"type": "regime"}')
    tg = make_channel(db_url, uid, "telegram", "1001")
    em = make_channel(db_url, uid, "email", "a@x.pl")
    make_channel(db_url, uid, "web_push", "https://fcm.googleapis.com/x", verified=False)
    other = make_user(db_url)
    make_channel(db_url, other, "telegram", "2002")
    s = store(db_url)
    rules = [r for r in s.rules() if r.rule_id == rid]
    assert len(rules) == 1
    assert rules[0].language == "en"
    stats, fired = run_rules(s, rules, s.states([rid]), regime_snaps("AAA", 1))
    assert (stats.fired, stats.recorded) == (1, 1)
    # restart przed zapisem stanu: ten sam przebieg od pustego stanu, ten sam klucz
    again, _ = run_rules(s, rules, {}, regime_snaps("AAA", 1))
    assert again.recorded == 0
    rows = sql(
        db_url,
        "SELECT d.channel_id, d.status, e.user_id, e.messages ? 'pl', e.messages ? 'en' "
        "FROM deliveries d JOIN alert_events e USING (alert_event_id) "
        "WHERE e.alert_rule_id = %s ORDER BY d.channel_id",
        (rid,),
    )
    assert rows == [(tg, "pending", uid, True, True), (em, "pending", uid, True, True)]
    assert s.states([rid])[rid] == RuleState(armed=None, last="crisis", fired_ms=fired[0].at_ms)


def drain(db_url: str) -> None:
    """Wiersze z poprzednich testów (wspólna baza modułu) nie mieszają się z bieżącym."""
    sql(db_url, "UPDATE deliveries SET status = 'failed' WHERE status = 'pending'")


def test_concurrent_workers_and_restart_mid_send_deliver_once(db_url: str) -> None:
    drain(db_url)
    uid = make_user(db_url)
    rid = make_rule(db_url, uid, "BBB", '{"type": "regime"}')
    ch = make_channel(db_url, uid, "telegram", "3003")
    a, b = store(db_url), store(db_url)
    rules = [r for r in a.rules() if r.rule_id == rid]
    run_rules(a, rules, {}, regime_snaps("BBB", 4))  # 4 zdarzenia
    now = T0 + 10**7
    first = a.claim(2, now, ("telegram",))
    second = b.claim(10, now, ("telegram",))
    ids_a = {c.delivery_id for c in first}
    ids_b = {c.delivery_id for c in second}
    mine = {
        int(r[0])
        for r in sql(
            db_url,
            "SELECT delivery_id FROM deliveries WHERE channel_id = %s",
            (ch,),
        )
    }
    assert len(mine) == 4
    assert ids_a.isdisjoint(ids_b)
    assert ids_a | ids_b == mine
    assert all(c.channel.address == "3003" and c.attempts == 1 for c in first)
    assert all(c.message.body.endswith("To nie jest porada inwestycyjna.") for c in first)
    # worker A pada po przejęciu (bez wysyłki); B wysyła swoje
    received: list[int] = []

    def send(channel: Channel, message: Message, key: str) -> None:
        received.append(int(key.split(":")[1]))

    for c in second:
        send(c.channel, c.message, f"delivery:{c.delivery_id}")
        b.sent(c, now)
    assert deliver_alerts(b, {"telegram": send}, now + 1000).sent == 0  # dzierżawa A trwa
    out = deliver_alerts(b, {"telegram": send}, now + LEASE)
    assert out.sent == len(ids_a)
    assert sorted(received) == sorted(mine)  # każdy dokładnie raz
    status = sql(
        db_url,
        "SELECT status, count(*), max(attempts) FROM deliveries WHERE channel_id = %s "
        "GROUP BY status",
        (ch,),
    )
    assert status[0][0] == "sent"
    assert status[0][1] == 4


def test_failures_disable_channel_and_success_resets(db_url: str) -> None:
    drain(db_url)
    uid = make_user(db_url)
    rid = make_rule(db_url, uid, "CCC", '{"type": "regime"}')
    tg = make_channel(db_url, uid, "telegram", "4004")
    em = make_channel(db_url, uid, "email", "c@x.pl")
    s = store(db_url)
    rules = [r for r in s.rules() if r.rule_id == rid]
    run_rules(s, rules, {}, regime_snaps("CCC", CHANNEL_MAX_FAILURES + 1))

    def ok(channel: Channel, message: Message, key: str) -> None:
        return None

    def bad(channel: Channel, message: Message, key: str) -> None:
        raise PermanentError("Resend: HTTP 422")

    out = deliver_alerts(s, {"telegram": ok, "email": bad}, T0 + 10**6)
    assert out.disabled == (em,)
    row = sql(
        db_url,
        "SELECT failures, disabled_at IS NOT NULL, disabled_reason FROM notification_channels "
        "WHERE channel_id = %s",
        (em,),
    )[0]
    assert row[0] == CHANNEL_MAX_FAILURES
    assert row[1] is True
    assert "5 nieudanych wysyłek z rzędu" in row[2]
    sent_tg = sql(
        db_url, "SELECT count(*) FROM deliveries WHERE channel_id = %s AND status = 'sent'", (tg,)
    )[0][0]
    assert sent_tg == CHANNEL_MAX_FAILURES + 1
    # nowe zdarzenie: bez wiersza dla wyłączonego kanału
    before = sql(db_url, "SELECT count(*) FROM deliveries WHERE channel_id = %s", (em,))[0][0]
    run_rules(s, rules, s.states([rid]), [Snapshot("CCC", T0 + 2 * 10**6, regime="trend_up")])
    after = sql(db_url, "SELECT count(*) FROM deliveries WHERE channel_id = %s", (em,))[0][0]
    assert after == before
    # sukces zeruje licznik (kanał Telegram po jednym błędzie)
    sql(db_url, "UPDATE notification_channels SET failures = 3 WHERE channel_id = %s", (tg,))
    deliver_alerts(s, {"telegram": ok}, T0 + 3 * 10**6)
    assert (
        sql(db_url, "SELECT failures FROM notification_channels WHERE channel_id = %s", (tg,))[0][0]
        == 0
    )


def test_deleted_rule_skipped_and_bad_rule_ignored(db_url: str) -> None:
    uid = make_user(db_url)
    rid = make_rule(db_url, uid, "DDD", '{"type": "regime"}')
    bad = make_rule(db_url, uid, "DDD", '{"type": "price", "op": "sideways", "value": 1}')
    s = store(db_url)
    ids = {r.rule_id for r in s.rules()}
    assert rid in ids
    assert bad not in ids  # zła reguła pominięta, przebieg działa
    rules = [r for r in s.rules() if r.rule_id == rid]
    sql(db_url, "DELETE FROM alert_rules WHERE alert_rule_id = %s", (rid,))
    stats, _ = run_rules(s, rules, {}, regime_snaps("DDD", 1))
    assert stats.fired == 1
    assert stats.recorded == 0  # reguła usunięta: brak zdarzenia, brak błędu klucza obcego
    assert sql(
        db_url, "SELECT count(*) FROM alert_rule_state WHERE alert_rule_id = %s", (rid,)
    ) == [(0,)]


def test_stale_worker_cannot_overwrite_result_after_lease_expired(db_url: str) -> None:
    """Recenzja PR 1, W2: worker A zawiesza się dłużej niż dzierżawa; B przejmuje wiersz;
    spóźnione `retry` i `sent` A nic nie zmieniają (strażnik dzierżawy w UPDATE)."""
    drain(db_url)
    uid = make_user(db_url)
    rid = make_rule(db_url, uid, "EEE", '{"type": "regime"}')
    make_channel(db_url, uid, "telegram", "5005")
    a, b = store(db_url), store(db_url)
    rules = [r for r in a.rules() if r.rule_id == rid]
    run_rules(a, rules, {}, regime_snaps("EEE", 1))
    now = T0 + 10**7
    (ca,) = a.claim(10, now, ("telegram",))
    (cb,) = b.claim(10, now + LEASE, ("telegram",))  # dzierżawa A wygasła
    assert cb.delivery_id == ca.delivery_id
    assert cb.attempts == 2
    a.retry(ca, "TransientError: Telegram: HTTP 502", now + 10)  # spóźnione: bez skutku
    assert b.claim(10, now + LEASE + 20, ("telegram",)) == []  # dzierżawa B nadal trwa
    a.sent(ca, now + LEASE + 30)  # spóźnione: bez skutku
    row = sql(
        db_url, "SELECT status, lease_until IS NOT NULL FROM deliveries WHERE delivery_id = %s",
        (cb.delivery_id,),
    )  # fmt: skip
    assert row == [("pending", True)]
    b.sent(cb, now + LEASE + 40)
    assert sql(
        db_url, "SELECT status FROM deliveries WHERE delivery_id = %s", (cb.delivery_id,)
    ) == [("sent",)]


def test_old_alert_not_sent_and_disable_closes_pending_rows(db_url: str) -> None:
    drain(db_url)
    uid = make_user(db_url)
    rid = make_rule(db_url, uid, "FFF", '{"type": "regime"}')
    ch = make_channel(db_url, uid, "email", "f@x.pl")
    s = store(db_url)
    rules = [r for r in s.rules() if r.rule_id == rid]
    run_rules(s, rules, {}, regime_snaps("FFF", CHANNEL_MAX_FAILURES + 3))
    day = 24 * 3_600_000
    assert s.claim(10, T0 + 2 * day, ("email",)) == []  # alerty sprzed doby nie wychodzą

    def bad(channel: Channel, message: Message, key: str) -> None:
        raise PermanentError("Resend: HTTP 422")

    out = deliver_alerts(s, {"email": bad}, T0 + 10**6)
    assert out.disabled == (ch,)
    assert out.failed == CHANNEL_MAX_FAILURES
    rows = sql(
        db_url, "SELECT status, count(*) FROM deliveries WHERE channel_id = %s GROUP BY status",
        (ch,),
    )  # fmt: skip
    assert rows == [("failed", CHANNEL_MAX_FAILURES + 3)]  # bez wiszących `pending`
