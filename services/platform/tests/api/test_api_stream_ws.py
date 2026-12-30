"""WebSocket `/v1/stream` (E6-8): stan zbierania danych na żywo jako strumień.

- pierwsza wiadomość to dokładnie to samo co `GET /v1/brain/data-status` (ta sama funkcja
  sprawdzająca i przycinająca pola, więc dane z RSS nie przechodzą inaczej niż w GET);
- zmiana plików stanu: nowa wiadomość; bez zmian: `ping`; po czasie życia: zamknięcie 1000;
- limity: połączenia na adres klienta (nagłówek od Caddy) i łącznie, nadmiar: 1013; miejsca
  wracają po rozłączeniu; wiadomość od klienta: 1008; brak katalogu stanu: 1011;
- uvicorn w obrazie ma implementację WebSocket (bez niej każde połączenie dostaje 404/400).
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, cast

import pytest
from api_data import reader
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from test_api_brain import NOW, write_sample
from test_api_chat import MemoryLimits

from goatcash.http_api import brain, stream_ws
from goatcash.http_api.app import create_app
from goatcash.http_api.auth import LIMITS
from goatcash.http_api.security import APP_ORIGIN
from goatcash.users.api import check

FAST = {"poll_s": 0.05, "ping_s": 0.3, "lifetime_s": 30.0}


def _client(directory: Path | None, **limits: float) -> TestClient:
    app = create_app(reader(), clock=lambda: NOW, brain_status_dir=directory)
    stream_ws.install(app.state, **cast("dict[str, Any]", {**FAST, **limits}))
    return TestClient(app)


def _ip(addr: str) -> dict[str, str]:
    return {"x-goatcash-client-ip": addr}


def _drain(ws: Any) -> tuple[list[dict[str, Any]], int]:
    """Wiadomości do zamknięcia przez serwer i kod zamknięcia."""
    got: list[dict[str, Any]] = []
    while True:
        try:
            got.append(ws.receive_json())
        except WebSocketDisconnect as exc:
            return got, exc.code


def _closed_with(ws: Any) -> int:
    with pytest.raises(WebSocketDisconnect) as exc:
        ws.receive_json()
    return exc.value.code


def test_first_message_equals_get_data_status(tmp_path: Path) -> None:
    write_sample(tmp_path)
    client = _client(tmp_path)
    expected = client.get("/v1/brain/data-status").json()
    with client.websocket_connect("/v1/stream", headers=_ip("198.51.100.1")) as ws:
        msg = ws.receive_json()
    assert msg == {"type": "data-status", "data": expected}
    assert msg["data"]["available"] is True
    assert msg["data"]["disclaimer"]


def test_change_sends_new_state_otherwise_ping(tmp_path: Path) -> None:
    path = write_sample(tmp_path)
    client = _client(tmp_path)
    with client.websocket_connect("/v1/stream", headers=_ip("198.51.100.2")) as ws:
        first = ws.receive_json()
        stream = json.loads((tmp_path / "stream.json").read_text())
        stream["pairs"] = ["BTC-USDT"]
        # Jedna zmiana stanu, atomowo: plik tymczasowy z czasem zmiany i `os.replace`. Zapis
        # wprost (obcięcie, zapis, `utime`) dawał serwerowi (sprawdza co 50 ms czas zmiany
        # i rozmiar) dwie albo trzy zmiany, a więc dwa stany zamiast stanu i `ping` (main
        # 46ef4a7, 26.12.2026, przebieg 51963083997).
        tmp = tmp_path / "stream.json.tmp"
        tmp.write_text(json.dumps(stream))
        later = time.time() + 5
        os.utime(tmp, (later, later))
        os.replace(tmp, tmp_path / "stream.json")
        # pod obciążeniem `ping` może przyjść przed nowym stanem
        second = ws.receive_json()
        while second["type"] == "ping":
            second = ws.receive_json()
        assert second["type"] == "data-status"
        assert second["data"]["pairs"] == ["BTC-USDT"]
        assert second["data"]["pairs"] != first["data"]["pairs"]
        assert ws.receive_json() == {"type": "ping"}
    assert path.exists()


def test_limits_per_ip_and_total_and_slots_released(tmp_path: Path) -> None:
    write_sample(tmp_path)
    client = _client(tmp_path, per_ip=2, total=3)
    app: Any = client.app
    slots = cast("stream_ws._Slots", app.state.stream_slots.local)  # pyright: ignore[reportPrivateUsage]
    with (
        client.websocket_connect("/v1/stream", headers=_ip("203.0.113.9")) as a,
        client.websocket_connect("/v1/stream", headers=_ip("203.0.113.9")) as b,
    ):
        a.receive_json()
        b.receive_json()
        with client.websocket_connect("/v1/stream", headers=_ip("203.0.113.9")) as c:
            assert _closed_with(c) == stream_ws.CLOSE_BUSY
        # inny adres: wolne miejsce łącznie (3), potem limit łączny
        with client.websocket_connect("/v1/stream", headers=_ip("203.0.113.10")) as d:
            d.receive_json()
            with client.websocket_connect("/v1/stream", headers=_ip("203.0.113.11")) as e:
                assert _closed_with(e) == stream_ws.CLOSE_BUSY
    # po rozłączeniu miejsca wracają (serwer kończy obsługę asynchronicznie)
    deadline = time.time() + 5
    while slots.total and time.time() < deadline:
        time.sleep(0.05)
    assert slots.total == 0
    with client.websocket_connect("/v1/stream", headers=_ip("203.0.113.9")) as again:
        assert again.receive_json()["type"] == "data-status"


def test_client_message_closes_with_policy_code(tmp_path: Path) -> None:
    write_sample(tmp_path)
    client = _client(tmp_path)
    with client.websocket_connect("/v1/stream", headers=_ip("198.51.100.3")) as ws:
        ws.receive_json()
        ws.send_text("x" * 100_000)
        got, code = _drain(ws)
    assert code == stream_ws.CLOSE_POLICY
    assert {m["type"] for m in got} <= {"ping", "data-status"}


def test_lifetime_ends_connection_normally(tmp_path: Path) -> None:
    write_sample(tmp_path)
    client = _client(tmp_path, lifetime_s=0.2, ping_s=0.05)
    with client.websocket_connect("/v1/stream", headers=_ip("198.51.100.4")) as ws:
        ws.receive_json()
        got, code = _drain(ws)
    assert code == 1000
    assert all(m == {"type": "ping"} for m in got)


def test_missing_status_dir_closes_unavailable() -> None:
    client = _client(None)
    with client.websocket_connect("/v1/stream", headers=_ip("198.51.100.5")) as ws:
        assert _closed_with(ws) == stream_ws.CLOSE_UNAVAILABLE


def test_missing_files_send_unavailable_state(tmp_path: Path) -> None:
    client = _client(tmp_path)
    with client.websocket_connect("/v1/stream", headers=_ip("198.51.100.6")) as ws:
        msg = ws.receive_json()
    assert msg["data"]["available"] is False
    assert msg["data"]["fresh"] is False


def test_uvicorn_has_websocket_implementation() -> None:
    """Bez biblioteki WebSocket uvicorn (`--ws auto`, polecenie api w compose.yaml) nie ma
    implementacji (`None`) i odrzuca każde połączenie WS."""
    from uvicorn.protocols.websockets.auto import AutoWebSocketsProtocol  # noqa: PLC0415

    assert AutoWebSocketsProtocol is not None


# --- recenzja W1, W2, N2, N4 ----------------------------------------------------------------


def test_foreign_origin_refused_panel_origin_and_no_origin_accepted(tmp_path: Path) -> None:
    write_sample(tmp_path)
    client = _client(tmp_path)
    bad = {**_ip("198.51.100.7"), "origin": "https://obca.example"}
    with client.websocket_connect("/v1/stream", headers=bad) as ws:
        assert _closed_with(ws) == stream_ws.CLOSE_POLICY
    good = {**_ip("198.51.100.7"), "origin": APP_ORIGIN}
    with client.websocket_connect("/v1/stream", headers=good) as ws:
        assert ws.receive_json()["type"] == "data-status"


def test_required_client_ip_missing_or_bad_is_refused(tmp_path: Path) -> None:
    write_sample(tmp_path)
    client = _client(tmp_path)
    app: Any = client.app
    app.state.require_client_ip = True
    for headers in ({}, _ip("nie-adres"), _ip("300.1.1.1")):
        with client.websocket_connect("/v1/stream", headers=headers) as ws:
            assert _closed_with(ws) == stream_ws.CLOSE_POLICY, headers
    with client.websocket_connect("/v1/stream", headers=_ip("2001:db8::1")) as ws:
        assert ws.receive_json()["type"] == "data-status"


def test_ipv6_network_cap(tmp_path: Path) -> None:
    """Adresy z jednej sieci /48 (różne /64) dzielą limit sieci."""
    write_sample(tmp_path)
    client = _client(tmp_path, per_ip=4, per_net=2)
    with (
        client.websocket_connect("/v1/stream", headers=_ip("2001:db8:1:1::1")) as a,
        client.websocket_connect("/v1/stream", headers=_ip("2001:db8:1:2::1")) as b,
    ):
        a.receive_json()
        b.receive_json()
        with client.websocket_connect("/v1/stream", headers=_ip("2001:db8:1:3::1")) as c:
            assert _closed_with(c) == stream_ws.CLOSE_BUSY
        with client.websocket_connect("/v1/stream", headers=_ip("2001:db8:2::1")) as d:
            assert d.receive_json()["type"] == "data-status"


def test_connections_count_towards_read_limit(tmp_path: Path) -> None:
    """Połączenie liczy się do limitu odczytu jak GET: po wyczerpaniu limitu adresu 1013."""
    write_sample(tmp_path)
    store = MemoryLimits()
    app = create_app(reader(), clock=lambda: NOW, brain_status_dir=tmp_path, ratelimit=store)
    stream_ws.install(app.state, **cast("dict[str, Any]", FAST))
    client = TestClient(app)
    now_ms = int(NOW.timestamp() * 1000)
    rule = next(r for r in LIMITS["read"] if r.scope == "ip")
    with client.websocket_connect("/v1/stream", headers=_ip("203.0.113.50")) as ws:
        assert ws.receive_json()["type"] == "data-status"
    for _ in range(rule.limit):
        check(store, [(rule, "203.0.113.50")], now_ms)
    with client.websocket_connect("/v1/stream", headers=_ip("203.0.113.50")) as ws:
        assert _closed_with(ws) == stream_ws.CLOSE_BUSY
    with client.websocket_connect("/v1/stream", headers=_ip("203.0.113.51")) as ws:
        assert ws.receive_json()["type"] == "data-status"


def test_slot_released_after_server_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_sample(tmp_path)
    client = _client(tmp_path)
    app: Any = client.app

    def broken(*_args: object) -> str:
        raise RuntimeError("zepsuty stan")

    monkeypatch.setattr(app.state.stream_cache, "message", broken)
    with client.websocket_connect("/v1/stream", headers=_ip("198.51.100.8")) as ws:
        assert _closed_with(ws) == stream_ws.CLOSE_UNAVAILABLE
    deadline = time.time() + 5
    while app.state.stream_slots.local.total and time.time() < deadline:
        time.sleep(0.05)
    assert app.state.stream_slots.local.total == 0


def test_shared_message_cache_reads_files_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Wiele połączeń przy tym samym stanie plików: jedna serializacja (recenzja W1)."""
    write_sample(tmp_path)
    client = _client(tmp_path)
    calls: list[int] = []
    original = brain.data_status

    def counted(directory: Path, now_ms: int) -> Any:
        calls.append(now_ms)
        return original(directory, now_ms)

    monkeypatch.setattr(brain, "data_status", counted)
    for n in range(5):
        with client.websocket_connect("/v1/stream", headers=_ip(f"198.51.100.{20 + n}")) as ws:
            ws.receive_json()
    assert len(calls) == 1


