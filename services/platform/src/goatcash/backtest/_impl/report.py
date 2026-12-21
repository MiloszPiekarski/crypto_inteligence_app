"""Raport backtestu: wyniki per reżim rynku i eksport CSV (roadmapa E11, „Zakres prac”,
punkt 8; ścieżka produktu, rozmowa 06, E11-8).

Reżim świecy decyzji t (decyzja asystenta, zgoda ogólna właściciela 16.12.2026; zapis
w `docs/produkt/stan/06.md`): z zamknięć znanych w t (świece zamknięte ≤ t, bez przyszłości),
średnia krocząca 200 świec 1 h (ok. 8 dni) i jej zmiana w 24 h:

- `wzrostowy`: ostatnie zamknięcie > średnia i średnia rośnie (wyżej niż 24 świece wcześniej);
- `spadkowy`: ostatnie zamknięcie < średnia i średnia spada;
- `boczny`: pozostałe przypadki;
- `brak_historii`: mniej niż 224 wcześniejszych świec.

Reguła jest deterministyczna i nie wymaga trenowania (agent Reżim E7 to model HMM dopasowany na
historii; jego etykiety nie są dostępne dla dowolnego zakresu backtestu). Świece liczone po
kolei (luka w danych nie wydłuża okna).

Wynik w reżimie: zwrot złożony ze zwrotów godzinowych krzywej kapitału w świecach tego reżimu
(strategia i kup-i-trzymaj), liczba godzin, transakcje otwarte w tym reżimie i ich trafność.
"""

from __future__ import annotations

import csv
import io
import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from goatcash.backtest._impl.context import Candle
from goatcash.backtest._impl.engine import REGIME_HISTORY_BARS, BacktestResult, Run

Regime = Literal["wzrostowy", "spadkowy", "boczny", "brak_historii"]
REGIMES: tuple[Regime, ...] = ("wzrostowy", "spadkowy", "boczny", "brak_historii")
SMA_BARS = 200
SLOPE_BARS = 24


@dataclass(frozen=True, slots=True)
class RegimeStats:
    regime: Regime
    hours: int
    strategy_return: float
    benchmark_return: float
    trades: int  # transakcje otwarte w tym reżimie
    win_rate: float | None


def regime_labels(history: Sequence[Candle], candles: Sequence[Candle]) -> list[Regime]:
    """Etykieta reżimu każdej świecy `candles` (decyzja na jej otwarciu) z zamknięć
    `history + candles` sprzed tej świecy."""
    closes = [c.close for c in history] + [c.close for c in candles]
    prefix = [0.0]
    for x in closes:
        prefix.append(prefix[-1] + x)
    out: list[Regime] = []
    base = len(history)
    for i in range(len(candles)):
        j = base + i  # znane zamknięcia: closes[:j]
        if j < REGIME_HISTORY_BARS:
            out.append("brak_historii")
            continue
        sma = (prefix[j] - prefix[j - SMA_BARS]) / SMA_BARS
        before = (prefix[j - SLOPE_BARS] - prefix[j - SLOPE_BARS - SMA_BARS]) / SMA_BARS
        last = closes[j - 1]
        if last > sma > before:
            out.append("wzrostowy")
        elif last < sma < before:
            out.append("spadkowy")
        else:
            out.append("boczny")
    return out


def compound_return(run: Run, idx: list[int]) -> float:
    """Zwrot złożony godzin `idx`; godzina z kapitałem 0 na początku (po likwidacji) ma zwrot
    0, a spadek z kapitału dodatniego do 0 to −100% całego reżimu."""
    eq = run.equity
    logs = 0.0
    for i in idx:
        if eq[i] <= 0:
            continue
        if eq[i + 1] <= 0:
            return -1.0
        logs += math.log(eq[i + 1] / eq[i])
    return math.expm1(logs)


def regime_report(res: BacktestResult) -> list[RegimeStats]:
    """Wyniki per reżim (tylko reżimy obecne w teście, w stałej kolejności)."""
    labels = regime_labels(res.regime_history, res.candles)
    by_bar = {c.ts_ms: lab for c, lab in zip(res.candles, labels, strict=True)}
    out: list[RegimeStats] = []
    for regime in REGIMES:
        idx = [i for i, lab in enumerate(labels) if lab == regime]
        if not idx:
            continue
        opened = [t for t in res.run.trades if by_bar.get(t.entry_bar_ms) == regime]
        wins = sum(1 for t in opened if t.pnl > 0)
        out.append(
            RegimeStats(
                regime=regime,
                hours=len(idx),
                strategy_return=compound_return(res.run, idx),
                benchmark_return=compound_return(res.benchmark, idx),
                trades=len(opened),
                win_rate=wins / len(opened) if opened else None,
            )
        )
    return out


def _iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


TRADE_COLUMNS = (
    "entry_ts", "side", "entry_price", "entry_fill", "exit_ts", "exit_price", "exit_fill",
    "exit_reason", "quantity", "cost", "proceeds", "pnl", "trade_return", "entry_regime",
)  # fmt: skip
EQUITY_COLUMNS = ("ts", "equity", "benchmark_equity", "regime")


def trades_csv(res: BacktestResult) -> str:
    """Wszystkie transakcje strategii (bez limitu listy z odpowiedzi JSON), z reżimem wejścia."""
    labels = regime_labels(res.regime_history, res.candles)
    by_bar = {c.ts_ms: lab for c, lab in zip(res.candles, labels, strict=True)}
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(TRADE_COLUMNS)
    for t in res.run.trades:
        w.writerow(
            (
                _iso(t.entry_bar_ms), t.side, repr(t.entry_price), repr(t.entry_fill),
                _iso(t.exit_bar_ms), repr(t.exit_price), repr(t.exit_fill), t.exit_reason,
                repr(t.quantity), repr(t.cost), repr(t.proceeds), repr(t.pnl), repr(t.ret),
                by_bar.get(t.entry_bar_ms, ""),
            )
        )  # fmt: skip
    return buf.getvalue()


def equity_csv(res: BacktestResult) -> str:
    """Krzywa kapitału co godzinę (strategia i kup-i-trzymaj) z reżimem świecy, która kończy
    się w danym punkcie (pierwszy punkt: początek testu, bez reżimu)."""
    labels = regime_labels(res.regime_history, res.candles)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(EQUITY_COLUMNS)
    run, bench = res.run, res.benchmark
    for i, t in enumerate(run.times_ms):
        regime = labels[i - 1] if i > 0 else ""
        w.writerow((_iso(t), repr(run.equity[i]), repr(bench.equity[i]), regime))
    return buf.getvalue()
