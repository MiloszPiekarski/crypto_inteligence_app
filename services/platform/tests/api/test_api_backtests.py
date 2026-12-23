"""`POST /v1/backtests` (E11, bramka G11p, cel `make backtest-api-test`).

- wynik endpointu = silnik `run_backtest` na tych samych danych (przebieg, kup-i-trzymaj,
  transakcje, metryki, pokrycie danych); poprawność silnika sprawdzają testy G11p
  w `tests/backtest` (niezależne przeliczenie);
- krzywa kapitału co godzinę do 90 dni (granica włącznie), dłużej dziennie: północ UTC,
  pierwszy i ostatni punkt; obsunięcie = od najwyższego kapitału;
- endpoint czyta świece od początku historii rozgrzewki do końca testu i oceny znane
  najpóźniej na końcu testu (bez danych późniejszych);
- uwagi w języku opisowym (`fusion.api.problems`) i informacja o braku porady;
- limity (stride.md, D): pełne godziny UTC, 1 h ≤ zakres ≤ 1096 dni, koniec ≤ ostatnia
  pełna godzina, najwyżej 2 backtesty naraz (503 + `Retry-After`, miejsce zwalniane po
  błędzie), limit czasu (503), ciało ≤ 4096 B (413, także bez `Content-Length`);
- CORS dla POST tylko z `https://app.goatcash.app`, nagłówek zapytania tylko `Content-Type`.
"""

from __future__ import annotations

import json
import math
import random
import threading
import time
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import psycopg
import pytest
from api_data import QUOTE, START_MS, backtest_data, backtest_points, clock, reader, refs
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import TypeAdapter

from goatcash.backtest.api import (
    AssessmentPoint,
    AssessmentThreshold,
    BuyAndHold,
    Costs,
    InMemoryAssessmentSource,
    InMemoryBacktestData,
    ResultCache,
    Run,
    StrategyConfig,
    data_start_ms,
    drawdowns,
    history_start_ms,
    run_backtest,
)
from goatcash.features.api import InMemoryRefSource, Pair, RefBar, RefCandleSource
from goatcash.fusion.api import problems
from goatcash.http_api import backtests
from goatcash.http_api.app import create_app
from goatcash.http_api.assessment import DISCLAIMER
from goatcash.http_api.market import from_ms
from goatcash.http_api.security import APP_ORIGIN
from goatcash.marketdata.api import HOUR_MS, asset_public_id

DAY = timedelta(days=1)
T0 = datetime.fromtimestamp(START_MS / 1000, UTC)
BTC = str(asset_public_id("BTC"))
APP = create_app(reader(), backtest_data=backtest_data(), clock=clock)
client = TestClient(APP, raise_server_exceptions=False)
JSON = {"content-type": "application/json"}
APP_ADAPTER: TypeAdapter[StrategyConfig] = TypeAdapter(StrategyConfig)


def post(c: TestClient, body: object, **kwargs: Any) -> Any:
    return cast(Response, c.post("/v1/backtests", json=body, **kwargs))  # pyright: ignore[reportUnknownMemberType]


def body(**over: object) -> dict[str, object]:
    base: dict[str, object] = {
        "asset_id": BTC,
        "start": (T0 + DAY).isoformat(),
        "end": (T0 + 9 * DAY).isoformat(),
        "strategy": {"type": "buy_and_hold"},
    }
    return base | over


def ms(text: str) -> int:
    return round(datetime.fromisoformat(text).timestamp() * 1000)


def expect_run(got: dict[str, Any], run: Run) -> None:
    """Przebieg w odpowiedzi = przebieg silnika (wartości bez zaokrągleń)."""
    assert got["final_capital"] == run.final_capital
    assert got["metrics"] == {
        "total_return": run.metrics.total_return,
        "cagr": run.metrics.cagr,
        "volatility": run.metrics.volatility,
        "sharpe": run.metrics.sharpe,
        "sortino": run.metrics.sortino,
        "max_drawdown": run.metrics.max_drawdown,
        "max_drawdown_duration_hours": run.metrics.max_drawdown_duration_hours,
        "win_rate": run.metrics.win_rate,
        "profit_factor": run.metrics.profit_factor,
        "exposure": run.metrics.exposure,
        "trades": run.metrics.trades,
    }
    assert [
        (
            ms(t["entry_ts"]),
            t["entry_price"],
            t["entry_fill"],
            ms(t["exit_ts"]),
            t["exit_price"],
            t["exit_fill"],
            t["exit_reason"],
            t["quantity"],
            t["pnl"],
            t["trade_return"],
        )
        for t in got["trades"]
    ] == [
        (
            t.entry_bar_ms,
            t.entry_price,
            t.entry_fill,
            t.exit_bar_ms,
            t.exit_price,
            t.exit_fill,
            t.exit_reason,
            t.quantity,
            t.pnl,
            t.ret,
        )
        for t in run.trades
    ]


STRATEGIES: list[dict[str, object]] = [
    {"type": "buy_and_hold"},
    {"type": "ema_cross", "fast": 3, "slow": 8},
    {"type": "ema_cross", "fast": 3, "slow": 8, "stop_loss": 0.01, "take_profit": 0.015},
    {"type": "assessment_threshold", "enter_above": 0.55, "exit_below": 0.5},
]


