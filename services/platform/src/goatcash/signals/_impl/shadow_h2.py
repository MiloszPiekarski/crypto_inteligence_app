"""Zadanie workera dla H2 w trybie cienia (krok S18, decyzje S34 i S35).

Co godzinę (krok sygnałów workera):

1. rozliczenie decyzji po terminie na świecach Binance z `ext_klines` (te same świece co
   trening): wejście = otwarcie świecy godzinę po decyzji, wyjście = zamknięcie świecy 24 h
   po niej; wynik dnia = −średni zwrot nóg − koszt; brak pełnych świec którejkolwiek nogi
   dobę po terminie = `void` (w teście jak pudło);
2. model miesiąca: wczytany z `shadow_models`, a gdy go nie ma, trenowany na danych z bazy
   (świece Binance i Coinbase, bieżące wartości dzienne `ext_daily.value`, decyzja S35)
   i zapisany raz; trening dopiero przy pełnej historii (wszystkie pary i źródła dzienne
   do początku miesiąca), inaczej ponowienie w następnej godzinie;
3. decyzja o 06:00 UTC (zapis do 06:50, przed wejściem o 07:00): cechy ze świec zamkniętych
   do 06:00 i z wartości dziennych zobaczonych przed 06:00 (`ext_daily_values`, chwila
   z bazy); bez wartości dziennych dnia (strach i chciwość z dnia decyzji, stablecoiny
   i on-chain BTC i ETH z dnia poprzedniego) brak decyzji tego dnia (pominięcie przed
   wynikiem); spóźnione świece: czekanie do 40 min po decyzji, potem pary bez pełnych świec
   poza decyzją (`excluded`); short każdej pary z pewnością ≥ progu z preregistracji; dzień
   bez takiej pary nie trafia do dziennika (obserwacja = dzień z sygnałem).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Protocol

import numpy as np

from goatcash.signals._impl import h2
from goatcash.signals._impl.settle import Bar
from goatcash.signals._impl.shadow import (
    FINAL_AFTER_MS,
    RETRY_EVERY_MS,
    RETRY_UNTIL_MS,
    VOID_AFTER_MS,
    Leg,
    ModelConfig,
    Pick,
    ShadowDecision,
    ShadowStore,
    Sprt,
    SprtState,
    StoredDecision,
    sprt_state,
)

HOUR_MS = h2.HOUR_MS
DAY_MS = h2.DAY_MS
MARKET_DAYS = 60  # świece BTC i Coinbase do premii (z-score z 30 dni) z zapasem
DAILY_DAYS = 500  # wartości dzienne (najdłuższe okno: 365 dni MVRV) z zapasem
HISTORY_FROM_MS = h2.TRAIN_FROM_MS - 400 * DAY_MS  # on-chain: rozgrzanie okien rocznych
STALE_DAYS = 3  # para bez świec dłużej: nieaktywna (nie blokuje treningu, recenzja S18, D2)
_log = logging.getLogger("goatcash.signals")

Daily = dict[tuple[str, str, str], dict[int, float]]


class H2Data(Protocol):
    """Odczyt nowych źródeł (S17) dla H2."""

    def klines(
        self, source: str, base: str, quote: str, since_ms: int, until_ms: int
    ) -> h2.Klines: ...  # świece z początkiem w [since, until)

    def kline_last(self, source: str, base: str, quote: str) -> int | None: ...

    def daily_current(self, since_day_ms: int) -> Daily: ...  # `ext_daily.value`

    def daily_as_of(self, since_day_ms: int, as_of_ms: int) -> Daily: ...  # widziane < as_of

    def daily_span(self, source: str) -> tuple[int, int] | None: ...  # pierwszy, ostatni dzień


class ModelStore(Protocol):
    """Modele miesięczne H2; `model_for` sprawdza skrót treści (zły skrót = błąd)."""

    def model_for(
        self, hypothesis: str, version: str, month_ms: int
    ) -> tuple[int, h2.H2Model] | None: ...
    def insert_model(self, hypothesis: str, version: str, m: h2.H2Model) -> None: ...


def _bars(k: h2.Klines) -> list[Bar]:
    cols = zip(k.ts, k.open, k.high, k.low, k.close, strict=True)
    return [Bar(int(t), float(o), float(hh), float(lo), float(c)) for t, o, hh, lo, c in cols]


def settle_h2(
    d: ShadowDecision, bars: Mapping[str, Sequence[Bar]], now_ms: int
) -> tuple[str, float | None, tuple[Leg, ...]]:
    """`open`, `void` (brak pełnych świec dobę po terminie) albo `hit` / `miss`: wynik dnia
    = −średni zwrot nóg − koszt (każda noga short), zwrot = zamknięcie ostatniej świecy okna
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
    net = -sum(x.ret for x in legs) / len(legs) - d.cost
    return ("hit" if net > 0 else "miss"), net, tuple(legs)


