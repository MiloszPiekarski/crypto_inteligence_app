"""Powiadomienia o sygnałach (E19c, pkt 3; testy.md 3b, G19c): podwójne zdarzenie i restart
workera dają jedno powiadomienie na zmianę statusu; token nie trafia do błędów; brief raz
dziennie; na Postgresie przejęcie wiersza jest wyłączne."""

from __future__ import annotations

import io
import json
import os
import urllib.error
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

from goatcash.alerts.api import (
    DISCLAIMER,
    InMemoryNotificationStore,
    PostgresNotificationStore,
    brief_message,
    deliver,
    enqueue_brief,
    enqueue_signals,
    sender_from_env,
    signal_message,
    telegram_sender,
)
from goatcash.signals.api import HOUR_MS, BarrierSpec, Plan, StoredSignal, from_plan, make_plan

T0 = 1_765_000_000_000 // HOUR_MS * HOUR_MS
TOKEN = "123456:" + "A" * 35


def _signal() -> StoredSignal:
    p = make_plan(
        "BTC/USDT", "long", BarrierSpec(24, 1.0), as_of_ms=T0, price=100.0, sigma_h=0.01,
        confidence=0.7,
    )  # fmt: skip
    assert isinstance(p, Plan)
    return from_plan(p, quote="USDT", model_version="m", type_status="testowy", now_ms=T0)


def test_double_event_and_restart_give_one_notification_per_status() -> None:
    s = _signal()
    store = InMemoryNotificationStore()
    sent: list[str] = []
    assert enqueue_signals(store, [s, s]) == 1  # podwójne zdarzenie
    assert deliver(store, sent.append) == (1, 0)
    assert enqueue_signals(store, [s]) == 0  # ponowne przetworzenie po restarcie workera
    assert deliver(store, sent.append) == (0, 0)
    opened = replace(s, status="open", entry_ms=T0, entry_price=100.0)
    closed = replace(
        opened, status="closed_tp", exit_ms=T0 + HOUR_MS, exit_price=s.target1, net=0.02
    )
    assert enqueue_signals(store, [opened, closed, closed]) == 2
    deliver(store, sent.append)
    assert len(sent) == 3
    assert sent[0].startswith("KUP BTC/USDT")
    assert "zamknięta na celu" in sent[2]
    assert all(m.endswith(DISCLAIMER) for m in sent)


def test_claimed_but_not_sent_is_never_resent() -> None:
    """Najwyżej raz: wiersz przejęty przed awarią nie wraca do kolejki."""
    store = InMemoryNotificationStore()
    enqueue_signals(store, [_signal()])
    assert len(store.claim(10)) == 1  # przejęty, proces pada przed wysłaniem
    assert deliver(store, lambda _: None) == (0, 0)


def test_sender_errors_do_not_leak_token_and_do_not_stop_queue() -> None:
    def failing(req: Any, timeout: float) -> Any:
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)  # type: ignore[arg-type]

    send = telegram_sender(TOKEN, "42", opener=failing)
    store = InMemoryNotificationStore()
    s = _signal()
    enqueue_signals(store, [s, replace(s, status="invalidated", exit_ms=T0 + 4 * HOUR_MS)])
    assert deliver(store, send) == (0, 2)
    errors = [str(r["error"]) for r in store.rows.values()]
    assert all("HTTP 401" in e and TOKEN not in e and "AAAA" not in e for e in errors)


def test_telegram_request_shape() -> None:
    seen: dict[str, Any] = {}

    class Resp(io.BytesIO):
        def __enter__(self) -> Resp:
            return self

        def __exit__(self, *_: object) -> None:
            return None

    def opener(req: Any, timeout: float) -> Resp:
        seen.update(url=req.full_url, body=json.loads(req.data), timeout=timeout)
        return Resp(b'{"ok": true}')

    telegram_sender(TOKEN, "-100", opener=opener)("tekst")
    assert seen["url"] == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    assert seen["body"]["chat_id"] == "-100"
    assert seen["body"]["text"] == "tekst"
    assert sender_from_env({}) is None
    assert sender_from_env({"GOATCASH_TELEGRAM_BOT_TOKEN": TOKEN}) is None


def test_brief_once_a_day_after_six_utc() -> None:
    store = InMemoryNotificationStore()
    day = T0 - T0 % (24 * HOUR_MS)
    assert not enqueue_brief(store, day + 5 * HOUR_MS, [], [])
    assert enqueue_brief(store, day + 6 * HOUR_MS, [], [])
    assert not enqueue_brief(store, day + 20 * HOUR_MS, [_signal()], [])
    body = brief_message("2026-12-13", [], [])
    assert "Brak sygnału" in body
    assert "KUP BTC" in brief_message("2026-12-13", [_signal()], [])
    assert signal_message(_signal()).count("\n") == 5


PLATFORM = Path(__file__).resolve().parents[2]
IMAGE = (
    "timescale/timescaledb-ha:pg17"
    "@sha256:c72b4cb8aaa0a52c0870c2b0a48173c595ee9bef0f3d8f92c3f546c69fef3567"
)


@pytest.fixture(scope="module")
def db_url() -> Iterator[str]:
    with PostgresContainer(IMAGE, driver=None) as pg:
        url = pg.get_connection_url()
        os.environ["GOATCASH_DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://")
        command.upgrade(Config(str(PLATFORM / "alembic.ini")), "head")
        yield url


@pytest.mark.db
def test_postgres_queue_claims_exclusively(db_url: str) -> None:
    a = PostgresNotificationStore(lambda: psycopg.connect(db_url))
    b = PostgresNotificationStore(lambda: psycopg.connect(db_url))
    s = _signal()
    assert enqueue_signals(a, [s, s]) == 1
    assert enqueue_signals(b, [s]) == 0
    assert enqueue_brief(a, T0 - T0 % (24 * HOUR_MS) + 7 * HOUR_MS, [s], [])
    first = a.claim(1)
    assert len(first) == 1
    rest = b.claim(10)
    assert len(rest) == 1
    assert first[0].notification_id != rest[0].notification_id
    assert a.claim(10) == []  # wszystko przejęte: restart nie wyśle drugi raz
    a.finish(first[0].notification_id, None)
    b.finish(rest[0].notification_id, "RuntimeError: Telegram: HTTP 500")
    with psycopg.connect(db_url) as conn:
        rows = conn.execute(
            "SELECT sent_at IS NOT NULL, error FROM notifications ORDER BY notification_id"
        ).fetchall()
        assert sorted(rows, key=str) == sorted(
            [(True, None), (False, "RuntimeError: Telegram: HTTP 500")], key=str
        )
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                "INSERT INTO notifications (event_key, channel, body) VALUES ('x', 'telegram', 'y')"
            )