@pytest.mark.parametrize("strategy", STRATEGIES, ids=lambda s: str(s["type"]) + str(len(s)))
def test_endpoint_equals_engine(strategy: dict[str, object]) -> None:
    costs = {"taker_fee": 0.002, "slippage": 0.001}
    response = post(client, body(strategy=strategy, costs=costs, initial_capital=2500.0))
    assert response.status_code == 200, response.text
    got = response.json()
    cfg = APP_ADAPTER.validate_python(strategy)
    data = backtest_data()
    start, end = START_MS + 24 * HOUR_MS, START_MS + 9 * 24 * HOUR_MS
    res = run_backtest(
        data.candles(since_ms=history_start_ms(cfg, start)),
        Pair("BTC", QUOTE),
        start_ms=start,
        end_ms=end,
        strategy=cfg,
        costs=Costs(taker_fee=0.002, slippage=0.001),
        initial_capital=2500.0,
        assessments=data if isinstance(cfg, AssessmentThreshold) else None,
    )
    assert res.run.trades  # kontrola danych: strategia handluje
    expect_run(got["result"], res.run)
    expect_run(got["benchmark"], res.benchmark)
    assert got["benchmark"]["trades"][0]["exit_reason"] == "end_of_test"
    assert got["coverage"] == {
        "bars": res.bars,
        "missing_bars": res.missing_bars,
        "history_bars": res.history_bars,
        "history_bars_needed": res.history_needed,
        "data_start": from_ms(res.data_start_ms).isoformat().replace("+00:00", "Z"),
        "data_end": from_ms(res.data_end_ms).isoformat().replace("+00:00", "Z"),
        "decisions": res.run.decisions,
        "decisions_without_assessment": res.run.decisions_without_assessment,
        "entries_without_size": 0,
        "halted_at": None,
    }
    assert got["asset"]["symbol"] == "BTC"
    assert (got["quote"], ms(got["start"]), ms(got["end"])) == (QUOTE, start, end)
    assert got["strategy"] == cfg.model_dump()
    assert got["costs"] == costs
    assert got["initial_capital"] == 2500.0
    assert got["equity_resolution"] == "1h"
    curve = got["result"]["equity"]
    assert [ms(p["ts"]) for p in curve] == list(res.run.times_ms)
    assert [p["equity"] for p in curve] == list(res.run.equity)
    assert [p["drawdown"] for p in curve] == drawdowns(res.run.equity)
    assert got["disclaimer"] == DISCLAIMER


def test_assessment_strategy_counts_decisions_without_assessment() -> None:
    got = post(client, body(strategy={"type": "assessment_threshold"})).json()
    without = got["coverage"]["decisions_without_assessment"]
    # Ocena z pełnej godziny jest znana 5 min po niej, więc decyzja o tej godzinie widzi
    # ocenę sprzed godziny. Bez aktualnej oceny (wiek > 2 h albo brak): dzień 1 i północ
    # dnia 2 (25), dzień 5 od 02:00 i północ dnia 6 (22 + 1), dzień 8 od 02:00 (22).
    assert without == 25 + 23 + 22
    assert any(f"Przy {without} z 192 decyzji" in n for n in got["notes"])


def _synthetic(days: int, seed: int = 7) -> InMemoryRefSource:
    rnd = random.Random(seed)
    price = 100.0
    bars: list[RefBar] = []
    for i in range(days * 24):
        o = price
        c = o * math.exp(rnd.gauss(0, 0.01))
        ts = START_MS + i * HOUR_MS
        bars.append(RefBar(ts, o, max(o, c) * 1.002, min(o, c) * 0.998, c, 1.0, ts + HOUR_MS))
        price = c
    return InMemoryRefSource({Pair("BTC", QUOTE): bars})


LONG = InMemoryBacktestData(_synthetic(100))
LONG_CLIENT = TestClient(
    create_app(reader(), backtest_data=LONG, clock=lambda: T0 + 101 * DAY),
    raise_server_exceptions=False,
)


@pytest.mark.parametrize(("days", "resolution"), [(90, "1h"), (91, "1d"), (95, "1d")])
def test_equity_curve_resolution(days: int, resolution: str) -> None:
    start = T0 + 2 * DAY + 5 * timedelta(hours=1)  # początek nie o północy
    req = body(start=start.isoformat(), end=(start + days * DAY).isoformat())
    got = post(LONG_CLIENT, req).json()
    assert got["equity_resolution"] == resolution
    s, e = ms(req["start"]), ms(req["end"])  # pyright: ignore[reportArgumentType]
    res = run_backtest(LONG.candles(since_ms=s), Pair("BTC", QUOTE), start_ms=s, end_ms=e,
                       strategy=BuyAndHold())  # fmt: skip
    times = list(res.run.times_ms)
    dd = drawdowns(res.run.equity)
    if resolution == "1h":
        keep = list(range(len(times)))
    else:
        keep = [
            i for i, t in enumerate(times) if i in (0, len(times) - 1) or t % (24 * HOUR_MS) == 0
        ]
        assert len(keep) == days + 2  # północe w zakresie (days) + pierwszy i ostatni
    for name, run in (("result", res.run), ("benchmark", res.benchmark)):
        curve = got[name]["equity"]
        assert [ms(p["ts"]) for p in curve] == [times[i] for i in keep]
        assert [p["equity"] for p in curve] == [run.equity[i] for i in keep]
        assert [p["drawdown"] for p in curve] == [drawdowns(run.equity)[i] for i in keep]
    assert [p["drawdown"] for p in got["result"]["equity"]] == [dd[i] for i in keep]
    # metryki zawsze z danych godzinowych
    assert got["result"]["metrics"]["volatility"] == res.run.metrics.volatility
    assert got["result"]["metrics"]["cagr"] == res.run.metrics.cagr
    assert res.run.metrics.cagr is not None
    daily_note = any("dziennie" in n for n in got["notes"])
    assert daily_note == (resolution == "1d")


