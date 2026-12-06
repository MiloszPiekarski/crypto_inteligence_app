"""Endpoint wskaźników i Brier w czasie (E12b, bramka G12p; dane dla wykresów interfejsu).

- `/v1/assets/{id}/indicators`: wartości = TA-Lib liczone w teście na zamknięciach z danych
  wejściowych (niezależnie od kodu), dla 1h, 4h i 1d; te same świece i kolejność co
  `/candles`; luka = wskaźniki od nowa i null; rozgrzewka 500 świec nie zmienia wartości
  względem liczenia od początku historii (różnica względem ceny < 1e-9); błędy 404 i 422;
- `brier_by_day` w `/v1/agents/{name}/metrics`: średnie liczone w teście z rozliczeń.
"""

from __future__ import annotations

import dataclasses
import itertools
import math
import random
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, cast

import numpy as np
import pytest
import talib
from api_data import ETH_MISSING_MS, NAMES, QUOTE, analysis, reader, refs
from fastapi.testclient import TestClient
from httpx import Response

from goatcash.http_api import analysis as analysis_router
from goatcash.http_api.app import create_app
from goatcash.http_api.market import INDICATOR_WARMUP
from goatcash.marketdata.api import HOUR_MS, InMemoryReader, RefCandle, asset_public_id

DATA = analysis()
client = TestClient(create_app(reader(), analysis_reader=DATA))
FIELDS = ("ema_20", "ema_50", "bb_middle", "bb_upper", "bb_lower", "rsi_14")
TOLERANCE = 1e-9


def get(url: str, **params: Any) -> Any:
    return cast(Response, client.get(url, params=params))  # pyright: ignore[reportUnknownMemberType]


def url(symbol: str, kind: str = "indicators") -> str:
    return f"/v1/assets/{asset_public_id(symbol)}/{kind}"


def iso_ms(value: str) -> int:
    return int(datetime.fromisoformat(value).timestamp() * 1000)


def _talib(closes: list[float]) -> list[dict[str, float]]:
    c = np.array(closes)
    upper, middle, lower = talib.BBANDS(c, 20, 2.0, 2.0)
    cols = {
        "ema_20": talib.EMA(c, 20),
        "ema_50": talib.EMA(c, 50),
        "bb_middle": middle,
        "bb_upper": upper,
        "bb_lower": lower,
        "rsi_14": talib.RSI(c, 14),
    }
    return [{k: float(v[i]) for k, v in cols.items()} for i in range(len(closes))]


def _same(got: float | None, ref: float) -> bool:
    if math.isnan(ref):
        return got is None
    return got is not None and abs(got - ref) < TOLERANCE


@pytest.mark.parametrize(("timeframe", "hours"), [("1h", 1), ("4h", 4), ("1d", 24)])
def test_indicators_equal_talib_on_api_candles(timeframe: str, hours: int) -> None:
    # BTC nie ma luk: świece interwału z /candles (sprawdzone w api-data) dają zamknięcia,
    # na których TA-Lib liczy wzorzec.
    candles = get(url("BTC", "candles"), timeframe=timeframe, limit=200).json()["items"]
    body = get(url("BTC"), timeframe=timeframe, limit=200)
    assert body.status_code == 200, body.text
    data = body.json()
    assert data["timeframe"] == timeframe
    items = data["items"]
    assert [i["ts"] for i in items] == [c["ts"] for c in candles]  # te same świece, od najnowszej
    stamps = [iso_ms(i["ts"]) for i in items]
    assert all(a - b == hours * HOUR_MS for a, b in itertools.pairwise(stamps))
    ref = list(reversed(_talib([float(c["close"]) for c in reversed(candles)])))
    assert len(items) == 240 // hours if hours > 1 else len(items) == 200
    for item, expected in zip(items, ref, strict=True):
        if hours == 1:
            continue  # 1h: historia dłuższa niż strona, wzorzec niżej z pełnej serii
        for name in FIELDS:
            assert _same(item[name], expected[name]), (timeframe, item["ts"], name)
    if hours == 1:
        closes = [float(r.close) for r in sorted(refs(), key=lambda r: r.ts_ms) if r.base == "BTC"]
        full = list(reversed(_talib(closes)))[:200]
        for item, expected in zip(items, full, strict=True):
            for name in FIELDS:
                assert _same(item[name], expected[name]), (item["ts"], name)
        assert data["warmup"] == 40  # 240 świec historii, 200 na stronie
        assert all(i["ema_50"] is not None for i in items[:150])


def test_limit_returns_newest_and_uses_older_history() -> None:
    five = get(url("BTC"), timeframe="1h", limit=5).json()
    full = get(url("BTC"), timeframe="1h", limit=200).json()
    assert five["items"] == full["items"][:5]
    assert five["warmup"] == 235
    assert get(url("BTC"), timeframe="1h").json() == full  # domyślnie 200


