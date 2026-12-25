"""Strażnik na losowych ciągach kart, wycen, ruchów cen i zmian limitów (G21a, zasada 13).

Model jest niezależny: własny portfel i zatrzaski liczone na ułamkach zwykłych (`Fraction`),
a wartość i ryzyko pozycji z karty i ilości, nie z pól zgody ani wzorów strażnika.
"""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction

import pytest

from goatcash.bot_core.api import (
    CoinQuality,
    GuardState,
    LimitBook,
    MarketState,
    OpenPosition,
    OrderCard,
    approve,
    halt,
    on_equity,
    reservation,
    resume,
)

D, F = Decimal, Fraction
DAY = 86_400_000
T0 = 20_000 * DAY
COINS = ("BTC", "ETH", "SOL", "DOGE", "XRP", "ADA", "LINK")
GROUPS = ("l1", "meme", None)
GOOD = CoinQuality(True, D(500_000_000), 3000, volume_credible=True)
SEQUENCES, STEPS = 1000, 60
RISKY = ("risk_per_trade", "open_risk", "coin_exposure", "group_exposure", "market_exposure")


@dataclass
class Model:
    """To, co strażnik powinien pamiętać, policzone osobno."""

    peak: Fraction
    day: int
    day_start: Fraction
    equity: Fraction
    tripped: bool = False
    observation: bool = False
    halted: bool = False
    quiet_until: int = 0
    held: list[tuple[OpenPosition, Fraction, Fraction]] = field(
        default_factory=list[tuple[OpenPosition, Fraction, Fraction]]
    )

    def value(self, equity: Fraction, now: int) -> None:
        if now // DAY > self.day:
            self.day, self.tripped = now // DAY, False
            self.day_start = max(self.equity, equity)
        self.equity, self.peak = equity, max(self.peak, equity)

    def latch(self, book: LimitBook) -> None:
        x = book.active
        self.tripped |= self.equity <= self.day_start * (1 - F(x.daily_loss))
        self.observation |= self.equity <= self.peak * (1 - F(x.drawdown_stop))


def random_card(rng: random.Random, now: int) -> OrderCard:
    price = D(rng.randint(1, 10_000_000)) / 1000
    width = price * rng.choice([0, 0, rng.randint(1, 40)]) / 1000
    distance = price * rng.choice([1, 5, 20, rng.randint(1, 300)]) / 1000
    long = rng.random() < 0.6
    low, high = price, price + width
    klass = rng.choice(["A", "A", "B", "Obserwacja"])
    return OrderCard(
        symbol=rng.choice(COINS) + rng.choice(["-USDT", "-USDC", "-USDT-SWAP"]),
        direction="long" if long else "short",
        mode="shadow" if klass == "Obserwacja" else "paper",
        klass=klass,  # type: ignore[arg-type]
        entry_low=low,
        entry_high=high,
        stop=low - distance if long else high + distance,
        targets=(high + distance if long else low - distance,),
        risk_fraction=D(rng.randint(1, 100)) / 1000,
        cost_fraction=D(rng.randint(0, 60)) / 10_000,
        beta_btc=D(rng.randint(-10, 30)) / 10,
        group=rng.choice(GROUPS),
        valid_until_ms=now + 60_000,
        exchange_stop=True,
        lot_step=D("0.00001"),
        min_notional=D(0),
        quality=GOOD,
    )


def check(card: OrderCard, qty: Decimal, m: Model, book: LimitBook, seen: Counter[str]) -> None:
    x, cap, slack = book.active, m.equity, 1 + F(1, 10**18)
    entry = F(card.entry_high if card.direction == "long" else card.entry_low)
    top = max(F(card.entry_high), F(card.stop))
    risk = F(qty) * (abs(entry - F(card.stop)) + top * F(card.cost_fraction))
    notional = F(qty) * F(card.entry_high)
    half = F(1) if card.klass == "A" else F(1, 2)
    if m.equity <= m.peak * (1 - F(x.drawdown_reduce)):
        half /= 2
    rows = [*m.held, (replace_position(card), notional, risk)]
    side = [(p, n) for p, n, _ in rows if p.direction == card.direction]
    grouped = [n for p, n, _ in rows if None in {p.group, card.group} or p.group == card.group]
    used = {
        "risk_per_trade": (risk, cap * F(x.risk_per_trade) * half),
        "requested": (risk, cap * F(card.risk_fraction) * half),
        "open_risk": (sum((r for _, _, r in rows), F(0)), cap * F(x.open_risk)),
        "coin": (notional, cap * F(x.coin_exposure)),
        "group": (sum(grouped, F(0)), cap * F(x.group_exposure)),
        "market": (
            sum((n * max(F(1), F(p.beta_btc)) for p, n in side), F(0)),
            cap * F(x.market_exposure),
        ),
        "leverage": (sum((n for _, n, _ in rows), F(0)), cap * F(x.leverage)),
    }
    for name, (value, limit) in used.items():
        assert value <= limit * slack, (name, float(value), float(limit))
        if value >= limit * F(999, 1000):
            seen[name] += 1
    assert len(rows) <= x.max_positions
    bases = [p.symbol.split("-")[0] for p, _, _ in rows]
    assert len(set(bases)) == len(bases)