class Recorder:
    """Dane backtestu zapisujące, o co pyta endpoint."""

    def __init__(self, inner: InMemoryBacktestData) -> None:
        self.inner = inner
        self.since: list[int] = []
        self.closes: list[int] = []
        self.known: list[tuple[int, int]] = []

    def until(self, deadline: float) -> Recorder:
        return self

    def candles(self, *, since_ms: int) -> RefCandleSource:
        self.since.append(since_ms)
        rec, inner = self, self.inner.candles(since_ms=since_ms)

        class Src:
            def pairs(self) -> Sequence[Pair]:
                return inner.pairs()

            def ref_bars(
                self, pair: Pair, *, close_until_ms: int, known_at_ms: int | None
            ) -> Sequence[RefBar]:
                rec.closes.append(close_until_ms)
                assert known_at_ms is None  # D8: bez known_at (historia wczytana zbiorczo)
                return inner.ref_bars(pair, close_until_ms=close_until_ms, known_at_ms=None)

        return Src()

    def assessment_points(
        self, pair: Pair, *, since_ms: int, known_until_ms: int
    ) -> Sequence[AssessmentPoint]:
        self.known.append((since_ms, known_until_ms))
        return self.inner.assessment_points(pair, since_ms=since_ms, known_until_ms=known_until_ms)


@pytest.mark.parametrize(
    "strategy",
    [{"type": "ema_cross", "fast": 3, "slow": 8}, {"type": "assessment_threshold"}],
)
def test_endpoint_reads_only_data_known_at_end(strategy: dict[str, object]) -> None:
    rec = Recorder(backtest_data())
    c = TestClient(create_app(reader(), backtest_data=rec, clock=clock))  # pyright: ignore[reportArgumentType]
    assert post(c, body(strategy=strategy)).status_code == 200
    start, end = START_MS + 24 * HOUR_MS, START_MS + 9 * 24 * HOUR_MS
    cfg = APP_ADAPTER.validate_python(strategy)
    # od początku rozgrzewki strategii albo historii etykiet reżimu (224 h), co wcześniejsze
    assert rec.since == [min(history_start_ms(cfg, start), start - 224 * HOUR_MS)]
    assert rec.since == [data_start_ms(cfg, start)]
    assert rec.closes == [end]
    if strategy["type"] == "assessment_threshold":
        assert rec.known == [(start - 2 * HOUR_MS, end)]
    else:
        assert rec.known == []


def test_assessments_written_after_end_are_not_used() -> None:
    """Ocena zapisana po końcu testu (np. przeliczona później) nie zmienia wyniku."""
    late = [
        AssessmentPoint(p.as_of_ms, p.as_of_ms + 30 * 24 * HOUR_MS, 0.99) for p in backtest_points()
    ]
    base = backtest_data()
    mixed = InMemoryBacktestData(
        InMemoryRefSource.from_ref_candles(
            refs(), ingested_at_ms={(r.base, r.quote, r.ts_ms): r.ts_ms + HOUR_MS for r in refs()}
        ),
        InMemoryAssessmentSource({Pair("BTC", QUOTE): [*backtest_points(), *late]}),
    )
    a = post(TestClient(create_app(reader(), backtest_data=base, clock=clock)),
             body(strategy={"type": "assessment_threshold"})).json()  # fmt: skip
    b = post(TestClient(create_app(reader(), backtest_data=mixed, clock=clock)),
             body(strategy={"type": "assessment_threshold"})).json()  # fmt: skip
    assert a["result"] == b["result"]


@pytest.mark.parametrize(
    "costs",
    [None, {"taker_fee": 0.0, "slippage": 0.0}, {"taker_fee": 0.0012345, "slippage": 0.01}],
)
@pytest.mark.parametrize("strategy", STRATEGIES, ids=lambda s: str(s["type"]) + str(len(s)))
def test_notes_are_descriptive(strategy: dict[str, object], costs: dict[str, float] | None) -> None:
    extra = {} if costs is None else {"costs": costs}
    for c, req in (
        (client, body(strategy=strategy, **extra)),
        (client, body(asset_id=str(asset_public_id("ETH")), strategy=strategy, **extra)),
        (LONG_CLIENT, body(end=(T0 + 99 * DAY).isoformat(), strategy=strategy, **extra)),
    ):
        got = post(c, req).json()
        assert got["notes"], got
        for note in got["notes"]:
            assert problems(note) == [], note
        assert "porad" in got["disclaimer"]
        fee = (costs or {}).get("taker_fee", 0.001)
        assert any(f"{fee * 100:.2f}".rstrip("0").rstrip(".").replace(".", ",") + "%" in n
                   for n in got["notes"])  # fmt: skip