def test_gap_gives_null_after_gap() -> None:
    items = {iso_ms(i["ts"]): i for i in get(url("ETH"), timeframe="1h", limit=200).json()["items"]}
    assert ETH_MISSING_MS not in items
    after = items[ETH_MISSING_MS + HOUR_MS]
    assert [after[n] for n in FIELDS] == [None] * len(FIELDS)
    assert items[ETH_MISSING_MS + 19 * HOUR_MS]["ema_20"] is None
    assert items[ETH_MISSING_MS + 20 * HOUR_MS]["ema_20"] is not None
    before = items[ETH_MISSING_MS - HOUR_MS]
    assert before["ema_20"] is not None
    assert before["ema_50"] is not None
    # mutacja: BTC w tej samej godzinie ma wartości
    btc = {iso_ms(i["ts"]): i for i in get(url("BTC"), timeframe="1h").json()["items"]}
    assert btc[ETH_MISSING_MS + HOUR_MS]["ema_20"] is not None


def _long_reader(hours: int) -> tuple[InMemoryReader, list[float]]:
    rng = random.Random(20261205)
    start = int(datetime(2025, 1, 1, tzinfo=UTC).timestamp() * 1000)
    price = 100.0
    rows: list[RefCandle] = []
    closes: list[float] = []
    for i in range(hours):
        # dryf w pierwszej części: EMA na początku okna rozgrzewki daleko od SMA okna
        price *= math.exp(rng.gauss(0.004 if i < hours - 700 else 0.0, 0.01))
        c = Decimal(str(round(price, 6)))
        rows.append(
            RefCandle(
                "BTC", QUOTE, "1h", start + i * HOUR_MS, c, c, c, c, Decimal(1), ("okx",), "single"
            )
        )
        closes.append(float(c))
    return InMemoryReader(QUOTE, NAMES, rows, {}), closes


def test_warmup_window_matches_full_history() -> None:
    hours = 2000
    store, closes = _long_reader(hours)
    app = TestClient(create_app(store))
    body = cast(Response, app.get(url("BTC"), params={"timeframe": "1h", "limit": 200}))  # pyright: ignore[reportUnknownMemberType]
    data = body.json()
    assert data["warmup"] == INDICATOR_WARMUP == 500
    full = list(reversed(_talib(closes)))[:200]  # wzorzec: TA-Lib od początku historii
    # Kryterium rozgrzewki: różnica względem ceny < 1e-9 (EMA 50 po 500 świecach "pamięta"
    # (49/51)^500 ≈ 2e-9 odchylenia startowego, a to odchylenie jest ułamkiem ceny); RSI
    # w skali 0..100 bezwzględnie < 1e-9.
    recent = list(reversed(closes))[:200]
    worst = 0.0
    for item, expected, close in zip(data["items"], full, recent, strict=True):
        for name in FIELDS:
            assert item[name] is not None
            scale = 1.0 if name == "rsi_14" else close
            worst = max(worst, abs(item[name] - expected[name]) / scale)
    assert worst < TOLERANCE, worst
    # test ma moc: rozgrzewka 60 świec dałaby różnicę o rzędy większą niż próg
    short = _talib(closes[-260:])
    assert abs(short[-200]["ema_50"] - full[199]["ema_50"]) / recent[199] > 1e-6


def test_errors_and_empty_asset() -> None:
    unknown = "00000000-0000-0000-0000-000000000000"
    assert get(f"/v1/assets/{unknown}/indicators", timeframe="1h").status_code == 404
    assert get("/v1/assets/nie-uuid/indicators", timeframe="1h").status_code == 422
    assert get(url("BTC")).status_code == 422  # brak interwału
    assert get(url("BTC"), timeframe="15m").status_code == 422
    assert get(url("BTC"), timeframe="1h", limit=0).status_code == 422
    assert get(url("BTC"), timeframe="1h", limit=201).status_code == 422
    empty = get(url("DOGE"), timeframe="1h")
    assert empty.status_code == 200
    assert empty.json() == {"timeframe": "1h", "warmup": 0, "items": []}
    assert get(url("BTC"), timeframe="1h").headers["content-security-policy"]
    bare = TestClient(create_app())
    assert cast(Response, bare.get(url("BTC"), params={"timeframe": "1h"})).status_code == 503  # pyright: ignore[reportUnknownMemberType]


def _mean(values: list[float]) -> float:
    return math.fsum(values) / len(values)


