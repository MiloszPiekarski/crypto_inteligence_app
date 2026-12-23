"""Pełny DSL w API backtestu (E11, bramka G11; rozmowa 06; cel `make backtest-dsl-api-test`).

- `POST /v1/backtests` z blokami `exits`, `sizing`, `limits` = silnik na tych samych danych;
  niespójne bloki: 422 z opisem (nie 500);
- `GET /v1/strategies/templates`: każdy szablon jest poprawnym ciałem i daje wynik 200;
- wyniki per reżim: godziny sumują się do świec testu, zwroty złożone = krzywa kapitału;
- `POST /v1/backtests/csv`: wszystkie transakcje (bez limitu listy JSON) albo krzywa kapitału;
- cache: identyczne zapytanie nie liczy symulacji drugi raz, wynik ten sam;
- fuzzing DSL (Hypothesis): losowe, także błędne konfiguracje → 200 albo 422 z czytelnym
  opisem, nigdy 500 (tabela „Testy” karty E11, „Walidacja DSL”).
"""

from __future__ import annotations

import csv
import io
import math
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest
from api_data import START_MS, backtest_data, clock, reader
from fastapi.testclient import TestClient
from httpx import Response
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from goatcash.backtest.api import (
    EQUITY_COLUMNS,
    TEMPLATES,
    TRADE_COLUMNS,
    EmaCross,
    Exits,
    FixedFraction,
    Limits,
    ResultCache,
    Rsi,
    data_start_ms,
    regime_report,
    run_backtest,
)
from goatcash.features.api import Pair
from goatcash.http_api import backtests
from goatcash.http_api.app import create_app
from goatcash.marketdata.api import HOUR_MS, asset_public_id

DAY = timedelta(days=1)
T0 = datetime.fromtimestamp(START_MS / 1000, UTC)
BTC = str(asset_public_id("BTC"))
APP = create_app(reader(), backtest_data=backtest_data(), clock=clock)
client = TestClient(APP, raise_server_exceptions=False)


def post(body: object, path: str = "/v1/backtests", **kw: Any) -> Response:
    return cast(Response, client.post(path, json=body, **kw))  # pyright: ignore[reportUnknownMemberType]


def body(**over: object) -> dict[str, object]:
    base: dict[str, object] = {
        "asset_id": BTC,
        "start": (T0 + DAY).isoformat(),
        "end": (T0 + 9 * DAY).isoformat(),
        "strategy": {"type": "buy_and_hold"},
    }
    return base | over


START, END = START_MS + 24 * HOUR_MS, START_MS + 9 * 24 * HOUR_MS
QUOTE = "USDT"


def engine(**kw: Any):
    data = backtest_data()
    return run_backtest(
        data.candles(since_ms=data_start_ms(kw["strategy"], START, kw.get("sizing"))),
        Pair("BTC", QUOTE),
        start_ms=START,
        end_ms=END,
        **kw,
    )


def test_dsl_blocks_equal_engine() -> None:
    req = body(
        strategy={"type": "rsi", "period": 5, "oversold": 40, "overbought": 60,
                  "direction": "long_short"},
        exits={"stop_loss": 0.01, "trailing_stop": 0.02, "max_hold_hours": 10},
        sizing={"type": "fixed_fraction", "fraction": 0.7},
        limits={"max_exposure": 0.6},
    )  # fmt: skip
    r = post(req)
    assert r.status_code == 200, r.text
    got = r.json()
    res = engine(
        strategy=Rsi(period=5, oversold=40, overbought=60, direction="long_short"),
        exits=Exits(stop_loss=0.01, trailing_stop=0.02, max_hold_hours=10),
        sizing=FixedFraction(fraction=0.7),
        limits=Limits(max_exposure=0.6),
    )
    assert res.run.trades
    assert got["result"]["final_capital"] == res.run.final_capital
    assert [(t["side"], t["exit_reason"]) for t in got["result"]["trades"]] == [
        (t.side, t.exit_reason) for t in res.run.trades
    ]
    assert {t.side for t in res.run.trades} == {"long", "short"}
    assert got["exits"] == {"stop_loss": 0.01, "take_profit": None, "trailing_stop": 0.02,
                            "max_hold_hours": 10}  # fmt: skip
    assert got["sizing"] == {"type": "fixed_fraction", "fraction": 0.7}
    assert got["limits"] == {"max_exposure": 0.6, "max_drawdown_stop": None}
    assert any("bez fundingu" in n for n in got["notes"])


