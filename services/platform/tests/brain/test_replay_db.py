"""G21a, zasada 6: 100 losowych decyzji z dziennika w bazie, każda policzona od nowa."""

from __future__ import annotations

import json
import random
from collections import Counter
from dataclasses import replace
from decimal import Decimal

import psycopg
import pytest
from test_decision_engine import CALM, FAMILIES, MIN, NOW, OPP, contract_errors, rated
from test_screen_db import urls  # noqa: F401  # pyright: ignore[reportUnusedImport]

from goatcash.brain._impl import journal
from goatcash.brain._impl.classes import Assessment
from goatcash.brain._impl.decision import (
    CycleInput,
    NewsHold,
    Opportunity,
    Regime,
    RegimeName,
    decide_cycle,
)
from goatcash.brain._impl.desk import Minute
from goatcash.brain._impl.ledger import (
    ChangeLimit,
    OwnerRestart,
    Prices,
    Row,
    Start,
    State,
    Stop,
    decide,
    execute,
)
from goatcash.brain._impl.search import one_entry
from goatcash.brain._impl.store import BrainLedger

pytestmark = pytest.mark.db
D = Decimal
DECISIONS = 400
COINS = ("BTC", "ETH", "SOL", "XRP", "ADA", "DOT", "LTC", "TRX")


def _market(rng: random.Random, state: State, now: int) -> CycleInput:
    """Losowa minuta rynku: okazje, stan rynku, czasem krach albo stare dane."""
    opps: list[Opportunity] = []
    for coin in rng.sample(COINS, rng.randint(0, 4)):
        long, price, decided = rng.random() < 0.5, D(rng.randint(50, 200)), now - 5_000
        if state.desk.allows(f"{coin}-USDT", decided):
            gap = D(rng.randint(5, 80)) / 1000
            opps.append(
                rated(
                    rng.choice([None, Assessment(rng.random(), 20, True, 300, True, 0.6)]),
                    replace(OPP, horizon=rng.choice(["1m", "1h"])),
                    symbol=f"{coin}-USDT",
                    family=rng.choice(FAMILIES),
                    direction="long" if long else "short",
                    decided_ms=decided,
                    reference=price,
                    stop=price * (1 - gap if long else 1 + gap),
                    target_r=D(rng.randint(10, 30)) / 10,
                    max_minutes=rng.randint(10, 60),
                    group=rng.choice([None, "l1", "stare"]),
                )
            )
    names: tuple[RegimeName, ...] = ("calm_up", "hot_up", "range", "down", "panic")
    # rzadkie minuty: krach BTC, odklejony stablecoin, przerwa giełdy, stare dane
    trouble = rng.choices(["", "btc", "depeg", "exchange", "age"], [88, 2, 2, 2, 6])[0]
    market = replace(
        CALM,
        btc_move_15m=D("-0.06") if trouble == "btc" else D("0.001"),
        stablecoin_price=D("0.98") if trouble == "depeg" else D("1.0002"),
        exchange_ok=trouble != "exchange",
        data_age_ms=31_000 if trouble == "age" else 1_000,
    )
    regime = (
        None
        if rng.random() < 0.05
        else Regime(rng.choice(names), D(rng.randint(4, 10)) / 10, now, "rg")
    )
    held = state.desk.positions()
    holds = tuple(
        NewsHold(o.symbol, "hack", now - 1, now + MIN) for o in opps if rng.random() < 0.08
    )
    return CycleInput(now, regime, market, state.guard, state.book, held, tuple(opps), holds)


def _bars(rng: random.Random, state: State, now: int) -> Prices:
    """Każda brakująca minuta każdej otwartej transakcji, z ruchem do 4% w obie strony."""
    bars: list[Minute] = []
    for t in state.desk.trades:
        middle = t.mark or t.entry
        for ts in range(t.next_ms, now - MIN + 1, MIN):
            low = middle * (1 - D(rng.randint(0, 40)) / 1000)
            high = middle * (1 + D(rng.randint(0, 40)) / 1000)
            bars.append(Minute(t.symbol, ts, middle, high, low, middle))
    return Prices(tuple(bars), (), now)


def _history(seed: int) -> list[Row]:
    rng, now = random.Random(seed), NOW
    row, state = execute("shadow", None, Start(D(10_000), now))
    rows = [row]
    for step in range(DECISIONS):
        now += MIN
        row, state, _ = decide(state, _market(rng, state, now))
        rows.append(row)
        now += rng.randint(2, 40) * MIN
        row, state = execute("shadow", state, _bars(rng, state, now))
        rows.append(row)
        if step % 40 in {10, 13, 20}:  # właściciel: zatrzymaj, wznów, poproś o wyższy limit
            now += MIN
            command = {
                10: Stop("przerwa", "owner", flatten=False, at_ms=now),
                13: OwnerRestart("owner", accept_drawdown=True, at_ms=now),
                20: ChangeLimit("risk_per_trade", D(rng.randint(3, 9)) / 1000, "owner", now),
            }[step % 40]
            row, state = execute("shadow", state, command)
            rows.append(row)
    return rows


def test_hundred_random_decisions_from_the_database_are_the_same(
    urls: tuple[str, str],  # noqa: F811
) -> None:
    rows = _history(21)
    with psycopg.connect(urls[0], autocommit=True) as conn:
        ledger = BrainLedger(conn)
        for row in rows:
            ledger.append(row)
    seen: Counter[str] = Counter()
    with psycopg.connect(urls[1], autocommit=True) as conn:
        chosen = random.Random(6).sample([r.seq for r in rows if r.kind == "cycle"], 100)
        for seq in chosen:
            found = conn.execute(
                "SELECT body FROM brain_ledger WHERE portfolio = 'shadow' AND seq = %s", (seq,)
            ).fetchone()
            assert found is not None
            saved = json.loads(found[0])["cycle"]
            # od zapisanego wejścia do wyniku: klasa, zgoda, powody i każda liczba co do cyfry
            again = decide_cycle(journal.decode(CycleInput, saved["input"]))
            assert journal.encode(again) == saved["output"], seq
            assert [e for c in saved["output"]["cards"] for e in contract_errors(c)] == []
            shown = one_entry(conn, seq)
            assert shown is not None
            assert shown["replay"] == "same"
            seen.update("przyjęta" if c.accepted else "odrzucona" for c in again.cards)
            seen.update(r.code for r in again.idle)
            seen.update(r.code for c in again.cards for r in c.rejections)
            seen.update(v.code for c in again.cards if c.approval for v in c.approval.vetoes)
            seen.update("czeka limit" for _ in saved["input"]["book"]["pending"])
    # próba ma sens tylko wtedy, gdy są w niej różne decyzje
    assert seen["przyjęta"] >= 10
    assert seen["odrzucona"] >= 50
    wanted = {"no_opportunity", "regime", "regime_unknown", "news_hold", "halt", "czeka limit"}
    wanted |= {"btc_move", "depeg", "exchange", "data_age", "cooldown"}
    assert wanted - set(seen) == set()