def test_brier_by_day_equals_independent_computation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(analysis_router, "load_walkforward_report", lambda: None)
    body = get("/v1/agents/trend/metrics").json()
    rows = DATA.settlements(["trend", "baseline_50", "baseline_freq"])
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    expected: dict[str, dict[str, list[float]]] = {}
    for s in rows:
        day = (epoch + timedelta(milliseconds=s.forecast.key.as_of_ms)).date().isoformat()
        p = cast(float, s.forecast.p_up)
        y = 1.0 if s.realized_return > 0 else 0.0
        expected.setdefault(day, {}).setdefault(s.forecast.key.agent, []).append((p - y) ** 2)
    series = body["brier_by_day"]
    assert [p["day"] for p in series] == sorted(expected)
    assert len(series) == 40
    for point in series:
        day = expected[point["day"]]
        assert point["n"] == len(day["trend"]) == 6  # 2 aktywa × godziny 0, 6 i 13
        assert point["brier"] == pytest.approx(_mean(day["trend"]), abs=1e-12)
        assert point["brier_baseline_50"] == pytest.approx(0.25, abs=1e-12)
        assert point["brier_baseline_freq"] == pytest.approx(_mean(day["baseline_freq"]), abs=1e-12)
    # średnia ważona dni = Brier całego bloku (ta sama definicja co `live_all_hours`)
    total = sum(p["brier"] * p["n"] for p in series) / sum(p["n"] for p in series)
    assert total == pytest.approx(body["live_all_hours"]["brier"], abs=1e-12)
    assert len({round(p["brier"], 9) for p in series}) > 30  # dni się różnią (moc testu)
    # agent bez p_up (kwantyle): brak serii, nie zera
    assert get("/v1/agents/risk/metrics").json()["brier_by_day"] == []
    # punkt odniesienia jako agent: własny Brier = kolumna odniesienia
    base = get("/v1/agents/baseline_freq/metrics").json()["brier_by_day"]
    assert all(p["brier"] == pytest.approx(p["brier_baseline_freq"], abs=1e-12) for p in base)


def test_brier_by_day_baseline_only_on_agent_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    """Punkt odniesienia liczony tylko na chwilach, w których agent ma prognozę."""
    monkeypatch.setattr(analysis_router, "load_walkforward_report", lambda: None)
    rows = DATA.settlements(["trend", "baseline_50", "baseline_freq"])
    first_day = min(s.forecast.key.as_of_ms for s in rows) // 86_400_000
    kept = [
        s
        for s in rows
        if not (
            s.forecast.key.agent == "trend"
            and s.forecast.key.as_of_ms // 86_400_000 == first_day
            and s.forecast.key.asset == "ETH"
        )
    ]
    series = analysis_router.brier_by_day("trend", kept)
    day0 = series[0]
    assert day0.n == 3
    freq = [
        (cast(float, s.forecast.p_up) - (1.0 if s.realized_return > 0 else 0.0)) ** 2
        for s in kept
        if s.forecast.key.agent == "baseline_freq"
        and s.forecast.key.as_of_ms // 86_400_000 == first_day
        and s.forecast.key.asset == "BTC"
    ]
    assert len(freq) == 3
    assert day0.brier_baseline_freq == pytest.approx(_mean(freq), abs=1e-12)
    # dzień bez żadnej prognozy agenta znika z serii (nie pokazujemy zera)
    none = [
        s
        for s in rows
        if not (
            s.forecast.key.agent == "trend" and s.forecast.key.as_of_ms // 86_400_000 == first_day
        )
    ]
    assert len(analysis_router.brier_by_day("trend", none)) == len(series) - 1


def test_brier_by_day_day_boundary_and_order() -> None:
    """Drugi audyt E12b, U6 (A01, A09): prognozy z 23:00 i 00:00 UTC trafiają do swoich dni
    UTC, a dni są rosnąco także przy rozliczeniach w odwrotnej kolejności."""
    rows = DATA.settlements(["trend", "baseline_50", "baseline_freq"])

    def shifted(s: Any, delta_ms: int) -> Any:
        original = s.forecast.key
        moved_at = original.as_of_ms + delta_ms
        moved_key = dataclasses.replace(original, as_of_ms=moved_at)
        return dataclasses.replace(s, forecast=dataclasses.replace(s.forecast, key=moved_key))

    # godziny 0, 6 i 13 → 23:00 dnia poprzedniego, 5:00 i 12:00 (granica dnia w danych)
    moved = [shifted(s, -HOUR_MS) for s in reversed(rows)]
    hours = {
        datetime.fromtimestamp(s.forecast.key.as_of_ms / 1000, UTC).hour
        for s in moved
        if s.forecast.key.agent == "trend"
    }
    assert 23 in hours
    assert 0 not in hours
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    expected: dict[str, list[float]] = {}
    for s in moved:
        if s.forecast.key.agent != "trend":
            continue
        day = (epoch + timedelta(milliseconds=s.forecast.key.as_of_ms)).date().isoformat()
        y = 1.0 if s.realized_return > 0 else 0.0
        expected.setdefault(day, []).append((cast(float, s.forecast.p_up) - y) ** 2)
    series = analysis_router.brier_by_day("trend", moved)
    assert [p.day for p in series] == sorted(expected)
    for point in series:
        assert point.n == len(expected[point.day])
        assert point.brier == pytest.approx(_mean(expected[point.day]), abs=1e-12)
    # moc testu: pierwszy dzień ma tylko prognozy 5:00 i 12:00, a ostatni dzień z 23:00
    assert {p.n for p in series} != {6}
