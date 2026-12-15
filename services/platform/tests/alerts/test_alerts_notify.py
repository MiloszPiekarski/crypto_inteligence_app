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
    assert deliver(store, sent.append, T0) == (1, 0)
    assert enqueue_signals(store, [s]) == 0  # ponowne przetworzenie po restarcie workera
    assert deliver(store, sent.append, T0) == (0, 0)
    opened = replace(s, status="open", entry_ms=T0, entry_price=100.0)
    closed = replace(
        opened, status="closed_tp", exit_ms=T0 + HOUR_MS, exit_price=s.target1, net=0.02
    )
    assert enqueue_signals(store, [opened, closed, closed]) == 2
    deliver(store, sent.append, T0)
    assert len(sent) == 3
    assert sent[0].startswith("KUP BTC/USDT")  # wszystkie w terminie ważności
    assert "zamknięta na celu" in sent[2]
    assert all(m.endswith(DISCLAIMER) for m in sent)


def test_claimed_but_not_sent_is_never_resent() -> None:
    """Najwyżej raz: wiersz przejęty przed awarią nie wraca do kolejki."""
    store = InMemoryNotificationStore()
    enqueue_signals(store, [_signal()])
    assert len(store.claim(10, T0)) == 1  # przejęty, proces pada przed wysłaniem
    assert deliver(store, lambda _: None, T0) == (0, 0)


def test_transient_errors_retry_then_give_up_and_expired_are_not_sent() -> None:
    """Audyt 13.12.2026, ustalenie 7: błąd sieci nie gubi alertu (ponowienie, najwyżej 5 prób),
    a nieaktualny plan (po terminie ważności strefy) nie wychodzi po włączeniu Telegrama."""
    from goatcash.alerts.api import MAX_ATTEMPTS, TransientSendError  # noqa: PLC0415

    store = InMemoryNotificationStore()
    s = _signal()
    enqueue_signals(store, [s])
    calls: list[str] = []

    def flaky(text: str) -> None:
        calls.append(text)
        if len(calls) < 3:
            raise TransientSendError("Telegram: brak połączenia (URLError)")

    for _ in range(3):
        deliver(store, flaky, T0)
    (row,) = store.rows.values()
    assert row["sent"]
    assert row["attempts"] == 2
    always: list[str] = []

    def down(text: str) -> None:
        always.append(text)
        raise TransientSendError("Telegram: HTTP 503")

    other = replace(s, public_id="01a24613-4e00-7fe9-9d3a-299511a2fd6f")
    enqueue_signals(store, [other])
    for _ in range(MAX_ATTEMPTS + 3):
        deliver(store, down, T0)
    assert len(always) == MAX_ATTEMPTS  # potem koniec prób, wiersz z błędem
    stale = InMemoryNotificationStore()
    enqueue_signals(stale, [s])
    assert deliver(stale, calls.append, s.entry_valid_until_ms) == (0, 0)


def test_queue_rebuilt_from_database_state_after_crash() -> None:
    """Awaria między zapisem sygnału a kolejką (ustalenie 7c): worker co godzinę kolejkuje
    cały bieżący stan; klucz zdarzenia daje jeden wiersz na (sygnał, status)."""
    from goatcash.signals.api import InMemorySignalStore  # noqa: PLC0415

    db = InMemorySignalStore()
    s = _signal()
    assert db.insert(s, now_ms=T0)  # zapisany, proces pada przed kolejką
    store = InMemoryNotificationStore()
    assert enqueue_signals(store, db.recent(T0 - 48 * HOUR_MS)) == 1
    assert enqueue_signals(store, db.recent(T0 - 48 * HOUR_MS)) == 0