@pytest.mark.parametrize(
    ("start", "end", "missing", "text"),
    [
        # luka 7.01 05:00
        (T0 + DAY, T0 + 9 * DAY, 1, "brakuje 1 świecy 1 h: 1 w lukach w okresie z danymi."),
        # i 14.01 00:00 (ETH: po niej świece dopiero od 14.01 23:00)
        (T0 + DAY, T0 + 9 * DAY + timedelta(hours=1), 2,
         "brakuje 2 świec 1 h: 1 w lukach w okresie z danymi, 1 po ostatniej świecy w bazie."),
        # i 3 godziny przed pierwszą świecą ETH (T0)
        (T0 - timedelta(hours=3), T0 + 9 * DAY + timedelta(hours=1), 5,
         "brakuje 5 świec 1 h: 3 przed pierwszą świecą w bazie, 1 w lukach w okresie z danymi, "
         "1 po ostatniej świecy w bazie."),
    ],
)  # fmt: skip
def test_missing_bars_note(start: datetime, end: datetime, missing: int, text: str) -> None:
    """Drugi audyt E11, U13: braki rozdzielone na godziny przed pierwszą świecą w bazie,
    luki w okresie z danymi i godziny po ostatniej świecy."""
    eth = str(asset_public_id("ETH"))
    got = post(client, body(asset_id=eth, start=start.isoformat(), end=end.isoformat())).json()
    assert got["coverage"]["missing_bars"] == missing
    assert [n for n in got["notes"] if "brakuje" in n] == ["W zakresie testu " + text]
    for n in got["notes"]:
        assert problems(n) == [], n
    full = post(client, body(end=end.isoformat())).json()  # BTC bez luk: bez uwagi
    assert full["coverage"]["missing_bars"] == 0
    assert not any("brakuje" in n for n in full["notes"])


@pytest.mark.parametrize(
    ("over", "fragment"),
    [
        ({"start": (T0 + DAY + timedelta(minutes=30)).isoformat()}, "pełną godziną"),
        ({"end": (T0 + 2 * DAY + timedelta(seconds=1)).isoformat()}, "pełną godziną"),
        ({"start": "2026-01-06T05:00:00+05:30"}, "pełną godziną"),
        ({"start": "2026-01-06T00:00:00"}, "strefę czasową"),
        ({"end": (T0 + DAY).isoformat()}, "po start"),
        ({"end": T0.isoformat()}, "po start"),
        ({"start": (T0 - 1097 * DAY).isoformat()}, "1096"),
        # pierwsza godzina za granicą 1096 dni (drugi audyt E11, U2)
        ({"start": (T0 + 9 * DAY - 1096 * DAY - timedelta(hours=1)).isoformat()}, "1096"),
        ({"end": (T0 + 10 * DAY).isoformat()}, "ostatnia pełna godzina"),
        ({"end": (T0 + 9 * DAY + timedelta(hours=2)).isoformat()}, "ostatnia pełna godzina"),
        ({"strategy": {"type": "python", "source": "print(1)"}}, "strategy"),
        ({"strategy": {"type": "ema_cross", "fast": 30, "slow": 20}}, "mniejszy"),
        ({"strategy": {"type": "ema_cross", "fast": "12"}}, "strategy"),
        ({"costs": {"taker_fee": 0.5}}, "costs"),
        ({"initial_capital": 0}, "initial_capital"),
        ({"initial_capital": "1000"}, "initial_capital"),
        ({"initial_capital": 1e10}, "initial_capital"),
        ({"code": "import os"}, "code"),
        ({"asset_id": "BTC"}, "asset_id"),
    ],
)
def test_invalid_requests_rejected(over: dict[str, object], fragment: str) -> None:
    response = post(client, body(**over))
    assert response.status_code == 422, response.text
    assert response.headers["content-type"] == "application/problem+json"
    assert fragment in response.json()["detail"]


@pytest.mark.parametrize("offset", ["+05:30", "+05:45", "-03:30"])
def test_full_utc_hour_in_other_zone_accepted(offset: str) -> None:
    """Drugi audyt E11, U7: pełna godzina UTC zapisana w strefie z minutami (05:30+05:30 =
    00:00 UTC) jest przyjmowana i daje ten sam wynik co zapis w UTC."""
    shift = datetime.fromisoformat("2026-01-01T00:00:00" + offset).utcoffset()
    assert shift is not None
    local = (T0 + DAY + shift).replace(tzinfo=None).isoformat() + offset
    got = post(client, body(start=local))
    assert got.status_code == 200, got.text
    assert got.json()["result"] == post(client, body()).json()["result"]
    assert got.json()["start"] == (T0 + DAY).isoformat().replace("+00:00", "Z")


