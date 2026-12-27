"""Dowód dla wpisu ZAP 40018 (SQL Injection) na `POST /v1/backtests` w
`tests/zap/falszywe-alarmy.json` (E15, `docs/bezpieczenstwo/zap.md`).

Pełny skan stagingu 25.12.2026 zgłosił SQL Injection na tym adresie z dowodem w postaci
odpowiedzi 429 (limit backtestów na godzinę). Ten test pokazuje, że ładunek SQL w dowolnym
polu ciała (także zagnieżdżonym w strategii, kosztach i wyjściach) albo jako dodatkowe pole
kończy się 422 przed jakimkolwiek odczytem danych, a poprawne ciało daje 200: wejście nie
dociera do zapytań jako tekst. Zapytania czytników są parametryzowane (`%(nazwa)s`).
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest
from api_data import START_MS, backtest_data, clock, reader
from fastapi.testclient import TestClient
from httpx import Response

from goatcash.http_api.app import create_app
from goatcash.marketdata.api import asset_public_id

DAY = timedelta(days=1)
T0 = datetime.fromtimestamp(START_MS / 1000, UTC)


class CountingData:
    """Dane backtestu, które liczą odczyty (dowód: 422 zapada przed odczytem danych)."""

    def __init__(self) -> None:
        self.inner = backtest_data()
        self.reads = 0

    def __getattr__(self, name: str) -> Any:
        self.reads += 1
        return getattr(self.inner, name)


DATA = CountingData()
client = TestClient(
    create_app(reader(), backtest_data=cast(Any, DATA), clock=clock),
    raise_server_exceptions=False,
)
# Ładunki z reguł ZAP 40018 i 40022 (logiczne, UNION, czasowe PostgreSQL, komentarz).
PAYLOADS = [
    "' OR '1'='1",
    '" OR "1"="1',
    "1 AND 1=1 -- ",
    "1 AND 1=2 -- ",
    "' UNION ALL SELECT NULL--",
    "'; SELECT pg_sleep(15)--",
    "1) OR (1=1",
]
BASE: dict[str, Any] = {
    "asset_id": str(asset_public_id("BTC")),
    "start": (T0 + DAY).isoformat(),
    "end": (T0 + 9 * DAY).isoformat(),
    "costs": {"taker_fee": 0.001, "slippage": 0.0005},
    "initial_capital": 10_000.0,
}
# Wszystkie pola schematu `BacktestRequest` (recenzja E15-pr4, R3): wyjścia, wielkość pozycji,
# limity, kierunek i warianty strategii.
BODIES: list[dict[str, Any]] = [
    BASE
    | {
        "strategy": {"type": "ema_cross", "fast": 12, "slow": 26, "direction": "long"},
        "exits": {
            "stop_loss": 0.05,
            "take_profit": 0.1,
            "trailing_stop": 0.03,
            "max_hold_hours": 48,
        },
        "sizing": {"type": "fixed_fraction", "fraction": 0.5},
        "limits": {"max_exposure": 0.8, "max_drawdown_stop": 0.3},
    },
    BASE | {"strategy": {"type": "rsi", "direction": "long"}},
    BASE
    | {
        "strategy": {"type": "buy_and_hold"},
        "sizing": {"type": "volatility_target", "target_volatility": 0.5, "lookback": 168},
    },
]


def post(body: object) -> Response:
    return cast(Response, client.post("/v1/backtests", json=body))  # pyright: ignore[reportUnknownMemberType]


def leaves(node: Any, path: tuple[str, ...] = ()) -> Iterator[tuple[str, ...]]:
    if isinstance(node, dict):
        for key, value in cast(dict[str, Any], node).items():
            yield from leaves(value, (*path, key))
    else:
        yield path


def replaced(node: Any, path: tuple[str, ...], value: object) -> Any:
    if not path:
        return value
    out = dict(cast(dict[str, Any], node))
    out[path[0]] = replaced(out[path[0]], path[1:], value)
    return out


@pytest.mark.parametrize("body", BODIES, ids=lambda b: str(b["strategy"]["type"]))
def test_valid_body_is_accepted(body: dict[str, Any]) -> None:
    response = post(body)
    assert response.status_code == 200, response.text


CASES = [
    (n, path, mode, payload)
    for n, body in enumerate(BODIES)
    for path in leaves(body)
    for payload in PAYLOADS
    for mode in ("zamiast", "doklejony")
]


@pytest.mark.parametrize(("n", "path", "mode", "payload"), CASES, ids=lambda v: str(v)[:30])
def test_sql_payload_in_any_field_is_rejected(
    n: int, path: tuple[str, ...], mode: str, payload: str
) -> None:
    body = BODIES[n]
    original: Any = body
    for key in path:
        original = original[key]
    value = payload if mode == "zamiast" else f"{original}{payload}"
    before = DATA.reads
    response = post(replaced(body, path, value))
    assert response.status_code == 422, (path, mode, response.text)
    assert DATA.reads == before, "odczyt danych przed odrzuceniem ciała"


@pytest.mark.parametrize("payload", PAYLOADS)
def test_sql_payload_as_extra_field_is_rejected(payload: str) -> None:
    body = BODIES[0]
    before = DATA.reads
    assert post(body | {"id": payload}).status_code == 422
    for part in ("strategy", "exits", "sizing", "limits", "costs"):
        assert post(replaced(body, (part,), body[part] | {"filter": payload})).status_code == 422
    assert DATA.reads == before


def test_counting_data_sees_reads_of_valid_request() -> None:
    before = DATA.reads
    assert post(BODIES[0]).status_code == 200
    assert DATA.reads > before
