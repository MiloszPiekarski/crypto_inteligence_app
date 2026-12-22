"""Klient RPC: budżet kredytów (≤ 80% planu), limit zapytań, ponowienia, klucz poza logami."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from goatcash.onchain._impl.rpc import (
    CREDITS,
    KEYED_URL_ENV,
    Budget,
    BudgetExceededError,
    RateLimiter,
    RpcError,
    RpcUnavailableError,
    ScanBudget,
    SolanaRpc,
    TransportError,
    transport_from_env,
)


class Script:
    def __init__(self, replies: list[Any]) -> None:
        self.replies = replies
        self.payloads: list[dict[str, Any]] = []

    async def post(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.payloads.append(payload)
        r = self.replies.pop(0)
        if isinstance(r, BaseException):
            raise r
        return r


async def nosleep(_: float) -> None:
    return None


def test_budget_cap_is_80_percent_of_free_plan() -> None:
    b = Budget()
    assert b.cap == 800_000
    b.used_this_month = 800_000 - 1
    b.charge("getAccountInfo")
    with pytest.raises(BudgetExceededError):
        b.charge("getAccountInfo")
    assert b.share_used == pytest.approx(0.8)


def test_scan_budget() -> None:
    s = ScanBudget(max_credits=20)
    s.charge(10, "getTransaction")
    s.charge(10, "getTransaction")
    with pytest.raises(BudgetExceededError):
        s.charge(1, "getAccountInfo")


def test_rpc_error_is_not_retried_and_server_errors_are() -> None:
    t = Script([{"error": {"code": -32602, "message": "zły parametr"}}])
    with pytest.raises(RpcError):
        asyncio.run(SolanaRpc(t, sleep=nosleep).call("getAccountInfo", ["x"]))
    t2 = Script([TransportError("5xx"), {"error": {"code": 429, "message": "x"}}, {"result": 7}])
    rpc = SolanaRpc(t2, sleep=nosleep)
    assert asyncio.run(rpc.call("getSlot", [])) == 7
    assert rpc.retries == 2
    t3 = Script([TransportError("x")] * 4)
    with pytest.raises(RpcUnavailableError):
        asyncio.run(SolanaRpc(t3, sleep=nosleep).call("getSlot", []))


def test_credits_are_charged_once_per_call_not_per_retry() -> None:
    t = Script([TransportError("x"), {"result": 1}])
    budget = Budget()
    asyncio.run(SolanaRpc(t, budget=budget, sleep=nosleep).call("getTransaction", ["s"]))
    assert budget.used_this_month == CREDITS["getTransaction"]


def test_rate_limiter_spacing() -> None:
    now = [0.0]
    waits: list[float] = []

    async def sleep(d: float) -> None:
        waits.append(d)
        now[0] += d

    lim = RateLimiter(8, clock=lambda: now[0], sleep=sleep)

    async def go() -> None:
        for _ in range(9):
            await lim.acquire()

    asyncio.run(go())
    assert now[0] == pytest.approx(1.0)  # 9 zapytań przy 8/s = 1 s
    assert all(w == pytest.approx(0.125) for w in waits)


def test_keyed_url_from_env_only_https_and_hidden() -> None:
    assert transport_from_env({}) is None
    with pytest.raises(ValueError, match="https"):
        transport_from_env({KEYED_URL_ENV: "http://x"})
    t = transport_from_env({KEYED_URL_ENV: "https://rpc.example/?api-key=SEKRET"})
    assert t is not None
    assert "SEKRET" not in repr(t)
