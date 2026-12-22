"""Zadanie alertów na Postgresie kontem `goatcash_alerts` z prawdziwego `ensure-writer-role.sh
alerts` (E13; karta E13 „Testy”: opóźnienie, 1000 reguł i symulowany strumień ocen, p95 ≤ 60 s;
zalew; G13, F-27).

- lista uprawnień konta wystarcza prawdziwemu kodowi (`PostgresAlertStore`,
  `PostgresSnapshotSource`, `AlertsJob`), a konto nie widzi e-maili, nie zmienia ani nie usuwa
  reguł użytkowników;
- opóźnienie: 1000 reguł na 150 aktywach u 100 użytkowników, strumień ocen (co rundę nowa ocena
  każdego aktywa ze zmianą reżimu), przebieg workera co sekundę: p95 od oceny do zapisu wysłania
  ≤ 60 s, 0 duplikatów i 0 zgubionych (każde powiadomienie z wierszem dostarczenia wysłane raz);
- grupowanie i limit przy krachu na prawdziwej bazie (powiadomienia zbiorcze jako zdarzenia
  `group`, alerty w skrzynce).
Marker `db`. Decyzja D7 (`docs/produkt/stan/08.md`): pomiar opóźnienia potoku workera robi ten
test (zegar ścienny, prawdziwa baza), a nie k6, bo potok nie ma wejścia HTTP.
"""

from __future__ import annotations

import os
import statistics
import time
import uuid
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from staging_db_account import account_url, deploy_dir, run_writer_role
from testcontainers.community.postgres import PostgresContainer

from goatcash.alerts.api import (
    AlertsJob,
    Channel,
    Message,
    PostgresAlertStore,
    PostgresSnapshotSource,
)

pytestmark = pytest.mark.db

PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)
PASSWORD = uuid.uuid4().hex
N_ASSETS = 150
N_USERS = 100
N_RULES = 1000
P95_MAX_S = 60.0


def admin(db_url: str, sql: str, params: Any = None) -> list[tuple[Any, ...]]:
    with psycopg.connect(db_url, autocommit=True) as conn:
        cur = conn.execute(sql, params)  # type: ignore[arg-type]
        return cur.fetchall() if cur.description else []


@pytest.fixture(scope="module")
def urls(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[str, str]]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        work = deploy_dir(tmp_path_factory.mktemp("alerts-role"))
        res = run_writer_role(url, work, "alerts", PASSWORD)
        assert res.returncode == 0, res.stdout + res.stderr
        yield url, account_url(url, "alerts", PASSWORD)


def _seed(db_url: str) -> None:
    admin(db_url, "INSERT INTO assets (symbol, name) VALUES ('USDT', 'USDT')")
    admin(
        db_url,
        "INSERT INTO assets (symbol, name) SELECT 'A' || g, 'A' || g FROM generate_series(0, %s) g",
        (N_ASSETS - 1,),
    )
    admin(
        db_url,
        'INSERT INTO "user" (id, name, email) '
        "SELECT 'u' || g, 'u' || g, 'u' || g || '@x.pl' FROM generate_series(0, %s) g",
        (N_USERS - 1,),
    )
    admin(
        db_url,
        "INSERT INTO notification_channels (public_id, user_id, kind, address, verified) "
        "SELECT gen_random_uuid(), 'u' || g, 'telegram', 'tg' || g, true "
        "FROM generate_series(0, %s) g",
        (N_USERS - 1,),
    )
    # 1000 reguł: użytkownik g ma 10 reguł na kolejnych aktywach (wyciszenie 1 min)
    admin(
        db_url,
        "INSERT INTO alert_rules (public_id, user_id, asset_id, condition, cooldown) "
        "SELECT gen_random_uuid(), 'u' || (g / 10), a.asset_id, '{\"type\": \"regime\"}', "
        "interval '1 minute' FROM generate_series(0, %s) g "
        "JOIN assets a ON a.symbol = 'A' || ((g * 7) %% %s)",
        (N_RULES - 1, N_ASSETS),
    )