def test_range_limits_inclusive() -> None:
    hour = post(
        client, body(start=(T0 + DAY).isoformat(), end=(T0 + DAY + timedelta(hours=1)).isoformat())
    )
    assert hour.status_code == 200
    assert hour.json()["coverage"]["bars"] == 1
    end = T0 + 9 * DAY + timedelta(hours=1)  # = ostatnia pełna godzina zegara
    longest = post(client, body(start=(end - 1096 * DAY).isoformat(), end=end.isoformat()))
    assert longest.status_code == 200, longest.text  # brak danych wcześniej to nie błąd
    assert longest.json()["coverage"]["missing_bars"] > 0
    hours = (1096 - 9) * 24 - 1  # od początku zakresu do pierwszej świecy BTC (T0)
    text = f"brakuje {hours} świec 1 h: {hours} przed pierwszą świecą w bazie."
    assert [n for n in longest.json()["notes"] if "brakuje" in n] == ["W zakresie testu " + text]


@pytest.mark.parametrize("strategy", STRATEGIES, ids=lambda s: str(s["type"]) + str(len(s)))
def test_metrics_cover_period_with_data(strategy: dict[str, object]) -> None:
    """Audyt E11, P1: dane BTC zaczynają się 5.01 (T0); zakres od 1096 dni przed końcem
    i zakres od T0 dają ten sam przebieg i te same metryki (CAGR null: dane < 30 dni,
    czas obsunięcia ≤ okres z danymi), a uwaga podaje okres z danymi."""
    end = T0 + 9 * DAY + timedelta(hours=1)
    longest = post(client, body(start=(end - 1096 * DAY).isoformat(), end=end.isoformat(),
                                strategy=strategy)).json()  # fmt: skip
    data_only = post(client, body(start=T0.isoformat(), end=end.isoformat(),
                                  strategy=strategy)).json()  # fmt: skip
    assert longest["coverage"]["data_start"] == T0.isoformat().replace("+00:00", "Z")
    assert longest["coverage"]["data_end"] == data_only["coverage"]["data_end"]
    assert (longest["equity_resolution"], data_only["equity_resolution"]) == ("1d", "1h")
    for name in ("result", "benchmark"):
        for key in ("final_capital", "metrics", "trades"):
            assert longest[name][key] == data_only[name][key]
        hourly = data_only[name]["equity"]
        assert longest[name]["equity"][0] == hourly[0]  # krzywa od pierwszej świecy
        assert all(p in hourly for p in longest[name]["equity"])
        metrics = longest[name]["metrics"]
        assert metrics["cagr"] is None
        assert metrics["max_drawdown_duration_hours"] <= (end - T0) / timedelta(hours=1)
    note = "Krzywa kapitału i metryki obejmują okres z danymi: od 2026-01-05 00:00 UTC"
    assert any(note in n for n in longest["notes"]), longest["notes"]
    assert not any("okres z danymi: od" in n for n in data_only["notes"])
    for n in longest["notes"]:
        assert problems(n) == [], n


def test_data_ending_before_end_is_described() -> None:
    """Audyt E11, P1: ETH nie ma świecy 14.01 00:00, więc przy końcu 14.01 01:00 krzywa
    i metryki kończą się na zamknięciu świecy 13.01 23:00 (= 14.01 00:00)."""
    end = T0 + 9 * DAY + timedelta(hours=1)
    got = post(client, body(asset_id=str(asset_public_id("ETH")), end=end.isoformat())).json()
    assert got["coverage"]["data_start"] == (T0 + DAY).isoformat().replace("+00:00", "Z")
    assert got["coverage"]["data_end"] == (T0 + 9 * DAY).isoformat().replace("+00:00", "Z")
    assert ms(got["result"]["equity"][-1]["ts"]) == ms(got["coverage"]["data_end"])
    text = "od 2026-01-06 00:00 UTC do 2026-01-14 00:00 UTC (zakres testu: od 2026-01-06 00:00 UTC"
    assert any(text in n for n in got["notes"]), got["notes"]


def test_history_shorter_than_warmup_is_described() -> None:
    """Audyt E11, P4: EMA 3/8 potrzebuje 80 świec historii; od T0 + 1 dzień jest 24."""
    short = post(client, body(strategy={"type": "ema_cross", "fast": 3, "slow": 8})).json()
    assert (short["coverage"]["history_bars"], short["coverage"]["history_bars_needed"]) == (24, 80)
    text = "Przed początkiem testu jest 24 z 80 świec 1 h historii potrzebnej wskaźnikom"
    assert any(text in n for n in short["notes"]), short["notes"]
    for n in short["notes"]:
        assert problems(n) == [], n
    ema = {"type": "ema_cross", "fast": 3, "slow": 8}
    # granica z obu stron (drugi audyt E11, U2): 79 świec historii = uwaga, 80 = bez uwagi
    one_short = post(client, body(start=(T0 + timedelta(hours=79)).isoformat(),
                                  strategy=ema)).json()  # fmt: skip
    assert one_short["coverage"]["history_bars"] == 79
    assert any("jest 79 z 80 świec" in n for n in one_short["notes"]), one_short["notes"]
    full = post(client, body(start=(T0 + timedelta(hours=80)).isoformat(), strategy=ema)).json()
    assert full["coverage"]["history_bars"] == 80
    assert not any("historii potrzebnej" in n for n in full["notes"])
    hold = post(client, body()).json()  # kup i trzymaj: bez rozgrzewki
    assert hold["coverage"]["history_bars_needed"] == 0
    assert not any("historii potrzebnej" in n for n in hold["notes"])


