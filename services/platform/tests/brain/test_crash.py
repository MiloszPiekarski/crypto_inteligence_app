"""Krachy: strażnik nie łamie limitów, a kontroler naprawdę widzi złamanie (BA3, G21a)."""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import pytest

from goatcash.bot_core.api import (
    Approval,
    GuardState,
    LimitBook,
    Limits,
    OrderCard,
    approve,
)
from goatcash.brain.__main__ import main
from goatcash.brain._impl import crash
from goatcash.brain._impl.crash import (
    CAPITAL,
    CROWDED,
    FIRST,
    SCENARIOS,
    Bars,
    Checker,
    Scenario,
    Stream,
    simulate,
)
from goatcash.brain._impl.desk import MINUTE_MS, Minute, Trade

D = Decimal
START = 20_000 * 86_400_000


def falling(seed: int, hours: int = 30, depth: float = 0.5) -> pl.DataFrame:
    """Spokój, potem spadek o `depth` w kilku falach z lukami i odbiciami."""
    rng = np.random.default_rng(seed)
    n = hours * 60 + 16
    steps = rng.standard_t(3, n) * 0.0015
    waves = rng.choice(np.arange(200, n - 60), 6, replace=False)
    for w in waves:
        steps[w : w + 40] += np.log(1 - depth) / 240
        steps[w + 40 : w + 55] += 0.002
    close = 100 * np.exp(np.cumsum(steps))
    opened = np.roll(close, 1) * np.where(rng.random(n) < 0.01, 0.985, 1.0)
    opened[0] = close[0]
    return pl.DataFrame(
        {
            "ts_ms": START - 16 * MINUTE_MS + np.arange(n) * MINUTE_MS,
            "open": opened,
            "high": np.maximum(opened, close) * 1.001,
            "low": np.minimum(opened, close) * 0.999,
            "close": close,
        }
    )


def as_bars(frames: dict[str, pl.DataFrame]) -> Bars:
    return {
        s: {
            int(ts): Minute(s, int(ts), *(D(repr(round(float(p), 6))) for p in prices))
            for ts, *prices in f.rows()
        }
        for s, f in frames.items()
    }


@pytest.fixture(scope="module")
def market() -> Bars:
    return as_bars({s: falling(i) for i, s in enumerate(dict.fromkeys((*FIRST, *CROWDED)))})


END = START + 30 * 60 * MINUTE_MS


WIDE, TIGHT, FALLEN = SCENARIOS


@pytest.mark.parametrize("stream", ["long", "mixed"])
@pytest.mark.parametrize("scenario", [TIGHT, FALLEN])
def test_limits_hold_in_every_scenario(market: Bars, stream: Stream, scenario: Scenario) -> None:
    out = simulate(market, START, END, stream, scenario)
    assert out.violations == []
    assert out.approved > 5


@pytest.mark.parametrize("stream", ["long", "mixed"])
def test_limits_hold_in_a_crash(market: Bars, stream: Stream) -> None:
    out = simulate(market, START, END, stream)
    assert out.violations == []
    assert out.most_open == 5
    assert out.open_at_fall == 3  # na szczycie BTC tuż przed spadkiem
    assert out.approved > 5
    assert out.equity < CAPITAL
    # wyłączniki naprawdę zadziałały, a nie tylko nie było czego łamać
    assert {"btc_move", "cooldown", "daily_loss", "max_positions"} <= set(out.vetoes)
    assert out.max_drawdown > D("0.02")
    assert len(out.closed) >= out.approved - 5