def _assess(db_url: str, regime: str) -> None:
    """Nowa ocena każdego aktywa (strumień ocen) z chwilą `now()`."""
    admin(
        db_url,
        "INSERT INTO assessments (public_id, asset_id, quote_asset_id, horizon, as_of, p_up, "
        "regime, evidence_ids, fusion_version, method, risk_level, risk_reasons, messages, "
        "missing_agents, rules_version, templates_version) "
        "SELECT gen_random_uuid(), b.asset_id, q.asset_id, '1d', clock_timestamp(), 0.5, %s, "
        "'{1}', 'f', 'fusion', 'niskie', '[]', "
        """'[{"id": "metoda_czestosc", "kind": "podpowiedź", "text": "t"}]', '{}', 1, 1 """
        "FROM assets b, assets q WHERE q.symbol = 'USDT' AND b.symbol LIKE 'A%%'",
        (regime,),
    )


def test_account_cannot_touch_user_secrets_or_rules(urls: tuple[str, str]) -> None:
    db_url, alerts_url = urls
    with psycopg.connect(alerts_url, autocommit=True) as conn:
        for sql in (
            'SELECT email FROM "user"',
            "UPDATE alert_rules SET active = false",
            "DELETE FROM alert_rules",
            "DELETE FROM deliveries",
            "UPDATE alert_events SET messages = '{}'",
            "UPDATE notification_channels SET address = 'x'",
            "SELECT display_name FROM profiles",
        ):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(sql)  # type: ignore[arg-type]
    del db_url


def test_latency_p95_with_1000_rules_and_exactly_once(urls: tuple[str, str]) -> None:
    db_url, alerts_url = urls
    _seed(db_url)
    sent: list[tuple[str, str]] = []

    def send(channel: Channel, message: Message, key: str) -> None:
        time.sleep(0.002)  # wywołanie dostawcy
        sent.append((channel.address, key))

    def connect() -> psycopg.Connection[Any]:
        return psycopg.connect(alerts_url)

    store = PostgresAlertStore(connect)
    job = AlertsJob(store, PostgresSnapshotSource(connect), {"telegram": send})
    assert len(store.rules()) == N_RULES

    def run_until_idle(deadline_s: float) -> None:
        end = time.monotonic() + deadline_s
        while time.monotonic() < end:
            now = int(time.time() * 1000)
            job.last_eval_ms = -(10**15)  # przebieg co sekundę (krok testu)
            job.tick(now, clock=lambda: int(time.time() * 1000))
            pending = admin(db_url, "SELECT count(*) FROM deliveries WHERE status = 'pending'")
            if pending[0][0] == 0:
                return
            time.sleep(1)

    _assess(db_url, "range")
    run_until_idle(10)  # pierwsza obserwacja: tylko stan
    assert admin(db_url, "SELECT count(*) FROM alert_events") == [(0,)]
    for regime in ("crisis", "range", "crisis"):
        # wyciszenie reguł (1 min) minęło: przesunięcie znacznika odpalenia zamiast czekania
        admin(db_url, "UPDATE alert_rule_state SET state = state || '{\"fired_ms\": 0}'")
        _assess(db_url, regime)
        run_until_idle(120)
    events = admin(db_url, "SELECT kind, count(*) FROM alert_events GROUP BY kind ORDER BY 1")
    counts = dict(events)
    assert counts["rule"] == 3 * N_RULES  # każda reguła przy każdej zmianie, w skrzynce
    assert counts["group"] == 3 * N_USERS  # 10 alertów naraz → jedno zbiorcze na użytkownika
    rows = admin(
        db_url,
        "SELECT d.status, extract(epoch FROM d.sent_at - s.as_of) FROM deliveries d "
        "JOIN alert_events e ON e.alert_event_id = d.alert_event_id "
        "CROSS JOIN LATERAL (SELECT max(as_of) AS as_of FROM assessments "
        "WHERE as_of <= e.created_at) s",
    )
    assert {r[0] for r in rows} == {"sent"}  # 0 zgubionych
    assert len(rows) == 3 * N_USERS
    delays = sorted(float(r[1]) for r in rows)
    p95 = statistics.quantiles(delays, n=20)[18]
    print(
        f"opóźnienie od oceny do wysłania: p50 {statistics.median(delays):.2f} s, p95 {p95:.2f} s"
    )
    assert p95 <= P95_MAX_S
    keys = Counter(k for _, k in sent)
    assert all(n == 1 for n in keys.values())  # 0 duplikatów
    assert len(keys) == 3 * N_USERS


