"""Ostatnia godzina minut dla agentów Mózgu AI (BA6, `docs/mozg-ai/zespol-i-ekran.md`).

Proces `stream` co minutę zapisuje obok `stream.json` plik `agents.json`: przepływ, arkusz, stan
kontraktu i likwidacje każdej pary, minuta po minucie. Bez sum i ocen: liczy je mózg, więc widać,
z ilu minut powstała liczba.

`null` znaczy „nie wiemy”, a zero „nic się nie wydarzyło”. Minuta bez transakcji ma zero tylko
wtedy, gdy zamknięta świeca tej minuty też ma zerowy obrót; inaczej kanał transakcji milczał.
Stan kontraktu ma chwilę próbki, a nie początek minuty, więc wiadomo, kiedy był znany.
Po restarcie procesu taśma jest pusta i napełnia się przez godzinę.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from goatcash.stream._impl.replay import Output

TAPE_FILE = "agents.json"
TAPE_VERSION = 1
MINUTE_MS = 60_000
KEEP_MINUTES = 65  # godzina i zapas na spóźniony odczyt
FIELD_MAX_AGE_MS = 5 * MINUTE_MS  # pole kontraktu bez wiadomości od 5 min jest nieznane
FLOW = ("buy", "sell", "vwap", "imbalance", "spread_bps")
CONTRACT = ("funding_rate", "open_interest", "mark_price", "index_price")
Key = tuple[str, str]
Derivatives = Iterable[tuple[str, str, Mapping[str, object]]]


@dataclass(slots=True)
class MinuteTape:
    flow: dict[Key, dict[int, dict[str, float]]] = field(
        default_factory=dict[Key, dict[int, dict[str, float]]]
    )
    contracts: dict[Key, dict[int, list[float | None]]] = field(
        default_factory=dict[Key, dict[int, list[float | None]]]
    )
    liquidations: dict[Key, dict[int, list[float]]] = field(
        default_factory=dict[Key, dict[int, list[float]]]
    )

    def update(self, out: Output, derivatives: Derivatives, now_ms: int) -> None:
        for candle in out.candles:
            if candle.market == "spot" and candle.volume == 0:
                row = self._flow((candle.exchange, candle.symbol), candle.ts_ms)
                row.setdefault("buy", 0.0)
                row.setdefault("sell", 0.0)
        for t in out.trade_minutes:
            row = self._flow((t.exchange, t.symbol), t.ts_ms)
            row["buy"], row["sell"] = float(t.buy_volume), float(t.sell_volume)
            if t.vwap is not None:
                row["vwap"] = float(t.vwap)
        for b in out.book_minutes:
            row = self._flow((b.exchange, b.symbol), b.ts_ms)
            row["imbalance"] = float(b.mean_imbalance_1)
            row["spread_bps"] = float(b.mean_spread_bps)
        for liq in out.liquidations:
            if liq.size_unit != "base":
                continue  # OKX podaje kontrakty i tylko próbkę; w dolarach liczymy samego Bybita
            minute = liq.exchange_ts_ms // MINUTE_MS * MINUTE_MS
            sides = self.liquidations.setdefault((liq.exchange, liq.symbol), {}).setdefault(
                minute, [0.0, 0.0]
            )
            sides[liq.liquidated == "short"] += float(liq.price * liq.size)
        for exchange, symbol, state in derivatives:
            self.contracts.setdefault((exchange, symbol), {})[now_ms] = [
                _fresh(state, name, now_ms) for name in CONTRACT
            ]
        self._keep_only(now_ms - KEEP_MINUTES * MINUTE_MS, now_ms)

    def _flow(self, key: Key, ts_ms: int) -> dict[str, float]:
        return self.flow.setdefault(key, {}).setdefault(ts_ms, {})

    def _keep_only(self, since_ms: int, now_ms: int) -> None:
        """Bez starych minut i bez przyszłych: jedna wiadomość giełdy z chwilą z przyszłości
        kazałaby mózgowi odrzucić cały plik, dla wszystkich par."""
        for series in (self.flow, self.contracts, self.liquidations):
            for rows in series.values():
                for ts in [ts for ts in rows if not since_ms <= ts <= now_ms]:
                    del rows[ts]

    def document(self, now_ms: int, started_ms: int) -> dict[str, Any]:
        keys = sorted({*self.flow, *self.contracts, *self.liquidations})
        return {
            "version": TAPE_VERSION,
            "ts_ms": now_ms,
            "started_ms": started_ms,
            "pairs": [
                {
                    "exchange": exchange,
                    "symbol": symbol,
                    "flow": [
                        [ts, *(_short(row.get(name)) for name in FLOW)]
                        for ts, row in sorted(self.flow.get((exchange, symbol), {}).items())
                    ],
                    "contracts": [
                        [ts, *map(_short, values)]
                        for ts, values in sorted(self.contracts.get((exchange, symbol), {}).items())
                    ],
                    "liquidations": [
                        [ts, *map(_short, sides)]
                        for ts, sides in sorted(
                            self.liquidations.get((exchange, symbol), {}).items()
                        )
                    ],
                }
                for exchange, symbol in keys
            ],
        }


def _fresh(state: Mapping[str, object], name: str, now_ms: int) -> float | None:
    value, received = state.get(name), state.get(f"{name}_received_ms")
    if not isinstance(value, Decimal) or not isinstance(received, int):
        return None
    return float(value) if now_ms - received <= FIELD_MAX_AGE_MS else None


def _short(value: float | None) -> float | None:
    """Dziesięć cyfr znaczących wystarcza agentom, a plik jest o połowę mniejszy."""
    return None if value is None else float(f"{value:.10g}")