def test_assessments_without_direction_described() -> None:
    """Audyt E11, P3: oceny są aktualne, ale bez `p_up`; uwaga mówi o ocenie z kierunkiem."""
    nulls = [AssessmentPoint(p.as_of_ms, p.known_at_ms, None) for p in backtest_points()]
    data = InMemoryBacktestData(
        backtest_data().candles(since_ms=0),  # pyright: ignore[reportArgumentType]
        InMemoryAssessmentSource({Pair("BTC", QUOTE): nulls}),
    )
    c = TestClient(create_app(reader(), backtest_data=data, clock=clock))
    got = post(c, body(strategy={"type": "assessment_threshold"})).json()
    assert got["coverage"]["decisions_without_assessment"] == got["coverage"]["decisions"]
    text = "nie było aktualnej oceny łącznej z kierunkiem (brak oceny albo ocena bez p_up)"
    assert any(text in n for n in got["notes"]), got["notes"]


def test_trade_list_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    """Audyt E11, P8: lista transakcji najwyżej `MAX_TRADES_LISTED` pierwszych, metryki ze
    wszystkich, uwaga o skróceniu."""
    req = body(strategy={"type": "ema_cross", "fast": 3, "slow": 8, "stop_loss": 0.01,
                         "take_profit": 0.015})  # fmt: skip
    full = post(client, req).json()
    total = full["result"]["metrics"]["trades"]
    assert total == len(full["result"]["trades"]) > 3
    assert not any("Lista transakcji" in n for n in full["notes"])
    monkeypatch.setattr(backtests, "MAX_TRADES_LISTED", 3)
    capped = post(client, req).json()
    assert capped["result"]["trades"] == full["result"]["trades"][:3]
    assert capped["result"]["metrics"] == full["result"]["metrics"]
    assert capped["benchmark"]["trades"] == full["benchmark"]["trades"]  # 1 transakcja
    text = f"Lista transakcji pokazuje 3 pierwszych z {total}; metryki obejmują wszystkie"
    assert any(text in n for n in capped["notes"]), capped["notes"]
    for n in capped["notes"]:
        assert problems(n) == [], n


def test_time_limit_includes_reading_data() -> None:
    """Audyt E11, P2: endpoint czyta dane przez `until(deadline)` z limitem całego
    wywołania, ustalonym przed czytaniem (czekanie na bazę wlicza się do limitu)."""
    seen: list[float] = []
    inner = backtest_data()

    class Limited(InMemoryBacktestData):
        def until(self, deadline: float) -> InMemoryBacktestData:
            seen.append(deadline)
            return inner

    data = Limited(inner.candles(since_ms=0))  # pyright: ignore[reportArgumentType]
    c = TestClient(create_app(reader(), backtest_data=data, clock=clock))
    before = time.monotonic()
    assert post(c, body()).status_code == 200
    after = time.monotonic()
    assert len(seen) == 1
    assert before + backtests.TIME_LIMIT_S <= seen[0] <= after + backtests.TIME_LIMIT_S


def test_nan_and_infinity_rejected() -> None:
    for text in (
        '{"asset_id":"%s","start":"2026-01-06T00:00:00Z","end":"2026-01-14T00:00:00Z",'
        '"strategy":{"type":"buy_and_hold"},"initial_capital":NaN}',
        '{"asset_id":"%s","start":"2026-01-06T00:00:00Z","end":"2026-01-14T00:00:00Z",'
        '"strategy":{"type":"ema_cross","stop_loss":Infinity}}',
        '{"asset_id":"%s","start":"2026-01-06T00:00:00Z","end":"2026-01-14T00:00:00Z",'
        '"strategy":{"type":"buy_and_hold"},"costs":{"taker_fee":NaN}}',
    ):
        response = cast(Response, client.post(  # pyright: ignore[reportUnknownMemberType]
            "/v1/backtests", content=text % BTC, headers={"content-type": "application/json"}
        ))  # fmt: skip
        assert response.status_code == 422, (text, response.text)


def test_body_not_json() -> None:
    for content in (b"\xff\xfe\x00", b"{nie json", b"[1, 2]", b""):
        response = cast(Response, client.post("/v1/backtests", content=content, headers=JSON))  # pyright: ignore[reportUnknownMemberType]
        assert response.status_code in (400, 422), content
        assert response.headers["content-type"] == "application/problem+json"
        if response.status_code == 400:
            assert response.json()["detail"] == "Ciało zapytania nie jest poprawnym JSON w UTF-8."