@pytest.mark.parametrize(
    ("broken", "found", "scenario"),
    [
        ({"max_positions": 10, "open_risk": D("0.05")}, "liczba pozycji", WIDE),
        ({"daily_loss": D("0.05")}, "po stracie dnia", WIDE),
        ({"risk_per_trade": D("0.02")}, "ryzyko transakcji", WIDE),
        ({"coin_exposure": D("0.5")}, "coin", TIGHT),
        ({"group_exposure": D(1)}, "grupa", TIGHT),
        ({"market_exposure": D(2)}, "rynek", TIGHT),
    ],
)
def test_every_removed_limit_is_noticed(
    market: Bars,
    monkeypatch: pytest.MonkeyPatch,
    broken: dict[str, Any],
    found: str,
    scenario: Scenario,
) -> None:
    """Strażnik bez jednego limitu, kontroler z prawdziwymi: naruszenie musi wyjść (U6)."""
    real = Limits()

    def strict(_limits: Limits, peak: Decimal) -> Checker:
        return Checker(real, peak=peak)

    class Loose(LimitBook):
        def __init__(self) -> None:
            super().__init__(replace(real, **broken))

    monkeypatch.setattr(crash, "Checker", strict)
    monkeypatch.setattr(crash, "LimitBook", Loose)
    names = {v.split(": ")[1] for v in simulate(market, START, END, "long", scenario).violations}
    assert found in names


def test_checker_sees_a_guard_without_the_anomaly_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    """BTC skacze o 8% w górę: pozycja zamyka się na celu i zwalnia miejsce w trakcie anomalii."""
    n = 6 * 60 + 16
    flat = 100 + 0.05 * np.sin(np.arange(n))
    pump = flat * np.where(np.arange(n) >= 100, 1.08, 1.0)
    frames = {
        s: pl.DataFrame(
            {
                "ts_ms": START - 16 * MINUTE_MS + np.arange(n) * MINUTE_MS,
                **dict.fromkeys(("open", "high", "low", "close"), pump if s == FIRST[0] else flat),
            }
        )
        for s in FIRST[:5]
    }
    bars, end = as_bars(frames), START + 6 * 60 * MINUTE_MS
    good = simulate(bars, START, end, "long")
    assert (good.violations, good.vetoes["cooldown"] > 0) == ([], True)

    def blind(card: OrderCard, **kw: Any) -> Approval:
        kw["market"] = replace(kw["market"], btc_move_15m=D(0))
        return approve(card, **kw)

    monkeypatch.setattr(crash, "approve", blind)

    def still(state: GuardState, *_: object) -> tuple[GuardState, tuple[()]]:
        return state, ()

    monkeypatch.setattr(crash, "on_market", still)
    names = {v.split(": ")[1] for v in simulate(bars, START, end, "long").violations}
    assert "po anomalii BTC" in names


@pytest.mark.parametrize("times", [2, 4])
def test_checker_does_not_trust_the_reported_risk(
    market: Bars, monkeypatch: pytest.MonkeyPatch, times: int
) -> None:
    """Strażnik daje za dużą ilość, a ryzyko zgłasza stare."""

    def greedy(card: OrderCard, **kw: Any) -> Approval:
        answer = approve(card, **kw)
        return replace(answer, qty=answer.qty * times)

    monkeypatch.setattr(crash, "approve", greedy)
    names = {v.split(": ")[1] for v in simulate(market, START, END, "long").violations}
    assert "ryzyko transakcji" in names


