"""Zgodność biurka na żywo z badaniem na historii (BA4): ten sam mózg, te same świece."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any, cast

import numpy as np
import polars as pl
import pytest
from test_feed import NOW, Exchange
from test_service import Memory

from goatcash.brain.__main__ import main
from goatcash.brain._impl import compare_cli, service
from goatcash.brain._impl.compare import (
    History,
    Key,
    Order,
    Seen,
    candidates,
    compare,
    holes,
    key_of,
    lab_result,
    on_card,
    seen,
    text,
    watched,
)
from goatcash.brain._impl.crash_live import HistoryFeed, Past, to_hours
from goatcash.brain._impl.decision import Regime
from goatcash.brain._impl.desk import Closed
from goatcash.brain._impl.feed import OKX_CANDLES, OKX_FUNDING, OKX_HISTORY, FeedError, LiveFeed
from goatcash.brain._impl.labels import Candidate, Side
from goatcash.brain._impl.ledger import Row
from goatcash.brain._impl.live import BTC, DAY_MS, HOUR_MS, MINUTE_MS, Snapshot, last_closed
from goatcash.brain._impl.results import closed_trades
from goatcash.brain._impl.service import CLOSE_GRACE_MS, LiveBrain

D = Decimal
START = 20_000 * DAY_MS
WARMUP_DAYS = 14
SYMBOLS = (BTC, "ETH-USDT", "XRP-USDT", "DOGE-USDT")
LIVED = 9 * 60  # minut pracy mózgu
FUNDING = pl.DataFrame({"ts_ms": [0], "value": [0.0]})


def market(seed: int = 5) -> dict[str, History]:
    """Spokojny rynek, który co jakiś czas odskakuje od średniej i do niej wraca."""
    n = WARMUP_DAYS * 1440 + LIVED
    ts = START - WARMUP_DAYS * DAY_MS + np.arange(n) * MINUTE_MS
    rng = np.random.default_rng(seed)
    out: dict[str, History] = {}
    for symbol in SYMBOLS:
        steps = rng.standard_t(4, n) * 0.0012
        level = np.zeros(n)
        for i in range(1, n):
            level[i] = 0.985 * level[i - 1] + steps[i]
        close = 100 * np.exp(level)
        close = np.round(close, 2)  # ceny na kroku giełdy: bywają równe stopowi i celowi
        opened = np.concatenate([close[:1], close[:-1]])
        minutes = pl.DataFrame(
            {
                "ts_ms": ts,
                "open": opened,
                "high": np.round(np.maximum(opened, close) * 1.0004, 2),
                "low": np.round(np.minimum(opened, close) * 0.9996, 2),
                "close": close,
                "known_at_ms": ts + MINUTE_MS + 1_000,
            }
        )
        rates = np.full(len(ts[::60]), 0.0002)
        if symbol == "DOGE-USDT":
            rates[WARMUP_DAYS * 24 + 2 : WARMUP_DAYS * 24 + 5] = 0.0009  # skaner carry
        funding = pl.DataFrame({"ts_ms": ts[::60] + 7, "value": rates})
        out[symbol] = History(minutes, to_hours(minutes), funding)
    return out


@dataclass(frozen=True)
class Lived:
    market: dict[str, History]
    rows: list[Row]
    to_ms: int

    def closed(self) -> list[Closed]:
        return closed_trades(self.rows)

    def filled(self) -> list[Closed]:
        return [c for c in self.closed() if c.price is not None]

    def bodies(self) -> list[str]:
        return [r.body for r in self.rows if r.kind == "cycle"]

    def brain(self) -> Seen:
        return seen(self.bodies(), START, self.to_ms)

    def report(self, histories: dict[str, History] | None = None, **change: Any) -> dict[str, Any]:
        return compare(
            change.get("closed", self.closed()),
            change.get("brain", self.brain()),
            self.market if histories is None else histories,
            START,
            self.to_ms,
            change.get("missing"),
        )


@pytest.fixture(scope="module")
def lived() -> Lived:
    """Prawdziwa pętla decyzji minuta po minucie: skanery, silnik, strażnik, biurko, dziennik."""
    history = market()
    feed = HistoryFeed(
        Past(
            {s: h.minutes for s, h in history.items()},
            {s: h.hours for s, h in history.items()},
            {s: h.funding for s, h in history.items()},
        )
    )
    memory = Memory(lambda: feed.now)

    def calm(snap: Snapshot) -> Regime:
        return Regime("range", D(1), snap.now_ms // HOUR_MS * HOUR_MS, "test")

    live = LiveBrain(cast(LiveFeed, feed), regime=calm)
    end = START + LIVED * MINUTE_MS
    for minute in range(START, end, MINUTE_MS):
        feed.now = minute + CLOSE_GRACE_MS
        live.decide(memory.brain())
    return Lived(history, memory.saved, end)


def test_same_days_live_and_on_history_agree(lived: Lived) -> None:
    r = lived.report()
    assert r["cycles"] == LIVED
    assert r["chances_live"] == r["chances_lab"] == r["chances_both"] > 100
    assert r["trades"] >= 6
    assert {"carry", "mean_reversion", "squeeze"} <= {
        k.family for k in seen(lived.bodies(), START, lived.to_ms).chances
    }
    assert r["unfilled"] >= 1
    assert r["orders"] == r["trades"] + r["unfilled"] + r["running"]
    assert r["problems"] == []
    assert r["same"] == r["trades"] + r["unfilled"]
    assert {k.horizon for k in map(key_of, lived.closed())} == {"1m", "1h"}
    assert {c.end for c in lived.closed()} == {"stop", "target", "expired"}
    assert r["gaps"] < 1e-6 < r["scale"]
    assert r["raw_net"] != pytest.approx(r["lab_net"], abs=0.01)  # krok ceny zmienia wynik
    assert r["passed"] is True
    said = text(r)
    assert "(100,00%)" in said
    assert "\nzgodne: każda transakcja tak samo" in said
    assert "nie dowód zysku" in said


def test_numbers_are_the_same_as_counted_by_hand(lived: Lived) -> None:  # noqa: PLR0912
    """Etykieta liczona drugi raz, prostą pętlą po minutach i bez wspólnego kodu."""
    checked, orders = 0, lived.brain().orders
    for done in lived.closed():
        t, key = done.trade, key_of(done)
        history = lived.market[t.symbol]
        cand = candidates(t.symbol, history, START, lived.to_ms)[key]
        got = lab_result(cand, orders[key], history)
        sign = 1 if cand.side == "long" else -1
        target = cand.reference + cand.target_r * (cand.reference - cand.stop)
        rates = {ts // MINUTE_MS * MINUTE_MS: v for ts, v in history.funding.rows()}
        opened, paid, end = None, 0.0, None
        first = key.decided_ms + MINUTE_MS
        rows = history.minutes.filter(pl.col("ts_ms") >= first).iter_rows(named=True)
        for bar in rows:
            ts, best, worst = bar["ts_ms"], bar["high"], bar["low"]
            if sign < 0:
                best, worst = worst, best
            if opened is None:
                if ts >= first + 60 * MINUTE_MS:
                    break
                if sign * (worst - cand.reference) >= 0:
                    continue
                opened = ts
                if sign * (worst - cand.stop) <= 0:
                    end = ("stop", ts, cand.stop)
                    break
                continue
            paid -= sign * rates.get(ts, 0.0) * bar["open"]
            if sign * (bar["open"] - cand.stop) <= 0:
                end = ("stop", ts, bar["open"])
            elif sign * (worst - cand.stop) <= 0:
                end = ("stop", ts, cand.stop)
            elif sign * (best - target) > 0:
                end = ("target", ts, target)
            elif ts == opened + (cand.max_minutes - 1) * MINUTE_MS:
                end = ("time", ts, bar["close"])
            if end:
                break
        if opened is None:
            assert got.reason == "unfilled"
            continue
        assert end is not None
        assert (got.reason, got.entry_ms, got.exit_ms) == (end[0], opened, end[1])
        rate = 0.0002 if end[0] == "target" else 0.0008
        costs = cand.reference * 0.0002 + end[2] * rate
        by_hand = sign * (end[2] - cand.reference) - costs + paid
        assert got.r_net * got.risk == pytest.approx(by_hand, abs=1e-9)
        checked += 1
    assert checked >= 6


def test_price_equal_to_the_target_does_not_pass_it() -> None:
    """Zapis celu w R ma skończoną liczbę cyfr, a ceny giełdy często trafiają dokładnie w cel."""
    sides: tuple[tuple[Side, int], ...] = (("long", 1), ("short", -1))
    for side, sign in sides:
        for n in range(1, 60):
            entry, stop = D("99.97"), D("99.97") - sign * D(n) / 100
            goal = entry + sign * D(3 * n + 7) / 100
            order = Order(entry, stop, goal, D(1), START, START + HOUR_MS, 60, 1)
            for past, ended in ((0, "unknown"), (1, "target")):
                best = float(goal + sign * D(past) / 100)
                price = float(entry - sign * D("0.005"))  # wypełnia zlecenie, nie rusza stopu
                rows = [(START + i * MINUTE_MS, price) for i in range(3)]
                minutes = pl.DataFrame(
                    {
                        "ts_ms": [ts for ts, _ in rows],
                        "open": [p for _, p in rows],
                        "high": [max(p, best) for _, p in rows],
                        "low": [min(p, best) for _, p in rows],
                        "close": [p for _, p in rows],
                    }
                )
                cand = Candidate("squeeze", side, START - MINUTE_MS, 1.0, 1.0, 1.0, 100)
                history = History(minutes, minutes, FUNDING)
                got = lab_result(on_card(cand, order), order, history)
                assert got.reason == ended, (side, n, past)


@pytest.mark.parametrize(
    ("touched", "late", "ended"),
    [(0, 0, "stop"), (0, 1, "unfilled"), (59, 0, "stop"), (59, 1, "stop"), (60, 1, "unfilled")],
)
def test_order_lives_from_its_own_minute_to_the_end_of_the_hour(
    touched: int, late: int, ended: str
) -> None:
    """Karta zapisana minutę później nie wypełni się wstecz, ale nie traci końca okna."""
    n = 70
    minutes = pl.DataFrame(
        {
            "ts_ms": START + np.arange(n) * MINUTE_MS,
            "open": np.full(n, 101.0),
            "high": np.full(n, 101.0),
            "low": np.where(np.arange(n) == touched, 90.0, 100.5),
            "close": np.full(n, 101.0),
        }
    )
    order = Order(D(100), D(95), D(110), D(1), START + late * MINUTE_MS, START + HOUR_MS, 60, 1)
    cand = Candidate("squeeze", "long", START - MINUTE_MS, 100.0, 95.0, 2.0, 5)
    assert lab_result(cand, order, History(minutes, minutes, FUNDING)).reason == ended


# --- co sprawdzian ma zobaczyć -------------------------------------------------------------


def failed(r: dict[str, Any], why: str) -> bool:
    return r["passed"] is False and any(why in p for p in r["problems"]) and why in text(r)


def test_result_better_than_the_market_is_seen(lived: Lived) -> None:
    better = [replace(c, net=c.net + abs(c.net) / 80) for c in lived.closed()]
    assert failed(lived.report(closed=better), "różnice wyników to 1,2")
    nearly = [replace(c, net=c.net + abs(c.net) / 125) for c in lived.closed()]
    assert lived.report(closed=nearly)["passed"] is True  # 0,8%


def test_opposite_errors_do_not_cancel_out(lived: Lived) -> None:
    first, second, *rest = lived.closed()
    moved = [replace(first, net=first.net + 50), replace(second, net=second.net - 50), *rest]
    assert failed(lived.report(closed=moved), "różnice wyników")


def test_every_lost_trade_is_seen(lived: Lived) -> None:
    """Karta ze zgodą bez zakończenia, choć w badaniu transakcja dawno się skończyła."""
    closed = lived.closed()
    old = [c for c in closed if c.at_ms < lived.to_ms - 12 * MINUTE_MS]
    assert {c.end for c in old} == {"stop", "target", "expired"}
    for lost in old:
        r = lived.report(closed=[c for c in closed if c is not lost])
        assert failed(r, "na żywo bez końca")
        assert len(r["problems"]) == 1
    assert len(lived.report(closed=[])["problems"]) == len(old)


def test_desk_gets_ten_minutes_to_write_the_end(lived: Lived) -> None:
    done = next(c for c in lived.filled() if c.end == "target")
    key = key_of(done)
    history = lived.market[key.symbol]
    brain = replace(lived.brain(), orders={key: lived.brain().orders[key]}, chances=frozenset())
    later = frozenset({lived.to_ms // MINUTE_MS + 100})  # mózg pracuje, okazji nie porównujemy
    for minutes, running in ((9, 1), (10, 0)):
        last = done.at_ms + minutes * MINUTE_MS
        cut = replace(history, minutes=history.minutes.filter(pl.col("ts_ms") <= last))
        r = lived.report({key.symbol: cut}, closed=[], brain=replace(brain, cycles=later))
        assert r["running"] == running
        assert r["passed"] is (None if running else False)
        # świece są całe, ale mózg stanął: sam dopisze koniec po starcie
        stopped = replace(brain, cycles=frozenset({last // MINUTE_MS}))
        r = lived.report({key.symbol: history}, closed=[], brain=stopped)
        assert r["running"] == running
        assert r["stopped_ms"] == last
        assert "mózg nie pracuje od 2024-10-04T" in text(r)
    assert lived.report()["stopped_ms"] is None


def test_order_that_just_expired_is_not_lost_yet(lived: Lived) -> None:
    done = next(c for c in lived.closed() if c.end == "expired")
    key, brain = key_of(done), lived.brain()
    history = lived.market[key.symbol]
    until = brain.orders[key].valid_until_ms
    later = frozenset({lived.to_ms // MINUTE_MS + 100})
    only = replace(brain, orders={key: brain.orders[key]}, chances=frozenset(), cycles=later)
    for minutes, running in ((5, 1), (12, 0)):
        last = until + minutes * MINUTE_MS
        cut = replace(history, minutes=history.minutes.filter(pl.col("ts_ms") <= last))
        assert lived.report({key.symbol: cut}, closed=[], brain=only)["running"] == running


def test_open_card_unknown_to_the_study_is_named(lived: Lived) -> None:
    first, *_ = lived.filled()
    brain = lived.brain()
    odd = replace(key_of(first), family="breakout")
    orders = {odd: brain.orders[key_of(first)]}
    r = lived.report(closed=[], brain=replace(brain, orders=orders))
    assert failed(r, "badanie nie zna tej okazji")


def test_carry_on_the_rate_from_before_the_settlement_is_still_checked(lived: Lived) -> None:
    """Giełda rozlicza o pełnej godzinie, a mózg poznaje stawkę chwilę później: badanie takiej
    okazji nie widzi, ale koniec transakcji umie policzyć z samej karty."""
    first = next(c for c in lived.filled() if key_of(c).decided_ms % HOUR_MS == 0)
    after = next(c for c in lived.filled() if key_of(c).decided_ms % HOUR_MS == 20 * MINUTE_MS)
    brain = lived.brain()

    def as_carry(done: Closed) -> tuple[Closed, Seen]:
        moved = replace(done, trade=replace(done.trade, family="carry"))
        return moved, replace(brain, orders={key_of(moved): brain.orders[key_of(done)]})

    done, only = as_carry(first)
    r = lived.report(closed=[done], brain=only)
    assert (r["late_rates"], r["same"], r["trades"], r["passed"]) == (1, 1, 1, True)
    assert r["gaps"] < 1e-6
    assert "carry na stawce sprzed rozliczenia: 1" in text(r)
    wrong = replace(done, net=done.net + 5)
    assert failed(lived.report(closed=[wrong], brain=only), "różnice wyników")
    assert failed(lived.report(closed=[], brain=only), "na żywo bez końca")
    done, only = as_carry(after)
    assert failed(lived.report(closed=[done], brain=only), "badanie nie zna tej okazji")


def test_card_that_came_late_is_counted(lived: Lived) -> None:
    done = lived.filled()[0]
    key, brain = key_of(done), lived.brain()
    order = brain.orders[key]
    late = replace(order, enter_from_ms=order.enter_from_ms + MINUTE_MS)
    r = lived.report(brain=replace(brain, orders={**brain.orders, key: late}))
    assert r["late_entries"] == 1
    assert "wejście możliwe później niż w badaniu: 1" in text(r)
    assert lived.report()["late_entries"] == 0


@pytest.mark.parametrize("change", ["end", "exit", "entry"])
def test_same_money_with_another_end_is_not_the_same(lived: Lived, change: str) -> None:
    first, *rest = lived.filled()
    opened = first.trade.opened_ms
    assert opened is not None
    moved = {
        "end": replace(first, end="time"),
        "exit": replace(first, at_ms=first.at_ms + MINUTE_MS),
        "entry": replace(first, trade=replace(first.trade, opened_ms=opened - MINUTE_MS)),
    }[change]
    others = [c for c in lived.closed() if c.price is None]
    r = lived.report(closed=[moved, *rest, *others])
    assert r["gaps"] < 1e-6
    assert failed(r, "inny koniec albo inna minuta")


def test_brain_that_misses_chances_fails(lived: Lived) -> None:
    brain = lived.brain()
    few = frozenset(sorted(brain.chances)[: len(brain.chances) * 97 // 100])
    assert failed(lived.report(brain=replace(brain, chances=few)), "wspólnych okazji tylko 9")
    most = frozenset(sorted(brain.chances)[1:])
    assert lived.report(brain=replace(brain, chances=most))["passed"] is True


def test_disagreement_is_never_called_too_little_data(lived: Lived) -> None:
    first, *_ = lived.filled()
    key, brain = key_of(first), lived.brain()
    only = replace(brain, orders={key: brain.orders[key]})
    # na żywo nic się nie wypełniło, a w badaniu tak
    idle = replace(first, end="expired", price=None, net=D(0), costs=D(0))
    idle = replace(idle, trade=replace(idle.trade, opened_ms=None))
    assert failed(lived.report(closed=[idle], brain=only), "inny koniec")
    # badanie nie zna jedynej transakcji
    odd = replace(first, trade=replace(first.trade, family="breakout"))
    strange = replace(brain, orders={key_of(odd): brain.orders[key]})
    assert failed(lived.report(closed=[odd], brain=strange), "badanie nie zna tej okazji")
    # transakcja bez karty, którą zamknął strażnik
    flat = replace(first, end="flatten")
    r = lived.report(closed=[flat], brain=replace(brain, orders={}))
    assert failed(r, "bez karty ze zgodą strażnika")
    # a bez żadnej transakcji i bez niezgodności naprawdę nie ma czego ocenić
    empty = lived.report(closed=[], brain=replace(brain, orders={}))
    assert empty["passed"] is None
    assert "nie da się ocenić: żadna transakcja" in text(empty)


def test_trades_ended_by_the_guard_are_counted_apart(lived: Lived) -> None:
    first, second, *rest = lived.filled()
    others = [c for c in lived.closed() if c.price is None]
    flat = replace(first, end="flatten", net=D(-500))
    moved = replace(second, trade=replace(second.trade, tightened=True), net=D(-500))
    r = lived.report(closed=[flat, moved, *rest, *others])
    assert r["outside"] == {"flatten": 1, "po anomalii": 1}
    assert r["trades"] == len(rest)
    assert r["passed"] is True


def test_trades_from_before_the_period_are_counted(lived: Lived) -> None:
    from_ms = START + 4 * HOUR_MS
    before = sum(key_of(c).decided_ms < from_ms for c in lived.closed())
    assert before >= 2
    brain = seen(lived.bodies(), from_ms, lived.to_ms)
    r = compare(lived.closed(), brain, lived.market, from_ms, lived.to_ms)
    assert r["outside"] == {"zaczęte przed okresem": before}
    assert r["trades"] + r["unfilled"] == len(lived.closed()) - before
    assert r["passed"] is True
    assert f"poza porównaniem (zaczęte przed okresem): {before}" in text(r)


def test_pair_without_history_is_named_and_not_called_agreement(lived: Lived) -> None:
    done = lived.filled()[0]
    symbol = done.trade.symbol
    rest = {s: h for s, h in lived.market.items() if s != symbol}
    r = lived.report(rest, missing={symbol: "FeedError: dziura"})
    assert r["problems"] == []
    assert r["unchecked"] >= 1
    assert r["passed"] is None
    assert f"brak historii {symbol}: FeedError: dziura" in text(r)
    assert "brakuje historii par" in text(r)


def test_two_trades_of_one_card_and_scaled_exits_are_not_passed_over(lived: Lived) -> None:
    first = lived.filled()[0]
    assert failed(lived.report(closed=[*lived.closed(), first]), "dwie transakcje z jednej karty")
    brain, key = lived.brain(), key_of(first)
    scaled = {**brain.orders, key: replace(brain.orders[key], parts=2)}
    assert failed(lived.report(brain=replace(brain, orders=scaled)), "wyjścia na raty")


def test_other_candles_give_other_chances(lived: Lived) -> None:
    """Mózg dostał inne ceny niż te, które giełda ma w historii."""
    eth = lived.market["ETH-USDT"]
    shifted = eth.minutes.with_columns(
        pl.when(pl.col("ts_ms") >= START)
        .then(pl.col(c).shift(7).over(pl.lit(1)))
        .otherwise(pl.col(c))
        .alias(c)
        for c in ("open", "high", "low", "close")
    )
    r = lived.report({**lived.market, "ETH-USDT": replace(eth, minutes=shifted)})
    assert r["only_live"]
    assert r["only_lab"]
    assert {k.symbol for k in (*r["only_live"], *r["only_lab"])} == {"ETH-USDT"}
    said = text(r)
    assert any("wspólnych okazji tylko" in p for p in r["problems"])
    assert "okazja tylko na żywo: 2024-10-04T" in said
    assert "okazja tylko na historii: 2024-10-04T" in said
    assert r["passed"] is False  # transakcji, której badanie nie zna, nie wolno przemilczeć
    assert "nie ma okazji" in said


def test_only_minutes_when_the_brain_worked_are_asked_about(lived: Lived) -> None:
    """Przerwa w pracy to nie niezgodność, ale godzinową okazję widać przez całą godzinę."""
    bodies = lived.bodies()
    r = lived.report(brain=seen(bodies[:60] + bodies[300:], START, lived.to_ms))
    assert r["cycles"] == LIVED - 240
    assert r["only_live"] == r["only_lab"] == []
    hour = Key(START + HOUR_MS, BTC, "squeeze", "1h", "long")
    minute = replace(hour, horizon="1m")
    late = frozenset({hour.decided_ms // MINUTE_MS + 59})
    assert watched(hour, late)
    assert not watched(minute, late)
    assert not watched(hour, frozenset({hour.decided_ms // MINUTE_MS + 60}))


def test_holes_are_counted() -> None:
    ts = pl.DataFrame({"ts_ms": [0, 1, 2, 5, 6]}) * MINUTE_MS
    assert holes(ts, MINUTE_MS) == 2
    assert holes(ts[:3], MINUTE_MS) == 0
    assert holes(ts[:0], MINUTE_MS) == 0


def test_end_before_the_time_limit_is_known_already(lived: Lived) -> None:
    """Etykieta z limitem trzech dni jest `unknown`, choć stop już padł; nie wolno jej zgubić."""
    history = lived.market[BTC]
    reasons: set[str] = set()
    for key, c in candidates(BTC, history, START, lived.to_ms).items():
        start = key.decided_ms + MINUTE_MS
        order = Order(D(1), D(1), D(1), D(1), start, start + HOUR_MS, 60, 1)
        x = lab_result(replace(c, max_minutes=10**6), order, history)
        reasons.add(x.reason)
        assert x.reason not in {"stop", "target"} or x.exit_ms < lived.to_ms
    assert {"stop", "target", "unknown"} <= reasons
    assert "time" not in reasons  # koniec danych to nie koniec transakcji


# --- pobieranie i polecenie ---------------------------------------------------------------

FROM = NOW // MINUTE_MS * MINUTE_MS - 2 * DAY_MS


RATES = [NOW - 5 - i * HOUR_MS for i in range(600)]


class Rates(Exchange):
    """Atrapa z pełną historią stawek co godzinę, najnowsze najpierw, jak na OKX."""

    def _okx(self, url: str, params: dict[str, str]) -> list[Any]:
        if url != OKX_FUNDING:
            return super()._okx(url, params)
        known = [NOW + 1, *RATES]  # pierwsza jeszcze nieznana
        older = [t for t in known if t < int(params.get("after", NOW + 2))]
        return [{"fundingTime": str(t), "fundingRate": "0.0001"} for t in older[:100]]


def load(fetch: Any) -> History:
    return asyncio.run(compare_cli.load_history(fetch, BTC, FROM, NOW))


def test_history_comes_whole_and_only_closed() -> None:
    ex = Rates()
    ex.now = NOW + 3 * MINUTE_MS  # pobieranie trwa: nowsze minuty nie należą do okresu
    got = load(ex.fetch)
    for frame, width, warm in ((got.minutes, MINUTE_MS, 1_700), (got.hours, HOUR_MS, 300)):
        ts = frame["ts_ms"].to_list()
        assert ts == list(range(ts[0], last_closed(NOW, width) + 1, width))
        assert 0 <= FROM - warm * width - ts[0] <= 101 * width
    rates = got.funding["ts_ms"].to_list()
    assert rates[-1] == NOW - 5  # przyszła stawka odpada
    assert rates[0] <= FROM - 300 * HOUR_MS  # skaner godzinowy zaczyna 300 h wcześniej
    assert {p["instId"] for _, p in ex.calls} == {"BTC-USDT-SWAP"}  # kontrakt, nie spot
    first = next(url for url, _ in ex.calls if url != OKX_FUNDING)
    assert first == OKX_CANDLES  # najnowsze świece z tego samego adresu co na żywo


@pytest.mark.parametrize("broken", ["dziura", "bez końca", "pusta strona", "bez postępu"])
def test_incomplete_history_is_an_error(broken: str) -> None:
    ex, pages = Rates(), [0]

    async def fetch(url: str, params: dict[str, str]) -> dict[str, Any]:
        body = await ex.fetch(url, params)
        if params.get("bar") != "1m":
            return body
        if url == OKX_CANDLES and broken == "bez końca":
            del body["data"][:2]
        if url == OKX_HISTORY:
            pages[0] += 1
            if pages[0] == 5:
                if broken == "dziura":
                    del body["data"][10]
                if broken == "pusta strona":
                    body["data"] = []
                if broken == "bez postępu":
                    return await ex.fetch(
                        url, {**params, "after": str(NOW // MINUTE_MS * MINUTE_MS)}
                    )
        return body

    said = {
        "dziura": "brakuje świec: 1$",
        "bez końca": "brakuje najnowszych",
        "pusta strona": "za późno",
        "bez postępu": "bez postępu",
    }
    with pytest.raises(FeedError, match=said[broken]):
        load(fetch)


def test_hourly_rates_come_from_many_pages() -> None:
    hours = [NOW // HOUR_MS * HOUR_MS - i * HOUR_MS for i in range(1_000)]
    asked: list[dict[str, str]] = []

    async def fetch(_url: str, params: dict[str, str]) -> dict[str, Any]:
        asked.append(params)
        older = [t for t in hours if t < int(params.get("after", NOW + 1))][:100]
        rows = [{"fundingTime": str(t), "fundingRate": "0.0001"} for t in older]
        return {"code": "0", "data": rows}

    got = asyncio.run(compare_cli.load_funding(fetch, BTC, hours[250], NOW))
    assert got["ts_ms"].to_list() == hours[:300][::-1]
    assert len(asked) == 3
    assert {p["instId"] for p in asked} == {"BTC-USDT-SWAP"}


@pytest.mark.parametrize(
    ("rates", "said"),
    [
        ([], "za późno"),
        ([1, 9], "za późno"),  # stawki tylko z ostatnich godzin
        ([10, *range(18, 250, 8)], "brakuje najnowszych stawek"),
    ],
)
def test_missing_rates_are_an_error(rates: list[int], said: str) -> None:
    """Bez stawek zniknęłyby okazje carry i opłaty, a raport obwiniałby skaner."""

    async def fetch(_url: str, _params: dict[str, str]) -> dict[str, Any]:
        rows = [{"fundingTime": str(NOW - h * HOUR_MS), "fundingRate": "0.0001"} for h in rates]
        return {"code": "0", "data": rows}

    with pytest.raises(FeedError, match=said):
        asyncio.run(compare_cli.load_funding(fetch, BTC, NOW - 200 * HOUR_MS, NOW))


def test_one_broken_pair_does_not_hide_the_rest() -> None:
    ex = Rates()
    ex.fail = {"XRP-USDT-SWAP"}
    pairs = (BTC, "XRP-USDT", "ETH-USDT")
    found, missing = asyncio.run(compare_cli.load_all(ex.fetch, pairs, FROM, NOW))
    assert list(found) == [BTC, "ETH-USDT"]
    assert list(missing) == ["XRP-USDT"]
    assert "giełda milczy" in missing["XRP-USDT"]
    ex.fail |= {"BTC-USDT-SWAP", "ETH-USDT-SWAP"}
    with pytest.raises(TimeoutError):  # trzy pary to już awaria giełdy, nie jednej monety
        asyncio.run(compare_cli.load_all(ex.fetch, pairs, FROM, NOW))


def test_command_needs_a_database_and_sane_days(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(service.URL_VAR, raising=False)
    assert main(["compare"]) == 2
    monkeypatch.setenv(service.URL_VAR, "postgresql://tajny:haslo@127.0.0.1:1/nic")
    assert main(["compare"]) == 2
    assert "tajny" not in capsys.readouterr().err
    assert compare_cli.REQUESTS_PER_S <= 5  # działający mózg ma ten sam limit giełdy na adres
    for days in ("0", "11"):
        with pytest.raises(SystemExit):
            main(["compare", "--days", days])


def test_late_funding_of_an_older_trade_is_skipped_only_on_request(lived: Lived) -> None:
    rows = [r for r in lived.rows if r.kind == "prices"]
    late = json.loads(rows[-1].body)
    late["late"] = [{"number": 999, "ts_ms": START, "amount": "1"}]
    orphan = replace(rows[-1], body=json.dumps(late))
    assert closed_trades([orphan], partial=True) == closed_trades([rows[-1]])
    with pytest.raises(KeyError):
        closed_trades([orphan])
