"""Kontrola jakości danych ze strumienia (krok M1, karta E20 punkt 3; bramka G20a).

Reguły dla zamkniętych świec 1 min jednej pary na jednej giełdzie (zbiór `candles_1m`),
w duchu reguł świec 1 h (`marketdata`, E4), z typem zdarzenia `DqEvent` z `marketdata.api`:

- odrzucenie (`rejected`): cena ≤ 0, niespójne OHLC, wolumen < 0, duplikat z innymi
  wartościami (ten sam początek świecy drugi raz; identyczna kopia jest pomijana bez
  zdarzenia, bo giełdy wysyłają zamkniętą świecę czasem dwa razy);
- oznaczenie (`flagged`): skok ceny > `spike_sigmas` odchyleń standardowych stóp zwrotu
  z poprzednich `window` minut (przy co najmniej `min_window` minutach historii);
- dziura (`gap_stream`): brak jednej albo kilku minut między kolejnymi świecami; zdarzenie
  podaje przedział [start, end) do uzupełnienia z REST (decyzja: uzupełnienie w procesie
  `stream`, PR a2);
- opóźnienie (`latency`): `received_at − exchange_ts` > `max_latency_ms` (30 s, tabela
  strażnika ryzyka w specyfikacji, „jakość danych”);
- świeżość (`stale`, `FreshnessTracker`): brak jakiejkolwiek wiadomości dla pary dłużej niż
  `max_silence_ms` (30 s) według zegara odbioru; stan wejściowy strażnika ryzyka (M4).

Brak zaglądania w przyszłość: werdykt dla świecy zależy tylko od świec wcześniejszych
(test właściwości: prefiks strumienia daje te same werdykty).
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from goatcash.marketdata.api import DqEvent
from goatcash.stream._impl.types import MINUTE_MS, Kline

DATASET = "candles_1m"
Decision = Literal["rejected", "flagged", "repaired"]  # jak `marketdata` (dq_events.decision)
NONPOSITIVE_PRICE = "nonpositive_price"
OHLC_INCONSISTENT = "ohlc_inconsistent"
NEGATIVE_VOLUME = "negative_volume"
DUPLICATE = "duplicate"
PRICE_SPIKE = "price_spike"
GAP_STREAM = "gap_stream"
LATENCY = "latency"


@dataclass(frozen=True, slots=True)
class StreamDqConfig:
    spike_sigmas: float = 8.0
    window: int = 1440  # stóp zwrotu (doba świec 1 min)
    min_window: int = 120
    min_sigma: float = 1e-5
    # Skok tylko przy ruchu co najmniej 0,2% w minutę: na stablecoinach większość minut ma
    # zwrot 0, więc ruch o jeden krok ceny (0,01%) byłby „ponad 8σ” (recenzja M1 a1, uwaga 6).
    min_abs_return: float = 0.002
    level_shift_after: int = 3
    max_latency_ms: int = 30_000
    max_silence_ms: int = 30_000


@dataclass(slots=True)
class KlineVerdict:
    """Wynik dla jednej świecy: czy zapisać, czy oznaczyć, jakie zdarzenia."""

    accept: bool
    flagged: bool
    events: list[DqEvent] = field(default_factory=list[DqEvent])


class KlineChecker:
    """Kontrola zamkniętych świec 1 min jednej pary na jednej giełdzie, chronologicznie."""

    def __init__(self, exchange: str, symbol: str, config: StreamDqConfig | None = None) -> None:
        self.exchange = exchange
        self.symbol = symbol
        self.config = config or StreamDqConfig()
        self._last: Kline | None = None  # ostatnia przyjęta świeca (czas, duplikaty, dziury)
        self._ref_close: Decimal | None = None  # cena odniesienia skoku (bez oznaczonych)
        self._ref_ts: int | None = None
        self._spikes_in_row = 0
        self._returns: deque[float] = deque(maxlen=self.config.window)

    def _event(self, ts_ms: int, kind: str, decision: Decision, **details: str) -> DqEvent:
        return DqEvent(
            exchange=self.exchange,
            symbol=self.symbol,
            ts_ms=ts_ms,
            kind=kind,
            decision=decision,
            details={"dataset": DATASET, **details},
        )

    def check(self, kline: Kline) -> KlineVerdict:
        if not kline.closed:
            raise ValueError("kontrola tylko dla zamkniętych świec")
        if kline.ts_ms % MINUTE_MS:
            raise ValueError(f"świeca niewyrównana do minuty: {kline.ts_ms}")
        events: list[DqEvent] = []
        if kline.exchange_ts_ms is not None:
            latency = kline.received_at_ms - kline.exchange_ts_ms
            if latency > self.config.max_latency_ms:
                events.append(self._event(kline.ts_ms, LATENCY, "flagged", latency_ms=str(latency)))
        rejected = _rejection(kline)
        if rejected is not None:
            events.append(self._event(kline.ts_ms, rejected, "rejected"))
            return KlineVerdict(accept=False, flagged=False, events=events)
        last = self._last
        if last is not None and kline.ts_ms <= last.ts_ms:
            if kline.ts_ms == last.ts_ms and _same_values(kline, last):
                return KlineVerdict(accept=False, flagged=False, events=events)
            events.append(self._event(kline.ts_ms, DUPLICATE, "rejected"))
            return KlineVerdict(accept=False, flagged=False, events=events)
        if last is not None and kline.ts_ms > last.ts_ms + MINUTE_MS:
            start = last.ts_ms + MINUTE_MS
            events.append(
                self._event(
                    start, GAP_STREAM, "flagged", start_ms=str(start), end_ms=str(kline.ts_ms)
                )
            )
        flagged = self._spike(kline, events)
        self._last = kline
        return KlineVerdict(accept=True, flagged=flagged, events=events)

    def _spike(self, kline: Kline, events: list[DqEvent]) -> bool:
        """Reguła skoku; po `level_shift_after` skokach z rzędu przyjmuje nowy poziom ceny."""
        if self._ref_close is None or self._ref_ts is None:
            self._ref_close, self._ref_ts = kline.close, kline.ts_ms
            return False
        ret = math.log(float(kline.close) / float(self._ref_close))
        # Po dziurze (albo po oznaczonych świecach) zwrot obejmuje kilka minut: próg rośnie jak
        # pierwiastek z liczby minut, a do historii trafiają tylko zwroty jednominutowe.
        minutes = max(1, (kline.ts_ms - self._ref_ts) // MINUTE_MS)
        flagged = False
        if len(self._returns) >= self.config.min_window:
            mean = sum(self._returns) / len(self._returns)
            var = sum((r - mean) ** 2 for r in self._returns) / (len(self._returns) - 1)
            sigma = max(math.sqrt(var), self.config.min_sigma) * math.sqrt(minutes)
            move = abs(ret - mean * minutes)
            if move > self.config.spike_sigmas * sigma and abs(ret) >= self.config.min_abs_return:
                flagged = True
                events.append(
                    self._event(kline.ts_ms, PRICE_SPIKE, "flagged", sigmas=f"{move / sigma:.2f}")
                )
        if flagged:
            self._spikes_in_row += 1
            if self._spikes_in_row >= self.config.level_shift_after:
                # nowy poziom; świeca zostaje oznaczona
                self._ref_close, self._ref_ts = kline.close, kline.ts_ms
                self._spikes_in_row = 0
            return True
        self._spikes_in_row = 0
        if minutes == 1:
            self._returns.append(ret)
        self._ref_close, self._ref_ts = kline.close, kline.ts_ms
        return False


def _rejection(kline: Kline) -> str | None:
    if min(kline.open, kline.high, kline.low, kline.close) <= 0:
        return NONPOSITIVE_PRICE
    if not (
        kline.low <= min(kline.open, kline.close) and max(kline.open, kline.close) <= kline.high
    ):
        return OHLC_INCONSISTENT
    if kline.volume < 0:
        return NEGATIVE_VOLUME
    return None


def _same_values(a: Kline, b: Kline) -> bool:
    return (a.open, a.high, a.low, a.close, a.volume) == (b.open, b.high, b.low, b.close, b.volume)


class FreshnessTracker:
    """Świeżość strumienia: kiedy ostatnio przyszła wiadomość dla (giełda, para, rynek).

    Oczekiwane strumienie (`expect`) dostają czas startu, więc para, która nigdy nic nie
    przysłała (odrzucona subskrypcja, blokada od startu), też staje się nieświeża po
    `max_silence_ms` (recenzja M1 a1, uwaga 7). Rynek w kluczu: likwidacja z kontraktu nie
    świadczy o świeżości rynku spot.
    """

    def __init__(self, config: StreamDqConfig | None = None) -> None:
        self.config = config or StreamDqConfig()
        self._last: dict[tuple[str, str, str], int] = {}

    def expect(self, keys: Iterable[tuple[str, str, str]], start_ms: int) -> None:
        for key in keys:
            self._last.setdefault(key, start_ms)

    def seen(self, exchange: str, symbol: str, market: str, received_at_ms: int) -> None:
        key = (exchange, symbol, market)
        self._last[key] = max(self._last.get(key, received_at_ms), received_at_ms)

    def stale(self, now_ms: int) -> list[tuple[str, str, str]]:
        """Strumienie bez wiadomości dłużej niż `max_silence_ms`, posortowane."""
        return sorted(k for k, t in self._last.items() if now_ms - t > self.config.max_silence_ms)

    def is_fresh(self, exchange: str, symbol: str, market: str, now_ms: int) -> bool:
        last = self._last.get((exchange, symbol, market))
        return last is not None and now_ms - last <= self.config.max_silence_ms