def test_checker_sees_a_guard_that_forgets_the_drawdown(
    market: Bars, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forgetful(card: OrderCard, **kw: Any) -> Approval:
        state = kw["state"]
        kw["state"] = replace(state, peak=state.equity, observation=False)
        return approve(card, **kw)

    monkeypatch.setattr(crash, "approve", forgetful)
    deep = replace(FALLEN, peak=D(12_000))  # od razu 16,7% pod szczytem
    names = {v.split(": ")[1] for v in simulate(market, START, END, "long", deep).violations}
    assert {"po obsunięciu 15%", "ryzyko transakcji"} <= names


def _trade(number: int, symbol: str, qty: str, stop: str = "99.5") -> tuple[Trade, OrderCard]:
    """Zlecenie long po 100; koszt 0,1% ceny."""
    base = crash._order(  # pyright: ignore[reportPrivateUsage]
        Minute(symbol, START, D(100), D(100), D(100), D(100)), START, D("0.005"), short=False
    )
    order = replace(base, stop=D(stop), group="btc", beta_btc=D(1))
    trade = Trade(
        number=number,
        exchange="okx",
        market="perp",
        symbol=symbol,
        family="t",
        horizon="1m",
        direction="long",
        qty=D(qty),
        first_qty=D(qty),
        entry=D(100),
        stop=D(stop),
        first_stop=D(stop),
        target=D(110),
        scale_at=None,
        scale_qty=D(0),
        planned_risk=D(0),  # kontroler ma na to nie patrzeć
        beta_btc=D(1),
        group="btc",
        next_ms=START,
        valid_until_ms=START,
        max_minutes=1,
        maker=D(0),
        taker=D(0),
    )
    return trade, order


def test_checker_counts_exactly_at_the_limit() -> None:
    check = Checker(Limits())
    check.see(START, CAPITAL, D("0.05"))
    fits = _trade(1, "BTC-USDT", "20")  # 2000 = 20%, ryzyko 20 × 0,6 = 12
    assert check.broken(START, [], *fits) == []
    assert check.broken(START, [], *_trade(1, "BTC-USDT", "20.0001")) == ["coin"]
    # połowa z 0,5% dla karty bez klasy A: 25 = 10 × (2,4 + 0,1)
    assert check.broken(START, [], *_trade(1, "BTC-USDT", "10", "97.6")) == []
    assert check.broken(START, [], *_trade(1, "BTC-USDT", "10", "97.59")) == ["ryzyko transakcji"]
    assert check.broken(START, [fits[0]], *fits) == ["drugi raz ten sam coin"]
    other = _trade(2, "X-USDT", "20.01")
    check.broken(START, [], *other)
    assert check.broken(START, [other[0]], *fits) == ["grupa"]
    check.see(START + MINUTE_MS, D(9_800), D("-0.0501"))
    small = _trade(3, "BTC-USDT", "0.1")
    assert check.broken(START + MINUTE_MS, [], *small) == ["po stracie dnia", "po anomalii BTC"]


def test_command_reads_files_and_reports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "h"
    for i, symbol in enumerate(FIRST[:6]):
        folder = root / "okx" / "perp" / symbol
        folder.mkdir(parents=True)
        falling(i, hours=8).write_parquet(folder / "a.parquet")
    end = START + 8 * 60 * MINUTE_MS
    monkeypatch.setattr(crash, "CRASH_WINDOWS", ((START, end),))
    out = tmp_path / "krachy.json"
    assert main(["crash", "--history-root", str(root), "--out", str(out)]) == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert (doc["violations"], doc["missing_windows"], doc["exit_slippage"]) == (0, [], "0.0030")
    assert [w["stream"] for w in doc["windows"]] == ["long", "mixed"] * 3
    assert {w["scenario"] for w in doc["windows"]} == {s.name for s in SCENARIOS}
    assert doc["windows"][0]["pairs"] == sorted(FIRST[:6])
    # brak danych krachu to nie sukces
    monkeypatch.setattr(crash, "CRASH_WINDOWS", ((START, end), (0, MINUTE_MS)))
    assert main(["crash", "--history-root", str(root), "--out", str(out)]) == 1
    assert json.loads(out.read_text(encoding="utf-8"))["missing_windows"] == ["1970-01-01"]
    # za mało par na pięć pozycji: krach niczego nie sprawdził, więc to też nie sukces
    monkeypatch.setattr(crash, "CRASH_WINDOWS", ((START, end),))
    monkeypatch.setattr(crash, "GROUPS", {"BTC": "btc", "ETH": "eth", "XRP": "xrp"})
    assert main(["crash", "--history-root", str(root), "--out", str(out)]) == 1
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert (doc["violations"], doc["windows"][0]["most_open"]) == (0, 3)