def test_unknown_asset_and_no_data() -> None:
    missing = post(client, body(asset_id=str(asset_public_id("NIEMA"))))
    assert missing.status_code == 404
    doge = post(client, body(asset_id=str(asset_public_id("DOGE"))))  # aktywo bez świec
    assert doge.status_code == 422
    assert doge.json()["detail"] == "Brak świec referencyjnych aktywa w zakresie testu."


def test_not_configured() -> None:
    bare = TestClient(create_app(reader(), clock=clock), raise_server_exceptions=False)
    response = post(bare, body())
    assert response.status_code == 503
    assert response.json()["detail"] == "Dane backtestu nie są skonfigurowane."


def test_concurrency_limit_and_release_after_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    app = create_app(reader(), backtest_data=backtest_data(), clock=clock)
    c = TestClient(app, raise_server_exceptions=False)
    gate: threading.BoundedSemaphore = app.state.backtest_slots
    assert gate.acquire(blocking=False)
    assert post(c, body()).status_code == 200  # jedno miejsce wolne
    assert gate.acquire(blocking=False)
    busy = post(c, body())
    assert busy.status_code == 503
    assert busy.headers["retry-after"] == "10"
    assert busy.headers["content-type"] == "application/problem+json"
    gate.release()
    gate.release()
    # miejsce zwalniane po każdym wyniku: brak danych, limit czasu, błąd bazy, błąd w kodzie
    for _ in range(3):
        assert post(c, body(asset_id=str(asset_public_id("DOGE")))).status_code == 422
    # bez cache: wynik identycznego zapytania z cache nie liczy symulacji (limit czasu
    # sprawdza pętla symulacji i czytanie danych)
    monkeypatch.setattr(backtests, "RESULTS", ResultCache())
    monkeypatch.setattr(backtests, "TIME_LIMIT_S", -1.0)
    for _ in range(3):
        slow = post(c, body())
        assert slow.status_code == 503
        assert slow.headers["retry-after"] == "10"
        assert "limit czasu" in slow.json()["detail"]
    monkeypatch.setattr(backtests, "TIME_LIMIT_S", 10.0)
    for exc in (
        psycopg.OperationalError("x"),
        psycopg.errors.QueryCanceled("x"),
        RuntimeError("x"),
    ):
        app.state.backtests = Broken(exc)
        for _ in range(3):
            assert post(c, body()).status_code == (500 if isinstance(exc, RuntimeError) else 503)
    app.state.backtests = backtest_data()
    assert gate.acquire(blocking=False)
    assert gate.acquire(blocking=False)  # oba miejsca wolne
    gate.release()
    gate.release()


class Broken:
    def __init__(self, exc: Exception) -> None:
        self.exc = exc

    def until(self, deadline: float) -> Broken:
        return self

    def candles(self, *, since_ms: int) -> RefCandleSource:
        raise self.exc

    def assessment_points(self, pair: Pair, *, since_ms: int, known_until_ms: int) -> Any:
        raise self.exc


def test_concurrent_requests_really_limited() -> None:
    """Prawdziwe zapytania równoległe: dwa trwają (dane blokują), trzecie dostaje 503."""
    entered = threading.Semaphore(0)
    release = threading.Event()
    inner = backtest_data()

    class Slow:
        def until(self, deadline: float) -> Slow:
            return self

        def candles(self, *, since_ms: int) -> RefCandleSource:
            entered.release()
            assert release.wait(10)
            return inner.candles(since_ms=since_ms)

        def assessment_points(self, pair: Pair, *, since_ms: int, known_until_ms: int) -> Any:
            return inner.assessment_points(pair, since_ms=since_ms, known_until_ms=known_until_ms)

    c = TestClient(create_app(reader(), backtest_data=Slow(), clock=clock))  # pyright: ignore[reportArgumentType]
    codes: list[int] = []
    threads = [
        threading.Thread(target=lambda: codes.append(post(c, body()).status_code)) for _ in range(2)
    ]
    for t in threads:
        t.start()
    assert entered.acquire(timeout=10)
    assert entered.acquire(timeout=10)
    assert post(c, body()).status_code == 503
    release.set()
    for t in threads:
        t.join(10)
    assert codes == [200, 200]


def _padded(size: int) -> bytes:
    """Ciało JSON o długości dokładnie `size` bajtów."""
    head = '{"asset_id":"%s","pad":"' % BTC  # noqa: UP031
    return (head + "x" * (size - len(head) - 2) + '"}').encode()


@pytest.mark.parametrize("size", [4097, 10_000])
def test_body_limit(size: int) -> None:
    """Pierwszy bajt za granicą jest odrzucany z `Content-Length` i bez niego (drugi audyt
    E11, U2: wcześniej ciało miało ok. 60 B więcej niż `size`)."""
    padded = _padded(size)
    assert len(padded) == size
    for headers, content in (
        ({"content-type": "application/json"}, padded),
        ({"content-type": "application/json"}, _chunks(padded)),  # bez Content-Length
    ):
        response = cast(Response, client.post("/v1/backtests", content=content, headers=headers))  # pyright: ignore[reportUnknownMemberType]
        assert response.status_code == 413, response.text
        assert response.headers["content-type"] == "application/problem+json"
        assert response.headers["x-content-type-options"] == "nosniff"
    lying = cast(Response, client.post(  # pyright: ignore[reportUnknownMemberType]
        "/v1/backtests", content=b"{}", headers={"content-length": "999999"}
    ))  # fmt: skip
    assert lying.status_code == 413


