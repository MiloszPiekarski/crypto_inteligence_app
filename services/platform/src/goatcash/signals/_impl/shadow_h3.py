"""Zadanie workera dla H3 w trybie cienia (krok S20, decyzja S38).

H3 (`docs/praca/preregistracja-s20.md`): najbliższy kandydat fabryki S19 (rodzina F11).
Co godzinę (krok sygnałów workera):

1. rozliczenie decyzji po terminie na świecach Binance z `ext_klines`: wejście = otwarcie
   świecy godzinę po decyzji, wyjście = zamknięcie świecy otwartej `hold_h` godzin po
   decyzji; wynik = średni zwrot nóg − koszt; brak pełnych świec którejkolwiek nogi dobę po
   terminie = `void` (w teście jak pudło);
2. decyzja o 00:00 UTC (zapis do 00:50): wzrost podaży stablecoinów z 30 dni do dnia D − 2
   z wartości zobaczonych przed decyzją (`ext_daily_values`, chwila z bazy), porównany
   z 80. percentylem takich wzrostów z 365 dni przed nim; od progu: long BTC i ETH;
   bez decyzji, gdy poprzednia decyzja H3 zapadła mniej niż `hold_h` godzin wcześniej
   (bez nakładania, jak S19) albo gdy brakuje danych (pominięcie przed wynikiem).

Decyzja korzysta tylko z danych dziennych, więc nie czeka na świece; ten sam kod liczy
regułę w teście zgodności z fabryką S19 (`tests/signals/test_signals_h3.py`).
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Protocol

import numpy as np

from goatcash.signals._impl import h2
from goatcash.signals._impl.settle import Bar
from goatcash.signals._impl.shadow import (
    RETRY_EVERY_MS,
    RETRY_UNTIL_MS,
    VOID_AFTER_MS,
    Leg,
    Pick,
    ShadowDecision,
    ShadowStore,
    Sprt,
    SprtState,
    StableConfig,
    StoredDecision,
    sprt_state,
)
from goatcash.signals._impl.shadow_h2 import Daily

HOUR_MS = h2.HOUR_MS
DAY_MS = h2.DAY_MS
SERIES = ("defillama", "stable_usd", "")
_log = logging.getLogger("goatcash.signals")


class H3Data(Protocol):
    """Odczyt nowych źródeł (S17) dla H3: świece Binance i wartości dzienne."""

    def klines(
        self, source: str, base: str, quote: str, since_ms: int, until_ms: int
    ) -> h2.Klines: ...

    def daily_as_of(self, since_day_ms: int, as_of_ms: int) -> Daily: ...


def growth(series: Mapping[int, float], day_ms: int, days: int) -> float | None:
    """S(d) / S(d − days) − 1; None bez którejś wartości albo przy S(d − days) ≤ 0."""
    a = series.get(day_ms)
    b = series.get(day_ms - days * DAY_MS)
    if a is None or b is None or b <= 0:
        return None
    return a / b - 1


def h3_signal(
    cfg: StableConfig, series: Mapping[int, float], made_ms: int
) -> tuple[float, float] | None:
    """(wzrost dnia D − `lag_days`, próg z kwantyla poprzednich `history_days` dni) albo None
    przy brakach (mniej niż `min_history` wartości historii albo brak wzrostu dnia)."""
    day = made_ms - made_ms % DAY_MS
    d0 = day - cfg.lag_days * DAY_MS
    g = growth(series, d0, cfg.growth_days)
    hist = [
        x
        for k in range(1, cfg.history_days + 1)
        if (x := growth(series, d0 - k * DAY_MS, cfg.growth_days)) is not None
    ]
    if g is None or len(hist) < cfg.min_history:
        return None
    return g, float(np.quantile(hist, cfg.quantile))


def decision_ms(cfg: StableConfig, now_ms: int) -> int:
    return now_ms - now_ms % DAY_MS + cfg.hour_utc * HOUR_MS


def settle_h3(
    d: ShadowDecision, bars: Mapping[str, Sequence[Bar]], now_ms: int
) -> tuple[str, float | None, tuple[Leg, ...]]:
    """`open`, `void` (brak pełnych świec dobę po terminie) albo `hit` / `miss`: wynik
    = średni zwrot nóg − koszt (każda noga long), zwrot = zamknięcie ostatniej świecy okna
    / otwarcie pierwszej − 1."""
    legs: list[Leg] = []
    for p in d.picks:
        w = [b for b in bars.get(p.asset, ()) if d.entry_ms <= b.ts_ms < d.due_ms]
        full = len(w) == d.hold_h and all(
            b.ts_ms == d.entry_ms + i * HOUR_MS for i, b in enumerate(w)
        )
        if not full or w[0].open <= 0:
            return ("void", None, ()) if now_ms >= d.due_ms + VOID_AFTER_MS else ("open", None, ())
        legs.append(Leg(p.asset, p.side, w[0].open, w[-1].close, w[-1].close / w[0].open - 1))
    net = sum(x.ret for x in legs) / len(legs) - d.cost
    return ("hit" if net > 0 else "miss"), net, tuple(legs)


def _bars(k: h2.Klines) -> list[Bar]:
    cols = zip(k.ts, k.open, k.high, k.low, k.close, strict=True)
    return [Bar(int(t), float(o), float(hh), float(lo), float(c)) for t, o, hh, lo, c in cols]


@dataclass
class H3Run:
    settled: int = 0
    void: int = 0
    recorded: bool = False
    growth: float | None = None  # wzrost dnia D − 2 (gdy policzony)
    threshold: float | None = None  # próg z kwantyla
    reason: str = ""  # dlaczego bez decyzji (opis do logu)
    missing: list[str] = field(default_factory=lambda: [])
    state: SprtState | None = None


class H3Job:
    """H3 w trybie cienia: rozliczenie i decyzja o 00:00 UTC."""

    def __init__(
        self, cfg: StableConfig, sprt: Sprt, store: ShadowStore, data: H3Data, *,
        quote: str,
    ) -> None:  # fmt: skip
        self.cfg = cfg
        self.sprt = sprt
        self.store = store
        self.data = data
        self.quote = quote
        self._retry: tuple[int, int] | None = None
        self._done: int | None = None  # chwila decyzji już obsłużonej (zapis albo brak)

    def retry_due(self, now_ms: int) -> bool:
        if self._retry is None:
            return False
        made, last = self._retry
        return now_ms - made < RETRY_UNTIL_MS and now_ms - last >= RETRY_EVERY_MS

    def settle(self, rows: Sequence[StoredDecision], now_ms: int, out: H3Run) -> None:
        for x in rows:
            d = x.decision
            if x.status != "open" or now_ms < d.due_ms:
                continue
            bars = {
                p.asset: _bars(self.data.klines("binance", p.asset, self.quote, d.entry_ms,
                                                d.due_ms))
                for p in d.picks
            }  # fmt: skip
            status, net, legs = settle_h3(d, bars, now_ms)
            if status == "open":
                continue
            self.store.settle_decision(x.decision_id, status, net, legs)
            if status == "void":
                out.void += 1
            else:
                out.settled += 1

    def decide(
        self, made_ms: int, rows: Sequence[StoredDecision], out: H3Run
    ) -> ShadowDecision | None:
        """Decyzja w `made_ms` albo None (nakładanie, brak danych, wzrost poniżej progu)."""
        c = self.cfg
        last = max((x.decision.made_ms for x in rows), default=None)
        if last is not None and made_ms < last + c.hold_h * HOUR_MS:
            out.reason = "poprzednia decyzja jeszcze trwa (bez nakładania)"
            return None
        days = c.lag_days + c.growth_days + c.history_days + 5
        daily = self.data.daily_as_of(made_ms - made_ms % DAY_MS - days * DAY_MS, made_ms)
        sig = h3_signal(c, daily.get(SERIES, {}), made_ms)
        if sig is None:
            out.missing = ["podaż stablecoinów (dzień D − 2, D − 32 albo historia roku)"]
            out.reason = "brak danych"
            return None
        out.growth, out.threshold = sig
        if sig[0] < sig[1]:
            out.reason = "wzrost poniżej progu"
            return None
        return ShadowDecision(
            c.hypothesis, c.version, made_ms, c.hold_h, c.cost,
            tuple(Pick(a, "long", sig[0]) for a in c.assets), (), delay_h=c.delay_h,
        )  # fmt: skip

    def run(self, now_ms: int) -> H3Run:
        out = H3Run()
        try:  # błąd rozliczenia nie może zabrać decyzji (jak H1 i H2)
            self.settle(self.store.decisions(self.cfg.hypothesis), now_ms, out)
        except Exception:
            _log.exception("tryb cienia H3: rozliczenie (ponowienie w następnej godzinie)")
        made = decision_ms(self.cfg, now_ms)
        in_window = 0 <= now_ms - made < RETRY_UNTIL_MS
        # ponowienie najwcześniej za `RETRY_EVERY_MS`, także gdy niżej poleci wyjątek (S18, W2)
        self._retry = (made, now_ms) if in_window and self._done != made else None
        rows = self.store.decisions(self.cfg.hypothesis)
        out.state = sprt_state(self.sprt, rows, now_ms=now_ms, version=self.cfg.version)
        if (
            self._retry is None
            or out.state.status == "odrzucona"
            or any(x.decision.made_ms == made for x in rows)
        ):
            self._retry = None
            return out
        d = self.decide(made, rows, out)
        if d is not None:
            # dzień zamknięty dopiero po udanym zapisie (jak H2, recenzja S18, W3)
            out.recorded = self.store.insert_decision(d, now_ms=now_ms)
        self._retry = None
        self._done = made
        return out