def test_many_connect_disconnect_cycles_leave_no_slot(tmp_path: Path) -> None:
    """Recenzja dwóch procesów, D1: zwolnienie miejsca nie ginie, gdy zadanie połączenia jest
    anulowane po rozłączeniu (TestClient anuluje je zawsze)."""
    write_sample(tmp_path)
    client = _client(tmp_path, per_ip=1, total=1)
    app: Any = client.app
    for _ in range(50):
        with client.websocket_connect("/v1/stream", headers=_ip("203.0.113.60")) as ws:
            assert ws.receive_json()["type"] == "data-status"
    deadline = time.time() + 5
    while app.state.stream_slots.local.total and time.time() < deadline:
        time.sleep(0.05)
    assert app.state.stream_slots.local.total == 0


class _Down:
    """Valkey, który zawsze zawodzi; liczy wywołania (wyłącznik, recenzja D3)."""

    def __init__(self) -> None:
        self.calls = 0

    def eval(self, script: str, numkeys: int, *keys_and_args: str | int) -> object:
        self.calls += 1
        raise ConnectionError("brak Valkey")


def test_breaker_skips_valkey_after_failure_then_retries() -> None:
    now = [100.0]
    down = _Down()
    slots = stream_ws._SharedSlots(down, 2, clock=lambda: now[0])  # pyright: ignore[reportPrivateUsage]
    first = slots.take([("ip:203.0.113.70", 4)], 200, 60.0)
    assert first is not None
    assert first.member is None  # limity procesu
    assert down.calls == 1
    second = slots.take([("ip:203.0.113.70", 4)], 200, 60.0)
    assert second is not None
    assert down.calls == 1  # w oknie wyłącznika bez pytania Valkey
    assert slots.take([("ip:203.0.113.70", 4)], 200, 60.0) is None  # 4 / 2 procesy
    assert not slots.renew(first, 60.0)  # miejsce z awarii przy skonfigurowanym Valkey
    slots.give(first)
    assert down.calls == 1
    now[0] += stream_ws.BREAKER_S
    assert slots.take([("ip:203.0.113.70", 4)], 200, 60.0) is not None
    assert down.calls == 2


def test_local_slot_renews_without_valkey_configured() -> None:
    slots = stream_ws._SharedSlots(None, 1)  # pyright: ignore[reportPrivateUsage]
    lease = slots.take([("ip:203.0.113.71", 4)], 200, 60.0)
    assert lease is not None
    assert slots.renew(lease, 60.0)


def test_connection_on_outage_slot_ends_after_lease(tmp_path: Path) -> None:
    """Recenzja D2: połączenie na miejscu z czasu awarii Valkey nie trwa godzinę poza
    wspólnym licznikiem, tylko kończy się po dzierżawie (1013, klient łączy się ponownie)."""
    write_sample(tmp_path)
    app = create_app(reader(), clock=lambda: NOW, brain_status_dir=tmp_path)
    stream_ws.install(app.state, valkey=_Down(), workers=2, **{**FAST, "lease_s": 0.6})
    client = TestClient(app)
    started = time.time()
    with client.websocket_connect("/v1/stream", headers=_ip("203.0.113.72")) as ws:
        got, code = _drain(ws)
    assert code == stream_ws.CLOSE_BUSY
    assert got[0]["type"] == "data-status"
    assert 0.5 < time.time() - started < 5
