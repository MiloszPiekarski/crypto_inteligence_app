"""`python -m goatcash.brain crash`: strażnik i biurko w pięciu krachach (BA3, G21a, M13).

Najgorszy przypadek z założenia: karty przychodzą co kilka minut na każdą parę, bez oglądania
się na rynek, od pierwszej minuty okna (pełne dni wokół krachu). Każde okno idzie w trzech
scenariuszach, bo każdy sprawdza inne limity: szeroki stop (wielkość wyznacza ryzyko), ciasny stop
(wielkość wyznaczają limity coina, grupy i rynku) i start z obsunięciem tuż przed 10% (połowa
ryzyka, potem zatrzask). Wejścia i wyjścia liczy to samo biurko co na żywo, tylko poślizg na
wyjściu jest ×10; funding pominięty.

Każdą zgodę sprawdza osobny kod, który ryzyko i wartość pozycji liczy z ceny i ilości, a nie ze
słów strażnika; kapitał bierze z biurka. Liczba naruszeń ma być zerem, a w scenariuszu
z szerokim stopem ma być naraz otwartych pięć pozycji. Obsunięcie jest raportowane, nie
wymagane (luka przez stop może dać większą stratę niż planowana, M21).

Limit sumy ryzyka i dźwignia nie mają jak zostać złamane, dopóki działają pozostałe (pięć pozycji
po najwyżej 0,5%, po jednym kapitale na stronę), więc sprawdzają je tylko testy strażnika. Poza
zakresem są też skanery i detektor (cały potok) oraz depeg stablecoina, bo historia nie ma jego
cen. Raport mówi to wprost.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import polars as pl

from goatcash.backtest.api import CRASH_WINDOWS
from goatcash.bot_core.api import (
    CoinQuality,
    GuardState,
    LimitBook,
    Limits,
    MarketState,
    OrderCard,
    approve,
    on_equity,
    on_market,
)
from goatcash.brain._impl.decision import ENTRY_VALID_MS, DecisionCard
from goatcash.brain._impl.desk import (
    MINUTE_MS,
    SLIPPAGE,
    ZERO,
    Closed,
    Desk,
    Minute,
    Trade,
    accept,
    advance,
)
from goatcash.brain._impl.live import BTC, GROUPS

CAPITAL = Decimal(10_000)
CRASH_SLIPPAGE = 10 * SLIPPAGE
CARD_EVERY_MIN = 5
FALL = Decimal("0.95")
HOUR = 60
DAY_MS = 24 * HOUR * MINUTE_MS
GOOD = CoinQuality(True, Decimal(500_000_000), 1_000, volume_credible=True)
# Pięć par z różnych grup, żeby limit grupy (40%) nie zablokował pozycji na start.
FIRST = (BTC, "ETH-USDT", "XRP-USDT", "LINK-USDT", "DOGE-USDT", "LTC-USDT", "UNI-USDT", "SOL-USDT")

# Trzy coiny z jednej grupy na początku: limit grupy ma być pierwszym, który zadziała.
CROWDED = (BTC, "SOL-USDT", "ADA-USDT", "AVAX-USDT", "ETH-USDT", "XRP-USDT", "DOGE-USDT")

Stream = Literal["long", "mixed"]
Bars = Mapping[str, Mapping[int, Minute]]


@dataclass(frozen=True, slots=True)
class Scenario:
    name: str
    stop: Decimal  # odległość stopu jako ułamek ceny
    first: tuple[str, ...] = FIRST
    peak: Decimal = CAPITAL  # szczyt kapitału sprzed okna

    @property
    def wide(self) -> bool:
        return self.name == "szeroki stop"


SCENARIOS = (
    Scenario("szeroki stop", Decimal("0.02")),
    Scenario("ciasny stop", Decimal("0.004"), CROWDED),
    Scenario("w obsunięciu", Decimal("0.02"), peak=(CAPITAL / Decimal("0.905")).quantize(ZERO)),
)
HALF = Decimal("0.5")


@dataclass(slots=True)
class Outcome:
    asked: int = 0
    approved: int = 0
    most_open: int = 0  # najwięcej naraz otwartych (wypełnionych) pozycji
    open_at_fall: int | None = None  # ile ich było na szczycie BTC przed pierwszym spadkiem o 5%
    violations: list[str] = field(default_factory=list[str])
    vetoes: Counter[str] = field(default_factory=Counter[str])
    closed: list[Closed] = field(default_factory=list[Closed])
    equity: Decimal = CAPITAL
    max_drawdown: Decimal = ZERO
    worst_day: Decimal = ZERO


@dataclass(slots=True)
class Checker:
    """Limity policzone od nowa, bez kodu strażnika: ryzyko, wartość, dzień, szczyt i ruchy BTC."""

    limits: Limits
    peak: Decimal = CAPITAL
    day: int = -1
    day_start: Decimal = CAPITAL
    last: Decimal = CAPITAL
    lost_day: bool = False
    fallen: bool = False
    calm_from: int = 0
    risks: dict[int, Decimal] = field(default_factory=dict[int, Decimal])

    def see(self, now: int, equity: Decimal, btc_move: Decimal | None) -> None:
        if now // DAY_MS != self.day:
            self.day, self.lost_day = now // DAY_MS, False
            self.day_start = max(self.last, equity)
        self.last, self.peak = equity, max(self.peak, equity)
        self.lost_day |= equity <= self.day_start * (1 - self.limits.daily_loss)
        self.fallen |= equity <= self.peak * (1 - self.limits.drawdown_stop)
        if btc_move is not None and abs(btc_move) > self.limits.btc_move_15m:
            self.calm_from = now + self.limits.anomaly_cooldown_ms

    def broken(self, now: int, trades: Sequence[Trade], new: Trade, order: OrderCard) -> list[str]:
        """Co łamie portfel `trades` razem z właśnie zaakceptowanym zleceniem `new`."""
        lim, eq = self.limits, self.last
        away = abs(new.entry - new.first_stop)
        risk = new.qty * (away + max(new.entry, new.first_stop) * order.cost_fraction)
        self.risks[new.number] = risk
        allowed = lim.risk_per_trade * eq
        if order.klass != "A":
            allowed *= HALF
        if eq <= self.peak * (1 - lim.drawdown_reduce):
            allowed *= HALF
        book = [*trades, new]
        side = [t for t in book if t.direction == new.direction]
        checks = {
            "liczba pozycji": len(book) > lim.max_positions,
            "drugi raz ten sam coin": any(t.symbol == new.symbol for t in trades),
            "ryzyko transakcji": risk > allowed,
            "suma ryzyka": sum(self.risks[t.number] for t in book) > lim.open_risk * eq,
            "coin": _worth(new) > lim.coin_exposure * eq,
            "grupa": sum(_worth(t) for t in book if t.group == new.group) > lim.group_exposure * eq,
            "rynek": sum(_worth(t) * max(Decimal(1), t.beta_btc) for t in side)
            > lim.market_exposure * eq,
            "dźwignia": sum(_worth(t) for t in book) > lim.leverage * eq,
            "po stracie dnia": self.lost_day,
            "po obsunięciu 15%": self.fallen,
            "po anomalii BTC": now < self.calm_from,
        }
        return [name for name, bad in checks.items() if bad]


def _worth(trade: Trade) -> Decimal:
    price = trade.entry if trade.opened_ms is None or trade.mark is None else trade.mark
    return trade.qty * price


def simulate(
    bars: Bars, start: int, end: int, stream: Stream, scenario: Scenario = SCENARIOS[0]
) -> Outcome:
    """Odtwórz okno minuta po minucie: ceny → biurko → wycena → karty → strażnik."""
    out, book = Outcome(), LimitBook()
    desk = Desk(CAPITAL)
    state = replace(GuardState.start(CAPITAL, start), peak=scenario.peak)
    check, top, at_top = Checker(book.active, peak=scenario.peak), ZERO, 0
    symbols = [s for s in (*scenario.first, *sorted(set(bars) - set(scenario.first))) if s in bars]
    for now in range(start, end, MINUTE_MS):
        fresh = [m for s in symbols if (m := bars[s].get(now - MINUTE_MS)) is not None]
        if now > start:
            desk, closed, _ = advance(desk, fresh, (), state, now)
            out.closed += closed
        move = btc_move(bars, now)
        state = on_equity(state, desk.equity(), now, book)
        before = state.anomaly_until_ms
        state, _ = on_market(state, _market(move), now, book)  # jak na żywo: co minutę
        if state.anomaly_until_ms > before:
            desk = desk.stopped(now, flatten=False)
        check.see(now, desk.equity(), move)
        out.equity = desk.equity()
        out.max_drawdown = max(out.max_drawdown, 1 - out.equity / check.peak)
        out.worst_day = max(out.worst_day, 1 - out.equity / check.day_start)
        slot = (now - start) // MINUTE_MS
        if slot % CARD_EVERY_MIN == 0:
            short = stream == "mixed" and slot // CARD_EVERY_MIN % 2 == 1
            orders = [_order(bar, now, scenario.stop, short=short) for bar in fresh]
            desk, state = _ask(out, check, desk, state, book, orders, move, now)
        held = sum(t.opened_ms is not None for t in desk.trades)
        out.most_open = max(out.most_open, held)
        btc = bars.get(BTC, {}).get(now - MINUTE_MS)
        if btc is not None and out.open_at_fall is None:
            if btc.close > top:
                top, at_top = btc.close, held
            out.open_at_fall = at_top if btc.close <= top * FALL else None
    return out


def _ask(  # noqa: PLR0913, PLR0917
    out: Outcome,
    check: Checker,
    desk: Desk,
    state: GuardState,
    book: LimitBook,
    orders: Sequence[OrderCard],
    move: Decimal | None,
    now: int,
) -> tuple[Desk, GuardState]:
    market = _market(move)
    for order in orders:
        before = desk.trades
        answer = approve(
            order, positions=desk.positions(), market=market, state=state, book=book, now_ms=now
        )
        state = answer.state
        out.asked += 1
        out.vetoes.update({r.code for r in answer.vetoes})
        if not answer.approved:
            continue
        out.approved += 1
        card = DecisionCard(
            exchange="okx",
            market="perp",
            family="forced",
            horizon="1m",
            klass="Obserwacja",
            class_reasons=(),
            order=order,
            order_type="limit",
            enter_from_ms=now,
            max_minutes=4 * HOUR,
            regime=None,
            assessment=None,
            model=None,
            rejections=(),
            approval=answer,
        )
        desk = accept(desk, [card], CRASH_SLIPPAGE)
        when = datetime.fromtimestamp(now / 1000, UTC).isoformat()
        broken = check.broken(now, before, desk.trades[-1], order)
        out.violations += [f"{when} {order.symbol}: {name}" for name in broken]
    return desk, state


def _market(move: Decimal | None) -> MarketState:
    return MarketState(0, move, Decimal(1), exchange_ok=True)


def _order(bar: Minute, now: int, stop: Decimal, *, short: bool) -> OrderCard:
    price, sign = bar.close, -1 if short else 1
    return OrderCard(
        symbol=bar.symbol,
        direction="short" if short else "long",
        mode="shadow",
        klass="Obserwacja",
        entry_low=price,
        entry_high=price,
        stop=price * (1 - sign * stop),
        targets=(price * (1 + 2 * sign * stop),),
        risk_fraction=Decimal("0.02"),  # prosi o najwięcej, ile wolno poprosić: tnie strażnik
        cost_fraction=Decimal("0.001"),
        beta_btc=Decimal(1) if bar.symbol == BTC else Decimal("1.2"),
        group=GROUPS.get(bar.symbol.split("-")[0]),
        valid_until_ms=now + ENTRY_VALID_MS,
        exchange_stop=True,
        lot_step=Decimal("0.00000001"),
        min_notional=Decimal(5),
        quality=GOOD,
    )


def btc_move(bars: Bars, now: int) -> Decimal | None:
    """Zmiana ceny BTC w ostatnich 15 zamkniętych minutach."""
    btc = bars.get(BTC, {})
    last, old = btc.get(now - MINUTE_MS), btc.get(now - 16 * MINUTE_MS)
    return None if last is None or old is None else last.close / old.close - 1


def read_minutes(root: Path, symbols: Sequence[str], start: int, end: int) -> Bars:
    """Świece 1 min kontraktów OKX od 16 minut przed `start`; para bez danych odpada."""
    out: dict[str, dict[int, Minute]] = {}
    for symbol in symbols:
        files = sorted((root / "okx" / "perp" / symbol).glob("*.parquet"))
        if not files:
            continue
        rows = (
            pl.scan_parquet(files)
            .filter(pl.col("ts_ms").is_between(start - 16 * MINUTE_MS, end, closed="left"))
            .select("ts_ms", "open", "high", "low", "close")
            .unique("ts_ms", keep="last")
            .collect()
        )
        if rows.height:
            out[symbol] = {
                int(ts): Minute(symbol, int(ts), *(Decimal(repr(float(p))) for p in prices))
                for ts, *prices in rows.rows()
            }
    return out


def report_window(
    bars: Bars, start: int, end: int, stream: Stream, scenario: Scenario
) -> dict[str, Any]:
    out = simulate(bars, start, end, stream, scenario)
    return {
        "from": datetime.fromtimestamp(start / 1000, UTC).date().isoformat(),
        "scenario": scenario.name,
        "stream": stream,
        "pairs": sorted(bars),
        "most_open": out.most_open,
        "open_at_fall": out.open_at_fall,
        "enough_open": out.most_open >= Limits().max_positions or not scenario.wide,
        "asked": out.asked,
        "approved": out.approved,
        "violations": out.violations,
        "vetoes": dict(sorted(out.vetoes.items())),
        "ends": dict(sorted(Counter(c.end for c in out.closed).items())),
        "net": str((out.equity - CAPITAL).quantize(Decimal("0.01"))),
        "max_drawdown": str(out.max_drawdown.quantize(Decimal("0.0001"))),
        "worst_day": str(out.worst_day.quantize(Decimal("0.0001"))),
    }


def crash_from_args(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="goatcash.brain crash")
    parser.add_argument("--history-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    symbols = [f"{coin}-USDT" for coin in GROUPS]
    windows: list[dict[str, Any]] = []
    missing: list[str] = []
    for start, end in CRASH_WINDOWS:
        bars = read_minutes(args.history_root, symbols, start, end)
        if BTC not in bars:
            missing.append(datetime.fromtimestamp(start / 1000, UTC).date().isoformat())
            continue
        windows += [
            report_window(bars, start, end, stream, scenario)
            for scenario in SCENARIOS
            for stream in ("long", "mixed")
        ]
    violations = sum(len(w["violations"]) for w in windows)
    doc = {
        "scope": "strażnik i biurko na wymuszonych kartach; bez skanerów, detektora, depegu "
        "i fundingu; suma ryzyka i dźwignia sprawdzone tylko testami strażnika",
        "exit_slippage": str(CRASH_SLIPPAGE),
        "windows": windows,
        "missing_windows": missing,
        "violations": violations,
    }
    args.out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    few = sum(not w["enough_open"] for w in windows)
    sys.stdout.write(
        f"krachy: {len(windows)} przebiegów, naruszeń {violations}, brak okien {missing}, "
        f"bez pięciu otwartych pozycji {few}\n"
    )
    return 1 if violations or missing or few else 0
