"""Cache statystyk sygnałów i własna pula wątków limitu odczytu (profil beta10 rozmowy 09,
25.12.2026: `settled_all()` + `type_infos` przy każdym żądaniu dawały 82,6% czasu api).

Sprawdza: wynik z cache jest równy liczonemu wprost; czytnik z bazy jest czytany raz na
`STATS_TTL_S`, także przy wielu równoczesnych żądaniach; zmiana konfiguracji albo czytnika
i upływ TTL czytają od nowa; czytnik bez bazy (atrapa) zawsze wprost; `ReadLimit` liczy
w osobnej puli wątków aplikacji.
"""

from __future__ import annotations

import threading
import time
from dataclasses import replace
from types import SimpleNamespace
from typing import Any, cast

import pytest
from api_data import clock, reader, signals
from fastapi import Request
from fastapi.testclient import TestClient
from test_api_chat import MemoryLimits

from goatcash.http_api import readlimit
from goatcash.http_api import signals as sig
from goatcash.http_api.app import create_app
from goatcash.http_api.auth import CLIENT_IP_HEADER
from goatcash.signals.api import InMemorySignalStore, StoredSignal, load_types


class DbLike:
    """Czytnik „z bazy” (ma `connection`) z licznikiem odczytów rozliczonych sygnałów."""

    def __init__(self, store: InMemorySignalStore, delay_s: float = 0.0) -> None:
        self.connection = object()
        self._store = store
        self._delay = delay_s
        self.reads = 0
        self._mu = threading.Lock()

    def settled_all(self) -> list[StoredSignal]:
        with self._mu:
            self.reads += 1
        time.sleep(self._delay)
        return self._store.settled_all()


def _request() -> Request:
    return cast(Request, SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace())))


def _stats(req: Request, cfg: Any, data: Any) -> Any:
    return sig.settled_stats(req, cfg, data)


def test_cached_result_equals_direct_computation() -> None:
    store = signals()
    cfg = load_types()
    data = DbLike(store)
    req = _request()
    settled, infos = _stats(req, cfg, data)
    assert settled == store.settled_all()
    assert settled  # dane testowe mają rozliczone sygnały (ETH, SOL)
    assert infos == sig.type_infos(cfg, store.settled_all())
    again = _stats(req, cfg, data)
    assert again == (settled, infos)
    assert data.reads == 1


def test_ttl_expiry_and_key_change_read_again(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = load_types()
    data = DbLike(signals())
    req = _request()
    _stats(req, cfg, data)
    _stats(req, cfg, data)
    assert data.reads == 1
    now = time.monotonic()
    monkeypatch.setattr(time, "monotonic", lambda: now + sig.STATS_TTL_S + 1)
    _stats(req, cfg, data)
    assert data.reads == 2  # po TTL
    other = DbLike(signals())
    _stats(req, cfg, other)
    assert other.reads == 1  # inny czytnik: własny odczyt, nie cudzy wynik
    _stats(req, replace(cfg), other)
    assert other.reads == 2  # inna konfiguracja typów (np. podmieniona w app.state)


def test_concurrent_requests_read_database_once() -> None:
    cfg = load_types()
    data = DbLike(signals(), delay_s=0.2)
    req = _request()
    out: list[Any] = []
    threads = [
        threading.Thread(target=lambda: out.append(_stats(req, cfg, data))) for _ in range(20)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert len(out) == 20
    assert data.reads == 1
    assert all(o == out[0] for o in out)


def test_reader_without_database_is_read_directly() -> None:
    store = signals()
    cfg = load_types()
    req = _request()
    _, before = _stats(req, cfg, store)
    store.rows.clear()  # atrapa: zmiana widoczna od razu (testy API bez bazy)
    settled, after = _stats(req, cfg, store)
    assert settled == []
    assert after == sig.type_infos(cfg, [])
    assert after != before


def test_read_limit_uses_own_thread_pool() -> None:
    app = create_app(reader(), signal_reader=signals(), clock=clock, ratelimit=MemoryLimits())
    client = TestClient(app)
    r = client.get("/v1/signals", headers={CLIENT_IP_HEADER: "203.0.113.7"})
    assert r.status_code == 200
    assert "ratelimit" in {k.lower() for k in r.headers}  # licznik zadziałał
    limiter = getattr(app.state, "readlimit_threads", None)
    assert limiter is not None
    assert limiter.total_tokens == readlimit.LIMITER_THREADS
