"""Wyniki transakcji jako zbiór uczący decyzji (E11a-1) i etykiety metodą trzech barier.

Zasady braku wycieku (bramka G11a, „Brak wycieku w etykietach”):

- **cechy tylko sprzed decyzji:** każda cecha ma chwilę, od której była znana (`known_at_ms`);
  cecha znana po chwili decyzji (otwarcie świecy wejścia) to błąd (`LookAheadError`), a nie
  cicha wartość;
- **etykieta tylko z danych po wejściu:** ścieżka ceny zaczyna się na otwarciu świecy wejścia
  i kończy na pierwszej z barier: TP, SL (na high/low, najpierw strata, jak w silniku E11) albo
  limicie czasu; świece przed wejściem nie wpływają na etykietę;
- **wynik po kosztach:** zwrot netto z prowizją i poślizgiem na wejściu i wyjściu.

Źródła wyników: backtesty (E11), paper trading Mózgu AI (M6) i Ledger sygnałów (E19); wspólny
kształt `TradeOutcome` (tabela `trade_outcomes`: osobny PR rozmowy 06).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from goatcash.backtest.api import BacktestResult, Candle, regime_labels
from goatcash.features.api import LookAheadError
from goatcash.marketdata.api import HOUR_MS

Source = Literal["backtest", "paper", "signal_ledger"]
Label = Literal[1, -1, 0]  # TP, SL, limit czasu


@dataclass(frozen=True, slots=True)
class FeatureValue:
    value: float
    known_at_ms: int  # od kiedy wartość była znana


@dataclass(frozen=True, slots=True)
class TradeOutcome:
    source: Source
    strategy_id: str
    pair: str
    side: Literal["long", "short"]
    decision_ms: int  # chwila decyzji = otwarcie świecy wejścia
    exit_ms: int
    regime: str
    features: Mapping[str, float]
    net_return: float  # po kosztach
    label: Label


def check_features(features: Mapping[str, FeatureValue], decision_ms: int) -> dict[str, float]:
    """Cechy znane najpóźniej w chwili decyzji; cecha z przyszłości = `LookAheadError`."""
    out: dict[str, float] = {}
    for name, f in features.items():
        if f.known_at_ms > decision_ms:
            raise LookAheadError(f"cecha {name} znana po chwili decyzji ({f.known_at_ms})")
        out[name] = f.value
    return out


@dataclass(frozen=True, slots=True)
class Barrier:
    label: Label
    exit_ms: int
    exit_price: float
    net_return: float


def triple_barrier(  # noqa: PLR0913 (parametry etykiety jawnie)
    path: Sequence[Candle],
    *,
    side: Literal["long", "short"],
    take_profit: float,
    stop_loss: float,
    max_hours: int,
    fee: float = 0.001,
    slippage: float = 0.0005,
) -> Barrier:
    """Etykieta trzech barier od wejścia na otwarciu `path[0]`: TP i SL jako ułamek ceny
    wejścia (sprawdzane na high/low od świecy wejścia, najpierw SL; luka przez SL wypełniona po
    otwarciu), limit czasu: wyjście na zamknięciu ostatniej świecy w `max_hours` godzinach."""
    if not path:
        raise ValueError("pusta ścieżka po wejściu")
    entry = path[0].open
    sign = 1.0 if side == "long" else -1.0
    sl = entry * (1 - sign * stop_loss)
    tp = entry * (1 + sign * take_profit)
    end_ms = path[0].ts_ms + max_hours * HOUR_MS
    label: Label = 0
    exit_ms, exit_price = path[0].ts_ms, entry
    for c in path:
        if c.ts_ms >= end_ms:
            break
        exit_ms, exit_price = c.ts_ms, c.close
        hit_sl = c.low <= sl if side == "long" else c.high >= sl
        hit_tp = c.high >= tp if side == "long" else c.low <= tp
        if hit_sl:
            label, exit_price = -1, (min(c.open, sl) if side == "long" else max(c.open, sl))
            break
        if hit_tp:
            label, exit_price = 1, tp
            break
    buy_cost = (1 + slippage) * (1 + fee)
    sell_gain = (1 - slippage) * (1 - fee)
    if side == "long":
        net = exit_price * sell_gain / (entry * buy_cost) - 1
    else:
        net = (entry * sell_gain - exit_price * buy_cost) / (entry * sell_gain)
    return Barrier(label, exit_ms, exit_price, net)


def outcomes_from_backtest(
    res: BacktestResult,
    strategy_id: str,
    features: Mapping[int, Mapping[str, FeatureValue]] | None = None,
) -> list[TradeOutcome]:
    """Wyniki transakcji backtestu (po kosztach, z silnika) z reżimem i cechami z chwili
    wejścia (`features[entry_bar_ms]`, sprawdzane: tylko znane przed decyzją). Etykieta:
    znak zwrotu netto (1 zysk, −1 strata, 0 bez zmiany)."""
    labels = regime_labels(res.regime_history, res.candles)
    by_bar = {c.ts_ms: lab for c, lab in zip(res.candles, labels, strict=True)}
    out: list[TradeOutcome] = []
    for t in res.run.trades:
        feats = check_features((features or {}).get(t.entry_bar_ms, {}), t.entry_bar_ms)
        r = t.ret
        label: Label = 1 if r > 0 else -1 if r < 0 else 0
        out.append(
            TradeOutcome(
                source="backtest",
                strategy_id=strategy_id,
                pair=f"{res.pair.base}/{res.pair.quote}",
                side=t.side,
                decision_ms=t.entry_bar_ms,
                exit_ms=t.exit_bar_ms,
                regime=by_bar.get(t.entry_bar_ms, "brak_historii"),
                features=feats,
                net_return=r,
                label=label,
            )
        )
    return out