@pytest.mark.parametrize(
    ("over", "message"),
    [
        ({"strategy": {"type": "rebalance"}, "exits": {"stop_loss": 0.1}}, "rebalans"),
        ({"sizing": {"type": "fixed_risk"}}, "wymaga stałego SL"),
        ({"strategy": {"type": "ema_cross", "stop_loss": 0.1}, "exits": {"take_profit": 0.1}},
         "w jednym miejscu"),
        ({"strategy": {"type": "rsi", "direction": "short"}, "exits": {"take_profit": 2}},
         "TP pozycji krótkiej"),
        ({"limits": {"max_exposure": 1.5}}, "max_exposure"),
        ({"sizing": {"type": "kelly"}}, "sizing"),
    ],
)  # fmt: skip
def test_inconsistent_plan_is_422(over: dict[str, object], message: str) -> None:
    r = post(body(**over))
    assert r.status_code == 422
    assert message in r.json()["detail"]


def test_templates_are_valid_and_run() -> None:
    r = cast(Response, client.get("/v1/strategies/templates"))  # pyright: ignore[reportUnknownMemberType]
    assert r.status_code == 200
    got = r.json()
    assert got["disclaimer"]
    items = got["templates"]
    assert [t["id"] for t in items] == [t.id for t in TEMPLATES]
    assert len({t["id"] for t in items}) == len(items)
    refs = {t["strategy"]["type"] for t in items if t["reference"]}
    assert sum(t["reference"] for t in items) == 5
    assert refs == {"buy_and_hold", "ema_cross", "rsi", "rebalance"}
    for t in items:
        req = body(strategy=t["strategy"], exits=t["exits"], sizing=t["sizing"], limits=t["limits"])
        res = post(req)
        assert res.status_code == 200, (t["id"], res.text)


def test_regimes_sum_to_bars_and_match_curve() -> None:
    got = post(body(strategy={"type": "ema_cross", "fast": 3, "slow": 8})).json()
    regimes = got["regimes"]
    assert sum(r["hours"] for r in regimes) == got["coverage"]["bars"]
    res = engine(strategy=EmaCross(fast=3, slow=8))
    rep = regime_report(res)
    assert [r["regime"] for r in regimes] == [r.regime for r in rep]
    # iloczyn zwrotów reżimów = zwrot całkowity (każda godzina w dokładnie jednym reżimie)
    total = math.prod(1 + r["strategy_return"] for r in regimes) - 1
    assert total == pytest.approx(got["result"]["metrics"]["total_return"], rel=1e-9, abs=1e-12)
    bench = math.prod(1 + r["benchmark_return"] for r in regimes) - 1
    assert bench == pytest.approx(got["benchmark"]["metrics"]["total_return"], rel=1e-9, abs=1e-12)
    assert sum(r["trades"] for r in regimes) == got["result"]["metrics"]["trades"]