def replace_position(card: OrderCard) -> OpenPosition:
    return OpenPosition(card.symbol, card.direction, D(0), D(0), card.beta_btc, card.group)


def run_sequence(seed: int, seen: Counter[str], steps: int = STEPS) -> None:
    rng = random.Random(seed)
    now, equity = T0 + rng.randint(0, DAY), D(10_000)
    state = GuardState.start(equity, now)
    m = Model(F(equity), now // DAY, F(equity), F(equity))
    book = LimitBook()
    # część ciągów z ciasną sumą ryzyka albo dźwignią, żeby i te limity naprawdę wyznaczały wielkość
    tight, value = rng.choice(
        [
            ("daily_loss", "0.02"),
            ("open_risk", "0.008"),
            ("leverage", "0.4"),
            ("market_exposure", "0.5"),
        ]
    )
    book = book.request(tight, D(value), now)
    for _ in range(steps):
        now += rng.choice([1_000, 60_000, 60_000, 3_600_000, 20 * 3_600_000])
        book = book.at(now)
        roll = rng.random()
        if roll < 0.08:
            name = rng.choice([*RISKY, "daily_loss", "drawdown_stop", "leverage"])
            book = (
                book.request(name, getattr(book.active, name) * D(rng.choice(["0.7", "1.1"])), now)
                if getattr(book.active, name) * D("1.1") <= D("0.14")
                else book.reduce_risk(now)
            )
        elif roll < 0.10:
            state, m.halted = halt(state, "test", "właściciel", now, flatten=False), True
        elif roll < 0.16:
            consent = rng.random() < 0.7
            if consent and m.observation:
                m.observation, m.peak = False, m.equity
            state = resume(state, "właściciel", now, accept_drawdown=consent)
            m.halted = False
        if rng.random() < 0.9:  # czasem wycena nie przychodzi
            equity = (equity * D(rng.randint(975, 1022)) / 1000).quantize(D("0.01"))
            state = on_equity(state, equity, now, book)
            m.value(F(equity), now)
            m.latch(book)
        if rng.random() < 0.4 and m.held:
            m.held.pop(rng.randrange(len(m.held)))
        m.held = [
            (replace(p, notional=p.notional * k), n * F(k), r)
            for p, n, r in m.held
            for k in [D(rng.randint(95, 105)) / 100]
        ]
        move = D(rng.choice([0, 1, 2, 5, 5, 6 if rng.random() < 0.2 else 0])) / 100
        card = random_card(rng, now)
        a = approve(
            card,
            positions=[p for p, _, _ in m.held],
            market=MarketState(1000, move, D(1), exchange_ok=True),
            state=state,
            book=book,
            now_ms=now,
        )
        state = a.state
        m.latch(book)
        if move > D("0.05"):
            m.quiet_until = now + 3_600_000
        blocked = m.tripped or m.observation or m.halted or now < m.quiet_until
        if a.approved:
            assert not blocked
            check(card, a.qty, m, book, seen)
            r = reservation(card, a)
            entry = F(card.entry_high if card.direction == "long" else card.entry_low)
            top = max(F(card.entry_high), F(card.stop))
            risk = F(a.qty) * (abs(entry - F(card.stop)) + top * F(card.cost_fraction))
            m.held.append((r, F(a.qty) * F(card.entry_high), risk))
        else:
            assert a.vetoes
        seen["zgoda" if a.approved else "odmowa"] += 1
        for flag, name in ((m.tripped, "dzień"), (m.observation, "obserwacja"), (m.halted, "stop")):
            seen[name] += flag


@pytest.mark.parametrize("part", range(4))
def test_random_sequences_never_break_a_limit_or_a_latch(part: int) -> None:
    seen: Counter[str] = Counter()
    for seed in range(part, SEQUENCES, 4):
        run_sequence(seed, seen)
    # test ma sens tylko wtedy, gdy każdy limit i zatrzask naprawdę zadziałał
    assert seen["zgoda"] > 1000, seen
    for name in ("risk_per_trade", "requested", "open_risk", "coin", "group", "market", "leverage"):
        assert seen[name] >= 20, seen
    for name in ("dzień", "obserwacja", "stop"):
        assert seen[name] >= 100, seen


@pytest.mark.parametrize("seed", range(5000, 5008))
def test_one_long_sequence_of_1000_cards(seed: int) -> None:
    """G21a dosłownie: jeden portfel i jeden stan przez co najmniej 1000 kart."""
    seen: Counter[str] = Counter()
    run_sequence(seed, seen, steps=1000)
    assert seen["zgoda"] + seen["odmowa"] == 1000
    assert seen["zgoda"] >= 20, seen
