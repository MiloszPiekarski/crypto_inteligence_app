"""Kilka procesów api (`uvicorn --workers`, `WEB_CONCURRENCY`; E15 N3, 28.12.2026).

Limity trzymane w pamięci procesu dzielą się przez liczbę procesów, żeby ich suma po procesach
nie przekraczała limitu: backtesty synchroniczne, skaner onchain, zapasowe limity strumienia
(bez Valkey). Aplikacja z czytnikami z testów zawsze liczy się jako jeden proces.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from api_data import reader

from goatcash.http_api import backtests, onchain
from goatcash.http_api.app import api_workers, create_app
from goatcash.onchain.api import ScanService

ENV = ("GOATCASH_DATABASE_URL", "GOATCASH_VALKEY_URL", "GOATCASH_SOLANA_RPC_URL")


@pytest.mark.parametrize(
    ("value", "expected"), [(None, 1), ("2", 2), ("4", 4), ("0", 1), ("-3", 1), ("dwa", 1)]
)
def test_api_workers_from_web_concurrency(
    monkeypatch: pytest.MonkeyPatch, value: str | None, expected: int
) -> None:
    if value is None:
        monkeypatch.delenv("WEB_CONCURRENCY", raising=False)
    else:
        monkeypatch.setenv("WEB_CONCURRENCY", value)
    assert api_workers() == expected


def _env_app(monkeypatch: pytest.MonkeyPatch, workers: str) -> Any:
    for name in ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("WEB_CONCURRENCY", workers)
    return create_app()


def test_two_processes_split_backtests_and_stream_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _env_app(monkeypatch, "2")
    assert app.state.api_workers == 2
    slots = app.state.backtest_slots
    assert slots.acquire(blocking=False)
    assert not slots.acquire(blocking=False)  # 2 łącznie = 1 na proces
    slots.release()
    shared = app.state.stream_slots
    assert shared._workers == 2  # pyright: ignore[reportPrivateUsage]
    local = shared.take([("ip:203.0.113.1", 4)], 200, 60.0)  # bez Valkey: limity procesu
    second = shared.take([("ip:203.0.113.1", 4)], 200, 60.0)
    assert local is not None
    assert second is not None
    assert shared.take([("ip:203.0.113.1", 4)], 200, 60.0) is None  # 4 / 2 procesy


def test_one_process_keeps_full_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _env_app(monkeypatch, "1")
    slots = app.state.backtest_slots
    for _ in range(backtests.MAX_CONCURRENT):
        assert slots.acquire(blocking=False)
    assert not slots.acquire(blocking=False)


def test_test_readers_mean_one_process(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    app: Any = create_app(reader())
    assert app.state.api_workers == 1
    assert app.state.stream_slots._workers == 1  # pyright: ignore[reportPrivateUsage]


def test_onchain_limits_split_per_process(monkeypatch: pytest.MonkeyPatch) -> None:
    full = ScanService(scanner=None)
    for workers, divisor in ((1, 1), (2, 2)):
        monkeypatch.setattr(onchain, "service_from_env", lambda: ScanService(scanner=None))
        request: Any = SimpleNamespace(
            app=SimpleNamespace(state=SimpleNamespace(api_workers=workers))
        )
        service = onchain._service(request)  # pyright: ignore[reportPrivateUsage]
        assert service.max_concurrent == full.max_concurrent // divisor
        assert service.max_waiting == full.max_waiting // divisor
        assert service.daily_per_account == full.daily_per_account // divisor
        assert service.daily_global == full.daily_global // divisor
        assert onchain._service(request) is service  # pyright: ignore[reportPrivateUsage]