def test_telegram_link_with_alerts_account(urls: tuple[str, str]) -> None:
    from goatcash.alerts.api import code_hash  # noqa: PLC0415

    db_url, alerts_url = urls
    admin(db_url, """INSERT INTO "user" (id, name, email) VALUES ('tg1', 'tg1', 'tg1@x.pl')""")
    admin(
        db_url,
        "INSERT INTO telegram_link_codes (code_hash, user_id, expires_at) "
        "VALUES (%s, 'tg1', now() + interval '10 minutes')",
        (code_hash("AB2CD3EF"),),
    )
    store = PostgresAlertStore(lambda: psycopg.connect(alerts_url))
    now = int(time.time() * 1000)
    assert store.link_telegram(code_hash("AB2CD3EF"), "555", now) == "linked"
    assert store.link_telegram(code_hash("AB2CD3EF"), "666", now) == "invalid"  # jednorazowy
    assert store.chat_user("555") == "tg1"
    assert store.unlink_telegram("555") is True
    assert store.chat_user("555") is None
    store.save_telegram_offset(77)
    assert store.telegram_offset() == 77
    rows = admin(
        db_url,
        "SELECT verified, disabled_reason FROM notification_channels WHERE address = '555'",
    )
    assert rows == [(True, "wypisany")]


def test_hourly_limit_counts_by_write_time_not_snapshot_time(urls: tuple[str, str]) -> None:
    """Recenzja PR 2, W2: alert z migawki sprzed 70 min (świeca godzinowa) liczy się do limitu
    godziny, w której został zapisany."""
    from goatcash.alerts.api import Rule, RuleState, Triggered, parse_condition  # noqa: PLC0415

    db_url, alerts_url = urls
    admin(db_url, """INSERT INTO "user" (id, name, email) VALUES ('lim', 'lim', 'lim@x.pl')""")
    admin(
        db_url,
        "INSERT INTO notification_channels (public_id, user_id, kind, address, verified) "
        "VALUES (gen_random_uuid(), 'lim', 'telegram', 'tg-lim', true)",
    )
    rid = admin(
        db_url,
        "INSERT INTO alert_rules (public_id, user_id, condition) "
        """VALUES (gen_random_uuid(), 'lim', '{"type": "flip"}') """
        "RETURNING alert_rule_id, public_id",
    )[0]
    store = PostgresAlertStore(lambda: psycopg.connect(alerts_url))
    now = int(time.time() * 1000)
    rule = Rule(int(rid[0]), str(rid[1]), "lim", None, parse_condition({"type": "flip"}))
    old = now - 70 * 60_000
    t = Triggered(rule, "A0", old, f"{rid[1]}:{old}", "flip", "up")
    assert store.record([t], {rule.rule_id: RuleState()}, {}) == 1
    assert store.sent_last_hour(["lim"], now) == {"lim": 1}


def _code(db_url: str, user: str, code: str, minutes: int = 10) -> None:
    from goatcash.alerts.api import code_hash  # noqa: PLC0415

    admin(
        db_url,
        "INSERT INTO telegram_link_codes (code_hash, user_id, expires_at, created_at) "
        "VALUES (%s, %s, now() + make_interval(mins => %s), now() - interval '1 hour')",
        (code_hash(code), user, minutes),
    )