def decision_ms(cfg: ModelConfig, now_ms: int) -> int:
    """Chwila decyzji dnia `now_ms` (06:00 UTC)."""
    return now_ms - now_ms % DAY_MS + cfg.hour_utc * HOUR_MS


def daily_ready(daily: Daily, made_ms: int) -> list[str]:
    """Brakujące wartości dzienne do decyzji w `made_ms` (pusta lista: komplet).

    On-chain z dnia poprzedniego jest kompletny, gdy ma każdą metrykę, którą aktywo miało dzień
    wcześniej (recenzja S18, W1: Coin Metrics publikuje przepływy giełdowe później niż resztę,
    a wiersz bez nich dałby cechy NaN, których w treningu nie ma; metryki bez wartości od
    dawna, np. HashRate ETH, nie są wymagane)."""
    day = made_ms - made_ms % DAY_MS
    out: list[str] = []
    if day not in daily.get(("alternative", "fng", ""), {}):
        out.append("strach i chciwość z dnia decyzji")
    if day - DAY_MS not in daily.get(("defillama", "stable_usd", ""), {}):
        out.append("stablecoiny z dnia poprzedniego")
    for a in h2.ONCHAIN_ASSETS:
        keys = [("coinmetrics", m, a) for m in h2.CM_METRICS]
        prev = [k for k in keys if day - 2 * DAY_MS in daily.get(k, {})]
        have = [k for k in keys if day - DAY_MS in daily.get(k, {})]
        if not have or any(day - DAY_MS not in daily.get(k, {}) for k in prev):
            out.append(f"on-chain {a} z dnia poprzedniego")
    return out


@dataclass
class H2Run:
    settled: int = 0
    void: int = 0
    recorded: bool = False
    picks: int = 0
    model: str = ""  # stan modelu miesiąca (opis do logu)
    missing: list[str] = field(default_factory=lambda: [])  # brakujące dane do decyzji
    skipped: list[str] = field(default_factory=lambda: [])  # pary bez pełnych świec
    state: SprtState | None = None


