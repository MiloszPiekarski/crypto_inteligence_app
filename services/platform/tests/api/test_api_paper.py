"""Konta papierowe w API (Mózg AI BA7): wstęp po kosztach ×2, stan = backtest od włączenia,
dane tylko właściciela. Cudze i nieistniejące konta sprawdza też `idor_violations`
w `test_api_account.py` (każda operacja z `strategy_id`)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import auth_data as ad
import pytest
from api_data import QUOTE, START_MS, backtest_data, refs

from goatcash.backtest.api import BuyAndHold, Rsi, run_backtest
from goatcash.features.api import Pair
from goatcash.http_api import paper
from goatcash.http_api.schemas import BACKTEST_MAX_DAYS, BacktestRequest
from goatcash.marketdata.api import HOUR_MS
from goatcash.users.api import MAX_STRATEGIES

KEYS = ad.Keys("k1")
A = ad.bearer(ad.token(KEYS, ad.ALICE))
B = ad.bearer(ad.token(KEYS, ad.BOB))
T0 = datetime.fromtimestamp(START_MS / 1000, UTC)
CLOSES = [float(r.close) for r in refs() if r.base == "BTC"]
PAPER = "/v1/me/paper-accounts"


@pytest.fixture
def client() -> ad.Api:
    api = ad.Api(ad.app(ad.JwksSource([KEYS])))
    at(api, 24 * 4)
    return api


def at(api: ad.Api, hour: int, minute: int = 5) -> None:
    api.app.state.clock = lambda: T0 + timedelta(hours=hour, minutes=minute)


def rising(up: bool, last: int = 96) -> tuple[int, int]:
    """Zakres godzin, w którym BTC najbardziej urósł (albo spadł)."""
    sign = 1 if up else -1
    pairs = [(i, j) for i in range(1, last - 1) for j in range(i + 1, last)]
    i, j = max(pairs, key=lambda p: sign * CLOSES[p[1] - 1] / CLOSES[p[0] - 1])
    return i, j


def body(hours: tuple[int, int] | None = None, **over: Any) -> dict[str, Any]:
    i, j = hours or rising(up=True)
    request: dict[str, Any] = {
        "asset_id": str(ad.ASSETS[0]),
        "start": (T0 + timedelta(hours=i)).isoformat(),
        "end": (T0 + timedelta(hours=j)).isoformat(),
        "strategy": {"type": "buy_and_hold"},
    }
    return {"name": "Mój pomysł", "request": request | over}


def create(api: ad.Api, **over: Any) -> dict[str, Any]:
    r = api.post(PAPER, json=body(**over), headers=A)
    assert r.status_code == 201, r.text
    return r.json()


def state(api: ad.Api, account: dict[str, Any], who: dict[str, str] = A) -> Any:
    return api.get(f"/v1/me/strategies/{account['id']}/paper", headers=who)


def test_account_starts_with_the_next_hour_and_no_past_trades(client: ad.Api) -> None:
    got = create(client)
    assert got["started_at"] == got["until"] == "2026-01-09T01:00:00Z"
    assert (got["orders"], got["pending"], got["curve"], got["position"]) == ([], [], [], 0.0)
    assert got["equity"] == got["equity_double_costs"] == got["initial_capital"] == 10_000
    assert got["label"] == "wirtualne, bez dowodu przewagi"
    assert "nie jest porad" in got["disclaimer"]
    passed = got["backtest"]
    assert passed["trades"] == 1
    assert passed["final_capital"] > passed["final_capital_double_costs"] > 10_000
    # o pełnej godzinie decyzja jest znana, cena jeszcze nie
    at(client, 24 * 4 + 1)
    (order,) = state(client, got).json()["pending"]
    assert order == {
        "ts": "2026-01-09T01:00:00Z",
        "action": "buy",
        "opens": True,
        "quantity": None,
        "price": None,
        "fill": None,
        "reason": "entry",
    }


def test_account_is_the_backtest_since_the_start(client: ad.Api) -> None:
    """Wszystkie bloki strategii i koszty przechodzą przez zapis i dają te same zlecenia."""
    plan: dict[str, Any] = {
        "strategy": {"type": "rsi", "period": 3, "direction": "long_short"},
        "exits": {"stop_loss": 0.02, "max_hold_hours": 9},
        "sizing": {"type": "fixed_fraction", "fraction": 0.5},
        "limits": {"max_exposure": 0.4},
        "costs": {"taker_fee": 0.0004, "slippage": 0.0},
        "initial_capital": 5_000.0,
    }
    found = None
    for i, j in ((a, b) for a in range(10, 60, 5) for b in range(95, 30, -5) if b > a + 10):
        r = client.post(PAPER, json=body((i, j), **plan), headers=A)
        if r.status_code == 201:
            found = r.json()
            break
        assert r.status_code == 422
    assert found is not None
    end = 24 * 9
    at(client, end)
    got = state(client, found).json()
    start_ms = START_MS + 97 * HOUR_MS
    asked = BacktestRequest.model_validate(body(**plan)["request"])
    run = run_backtest(
        backtest_data().candles(since_ms=0),
        Pair("BTC", QUOTE),
        start_ms=start_ms,
        end_ms=START_MS + end * HOUR_MS,
        strategy=asked.strategy,
        costs=asked.costs,
        initial_capital=5_000.0,
        exits=asked.exits,
        sizing=asked.sizing,
        limits=asked.limits,
    ).run
    assert isinstance(asked.strategy, Rsi)
    assert got["equity"] == run.final_capital
    entries = [o for o in got["orders"] if o["opens"]]
    assert [(o["price"], o["fill"], o["quantity"]) for o in entries] == [
        (t.entry_price, t.entry_fill, t.quantity) for t in run.trades
    ]
    assert len(entries) > 3
    assert got["orders_total"] == len(got["orders"])
    assert got["curve"][-1]["equity"] == run.final_capital
    assert got["curve"][-1]["ts"] == got["until"] == "2026-01-14T00:00:00Z"


def test_panel_sends_back_the_backtest_result(client: ad.Api) -> None:
    """Panel wysyła konfigurację z odpowiedzi backtestu (`NaKontoPapierowe.tsx`): API ją
    przyjmuje i wstęp liczy z tym samym wynikiem, także ze SL w strategii."""
    for strategy in (
        {"type": "buy_and_hold"},
        {"type": "ema_cross", "fast": 2, "slow": 5, "stop_loss": 0.05},
    ):
        request = body((2, 95), strategy=strategy)["request"]
        result = client.post("/v1/backtests", json=request).json()
        blocks = ("strategy", "costs", "initial_capital", "exits", "sizing", "limits")
        again = {k: result[k] for k in ("start", "end", *blocks)}
        r = client.post(
            PAPER,
            json={"name": "x", "request": {"asset_id": result["asset"]["id"], **again}},
            headers=A,
        )
        final = result["result"]["final_capital"]
        if r.status_code == 201:
            assert r.json()["backtest"]["final_capital"] == final
        else:
            assert r.status_code == 422
            assert f"→ {final:.2f}" in r.json()["detail"]


def test_losing_idea_is_refused_and_not_saved(client: ad.Api) -> None:
    r = client.post(PAPER, json=body(rising(up=False)), headers=A)
    assert r.status_code == 422
    assert "strategia straciła w backteście" in r.json()["detail"]
    dear = {"taker_fee": 0.01, "slippage": 0.0}
    gains = {
        (i, j): CLOSES[j - 1] / CLOSES[i - 1]
        for i in range(1, 90)
        for j in range(i + 1, 96)
        if 1.025 < CLOSES[j - 1] / CLOSES[i - 1] < 1.035
    }
    r = client.post(PAPER, json=body(next(iter(gains)), costs=dear), headers=A)
    assert r.status_code == 422
    assert "zysk znika przy podwojonych kosztach" in r.json()["detail"]
    assert client.get("/v1/me/strategies", headers=A).json() == {"items": []}


@pytest.mark.parametrize(
    ("over", "status"),
    [
        ({"strategy": {"type": "rebalance"}}, 422),
        ({"asset_id": str(uuid4())}, 404),
        ({"end": (T0 + timedelta(hours=97)).isoformat()}, 422),
        ({"started_at": "2020-01-01T00:00:00Z"}, 422),
    ],
)
def test_bad_requests(client: ad.Api, over: dict[str, Any], status: int) -> None:
    assert client.post(PAPER, json=body(**over), headers=A).status_code == status


def test_only_the_owner_sees_the_account(client: ad.Api) -> None:
    got = create(client)
    assert state(client, got).status_code == 200
    assert state(client, got, B).status_code == 404
    assert client.get(f"/v1/me/strategies/{got['id']}/paper").status_code == 401
    assert client.post(PAPER, json=body()).status_code == 401
    assert client.get("/v1/me/strategies", headers=B).json() == {"items": []}


def test_account_is_a_saved_strategy(client: ad.Api) -> None:
    """Widać je na liście, zmiana strategii kończy konto, usunięcie usuwa jedno i drugie."""
    got = create(client)
    path = f"/v1/me/strategies/{got['id']}"
    (item,) = client.get("/v1/me/strategies", headers=A).json()["items"]
    assert (item["id"], item["paper"]["started_at"]) == (got["id"], got["started_at"])
    # kopia danych konta w panelu bierze tę listę, więc zapis jest tu cały
    assert item["paper"]["asset_id"] == got["asset"]["id"]
    assert item["paper"]["backtest"] == got["backtest"]
    r = client.put(path, json=ad.strategy_body(), headers=A)
    assert r.json()["paper"] is None
    assert state(client, got).status_code == 404
    other = create(client)
    assert client.delete(f"/v1/me/strategies/{other['id']}", headers=A).status_code == 204
    assert state(client, other).status_code == 404


def test_saved_strategy_cannot_smuggle_an_account(client: ad.Api) -> None:
    """Konto z wymyśloną datą startu nie przejdzie przez zwykły zapis strategii."""
    smuggled = ad.strategy_body() | {"paper": {"started_at": "2020-01-01T00:00:00Z"}}
    assert client.post("/v1/me/strategies", json=smuggled, headers=A).status_code == 422


def test_strategy_limit_covers_paper_accounts(client: ad.Api) -> None:
    for _ in range(MAX_STRATEGIES):
        assert (
            client.post("/v1/me/strategies", json=ad.strategy_body(), headers=A).status_code == 201
        )
    assert client.post(PAPER, json=body(), headers=A).status_code == 409


def test_old_account_stops_at_the_longest_backtest(
    client: ad.Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert BACKTEST_MAX_DAYS > 365
    got = create(client)
    monkeypatch.setattr(paper, "BACKTEST_MAX_DAYS", 1)
    at(client, 24 * 9)
    assert state(client, got).json()["until"] == "2026-01-10T01:00:00Z"


def test_unreadable_record_is_not_a_server_error(client: ad.Api) -> None:
    saved = client.app.state.accounts.create_strategy(
        ad.ALICE,
        "stara",
        {"strategy": BuyAndHold().model_dump(), "costs": {}, "paper": {"started_at": None}},
    )
    assert state(client, {"id": saved.public_id}).status_code == 404
    assert client.get("/v1/me/strategies", headers=A).status_code == 200


def test_busy_server_and_no_data(client: ad.Api) -> None:
    got = create(client)
    slots = client.app.state.backtest_slots
    assert slots.acquire(blocking=False)
    assert slots.acquire(blocking=False)
    busy = state(client, got)
    assert (busy.status_code, busy.headers["Retry-After"]) == (503, "10")
    slots.release()
    slots.release()
    client.app.state.backtests = None
    assert state(client, got).status_code == 503