def test_link_code_race_expiry_and_channel_limit(urls: tuple[str, str]) -> None:
    """Recenzja PR 2, W4 i W5 na prawdziwej ścieżce bota (konto goatcash_alerts): dwa użycia
    kodu naraz = jedno powiązanie; wygasły kod nieważny; przy 10 kanałach kod zużyty bez
    nowego kanału."""
    import threading  # noqa: PLC0415

    from goatcash.alerts.api import MAX_CHANNELS_PER_USER, code_hash  # noqa: PLC0415

    db_url, alerts_url = urls
    admin(db_url, """INSERT INTO "user" (id, name, email) VALUES ('rc', 'rc', 'rc@x.pl')""")
    _code(db_url, "rc", "RACE2345")
    stores = [PostgresAlertStore(lambda: psycopg.connect(alerts_url)) for _ in range(2)]
    results: list[str] = []
    barrier = threading.Barrier(2)
    now = int(time.time() * 1000)

    def use(i: int) -> None:
        barrier.wait()
        results.append(stores[i].link_telegram(code_hash("RACE2345"), str(7000 + i), now))

    threads = [threading.Thread(target=use, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == ["invalid", "linked"]
    tg = admin(db_url, "SELECT count(*) FROM notification_channels WHERE user_id = 'rc'")
    assert tg == [(1,)]
    _code(db_url, "rc", "OLD23456", minutes=-1)
    assert stores[0].link_telegram(code_hash("OLD23456"), "7100", now) == "invalid"
    admin(
        db_url,
        "INSERT INTO notification_channels (public_id, user_id, kind, address, verified) "
        "SELECT gen_random_uuid(), 'rc', 'email', 'rc' || g || '@x.pl', true "
        "FROM generate_series(1, %s) g",
        (MAX_CHANNELS_PER_USER - 1,),
    )
    _code(db_url, "rc", "FULL2345")
    assert stores[0].link_telegram(code_hash("FULL2345"), "7200", now) == "full"
    used = admin(
        db_url,
        "SELECT used_at IS NOT NULL FROM telegram_link_codes WHERE code_hash = %s",
        (code_hash("FULL2345"),),
    )
    assert used == [(True,)]
    count = admin(db_url, "SELECT count(*) FROM notification_channels WHERE user_id = 'rc'")
    assert count == [(MAX_CHANNELS_PER_USER,)]


def test_blocked_account_gets_no_alerts(urls: tuple[str, str]) -> None:
    """Recenzja PR 2, W6: konto zablokowane przez administratora nie ma reguł w przebiegu,
    podsumowania ani nowych wierszy dostarczeń."""
    from goatcash.alerts.api import Rule, RuleState, Triggered, parse_condition  # noqa: PLC0415

    db_url, alerts_url = urls
    admin(db_url, """INSERT INTO "user" (id, name, email) VALUES ('blk', 'blk', 'blk@x.pl')""")
    admin(
        db_url,
        "INSERT INTO profiles (user_id, public_id, blocked_at) "
        "VALUES ('blk', gen_random_uuid(), now())",
    )
    admin(db_url, "INSERT INTO alert_settings (user_id, digest) VALUES ('blk', true)")
    admin(
        db_url,
        "INSERT INTO notification_channels (public_id, user_id, kind, address, verified) "
        "VALUES (gen_random_uuid(), 'blk', 'telegram', 'tg-blk', true)",
    )
    rid = admin(
        db_url,
        "INSERT INTO alert_rules (public_id, user_id, condition) "
        """VALUES (gen_random_uuid(), 'blk', '{"type": "flip"}') """
        "RETURNING alert_rule_id, public_id",
    )[0]
    store = PostgresAlertStore(lambda: psycopg.connect(alerts_url))
    assert int(rid[0]) not in {r.rule_id for r in store.rules()}
    assert "blk" not in store.digest_users()
    now = int(time.time() * 1000)
    rule = Rule(int(rid[0]), str(rid[1]), "blk", None, parse_condition({"type": "flip"}))
    t = Triggered(rule, "A0", now, f"{rid[1]}:{now}", "flip", "up")
    assert store.record([t], {rule.rule_id: RuleState()}, {}) == 1
    rows = admin(
        db_url,
        "SELECT count(*) FROM deliveries d JOIN alert_events e USING (alert_event_id) "
        "WHERE e.user_id = 'blk'",
    )
    assert rows == [(0,)]