def test_sender_errors_do_not_leak_token_and_do_not_stop_queue() -> None:
    def failing(req: Any, timeout: float) -> Any:
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)  # type: ignore[arg-type]

    send = telegram_sender(TOKEN, "42", opener=failing)
    store = InMemoryNotificationStore()
    s = _signal()
    enqueue_signals(store, [s, replace(s, status="invalidated", exit_ms=T0 + 4 * HOUR_MS)])
    assert deliver(store, send, T0) == (0, 2)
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
    assert signal_message(_signal()).count("\n") == 6  # + dopisek o typie testowym (audyt D7)
    assert "Typ testowy" in signal_message(_signal())
    assert "Typ testowy" not in signal_message(replace(_signal(), type_status="potwierdzony"))
    closed = replace(
        _signal(), status="closed_tp", entry_price=100.0, entry_ms=_signal().as_of_ms + HOUR_MS,
        exit_price=105.0, net=0.046,
    )  # fmt: skip
    assert "wejście po 100,00" in signal_message(closed)  # zamknięcie niesie też wejście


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
    first = a.claim(1, T0)
    assert len(first) == 1
    rest = b.claim(10, T0)
    assert len(rest) == 1
    assert first[0].notification_id != rest[0].notification_id
    assert a.claim(10, T0) == []  # wszystko przejęte: restart nie wyśle drugi raz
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


def test_signal_schedule_retries_after_failure() -> None:
    """Ustalenie 19: błąd kroku sygnałów nie oznacza pominięcia godziny (ponowienie za 5 min,
    najwyżej 3 próby), sukces kończy godzinę."""
    from goatcash.agents.__main__ import SignalSchedule  # noqa: PLC0415

    h = T0 - T0 % HOUR_MS
    sch = SignalSchedule()
    assert not sch.due(h + 60_000)  # przed 5. minutą
    assert sch.due(h + 6 * 60_000)
    sch.failed(h + 6 * 60_000)
    assert not sch.due(h + 8 * 60_000)
    assert sch.due(h + 11 * 60_000)
    sch.failed(h + 11 * 60_000)
    sch.failed(h + 16 * 60_000)
    assert not sch.due(h + 30 * 60_000)  # trzy próby wyczerpane
    assert sch.due(h + HOUR_MS + 6 * 60_000)  # następna godzina od nowa
    sch.done(h + HOUR_MS + 6 * 60_000)
    assert not sch.due(h + HOUR_MS + 40 * 60_000)


def test_carry_messages_and_idempotent_queue() -> None:
    """S9: plan carry (dwie nogi, termin, typ testowy) i wynik zamknięcia; jedno
    powiadomienie na (sygnał carry, status)."""
    from goatcash.alerts.api import carry_message, enqueue_carry  # noqa: PLC0415
    from goatcash.signals.api import StoredCarry  # noqa: PLC0415

    c = StoredCarry(public_id="01a24613-4e00-7fe9-9d3a-299511a2fd6f", asset="ETH", quote="USDT",
                    exchange="bybit", model_version="m", type_status="testowy",
                    as_of_ms=1_765_000_800_000, hours=168, confidence=0.83, expected_net=0.0013,
                    price=3000.0, premium_entry=0.0002)  # fmt: skip
    text = carry_message(c)
    assert "KUP ETH na spot i SPRZEDAJ kontrakt wieczysty ETHUSDT" in text
    assert "pewność 83%" in text
    assert "Typ testowy" in text
    assert "porad" in text
    closed = replace(c, status="closed", net=0.0012, funding_sum=0.002, premium_exit=0.0001,
                     closed_ms=c.close_by_ms)  # fmt: skip
    # recenzja S9: okno wejścia (W1), jedna noga (W5), zamknięcie po rozliczeniu (W2),
    # ujemny funding (D3), wynik bez przeliczania z logarytmu (D1)
    assert "później nie otwieraj" in text
    assert "tylko jedna noga" in text
    assert "po rozliczeniu fundingu" in text
    assert "przy ujemnym płacisz ty" in text
    assert "na tę samą ilość ETH" in text
    assert "+0,12%" in carry_message(closed) or "+0,1%" in carry_message(closed)
    store = InMemoryNotificationStore()
    assert enqueue_carry(store, [c, closed]) == 2
    assert enqueue_carry(store, [c, closed]) == 0
    # plan otwarcia wygasa z oknem wejścia (godzina po decyzji), nie w dniu zamknięcia
    assert store.rows[f"carry:{c.public_id}:open"]["expires"] == c.as_of_ms + 3_600_000
