"""Miejsca WebSocket `/v1/stream` wspólne dla procesów api na prawdziwym Valkey (E15 N3, marker
`db`, `make api-db-test`; lokalnie bez Dockera: `GOATCASH_TEST_VALKEY_URL`).

Dwa procesy api (`uvicorn --workers 2`) to tu dwie aplikacje z tym samym Valkey:
- limit na adres i łączny obowiązuje sumarycznie dla obu, a miejsca wracają po rozłączeniu;
- skrypt zajęcia jest atomowy: z 20 równoległych prób przy limicie 5 przechodzi dokładnie 5;
- dzierżawa procesu, który padł (bez zwolnienia), wygasa po `lease_s`;
- połączenie odnawia dzierżawę, więc trwa dłużej niż `lease_s` i nadal się liczy; odnowienie po
  wygaśnięciu nie przywraca miejsca ponad limit (`XX`);
- Valkey niedostępny: limity w pamięci procesu podzielone przez liczbę procesów.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import pytest
import redis
from api_data import reader
from fastapi.testclient import TestClient
from test_api_brain import NOW, write_sample
from test_api_stream_ws import FAST, _closed_with, _drain, _ip  # pyright: ignore[reportPrivateUsage]
from testcontainers.community.redis import RedisContainer

from goatcash.http_api import stream_ws
from goatcash.http_api.app import create_app

pytestmark = pytest.mark.db

VALKEY_IMAGE = (
    "valkey/valkey:9.0.8-alpine"
    "@sha256:139d21c97b1a956e42e29b1e4ede4752a6ff52d1a0db9ef0ff4954a570f23976"
)


@pytest.fixture(scope="module")
def valkey_url() -> Iterator[str]:
    if url := os.environ.get("GOATCASH_TEST_VALKEY_URL"):
        yield url
        return
    with RedisContainer(VALKEY_IMAGE) as container:
        host = container.get_container_host_ip()
        yield f"redis://{host}:{container.get_exposed_port(6379)}/0"


@pytest.fixture
def valkey(valkey_url: str) -> Any:
    client = redis.Redis.from_url(valkey_url)  # pyright: ignore[reportUnknownMemberType]
    client.flushdb()  # pyright: ignore[reportUnknownMemberType]
    return client


def _process(directory: Path, client: Any, **limits: float) -> TestClient:
    """Jeden „proces” api: osobna aplikacja (osobne liczniki w pamięci), wspólny Valkey."""
    app = create_app(reader(), clock=lambda: NOW, brain_status_dir=directory)
    stream_ws.install(app.state, valkey=client, workers=2, **{**FAST, **limits})
    return TestClient(app)


def _members(client: Any, key: str) -> int:
    return int(client.zcard(stream_ws.SLOT_PREFIX + key))


def _wait_zero(client: Any, key: str) -> int:
    deadline = time.time() + 5
    while _members(client, key) and time.time() < deadline:
        time.sleep(0.05)
    return _members(client, key)


def test_limits_hold_across_two_processes_and_slots_return(tmp_path: Path, valkey: Any) -> None:
    write_sample(tmp_path)
    one = _process(tmp_path, valkey, per_ip=2, total=3)
    two = _process(tmp_path, valkey, per_ip=2, total=3)
    with (
        one.websocket_connect("/v1/stream", headers=_ip("203.0.113.9")) as a,
        two.websocket_connect("/v1/stream", headers=_ip("203.0.113.9")) as b,
    ):
        a.receive_json()
        b.receive_json()
        assert _members(valkey, "ip:203.0.113.9") == 2
        # trzecie połączenie z adresu odrzucone w obu procesach (w pamięci każdy ma tylko 1)
        for proc in (one, two):
            with proc.websocket_connect("/v1/stream", headers=_ip("203.0.113.9")) as c:
                assert _closed_with(c) == stream_ws.CLOSE_BUSY
        with two.websocket_connect("/v1/stream", headers=_ip("203.0.113.10")) as d:
            d.receive_json()
            assert _members(valkey, stream_ws.TOTAL_KEY) == 3
            with one.websocket_connect("/v1/stream", headers=_ip("203.0.113.11")) as e:
                assert _closed_with(e) == stream_ws.CLOSE_BUSY
    assert _wait_zero(valkey, stream_ws.TOTAL_KEY) == 0
    assert _members(valkey, "ip:203.0.113.9") == 0
    # nic nie poszło do liczników w pamięci procesu
    for proc in (one, two):
        app: Any = proc.app
        assert app.state.stream_slots.local.total == 0
    with one.websocket_connect("/v1/stream", headers=_ip("203.0.113.9")) as again:
        assert again.receive_json()["type"] == "data-status"


def test_ipv6_network_cap_across_processes(tmp_path: Path, valkey: Any) -> None:
    write_sample(tmp_path)
    one = _process(tmp_path, valkey, per_ip=1, per_net=2)
    two = _process(tmp_path, valkey, per_ip=1, per_net=2)
    with (
        one.websocket_connect("/v1/stream", headers=_ip("2001:db8:1:1::1")) as a,
        two.websocket_connect("/v1/stream", headers=_ip("2001:db8:1:2::1")) as b,
    ):
        a.receive_json()
        b.receive_json()
        with one.websocket_connect("/v1/stream", headers=_ip("2001:db8:1:3::1")) as c:
            assert _closed_with(c) == stream_ws.CLOSE_BUSY


def test_take_is_atomic_under_concurrency(valkey: Any) -> None:
    slots = stream_ws._SharedSlots(valkey, workers=2)  # pyright: ignore[reportPrivateUsage]
    results: list[object] = []
    lock = threading.Lock()
    barrier = threading.Barrier(20)

    def take(i: int) -> None:
        barrier.wait()
        lease = slots.take([(f"ip:198.51.100.{i}", 4)], 5, 30.0)
        with lock:
            results.append(lease)

    threads = [threading.Thread(target=take, args=(i,)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(r is not None for r in results) == 5
    assert _members(valkey, stream_ws.TOTAL_KEY) == 5


def test_lease_of_dead_process_expires(valkey: Any) -> None:
    dead = stream_ws._SharedSlots(valkey, workers=2)  # pyright: ignore[reportPrivateUsage]
    alive = stream_ws._SharedSlots(valkey, workers=2)  # pyright: ignore[reportPrivateUsage]
    keys = [("ip:192.0.2.1", 1)]
    assert dead.take(keys, 10, 0.4) is not None  # proces pada bez zwolnienia
    assert alive.take(keys, 10, 0.4) is None
    time.sleep(0.6)
    assert alive.take(keys, 10, 0.4) is not None
    assert 0 < int(valkey.pttl(stream_ws.SLOT_PREFIX + "ip:192.0.2.1")) <= 800


def test_renew_keeps_lease_and_does_not_revive_expired_one(valkey: Any) -> None:
    slots = stream_ws._SharedSlots(valkey, workers=2)  # pyright: ignore[reportPrivateUsage]
    other = stream_ws._SharedSlots(valkey, workers=2)  # pyright: ignore[reportPrivateUsage]
    keys = [("ip:192.0.2.2", 1)]
    lease = slots.take(keys, 10, 0.5)
    assert lease is not None
    for _ in range(4):  # 1,2 s, czyli ponad dwie dzierżawy
        time.sleep(0.3)
        slots.renew(lease, 0.5)
    assert other.take(keys, 10, 0.5) is None
    time.sleep(0.7)  # bez odnowienia: wygasła
    taken = other.take(keys, 10, 5.0)
    assert taken is not None
    slots.renew(lease, 0.5)  # spóźnione odnowienie nie dodaje drugiego miejsca
    assert _members(valkey, "ip:192.0.2.2") == 1
    slots.give(lease)  # zwolnienie cudzej już dzierżawy niczego nie zabiera
    assert _members(valkey, "ip:192.0.2.2") == 1


def test_connection_renews_lease_while_open(tmp_path: Path, valkey: Any) -> None:
    write_sample(tmp_path)
    proc = _process(tmp_path, valkey, lease_s=0.6)
    with proc.websocket_connect("/v1/stream", headers=_ip("203.0.113.20")) as ws:
        ws.receive_json()
        end = time.time() + 1.5  # 2,5 dzierżawy
        while time.time() < end:
            ws.receive_json()  # ping co 0,3 s
        assert _members(valkey, "ip:203.0.113.20") == 1
        blocked = _process(tmp_path, valkey, per_ip=1, lease_s=0.6)
        with blocked.websocket_connect("/v1/stream", headers=_ip("203.0.113.20")) as c:
            assert _closed_with(c) == stream_ws.CLOSE_BUSY
    assert _wait_zero(valkey, "ip:203.0.113.20") == 0


def test_valkey_down_falls_back_to_per_process_share(tmp_path: Path) -> None:
    """Bez Valkey każdy z 2 procesów ma połowę limitów: suma nie przekracza limitu."""
    write_sample(tmp_path)
    down = cast(
        Any,
        redis.Redis(host="127.0.0.1", port=1, socket_timeout=0.2, socket_connect_timeout=0.2),
    )
    proc = _process(tmp_path, down, per_ip=4, total=200)
    with (
        proc.websocket_connect("/v1/stream", headers=_ip("203.0.113.30")) as a,
        proc.websocket_connect("/v1/stream", headers=_ip("203.0.113.30")) as b,
    ):
        a.receive_json()
        b.receive_json()
        with proc.websocket_connect("/v1/stream", headers=_ip("203.0.113.30")) as c:
            assert _closed_with(c) == stream_ws.CLOSE_BUSY
    app: Any = proc.app
    deadline = time.time() + 5
    while app.state.stream_slots.local.total and time.time() < deadline:
        time.sleep(0.05)
    assert app.state.stream_slots.local.total == 0


def test_lost_lease_closes_open_connection(tmp_path: Path, valkey: Any) -> None:
    """Recenzja D2: dzierżawa utracona w trakcie (wygaśnięcie, utrata danych Valkey) kończy
    połączenie kodem 1013 po `lease_s`, zamiast trwać poza licznikiem."""
    write_sample(tmp_path)
    proc = _process(tmp_path, valkey, lease_s=0.6)
    with proc.websocket_connect("/v1/stream", headers=_ip("203.0.113.40")) as ws:
        ws.receive_json()
        valkey.flushdb()
        started = time.time()
        _, code = _drain(ws)
    assert code == stream_ws.CLOSE_BUSY
    assert time.time() - started < 5


def test_many_cycles_leave_no_valkey_slot(tmp_path: Path, valkey: Any) -> None:
    write_sample(tmp_path)
    proc = _process(tmp_path, valkey, per_ip=1)
    for _ in range(30):
        with proc.websocket_connect("/v1/stream", headers=_ip("203.0.113.41")) as ws:
            assert ws.receive_json()["type"] == "data-status"
        # zwolnienie w Valkey kończy się w wątku chwilę po rozłączeniu (limit 1 na adres)
        assert _wait_zero(valkey, "ip:203.0.113.41") == 0
    assert _wait_zero(valkey, stream_ws.TOTAL_KEY) == 0


def test_env_app_uses_shared_valkey_slots(
    valkey_url: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Podpięcie produkcyjne: aplikacja z env używa klienta limitów zapytań (krótki limit
    czasu, bez ponowień) także dla miejsc strumienia i liczby procesów z WEB_CONCURRENCY."""
    for name in ("GOATCASH_DATABASE_URL", "GOATCASH_SOLANA_RPC_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GOATCASH_VALKEY_URL", valkey_url)
    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    monkeypatch.setenv("GOATCASH_STREAM_STATUS_DIR", str(tmp_path))
    app: Any = create_app()
    slots = app.state.stream_slots
    assert slots._client is app.state.ratelimit  # pyright: ignore[reportPrivateUsage]
    assert slots._workers == 2  # pyright: ignore[reportPrivateUsage]
    lease = slots.take([("ip:203.0.113.42", 4)], 200, 30.0)
    assert lease is not None
    assert lease.member is not None
    slots.give(lease)