def test_csv_export_trades_and_equity() -> None:
    req = body(strategy={"type": "ema_cross", "fast": 3, "slow": 8})
    r = post(req, "/v1/backtests/csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "backtest-btc-trades.csv" in r.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(r.text)))
    assert tuple(rows[0]) == TRADE_COLUMNS
    js = post(req).json()
    assert len(rows) - 1 == js["result"]["metrics"]["trades"]
    assert [float(x[11]) for x in rows[1:]] == [t["pnl"] for t in js["result"]["trades"]]
    r = post(req, "/v1/backtests/csv", params={"table": "equity"})
    rows = list(csv.reader(io.StringIO(r.text)))
    assert tuple(rows[0]) == EQUITY_COLUMNS
    assert [float(x[1]) for x in rows[1:]] == [p["equity"] for p in js["result"]["equity"]]
    assert post(req, "/v1/backtests/csv", params={"table": "x"}).status_code == 422
    assert post(body(start="x"), "/v1/backtests/csv").status_code == 422


def test_identical_request_uses_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    cache = ResultCache()
    monkeypatch.setattr(backtests, "RESULTS", cache)
    req = body(strategy={"type": "ema_cross", "fast": 3, "slow": 8})
    a = post(req).json()
    assert cache.hits == 0
    b = post(req).json()
    assert cache.hits == 1
    assert a == b
    post(body(strategy={"type": "ema_cross", "fast": 3, "slow": 9}))
    assert cache.hits == 1  # inna konfiguracja: nowy klucz


def test_cache_key_changes_with_data_and_code() -> None:
    from goatcash.backtest.api import AssessmentPoint, Candle, cache_key  # noqa: PLC0415

    c = [Candle(0, 1, 2, 0.5, 1.5, 10)]
    base = cache_key(("x",), c, [])
    assert cache_key(("x",), [Candle(0, 1, 2, 0.5, 1.6, 10)], []) != base
    assert cache_key(("y",), c, []) != base
    assert cache_key(("x",), c, [AssessmentPoint(0, 0, None)]) != base
    assert cache_key(("x",), c, []) == base


def test_cache_lru_limit() -> None:
    cache = ResultCache(size=2)
    res = engine(strategy=Rsi())
    for k in ("a", "b", "c"):
        cache.put(k, res)
    assert cache.get("a") is None
    assert cache.get("c") is res


_number = st.one_of(
    st.integers(-5, 30_000),
    st.floats(allow_nan=False, allow_infinity=False),
    st.none(),
    st.text(max_size=5),
    st.booleans(),
)
STRATEGY_TYPES = ["buy_and_hold", "ema_cross", "rsi", "rebalance", "assessment_threshold", "macd"]
STRATEGY_FIELDS = (
    "fast", "slow", "period", "oversold", "overbought", "weight", "every_hours", "band",
    "stop_loss", "take_profit", "enter_above", "exit_below",
)  # fmt: skip
EXIT_FIELDS = ("stop_loss", "take_profit", "trailing_stop", "max_hold_hours", "x")
SIZING_FIELDS = ("fraction", "target_volatility", "lookback", "max_fraction", "risk")
_strategy = st.fixed_dictionaries(
    {"type": st.sampled_from([*STRATEGY_TYPES, ""])},
    optional=dict.fromkeys(STRATEGY_FIELDS, _number)
    | {"direction": st.sampled_from(["long", "short", "long_short", "both", 1])},
)
_exits = st.none() | st.fixed_dictionaries({}, optional=dict.fromkeys(EXIT_FIELDS, _number))
_sizing = st.none() | st.fixed_dictionaries(
    {"type": st.sampled_from(["fixed_fraction", "volatility_target", "fixed_risk", "y"])},
    optional=dict.fromkeys(SIZING_FIELDS, _number),
)
_limits = st.none() | st.fixed_dictionaries(
    {}, optional={"max_exposure": _number, "max_drawdown_stop": _number}
)


@settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(strategy=_strategy, exits=_exits, sizing=_sizing, limits=_limits)
def test_fuzz_dsl_never_500(
    strategy: dict[str, object], exits: object, sizing: object, limits: object
) -> None:
    req = body(strategy=strategy)
    for k, v in (("exits", exits), ("sizing", sizing), ("limits", limits)):
        if v is not None:
            req[k] = v
    r = post(req)
    assert r.status_code in (200, 422), r.text
    if r.status_code == 422:
        detail = r.json()["detail"]
        assert isinstance(detail, str)
        assert detail
        assert "Traceback" not in detail
    else:
        assert r.json()["disclaimer"]
