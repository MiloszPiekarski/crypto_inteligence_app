"""`python -m goatcash.brain crash-live`: cały mózg w pięciu krachach (BA3, G21a, M13).

`crash` wymusza karty, żeby sprawdzić strażnika. Tutaj nic nie jest wymuszone: minuta po minucie
działa ten sam `LiveBrain.decide` co na serwerze, czyli skanery, detektor, silnik, strażnik,
biurko i zapis stanu. Zamiast giełdy jest historia świec 1 min i fundingu, a zamiast bazy pamięć.

Każdą zgodę sprawdza ten sam osobny kontroler co w `crash`. Naruszeń ma być zero. Liczba transakcji
i wynik są tylko opisem: w krachu mózg ma prawo nie zrobić nic, a pięć okien to za mało, żeby
mówić o przewadze.

Historia nie ma wszystkiego, co mózg wie na żywo. Założenia (podane w raporcie): obrót i wiek
coina zawsze wystarczające, kurs USDC równy 1, krok ceny pięć cyfr znaczących. Detektor działa
także wtedy, gdy na żywo jest jeszcze zablokowany (`MEASURED`), bo bez niego nie byłoby
żadnej karty.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import numpy as np
import polars as pl

from goatcash.backtest.api import CRASH_WINDOWS
from goatcash.bot_core.api import Limits
from goatcash.brain._impl.crash import (
    CAPITAL,
    CRASH_SLIPPAGE,
    Bars,
    Checker,
    btc_move,
    read_minutes,
)
from goatcash.brain._impl.decision import Regime
from goatcash.brain._impl.desk import TAKER
from goatcash.brain._impl.feed import LiveFeed
from goatcash.brain._impl.ledger import Row, State, restore
from goatcash.brain._impl.live import (
    BTC,
    DAY_MS,
    GROUPS,
    HOUR_MS,
    HOUR_ROWS,
    MINUTE_MS,
    MINUTE_ROWS,
    REGIME_HOURS,
    LiveInstrument,
    Snapshot,
    after_hole,
    read_regime,
)
from goatcash.brain._impl.service import CLOSE_GRACE_MS, LiveBrain, Result
from goatcash.brain._impl.store import Brain, BrainLedger

WARMUP_MS = max(REGIME_HOURS, HOUR_ROWS) * HOUR_MS + DAY_MS
KNOWN_MS = 1_000  # świeca jest znana sekundę po końcu, cykl rusza po dwóch
TURNOVER = Decimal(500_000_000)
LISTED_MS = 1_000 * DAY_MS
LOT = Decimal("0.000001")
DIGITS = 4  # krok ceny: pięć cyfr znaczących
ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class Past:
    """Świece i stawki par od rozgrzewki do końca okna."""

    minutes: Mapping[str, pl.DataFrame]
    hours: Mapping[str, pl.DataFrame]
    funding: Mapping[str, pl.DataFrame]


def read_past(root: Path, symbols: Sequence[str], start: int, end: int) -> Past:
    minutes: dict[str, pl.DataFrame] = {}
    funding: dict[str, pl.DataFrame] = {}
    for symbol in symbols:
        files = sorted((root / "okx" / "perp" / symbol).glob("*.parquet"))
        if not files:
            continue
        frame = (
            pl.scan_parquet(files)
            .filter(pl.col("ts_ms").is_between(start - WARMUP_MS, end, closed="left"))
            .select("ts_ms", "open", "high", "low", "close")
            .unique("ts_ms", keep="last")
            .sort("ts_ms")
            .with_columns((pl.col("ts_ms") + MINUTE_MS + KNOWN_MS).alias("known_at_ms"))
            .collect()
        )
        if not frame.height or int(frame["ts_ms"][-1]) < start:
            continue
        minutes[symbol] = frame
        rates = root / "derivs" / "okx" / "funding" / f"{symbol}.parquet"
        if rates.is_file():
            funding[symbol] = (
                pl.scan_parquet(rates)
                .filter(pl.col("ts_ms").is_between(start - WARMUP_MS, end, closed="left"))
                .select("ts_ms", "value")
                .drop_nulls()
                .sort("ts_ms")
                .collect()
            )
    return Past(minutes, {s: to_hours(f) for s, f in minutes.items()}, funding)


def to_hours(minutes: pl.DataFrame) -> pl.DataFrame:
    """Świece 1 h; godzina bez ostatniej minuty odpada, bo jej zamknięcia nie znamy."""
    return (
        minutes.group_by((pl.col("ts_ms") // HOUR_MS * HOUR_MS).alias("hour"), maintain_order=True)
        .agg(
            pl.col("open").first(),
            pl.col("high").max(),
            pl.col("low").min(),
            pl.col("close").last(),
            pl.col("known_at_ms").last(),
        )
        .filter(pl.col("known_at_ms") == pl.col("hour") + HOUR_MS + KNOWN_MS)
        .rename({"hour": "ts_ms"})
    )


class HistoryFeed:
    """To, co `LiveFeed` wiedziałby w chwili `now`: nic, co było znane dopiero później."""

    def __init__(self, past: Past) -> None:
        self._past = past
        self.now = 0
        self._instruments = tuple(
            LiveInstrument("okx", "perp", s, _tick(f), LOT, LOT, -LISTED_MS)
            for s, f in past.minutes.items()
        )
        self._ends = {
            id(f): f["known_at_ms"].to_numpy()
            for f in (*past.minutes.values(), *past.hours.values())
        }

    def _until(self, frame: pl.DataFrame, rows: int) -> pl.DataFrame:
        n = int(np.searchsorted(self._ends[id(frame)], self.now, side="right"))
        return frame[max(0, n - rows) : n]

    def snapshot(self) -> Snapshot:
        past, now = self._past, self.now
        # jak `LiveFeed`: minuty tylko po ostatniej dziurze, a pary dopiero od pierwszej świecy
        minutes = {
            s: after_hole(self._until(f, MINUTE_ROWS), MINUTE_MS) for s, f in past.minutes.items()
        }
        return Snapshot(
            now_ms=now,
            instruments=tuple(i for i in self._instruments if minutes[i.symbol].height),
            minutes=minutes,
            hours={s: self._until(f, REGIME_HOURS) for s, f in past.hours.items()},
            funding={s: f.filter(pl.col("ts_ms") <= now) for s, f in past.funding.items()},
            turnover=dict.fromkeys(past.minutes, (TURNOVER, TURNOVER)),
            stable=(Decimal(1), now),
            outage=(False, now),
            asked_ms=now,
        )

    def follow(self, _symbols: Iterable[str]) -> None:
        """Historia ma wszystkie pary przez całe okno."""

    def asking_since(self, _symbol: str) -> int:
        return 1


def _tick(frame: pl.DataFrame) -> Decimal:
    first = Decimal(repr(float(frame["close"][0])))
    return Decimal(1).scaleb(first.adjusted() - DIGITS)


class MemoryLedger:
    """Dziennik w pamięci: tylko ostatni wpis, bo stan i tak jest z niego odtwarzany.

    Każdy odczyt daje zleceniom poślizg krachu (×10). Strażnik o nim nie wie: dobiera wielkość
    pozycji po zwykłych kosztach, a rynek liczy sobie więcej, jak w prawdziwym krachu."""

    def __init__(self, feed: HistoryFeed) -> None:
        self._feed = feed
        self._row: Row | None = None

    def now_ms(self) -> int:
        return self._feed.now

    def last(self, _portfolio: str) -> State | None:
        if self._row is None:
            return None
        state = restore(self._row)
        dear = tuple(replace(t, taker=TAKER + CRASH_SLIPPAGE) for t in state.desk.trades)
        return replace(state, desk=replace(state.desk, trades=dear))

    def append(self, row: Row) -> None:
        self._row = row


@dataclass(slots=True)
class Lived:
    cycles: int = 0
    cards: int = 0
    accepted: Counter[str] = field(default_factory=Counter[str])
    falling: int = 0  # kupna przyjęte, gdy BTC był co najmniej 10% niżej niż dobę wcześniej
    refused: Counter[str] = field(default_factory=Counter[str])
    regimes: Counter[str] = field(default_factory=Counter[str])
    violations: list[str] = field(default_factory=list[str])
    most_open: int = 0
    equity: Decimal = CAPITAL
    max_drawdown: Decimal = ZERO
    worst_day: Decimal = ZERO


FALL = Decimal("-0.10")
# Okno się liczy, gdy tyle minut ma BTC i tyle par, a detektor choć raz coś odczytał. Brak zgód
# jest dozwolony, ale raport mówi wtedy wprost, że kontroler nie miał czego sprawdzać.
MIN_MINUTES = 0.95
MIN_WHOLE = 0.80
MIN_PAIRS = 5
NO_REGIME = "brak"


def live_through(past: Past, btc: Bars, start: int, end: int) -> Lived:
    """Okno minuta po minucie przez `LiveBrain.decide`; kontroler widzi tylko zlecenia biurka."""
    feed, out, check = HistoryFeed(past), Lived(), Checker(Limits())
    # klasy na żywo mają te same metody; bez dziedziczenia, bo nie ma tu sieci ani bazy
    brain = Brain(cast("BrainLedger", MemoryLedger(feed)))
    live = LiveBrain(cast("LiveFeed", feed), CAPITAL, regime=_hourly(out))
    for minute in range(start, end, MINUTE_MS):
        feed.now = minute + CLOSE_GRACE_MS
        before = brain.state()
        known = set[int]() if before is None else {t.number for t in before.desk.trades}
        result = live.decide(brain)
        state = brain.state()
        assert state is not None  # noqa: S101 (decide właśnie zapisało wpis)
        check.see(feed.now, state.desk.equity(), btc_move(btc, minute))
        out.equity = state.desk.equity()
        out.max_drawdown = max(out.max_drawdown, 1 - out.equity / check.peak)
        out.worst_day = max(out.worst_day, 1 - out.equity / check.day_start)
        out.most_open = max(out.most_open, sum(t.opened_ms is not None for t in state.desk.trades))
        _count(out, result)
        _judge(out, check, result, state, known, feed.now, _day_move(btc, minute))
    return out


def _hourly(out: Lived) -> Any:
    """Odczyt zależy tylko od zamkniętych godzin i stawek, więc wystarczy raz na godzinę."""
    seen: dict[int, Regime | None] = {}

    def regime(snap: Snapshot) -> Regime | None:
        hour = snap.now_ms // HOUR_MS
        if hour not in seen:
            seen.clear()
            seen[hour] = read_regime(snap)
            now = seen[hour]
            out.regimes[NO_REGIME if now is None else now.name] += 1
        return seen[hour]

    return regime


def _count(out: Lived, result: Result) -> None:
    out.cycles += 1
    out.cards += len(result.output.cards)
    for card in result.output.cards:
        out.refused.update({r.code for r in card.rejections})
        if card.approval is not None:
            out.refused.update({r.code for r in card.approval.vetoes})
    out.refused.update({f"pominięte: {s.why}" for s in result.skipped})


def _judge(  # noqa: PLR0913, PLR0917
    out: Lived,
    check: Checker,
    result: Result,
    state: State,
    known: set[int],
    now: int,
    day_move: Decimal | None,
) -> None:
    """Zgody z tego cyklu, w tej kolejności, w jakiej weszły na biurko."""
    accepted = [c for c in result.output.cards if c.accepted]
    new = [t for t in state.desk.trades if t.number not in known]
    when = datetime.fromtimestamp(now / 1000, UTC).isoformat()
    if [(c.order.symbol, c.order.direction) for c in accepted] != [
        (t.symbol, t.direction) for t in new
    ]:
        out.violations.append(f"{when}: zlecenia na biurku inne niż zgody strażnika")
        return
    held = [t for t in state.desk.trades if t.number in known]
    for card, trade in zip(accepted, new, strict=True):
        out.accepted[f"{card.family} {card.horizon} {trade.direction}"] += 1
        out.falling += trade.direction == "long" and day_move is not None and day_move <= FALL
        out.violations += [
            f"{when} {trade.symbol}: {name}" for name in check.broken(now, held, trade, card.order)
        ]
        held.append(trade)


def _day_move(btc: Bars, now: int) -> Decimal | None:
    closes = btc.get(BTC, {})
    last, old = closes.get(now - MINUTE_MS), closes.get(now - DAY_MS - MINUTE_MS)
    return None if last is None or old is None else last.close / old.close - 1


def report_window(root: Path, symbols: Sequence[str], start: int, end: int) -> dict[str, Any]:
    past = read_past(root, symbols, start, end)
    btc = read_minutes(root, [BTC], start - DAY_MS, end)
    out = live_through(past, btc, start, end)
    return {
        "from": _day(start),
        "problems": problems(past, out, start, end),
        "pairs": sorted(past.minutes),
        "pairs_without_candles": sorted(set(symbols) - set(past.minutes)),
        "pairs_with_funding": sum(f.height > 0 for f in past.funding.values()),
        "cycles": out.cycles,
        "regime_hours": dict(sorted(out.regimes.items())),
        "cards": out.cards,
        "accepted": dict(sorted(out.accepted.items())),
        "longs_in_fall": out.falling,
        "refused": dict(sorted(out.refused.items())),
        "violations": out.violations,
        "most_open": out.most_open,
        "net": str((out.equity - CAPITAL).quantize(Decimal("0.01"))),
        "max_drawdown": str(out.max_drawdown.quantize(Decimal("0.0001"))),
        "worst_day": str(out.worst_day.quantize(Decimal("0.0001"))),
    }


def problems(past: Past, out: Lived, start: int, end: int) -> list[str]:
    """Dlaczego okno niczego nie sprawdziło; pusta lista = mózg naprawdę miał na czym pracować."""
    wanted = (end - start) // MINUTE_MS * MIN_MINUTES
    whole = {
        s for s, f in past.minutes.items() if f.filter(pl.col("ts_ms") >= start).height >= wanted
    }
    found: list[str] = []
    if BTC not in whole:
        found.append("za mało świec BTC")
    if len(whole) < max(MIN_PAIRS, MIN_WHOLE * len(past.minutes)):
        found.append(f"komplet świec tylko {len(whole)} z {len(past.minutes)} par")
    if sum(n for name, n in out.regimes.items() if name != NO_REGIME) == 0:
        found.append("ani jednego odczytu stanu rynku")
    return found


def _day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, UTC).date().isoformat()


def crash_live_from_args(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="goatcash.brain crash-live")
    parser.add_argument("--history-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    symbols = [f"{coin}-USDT" for coin in GROUPS]
    windows: list[dict[str, Any]] = []
    missing: list[str] = []
    for start, end in CRASH_WINDOWS:
        if BTC not in read_minutes(args.history_root, [BTC], start, end):
            missing.append(_day(start))
            continue
        windows.append(report_window(args.history_root, symbols, start, end))
        sys.stdout.write(json.dumps(windows[-1], ensure_ascii=False) + "\n")
        sys.stdout.flush()
    violations = sum(len(w["violations"]) for w in windows)
    empty = [w["from"] for w in windows if w["problems"]]
    quiet = [w["from"] for w in windows if not w["accepted"]]
    dry = [w["from"] for w in windows if not w["pairs_with_funding"]]
    doc = {
        "scope": "skanery, detektor, silnik, strażnik i biurko jak na żywo; wynik jest opisem, "
        "nie dowodem przewagi",
        "assumptions": "obrót i wiek coina wystarczające, USDC = 1, krok ceny pięć cyfr "
        "znaczących, krok ilości 0,000001 (bez odmów za małą pozycję), poślizg wyjścia ×10, "
        "funding znany od razu, dane bez opóźnień i awarii giełdy, zapis bez kontroli bazy; "
        "po dziurze w świecach BTC kontroler zna tylko bieżące 15 minut; w oknach bez fundingu "
        "detektor nie nazwie wzrostu, a strategia carry i koszt fundingu nie działają",
        "windows": windows,
        "missing_windows": missing,
        "failed_windows": empty,
        "windows_without_trades": quiet,
        "windows_without_funding": dry,
        "violations": violations,
    }
    args.out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    trades = sum(sum(w["accepted"].values()) for w in windows)
    sys.stdout.write(
        f"cały mózg w krachach: {len(windows)} okien, niezaliczonych {len(empty)}, zgód {trades}, "
        f"naruszeń {violations}, brak okien {missing}\n"
    )
    if quiet:
        sys.stdout.write(f"bez ani jednej zgody, kontroler nie miał czego sprawdzać: {quiet}\n")
    if dry:
        sys.stdout.write(f"bez fundingu, więc bez odczytu wzrostu i strategii carry: {dry}\n")
    # bez jednej zgody kontroler limitów nie miał czego sprawdzić, więc brak naruszeń nic nie znaczy
    return 1 if violations or missing or empty or not trades else 0