class H2Job:
    """H2 w trybie cienia: rozliczenie, model miesiąca i decyzja o 06:00 UTC."""

    def __init__(  # noqa: PLR0913, PLR0917 (zależności zadania)
        self, cfg: ModelConfig, sprt: Sprt, store: ShadowStore, models: ModelStore,
        data: H2Data, assets: Sequence[str], *, quote: str,
    ) -> None:  # fmt: skip
        self.cfg = cfg
        self.sprt = sprt
        self.store = store
        self.models = models
        self.data = data
        self.assets = list(assets)
        self.quote = quote
        self._model: tuple[int, h2.H2Model] | None = None
        self._retry: tuple[int, int] | None = None
        self._done: int | None = None  # chwila decyzji już obsłużonej (zapis albo brak)

    def retry_due(self, now_ms: int) -> bool:
        if self._retry is None:
            return False
        made, last = self._retry
        return now_ms - made < RETRY_UNTIL_MS and now_ms - last >= RETRY_EVERY_MS

    # ------------------------------------------------------------ rozliczenie

    def settle(self, rows: Sequence[StoredDecision], now_ms: int, out: H2Run) -> None:
        for x in rows:
            d = x.decision
            if x.status != "open" or now_ms < d.due_ms:
                continue
            bars = {
                p.asset: _bars(self.data.klines("binance", p.asset, self.quote, d.entry_ms,
                                                d.due_ms))
                for p in d.picks
            }  # fmt: skip
            status, net, legs = settle_h2(d, bars, now_ms)
            if status == "open":
                continue
            self.store.settle_decision(x.decision_id, status, net, legs)
            if status == "void":
                out.void += 1
            else:
                out.settled += 1

    # ------------------------------------------------------------ model miesiąca

    def history_ready(self, month_ms: int) -> list[str]:
        """Czego brakuje do treningu modelu miesiąca (pusta lista: komplet do jego początku).
        Para bez świec od ponad `STALE_DAYS` dni przed początkiem miesiąca (np. wycofana
        z giełdy) nie blokuje treningu: wchodzi z historią, jaką ma, a na żywo nie dostaje
        decyzji, bo nie ma pełnych świec (recenzja S18, D2)."""
        out: list[str] = []
        for a in self.assets:
            last = self.data.kline_last("binance", a, self.quote)
            # BTC i ETH zawsze aktualne (cechy rynkowe); inne pary: tylko gdy nie są wycofane
            lagging = last is not None and last < month_ms - HOUR_MS
            fresh_needed = a in h2.COINBASE_ASSETS or (
                last is not None and last >= month_ms - STALE_DAYS * DAY_MS
            )
            if last is None or (lagging and fresh_needed):
                out.append(f"świece Binance {a}")
        for a in h2.COINBASE_ASSETS:
            last = self.data.kline_last("coinbase", a, "USD")
            if last is None or last < month_ms - HOUR_MS:
                out.append(f"świece Coinbase {a}")
        for src, first_by, lag in (
            ("coinmetrics", HISTORY_FROM_MS, 2),
            ("defillama", h2.TRAIN_FROM_MS - 180 * DAY_MS, 2),
            ("alternative", h2.TRAIN_FROM_MS - 180 * DAY_MS, 1),
        ):
            span = self.data.daily_span(src)
            if span is None or span[0] > first_by or span[1] < month_ms - lag * DAY_MS:
                out.append(f"dane dzienne {src}")
        return out

    def _pairs(self, since_ms: int, until_ms: int) -> list[h2.PairData]:
        cb = {a: self.data.klines("coinbase", a, "USD", since_ms, until_ms)
              for a in h2.COINBASE_ASSETS}  # fmt: skip
        return [
            h2.PairData.of(a, self.data.klines("binance", a, self.quote, since_ms, until_ms),
                           cb.get(a))
            for a in self.assets
        ]  # fmt: skip

    def train(self, month_ms: int) -> h2.H2Model | None:
        """Model miesiąca na danych z bazy (wyniki znane przed `month_ms`)."""
        since = h2.TRAIN_FROM_MS - (h2.LOOKBACK_H + 24) * HOUR_MS
        pairs = self._pairs(since, month_ms)
        btc = next(p for p in pairs if p.base == "BTC").kl
        cb = self.data.klines("coinbase", "BTC", "USD", since, month_ms)
        ctx = h2.daily_context(btc, cb, self.data.daily_current(HISTORY_FROM_MS))
        return h2.fit_month(h2.training_cases(pairs, ctx, month_ms), month_ms)

    def model(
        self, now_ms: int, out: H2Run, log: Callable[[str], None]
    ) -> tuple[int, h2.H2Model] | None:
        month = h2.month_start(now_ms)
        if self._model is not None and self._model[1].month_ms == month:
            out.model = f"model {self._model[0]}"
            return self._model
        got = self.models.model_for(self.cfg.hypothesis, self.cfg.version, month)
        if got is None:
            missing = self.history_ready(month)
            if missing:
                out.model = "brak (niepełna historia: " + ", ".join(missing) + ")"
                return None
            log("worker: tryb cienia H2: trening modelu miesiąca")
            m = self.train(month)
            if m is None:
                out.model = "brak (za mało przypadków)"
                return None
            self.models.insert_model(self.cfg.hypothesis, self.cfg.version, m)
            got = self.models.model_for(self.cfg.hypothesis, self.cfg.version, month)
            if got is None:
                raise RuntimeError("tryb cienia H2: model nie zapisał się")
        self._model = got
        out.model = f"model {got[0]}"
        return got

    # ------------------------------------------------------------ decyzja

    def decide(
        self, made_ms: int, now_ms: int, model: tuple[int, h2.H2Model], out: H2Run
    ) -> ShadowDecision | bool | None:
        """Decyzja w `made_ms`; True: czekamy (dane spóźnione), None: brak decyzji dnia."""
        daily = self.data.daily_as_of(made_ms - DAILY_DAYS * DAY_MS, made_ms)
        out.missing = daily_ready(daily, made_ms)
        since = made_ms - h2.LOOKBACK_H * HOUR_MS
        pairs = self._pairs(since, made_ms)
        late = [p.base for p in pairs if not len(p.kl) or int(p.kl.ts[-1]) != made_ms - HOUR_MS]
        btc_since = made_ms - MARKET_DAYS * DAY_MS
        cb = self.data.klines("coinbase", "BTC", "USD", btc_since, made_ms)
        # spóźniona świeca Coinbase BTC albo ETH: czekamy jak na Binance (recenzja S18, D9)
        cb_late = any(
            p.prem is None or not len(p.kl) or not math.isfinite(float(p.prem[-1]))
            for p in pairs if p.base in h2.COINBASE_ASSETS
        ) or not len(cb) or int(cb.ts[-1]) != made_ms - HOUR_MS  # fmt: skip
        if (out.missing or late or cb_late) and now_ms - made_ms < FINAL_AFTER_MS:
            return True
        if out.missing:
            return None  # bez wartości dziennych dnia: brak decyzji (przed wynikiem)
        btc = self.data.klines("binance", "BTC", self.quote, btc_since, made_ms)
        ctx = h2.daily_context(btc, cb, daily)
        feats = {p.base: f for p in pairs if (f := h2.features_at(p, made_ms, ctx)) is not None}
        out.skipped = sorted(a for a in self.assets if a not in feats)
        if not feats:
            return None
        names = sorted(feats)
        prob = model[1].predict(np.vstack([h2.vector(feats[a]) for a in names]))
        chosen = sorted(
            ((a, float(p)) for a, p in zip(names, prob, strict=True)
             if math.isfinite(p) and p >= self.cfg.threshold),
            key=lambda x: (-x[1], x[0]),
        )  # fmt: skip
        out.picks = len(chosen)
        if not chosen:
            return None
        return ShadowDecision(
            self.cfg.hypothesis, self.cfg.version, made_ms, self.cfg.hold_h, self.cfg.cost,
            tuple(Pick(a, "short", p) for a, p in chosen), tuple(out.skipped),
            delay_h=self.cfg.delay_h, model_id=model[0],
        )  # fmt: skip

    def run(self, now_ms: int, log: Callable[[str], None] = print) -> H2Run:
        out = H2Run()
        try:  # błąd rozliczenia nie może zabrać decyzji (jak H1, recenzja S16, D3)
            self.settle(self.store.decisions(self.cfg.hypothesis), now_ms, out)
        except Exception:
            _log.exception("tryb cienia H2: rozliczenie (ponowienie w następnej godzinie)")
        made = decision_ms(self.cfg, now_ms)
        in_window = 0 <= now_ms - made < RETRY_UNTIL_MS
        if in_window and self._done != made:
            # ponowienie najwcześniej za `RETRY_EVERY_MS`, także gdy niżej poleci wyjątek
            # (recenzja S18, W2: bez tego pętla workera ponawiała w każdym obrocie)
            self._retry = (made, now_ms)
        else:
            self._retry = None
        rows = self.store.decisions(self.cfg.hypothesis)
        out.state = sprt_state(self.sprt, rows, now_ms=now_ms, version=self.cfg.version)
        model = self.model(now_ms, out, log)
        if (
            self._retry is None
            or out.state.status == "odrzucona"
            or any(x.decision.made_ms == made for x in rows)
        ):
            self._retry = None
            return out
        if model is None:
            return out  # model jeszcze niegotowy: ponowienie w oknie decyzji
        d = self.decide(made, now_ms, model, out)
        if d is True:
            return out  # dane spóźnione: ponowienie
        if isinstance(d, ShadowDecision):
            # dzień zamknięty dopiero po udanym zapisie (recenzja S18, W3); powtórny zapis
            # po błędzie jest bezpieczny (UNIQUE i ON CONFLICT DO NOTHING)
            out.recorded = self.store.insert_decision(d, now_ms=now_ms)
        self._retry = None
        self._done = made
        return out


class InMemoryModelStore:
    def __init__(self) -> None:
        self.rows: list[tuple[int, str, str, h2.H2Model]] = []

    def model_for(
        self, hypothesis: str, version: str, month_ms: int
    ) -> tuple[int, h2.H2Model] | None:
        for i, hyp, ver, m in self.rows:
            if (hyp, ver, m.month_ms) == (hypothesis, version, month_ms):
                return i, m
        return None

    def insert_model(self, hypothesis: str, version: str, m: h2.H2Model) -> None:
        if self.model_for(hypothesis, version, m.month_ms) is None:
            self.rows.append((len(self.rows) + 1, hypothesis, version, replace(m)))
