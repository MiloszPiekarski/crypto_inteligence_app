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
from goatcash.brain._impl import compare as compare_module
from goatcash.brain._impl import compare_cli, service
from goatcash.brain._impl.compare import (
    History,
    Key,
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
from goatcash.brain._impl.feed import OKX_HISTORY, FeedError, LiveFeed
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

    def report(self, histories: dict[str, History] | None = None, **change: Any) -> dict[str, Any]:
        brain = seen(self.bodies(), START, self.to_ms)
        return compare(
            change.get("closed", self.closed()),
            change.get("brain", brain),
            histories or self.market,
            START,
            self.to_ms,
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
    assert r["same"] == r["trades"] + r["unfilled"]
    assert {k.horizon for k in map(key_of, lived.closed())} == {"1m", "1h"}
    assert {c.end for c in lived.closed()} == {"stop", "target", "expired"}
    assert r["difference"] < 1e-9
    assert r["raw_net"] != pytest.approx(r["lab_net"], abs=0.01)  # krok ceny zmienia wynik
    assert r["no_card"] == 0
    assert r["passed"] is True
    said = text(r)
    assert "(100,00%)" in said
    assert "zgodne: różnica poniżej 1%" in said
    assert "nie dowód zysku" in said


def test_numbers_are_the_same_as_counted_by_hand(lived: Lived) -> None:  # noqa: PLR0912
    """Etykieta liczona drugi raz, prostą pętlą po minutach i bez wspólnego kodu."""
    checked = 0
    for done in lived.closed():
        t, key = done.trade, key_of(done)
        history = lived.market[t.symbol]
        cand = candidates(t.symbol, history, START, lived.to_ms)[key]
        got = lab_result(cand, history)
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


def test_price_equal_to_the_target_does_not_pass_it(lived: Lived) -> None:
    """Zapis celu w R ma skończoną liczbę cyfr, a ceny giełdy często trafiają dokładnie w cel."""
    done = lived.closed()[0]
    sides: tuple[tuple[Side, int], ...] = (("long", 1), ("short", -1))
    for side, sign in sides:
        for n in range(1, 60):
            entry, stop = D("99.97"), D("99.97") - sign * D(n) / 100
            goal = entry + sign * D(3 * n + 7) / 100
            trade = replace(
                done.trade, direction=side, entry=entry, first_stop=stop, stop=stop, target=goal
            )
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
                got = lab_result(on_card(cand, replace(done, trade=trade)), history)
                assert got.reason == ended, (side, n, past)


@pytest.mark.parametrize(("touched", "ended"), [(59, "stop"), (60, "unfilled")])
def test_order_waits_an_hour_and_not_a_minute_longer(touched: int, ended: str) -> None:
    n = 70
    minutes = pl.DataFrame(
        {
            "ts_ms": START + np.arange(n) * MINUTE_MS,
            "open": np.full(n, 101.0),
            "high": np.full(n, 101.0),
            "low": np.where(np.arange(n) >= touched, 90.0, 100.5),
            "close": np.full(n, 101.0),
        }
    )
    cand = Candidate("squeeze", "long", START - MINUTE_MS, 100.0, 95.0, 2.0, 5)
    assert lab_result(cand, History(minutes, minutes, FUNDING)).reason == ended


def test_wrong_price_on_the_desk_is_seen(lived: Lived) -> None:
    """Biurko, które liczy transakcje o 2% za dobrze, nie przechodzi."""
    better = [replace(c, net=c.net + abs(c.net) / 50) for c in lived.closed()]
    r = lived.report(closed=better)
    assert r["difference"] > 0.01
    assert r["passed"] is False
    assert "NIEZGODNE" in text(r)


def test_opposite_errors_do_not_cancel_out(lived: Lived) -> None:
    first, second, *rest = lived.filled()
    moved = [replace(first, net=first.net + 50), replace(second, net=second.net - 50), *rest]
    assert lived.report(closed=moved)["passed"] is False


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


def test_trade_without_a_card_fails(lived: Lived) -> None:
    brain = seen(lived.bodies(), START, lived.to_ms)
    gone = key_of(lived.closed()[0])
    r = lived.report(brain=replace(brain, accepted=brain.accepted - {gone}))
    assert r["no_card"] == 1
    assert r["passed"] is False
    assert "bez karty ze zgodą strażnika: 1" in text(r)


def test_trades_ended_by_the_guard_are_counted_apart(lived: Lived) -> None:
    first, second, *rest = lived.filled()
    flat = replace(first, end="flatten", net=D(-500))
    moved = replace(second, trade=replace(second.trade, tightened=True), net=D(-500))
    r = lived.report(closed=[flat, moved, *rest])
    assert r["outside"] == {"flatten": 1, "po anomalii": 1}
    assert r["trades"] == len(rest)
    assert r["passed"] is True
    none = lived.report(closed=[flat])
    assert none["passed"] is None
    assert "za mało danych" in text(none)


def test_end_before_the_time_limit_is_known_already(lived: Lived) -> None:
    """Etykieta z limitem trzech dni jest `unknown`, choć stop już padł; nie wolno jej zgubić."""
    history = lived.market[BTC]
    found = candidates(BTC, history, START, lived.to_ms)
    ended = [lab_result(replace(c, max_minutes=10**6), history) for c in found.values()]
    reasons = {x.reason for x in ended}
    assert {"stop", "target", "unknown"} <= reasons
    assert "time" not in reasons  # koniec danych to nie koniec transakcji
    for x in ended:
        if x.reason in {"stop", "target"}:
            assert x.exit_ms < lived.to_ms


def test_holes_are_counted() -> None:
    ts = pl.DataFrame({"ts_ms": [0, 1, 2, 5, 6]}) * MINUTE_MS
    assert holes(ts, MINUTE_MS) == 2
    assert holes(ts[:3], MINUTE_MS) == 0
    assert holes(ts[:0], MINUTE_MS) == 0


# --- pobieranie i polecenie ---------------------------------------------------------------


def test_history_comes_whole_and_only_closed() -> None:
    ex = Exchange()
    from_ms = NOW - DAY_MS
    got = asyncio.run(compare_cli.load_history(ex.fetch, BTC, from_ms, NOW))
    for frame, width, warm in (
        (got.minutes, MINUTE_MS, compare_module.WARMUP_MS["1m"]),
        (got.hours, HOUR_MS, compare_module.WARMUP_MS["1h"]),
    ):
        ts = frame["ts_ms"].to_list()
        assert ts[-1] == last_closed(NOW, width)
        assert ts[0] <= from_ms - warm
        assert ts == list(range(ts[0], ts[-1] + 1, width))
    assert got.funding["ts_ms"].to_list() == [NOW - 9, NOW - 5]  # przyszła stawka odpada


def test_hole_in_the_exchange_history_is_an_error() -> None:
    ex = Exchange()

    async def fetch(url: str, params: dict[str, str]) -> dict[str, Any]:
        body = await ex.fetch(url, params)
        if url == OKX_HISTORY:
            del body["data"][10]
        return body

    with pytest.raises(FeedError, match="brakuje"):
        asyncio.run(compare_cli.load_history(fetch, BTC, NOW - DAY_MS, NOW))


def test_command_needs_a_database_and_sane_days(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(service.URL_VAR, raising=False)
    assert main(["compare"]) == 2
    monkeypatch.setenv(service.URL_VAR, "postgresql://tajny:haslo@127.0.0.1:1/nic")
    assert main(["compare"]) == 2
    assert "tajny" not in capsys.readouterr().err
    for days in ("0", "8"):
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