def _chunks(data: bytes) -> Iterator[bytes]:
    for i in range(0, len(data), 1000):
        yield data[i : i + 1000]


def test_body_at_limit_passes_through() -> None:
    req = body()
    text = json.dumps(req)
    padded = text[:-1] + ',"x":"' + "y" * (4096 - len(text) - 7) + '"}'
    assert len(padded.encode()) == 4096
    # w kawałkach (bez Content-Length) i w całości z Content-Length: 4096 (jak przeglądarka)
    for content in (_chunks(padded.encode()), padded.encode()):
        response = cast(Response, client.post(  # pyright: ignore[reportUnknownMemberType]
            "/v1/backtests", content=content, headers=JSON
        ))  # fmt: skip
        assert response.status_code == 422  # ciało dotarło do walidacji (pole spoza kontraktu)
        assert "x" in response.json()["detail"]
    assert len(_padded(4096)) == 4096
    exact = cast(Response, client.post(  # pyright: ignore[reportUnknownMemberType]
        "/v1/backtests", content=_padded(4096), headers=JSON
    ))  # fmt: skip
    assert exact.status_code == 422, exact.text
    ok = cast(Response, client.post(  # pyright: ignore[reportUnknownMemberType]
        "/v1/backtests", content=_chunks(text.encode()), headers=JSON
    ))  # fmt: skip
    assert ok.status_code == 200


def test_cors_preflight_for_post_only_from_app() -> None:
    allowed = cast(Response, client.options(  # pyright: ignore[reportUnknownMemberType]
        "/v1/backtests",
        headers={
            "Origin": APP_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    ))  # fmt: skip
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == APP_ORIGIN
    assert "POST" in allowed.headers["access-control-allow-methods"]
    assert "content-type" in allowed.headers["access-control-allow-headers"].lower()
    assert "access-control-allow-credentials" not in allowed.headers
    real = post(client, body(), headers={"Origin": APP_ORIGIN})
    assert real.status_code == 200
    assert real.headers["access-control-allow-origin"] == APP_ORIGIN


@pytest.mark.parametrize(
    "origin",
    [
        "https://evil.example",
        "http://app.goatcash.app",
        "https://app.goatcash.app.evil.example",
        "https://evilapp.goatcash.app",
        "https://goatcash.app",
        "https://app.goatcash.app:8443",
        "null",
    ],
)
def test_cors_post_rejects_other_origins(origin: str) -> None:
    preflight = cast(Response, client.options(  # pyright: ignore[reportUnknownMemberType]
        "/v1/backtests",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    ))  # fmt: skip
    assert preflight.status_code == 400
    assert "access-control-allow-origin" not in preflight.headers
    real = post(client, body(), headers={"Origin": origin})
    assert "access-control-allow-origin" not in real.headers


@pytest.mark.parametrize(
    "content_type",
    ["text/plain", "application/x-www-form-urlencoded", "multipart/form-data; boundary=x", None],
)
def test_simple_cross_site_post_does_not_run(content_type: str | None) -> None:
    """Formularz albo `fetch` obcej strony bez zapytania wstępnego CORS może wysłać tylko
    „proste” typy treści; endpoint przyjmuje tylko `application/json`, więc takie zapytanie
    nie uruchamia obliczenia (422), choć ciało jest poprawnym JSON."""
    headers = {"Origin": "https://evil.example"}
    if content_type:
        headers["content-type"] = content_type
    response = cast(Response, client.post(  # pyright: ignore[reportUnknownMemberType]
        "/v1/backtests", content=json.dumps(body()).encode(), headers=headers
    ))  # fmt: skip
    assert response.status_code == 422
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize("header", ["authorization", "x-api-key", "cookie"])
def test_cors_preflight_rejects_other_request_headers(header: str) -> None:
    preflight = cast(Response, client.options(  # pyright: ignore[reportUnknownMemberType]
        "/v1/backtests",
        headers={
            "Origin": APP_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": f"content-type, {header}",
        },
    ))  # fmt: skip
    assert preflight.status_code == 400


@pytest.mark.parametrize("method", ["PUT", "DELETE", "PATCH"])
def test_cors_preflight_rejects_other_methods(method: str) -> None:
    preflight = cast(Response, client.options(  # pyright: ignore[reportUnknownMemberType]
        "/v1/backtests", headers={"Origin": APP_ORIGIN, "Access-Control-Request-Method": method}
    ))  # fmt: skip
    assert preflight.status_code == 400


def test_get_and_other_methods_not_allowed() -> None:
    for method in ("GET", "PUT", "DELETE"):
        response = cast(Response, client.request(method, "/v1/backtests"))  # pyright: ignore[reportUnknownMemberType]
        assert response.status_code == 405


def test_quote_from_universe() -> None:
    assert backtests.quote_symbol() == QUOTE
