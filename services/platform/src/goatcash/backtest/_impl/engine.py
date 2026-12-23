"""Silnik zdarzeniowy backtestu (roadmapa E11, ścieżka pracy, punkt 1; F-22, F-23).

Przebieg (decyzje asystenta, zgoda ogólna właściciela 04.12.2026; karta E11, D3):

1. Świece pary wczytane raz przez `MarketView(as_of=koniec testu)` (jedyne wejście danych
   rynkowych, ta sama semantyka co cechy i agenci), od początku historii potrzebnej
   strategii (`warmup_bars` świec przed początkiem testu).
2. Dla każdej świecy testu [t, t + 1 h), po kolei:
   a. decyzja w chwili t: strategia dostaje `DecisionContext` ze świecami zamkniętymi
      najpóźniej w t i ocenami znanymi w t;
   b. wykonanie zmiany pozycji na otwarciu świecy (cena `open`);
   c. przy otwartej pozycji SL i TP na high/low świecy, najpierw SL (świeca, która dotyka
      obu poziomów, jest rozliczona jako SL); przy luce przez SL wypełnienie po cenie
      otwarcia, TP zawsze po cenie TP;
   d. ujawnienie świecy (dopisanie do bufora strategii) i kapitał na zamknięciu.
3. Na koniec testu otwarta pozycja jest zamykana po ostatnim zamknięciu (z kosztami).

Krzywa kapitału i metryki obejmują okres z danymi: od otwarcia pierwszej świecy w zakresie
testu do zamknięcia ostatniej (audyt E11, P1: przy danych zaczynających się po `start`
CAGR i czas obsunięcia z nominalnego zakresu opisywałyby okres bez danych). Luki w środku
zakresu są liczone w `missing_bars` i opisane w wyniku API.

Pozycje (ścieżka produktu, rozmowa 06): długie i krótkie, udział w kapitale z bloku `Sizing`
(domyślnie cały kapitał, jak w ścieżce pracy), bez dźwigni (|udział| ≤ `Limits.max_exposure`
≤ 1), ilość ułamkowa. Każde wypełnienie po cenie z poślizgiem (kupno ·(1 + s), sprzedaż
·(1 − s)) i z prowizją taker od wartości; krótka sprzedaż daje gotówkę, kapitał = gotówka +
ilość · cena (ilość krótkiej pozycji ujemna). Pozycje krótkie bez fundingu i kosztu pożyczki
(funding w backteście należy do silnika minutowego M2; uwaga w wyniku API). Zmiana udziału
w trakcie pozycji (rebalans) to kupno albo sprzedaż różnicy, rozliczona w tej samej
transakcji (`Trade`: od otwarcia do zamknięcia albo odwrócenia pozycji).

Kolejność w świecy decyzji t (konserwatywnie): wyłącznik obsunięcia (kapitał z zamknięcia
poprzedniej świecy), limit czasu trzymania, decyzja strategii, wykonanie na otwarciu, potem
na high/low: SL albo trailing stop (najpierw strata), TP, likwidacja pozycji krótkiej (kapitał
spadłby do zera), na końcu aktualizacja najkorzystniejszej ceny trailing stopu z tej świecy.
Po wyjściu przez SL, TP, trailing stop albo limit czasu strategia otwiera pozycję w tym samym
kierunku dopiero po innym sygnale (wyjście albo kierunek przeciwny).
Porównanie z kup-i-trzymaj: ten sam przebieg ze strategią kup i trzymaj i tymi samymi kosztami.
"""

from __future__ import annotations

import hashlib
import math
import struct
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol

from goatcash.backtest._impl.config import (
    Costs,
    EmaCross,
    Exits,
    FixedFraction,
    FixedRisk,
    Limits,
    Sizing,
    StrategyConfig,
    VolatilityTarget,
    check_plan,
)
from goatcash.backtest._impl.context import (
    ASSESSMENT_MAX_AGE_MS,
    AssessmentPoint,
    Candle,
    DecisionContext,
    Tape,
)
from goatcash.backtest._impl.metrics import PERIODS_PER_YEAR, Metrics, compute
from goatcash.backtest._impl.strategies import (
    FLAT,
    LONG,
    SHORT,
    AssessmentThresholdStrategy,
    BuyAndHoldStrategy,
    Strategy,
    Weight,
    build_strategy,
)
from goatcash.features.api import LookAheadError, MarketView, Pair, RefCandleSource
from goatcash.marketdata.api import HOUR_MS

ExitReason = Literal[
    "signal",
    "stop_loss",
    "take_profit",
    "trailing_stop",
    "time_limit",
    "drawdown_stop",
    "liquidation",
    "end_of_test",
]
Side = Literal["long", "short"]
# Historia do etykiet reżimu w raporcie (średnia 200 h i jej zmiana w 24 h; `report.py`).
REGIME_HISTORY_BARS = 224
DEADLINE_EVERY = 512  # co ile świec silnik sprawdza limit czasu


class BacktestTimeoutError(RuntimeError):
    """Backtest przekroczył limit czasu (`deadline`)."""


class NoDataError(ValueError):
    """Brak świec pary w zakresie testu."""


class AssessmentSource(Protocol):
    def assessment_points(
        self, pair: Pair, *, since_ms: int, known_until_ms: int
    ) -> Sequence[AssessmentPoint]:
        """Oceny łączne E9 pary z `as_of ≥ since_ms`, zapisane najpóźniej w `known_until_ms`."""
        ...


class InMemoryAssessmentSource:
    def __init__(self, points: dict[Pair, Sequence[AssessmentPoint]]) -> None:
        self._points = points

    def assessment_points(
        self, pair: Pair, *, since_ms: int, known_until_ms: int
    ) -> Sequence[AssessmentPoint]:
        return [
            p
            for p in self._points.get(pair, [])
            if p.as_of_ms >= since_ms and p.known_at_ms <= known_until_ms
        ]


@dataclass(frozen=True, slots=True)
class Trade:
    """Zamknięta transakcja (od otwarcia do zamknięcia albo odwrócenia pozycji).
    `*_bar_ms` = początek świecy wypełnienia; `*_price` = cena rynkowa (otwarcie, SL, TP albo
    ostatnie zamknięcie), `*_fill` = cena z poślizgiem; `quantity` = ilość przy otwarciu."""

    entry_bar_ms: int
    entry_price: float
    entry_fill: float
    exit_bar_ms: int
    exit_price: float
    exit_fill: float
    exit_reason: ExitReason
    quantity: float
    cost: float  # gotówka wydana na kupno (z prowizją): wejście długie, zamknięcie krótkiej
    proceeds: float  # gotówka ze sprzedaży (po prowizji): wyjście długie, otwarcie krótkiej
    side: Side = "long"

    @property
    def pnl(self) -> float:
        return self.proceeds - self.cost

    @property
    def ret(self) -> float:
        """Zwrot transakcji: zysk netto / gotówka zaangażowana w transakcji: suma kupn
        pozycji długiej (wejście i dokupienia przy rebalansie), suma sprzedaży krótkiej; bez
        zmian udziału to wartość otwarcia."""
        base = self.cost if self.side == "long" else self.proceeds
        return self.pnl / base


@dataclass(frozen=True, slots=True)
class Run:
    """Przebieg jednej strategii: krzywa kapitału (pierwszy punkt: otwarcie pierwszej świecy
    w zakresie testu, potem zamknięcie każdej świecy testu), transakcje, metryki."""

    times_ms: tuple[int, ...]
    equity: tuple[float, ...]
    trades: tuple[Trade, ...]
    metrics: Metrics
    decisions: int
    decisions_without_assessment: int | None  # tylko strategia oceny E9
    entries_without_size: int = 0  # sygnały wejścia bez wielkości (za krótka historia zmienności)
    halted_ms: int | None = None  # chwila wyłącznika obsunięcia albo likwidacji

    @property
    def final_capital(self) -> float:
        return self.equity[-1]


@dataclass(frozen=True, slots=True)
class BacktestResult:
    pair: Pair
    start_ms: int
    end_ms: int
    strategy: StrategyConfig
    costs: Costs
    initial_capital: float
    run: Run
    benchmark: Run  # kup i trzymaj z tymi samymi kosztami
    bars: int  # świece w zakresie testu
    missing_bars: int  # godziny zakresu bez świecy (przed danymi, luki, po danych)
    history_bars: int  # świece historii przed początkiem testu (rozgrzewka wskaźników)
    history_needed: int  # świece historii, których potrzebuje strategia (`warmup_bars`)
    data_start_ms: int  # otwarcie pierwszej świecy w zakresie (początek krzywej i metryk)
    data_end_ms: int  # zamknięcie ostatniej świecy w zakresie (koniec krzywej i metryk)
    exits: Exits = field(default_factory=Exits)
    sizing: Sizing | None = None
    limits: Limits = field(default_factory=Limits)
    candles: tuple[Candle, ...] = ()  # świece testu (raport per reżim)
    regime_history: tuple[Candle, ...] = ()  # świece przed testem do etykiet reżimu


def _candles(view: MarketView, pair: Pair, since_ms: int) -> list[Candle]:
    df = view.bars(pair)
    out: list[Candle] = []
    for ts, o, h, lo, c, v in zip(
        df["ts"].to_list(),
        df["open"].to_list(),
        df["high"].to_list(),
        df["low"].to_list(),
        df["close"].to_list(),
        df["volume"].to_list(),
        strict=True,
    ):
        if ts >= since_ms:
            out.append(Candle(int(ts), float(o), float(h), float(lo), float(c), float(v)))
    return out


@dataclass(slots=True)
class _Open:
    side: Side
    entry_bar_ms: int
    entry_price: float
    entry_fill: float
    entry_qty: float
    stop: float | None
    take: float | None
    extreme: float  # najkorzystniejsza cena od wejścia (trailing stop)
    bought: float = 0.0  # gotówka wydana na kupno w tej transakcji
    sold: float = 0.0  # gotówka ze sprzedaży w tej transakcji


def realized_volatility(closes: Sequence[float], lookback: int) -> float | None:
    """Zmienność roczna z `lookback` ostatnich log-zwrotów 1 h (odchylenie próby, √8760);
    None, gdy historia krótsza."""
    if len(closes) < lookback + 1:
        return None
    window = closes[len(closes) - lookback - 1 :]
    r = [math.log(window[i] / window[i - 1]) for i in range(1, len(window))]
    m = math.fsum(r) / len(r)
    var = math.fsum((x - m) ** 2 for x in r) / (len(r) - 1)
    return math.sqrt(var * PERIODS_PER_YEAR)


class _Book:
    """Gotówka, pozycja i transakcje jednego przebiegu (rozliczenia z kosztami)."""

    def __init__(self, capital: float, costs: Costs) -> None:
        self.cash = capital
        self.q = 0.0
        self.fee, self.slip = costs.taker_fee, costs.slippage
        self.pos: _Open | None = None
        self.trades: list[Trade] = []
        self.liquidated = False

    def current(self) -> _Open:
        if self.pos is None:
            raise RuntimeError("brak otwartej transakcji")
        return self.pos

    def liquidation_price(self) -> float:
        """Cena odkupienia pozycji krótkiej (z poślizgiem i prowizją), przy której gotówka po
        zamknięciu spada do zera."""
        return self.cash / (-self.q * (1 + self.slip) * (1 + self.fee))

    def equity(self, price: float) -> float:
        return self.cash + self.q * price

    def _buy(self, qty: float, price: float, *, spend: float | None = None) -> None:
        cost = qty * price * (1 + self.slip) * (1 + self.fee) if spend is None else spend
        self.cash = 0.0 if spend is not None else self.cash - cost
        self.q += qty
        self.current().bought += cost

    def _sell(self, qty: float, price: float) -> None:
        proceeds = qty * (price * (1 - self.slip)) * (1 - self.fee)  # kolejność jak w G11p
        self.cash += proceeds
        self.q -= qty
        self.current().sold += proceeds

    def open(  # noqa: PLR0913 (parametry wejścia jawnie)
        self,
        *,
        side: Side,
        weight: float,
        bar_ms: int,
        price: float,
        stop_loss: float | None,
        take_profit: float | None,
    ) -> None:
        """Otwarcie z gotówki: udział `weight` (> 0) kapitału, po cenie `price`."""
        if self.cash <= 0 or self.q != 0:
            raise RuntimeError("otwarcie bez dodatniej gotówki albo przy otwartej pozycji")
        sign = 1.0 if side == "long" else -1.0
        fill = price * (1 + sign * self.slip)
        self.pos = _Open(
            side,
            bar_ms,
            price,
            fill,
            0.0,
            None if stop_loss is None else price * (1 - sign * stop_loss),
            None if take_profit is None else price * (1 + sign * take_profit),
            price,
        )
        self.adjust(weight * sign, price)
        self.pos.entry_qty = abs(self.q)

    def adjust(self, w: float, price: float) -> None:
        """Zmiana pozycji do udziału `w` kapitału (wycena po `price`) w otwartej transakcji;
        rozwiązanie dokładne z kosztami: po wypełnieniu q·p = w·(gotówka + q·p)."""
        a = price * (1 + self.slip) * (1 + self.fee)  # gotówka za kupno jednostki
        b = price * (1 - self.slip) * (1 - self.fee)  # gotówka ze sprzedaży jednostki
        c, q = self.cash, self.q
        if q * price < w * (c + q * price):
            if q == 0 and w == 1:  # cały kapitał: dokładnie zero gotówki (jak w G11p)
                self._buy(c / a, price, spend=c)
            else:
                self._buy((w * c - q * price * (1 - w)) / (price * (1 - w) + w * a), price)
        elif q * price > w * (c + q * price):
            dq = (w * c - q * price * (1 - w)) / (price * (1 - w) + w * b)
            self._sell(-dq if w != 0 else q, price)

    def close(self, bar_ms: int, price: float, reason: ExitReason) -> ExitReason:
        """Zamknięcie po `price`. Pozycja krótka zamknięta po cenie, przy której kapitał
        ≤ 0 (także po luce w danych), to likwidacja: kapitał 0 i koniec handlu
        (`liquidated`); zwraca faktyczny powód wyjścia."""
        p = self.current()
        if self.q < 0 and price >= self.liquidation_price():
            reason = "liquidation"
        if self.q > 0:
            self._sell(self.q, price)
            fill = price * (1 - self.slip)
        else:
            self._buy(-self.q, price)
            fill = price * (1 + self.slip)
        self.q = 0.0
        self.trades.append(
            Trade(
                p.entry_bar_ms,
                p.entry_price,
                p.entry_fill,
                bar_ms,
                price,
                fill,
                reason,
                p.entry_qty,
                p.bought,
                p.sold,
                p.side,
            )
        )
        self.pos = None
        if self.cash <= 0:  # tylko po pozycji krótkiej (bez dźwigni długa nie schodzi do 0)
            self.cash = 0.0
            self.liquidated = True
        return reason


def _size(
    sizing: Sizing | None, limits: Limits, closes: Sequence[float], stop_loss: float | None
) -> float | None:
    """Udział kapitału nowej pozycji kierunkowej (None: brak wielkości)."""
    match sizing:
        case None:
            f = 1.0
        case FixedFraction():
            f = sizing.fraction
        case FixedRisk():
            if stop_loss is None:  # check_plan odrzuca taki plan
                raise ValueError("wielkość fixed_risk wymaga stałego SL")
            f = sizing.risk / stop_loss
        case VolatilityTarget():
            vol = realized_volatility(closes, sizing.lookback)
            if vol is None:
                return None
            f = (
                sizing.max_fraction
                if vol == 0
                else min(sizing.max_fraction, sizing.target_volatility / vol)
            )
    return min(f, limits.max_exposure)


def _intrabar(book: _Book, c: Candle, trailing: float | None) -> ExitReason | None:
    """SL albo trailing stop (najpierw strata), TP i likwidacja pozycji krótkiej na high/low
    świecy; potem aktualizacja najkorzystniejszej ceny. Zwraca powód wyjścia."""
    p = book.current()
    t = c.ts_ms
    if p.side == "long":
        trail = None if trailing is None else p.extreme * (1 - trailing)
        stop = p.stop if trail is None else trail if p.stop is None else max(p.stop, trail)
        if stop is not None and c.low <= stop:
            why: ExitReason = "stop_loss" if stop == p.stop else "trailing_stop"
            book.close(t, min(c.open, stop), why)
            return why
        if p.take is not None and c.high >= p.take:
            book.close(t, p.take, "take_profit")
            return "take_profit"
        p.extreme = max(p.extreme, c.high)
        return None
    trail = None if trailing is None else p.extreme * (1 + trailing)
    stop = p.stop if trail is None else trail if p.stop is None else min(p.stop, trail)
    liq = book.liquidation_price()  # gotówka po odkupieniu = 0
    level = liq if stop is None else min(stop, liq)
    if c.high >= level:  # najpierw strata: SL, trailing stop albo likwidacja, potem TP
        why = (
            "liquidation"
            if level == liq and (stop is None or liq < stop)
            else "stop_loss"
            if stop == p.stop
            else "trailing_stop"
        )
        return book.close(t, max(c.open, level), why)
    if p.take is not None and c.low <= p.take:
        return book.close(t, p.take, "take_profit")
    p.extreme = min(p.extreme, c.low)
    return None


def simulate(  # noqa: PLR0912, PLR0913, PLR0915 (kroki 2a–2d w jednej pętli, jawnie)
    candles: Sequence[Candle],
    first: int,
    strategy: Strategy,
    *,
    start_ms: int,
    costs: Costs,
    capital: float,
    stop_loss: float | None = None,
    take_profit: float | None = None,
    trailing_stop: float | None = None,
    max_hold_hours: int | None = None,
    sizing: Sizing | None = None,
    limits: Limits | None = None,
    assessments: Sequence[AssessmentPoint] = (),
    deadline: float | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> Run:
    """Przebieg strategii po świecach `candles[first:]` (świece `[:first]` to historia)."""
    limits = limits or Limits()
    tape = Tape()
    for c in candles[:first]:
        tape.reveal(c)
    reveal = sorted(assessments, key=lambda a: (max(a.known_at_ms, a.as_of_ms), a.as_of_ms))
    ai = 0
    book = _Book(capital, costs)
    times: list[int] = [start_ms]
    equity: list[float] = [capital]
    held = 0
    blocked: str | None = None  # kierunek zablokowany po wyjściu przez SL/TP/trailing/czas
    halted_ms: int | None = None
    peak = capital
    no_size = 0
    last_close = candles[first - 1].close if first > 0 else None

    for k in range(first, len(candles)):
        c = candles[k]
        t = c.ts_ms
        if deadline is not None and (k - first) % DEADLINE_EVERY == 0 and clock() > deadline:
            raise BacktestTimeoutError("backtest przekroczył limit czasu")
        while ai < len(reveal) and max(reveal[ai].known_at_ms, reveal[ai].as_of_ms) <= t:
            tape.reveal_assessment(reveal[ai])
            ai += 1
        prev_eq = equity[-1]
        peak = max(peak, prev_eq)
        if (
            halted_ms is None
            and limits.max_drawdown_stop is not None
            and prev_eq <= peak * (1 - limits.max_drawdown_stop)
        ):
            halted_ms = t
            if book.pos is not None:
                book.close(t, c.open, "drawdown_stop")
        pos = book.pos
        if (
            pos is not None
            and max_hold_hours is not None
            and t - pos.entry_bar_ms >= max_hold_hours * HOUR_MS
        ):
            blocked = pos.side
            book.close(t, c.open, "time_limit")
        if book.liquidated and halted_ms is None:
            halted_ms = t
        weight = 0.0
        if last_close is not None and prev_eq > 0:
            weight = book.q * last_close / prev_eq
        target = strategy.decide(
            DecisionContext(tape, t, in_position=book.pos is not None, weight=weight)
        )
        if halted_ms is not None:
            target = None
        if isinstance(target, Weight):
            w = max(-limits.max_exposure, min(limits.max_exposure, target.value))
            side = "long" if w > 0 else "short"
            if book.pos is not None and (w == 0 or book.pos.side != side):
                book.close(t, c.open, "signal")
            if book.liquidated:
                halted_ms = t
            elif w != 0 and book.pos is None:
                book.open(
                    side=side,
                    weight=abs(w),
                    bar_ms=t,
                    price=c.open,
                    stop_loss=None,
                    take_profit=None,
                )
            elif w != 0:
                book.adjust(w, c.open)
        elif target is not None:
            if target == blocked:
                target = None
            else:
                blocked = None
        if target in (LONG, SHORT, FLAT):
            want = None if target == FLAT else ("long" if target == LONG else "short")
            if book.pos is not None and book.pos.side != want:
                book.close(t, c.open, "signal")
            if book.liquidated:
                halted_ms = t
            elif want is not None and book.pos is None:
                f = _size(sizing, limits, tape.close, stop_loss)
                if f is None:
                    no_size += 1
                else:
                    book.open(
                        side=want,
                        weight=f,
                        bar_ms=t,
                        price=c.open,
                        stop_loss=stop_loss,
                        take_profit=take_profit,
                    )
        if book.pos is not None:
            held += 1
            why = _intrabar(book, c, trailing_stop)
            if why in ("stop_loss", "take_profit", "trailing_stop"):
                blocked = book.trades[-1].side
            elif why == "liquidation":
                halted_ms = t
        tape.reveal(c)
        last_close = c.close
        times.append(t + HOUR_MS)
        equity.append(book.equity(c.close))
    if book.pos is not None:
        last = candles[-1]
        if book.close(last.ts_ms, last.close, "end_of_test") == "liquidation":
            halted_ms = halted_ms or last.ts_ms
        equity[-1] = book.cash
    n = len(candles) - first
    without = (
        strategy.without_assessment if isinstance(strategy, AssessmentThresholdStrategy) else None
    )
    trades = book.trades
    return Run(
        times_ms=tuple(times),
        equity=tuple(equity),
        trades=tuple(trades),
        metrics=compute(times, equity, [tr.pnl for tr in trades], exposure=held / n if n else 0),
        decisions=n,
        decisions_without_assessment=without,
        entries_without_size=no_size,
        halted_ms=halted_ms,
    )


def strategy_history_bars(strategy: StrategyConfig, sizing: Sizing | None = None) -> int:
    """Świece historii przed testem potrzebne strategii i wielkości pozycji."""
    need = build_strategy(strategy).warmup_bars
    if isinstance(sizing, VolatilityTarget):
        need = max(need, sizing.lookback + 1)
    return need


def history_start_ms(strategy: StrategyConfig, start_ms: int, sizing: Sizing | None = None) -> int:
    """Początek danych potrzebnych testowi: `start` minus historia rozgrzewki strategii."""
    return start_ms - strategy_history_bars(strategy, sizing) * HOUR_MS


def data_start_ms(strategy: StrategyConfig, start_ms: int, sizing: Sizing | None = None) -> int:
    """Początek danych do wczytania: rozgrzewka strategii albo historia etykiet reżimu
    (raport per reżim), co wcześniejsze."""
    return min(
        history_start_ms(strategy, start_ms, sizing), start_ms - REGIME_HISTORY_BARS * HOUR_MS
    )


# Wersja kodu silnika w kluczu cache: zmiana zasad symulacji = nowa wartość (E11-7).
ENGINE_VERSION = "e11-dsl-2"
CACHE_SIZE = 32
# Limit pamięci cache: łączna liczba świec w wynikach (świece testu i historii reżimu); wynik
# 3 lat to ok. 26 tys. świec i kilka MB obiektów Pythona (recenzja silnika, uwaga 7).
CACHE_MAX_BARS = 200_000


class ResultCache:
    """Cache wyników identycznych backtestów w procesie (E11-7; decyzja w
    `docs/produkt/stan/06.md`): klucz = skrót konfiguracji, wczytanych świec i ocen oraz
    wersji kodu (`ENGINE_VERSION`), więc poprawka danych albo zmiana silnika daje nowy klucz.
    Oszczędza symulację (czytanie danych zostaje). LRU, najwyżej `CACHE_SIZE` wyników."""

    def __init__(self, size: int = CACHE_SIZE, max_bars: int = CACHE_MAX_BARS) -> None:
        self._size = size
        self._max_bars = max_bars
        self._data: OrderedDict[str, BacktestResult] = OrderedDict()
        self._lock = threading.Lock()
        self.hits = 0

    def get(self, key: str) -> BacktestResult | None:
        with self._lock:
            found = self._data.get(key)
            if found is not None:
                self._data.move_to_end(key)
                self.hits += 1
            return found

    def put(self, key: str, value: BacktestResult) -> None:
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > 1 and (
                len(self._data) > self._size
                or sum(len(r.candles) + len(r.regime_history) for r in self._data.values())
                > self._max_bars
            ):
                self._data.popitem(last=False)


def cache_key(
    config: tuple[object, ...],
    candles: Sequence[Candle],
    points: Sequence[AssessmentPoint],
) -> str:
    h = hashlib.sha256(ENGINE_VERSION.encode())
    h.update(repr(config).encode())
    for c in candles:
        h.update(struct.pack("<q5d", c.ts_ms, c.open, c.high, c.low, c.close, c.volume))
    for p in points:
        h.update(
            struct.pack("<qqd", p.as_of_ms, p.known_at_ms, math.nan if p.p_up is None else p.p_up)
        )
    return h.hexdigest()


def run_backtest(  # noqa: PLR0913 (konfiguracja backtestu jawnie)
    source: RefCandleSource,
    pair: Pair,
    *,
    start_ms: int,
    end_ms: int,
    strategy: StrategyConfig,
    costs: Costs | None = None,
    initial_capital: float = 10_000.0,
    assessments: AssessmentSource | None = None,
    known_at_ms: int | None = None,
    deadline: float | None = None,
    clock: Callable[[], float] = time.monotonic,
    exits: Exits | None = None,
    sizing: Sizing | None = None,
    limits: Limits | None = None,
    cache: ResultCache | None = None,
) -> BacktestResult:
    """Backtest strategii na parze w zakresie [start, end) (pełne godziny UTC, ms)."""
    if start_ms % HOUR_MS or end_ms % HOUR_MS:
        raise ValueError("granice testu muszą być pełnymi godzinami")
    if end_ms <= start_ms:
        raise ValueError("koniec testu musi być po początku")
    if not initial_capital > 0:
        raise ValueError("kapitał początkowy musi być dodatni")
    check_plan(strategy, exits, sizing, limits)
    costs = costs or Costs()
    exits = exits or Exits()
    limits = limits or Limits()
    need = strategy_history_bars(strategy, sizing)
    history_ms = start_ms - need * HOUR_MS
    loaded = _candles(
        MarketView(source, as_of=end_ms, known_at=known_at_ms),
        pair,
        min(history_ms, start_ms - REGIME_HISTORY_BARS * HOUR_MS),
    )
    regime_history = tuple(c for c in loaded if c.ts_ms < start_ms)
    candles = [c for c in loaded if c.ts_ms >= history_ms]
    first = next((i for i, c in enumerate(candles) if c.ts_ms >= start_ms), len(candles))
    if first == len(candles):
        raise NoDataError(f"brak świec {pair} w zakresie testu")
    points: Sequence[AssessmentPoint] = ()
    if assessments is not None:
        points = assessments.assessment_points(
            pair, since_ms=start_ms - ASSESSMENT_MAX_AGE_MS, known_until_ms=end_ms
        )
        for p in points:
            if p.known_at_ms > end_ms:
                raise LookAheadError(f"{pair}: ocena {p.as_of_ms} zapisana po końcu testu")
    key = None
    if cache is not None:
        config = (pair, start_ms, end_ms, strategy, costs, initial_capital, exits, sizing, limits)
        key = cache_key(config, loaded, points)
        hit = cache.get(key)
        if hit is not None:
            return hit
    stop, take = exits.stop_loss, exits.take_profit
    if isinstance(strategy, EmaCross):
        stop = stop if stop is not None else strategy.stop_loss
        take = take if take is not None else strategy.take_profit
    data_start = candles[first].ts_ms
    common = {"start_ms": data_start, "costs": costs, "capital": initial_capital}
    run = simulate(
        candles,
        first,
        build_strategy(strategy),
        stop_loss=stop,
        take_profit=take,
        trailing_stop=exits.trailing_stop,
        max_hold_hours=exits.max_hold_hours,
        sizing=sizing,
        limits=limits,
        assessments=points,
        deadline=deadline,
        clock=clock,
        **common,  # pyright: ignore[reportArgumentType]
    )
    benchmark = simulate(
        candles,
        first,
        BuyAndHoldStrategy(),
        deadline=deadline,
        clock=clock,
        **common,  # pyright: ignore[reportArgumentType]
    )
    bars = len(candles) - first
    result = BacktestResult(
        pair=pair,
        start_ms=start_ms,
        end_ms=end_ms,
        strategy=strategy,
        costs=costs,
        initial_capital=initial_capital,
        run=run,
        benchmark=benchmark,
        bars=bars,
        missing_bars=(end_ms - start_ms) // HOUR_MS - bars,
        history_bars=first,
        history_needed=need,
        data_start_ms=data_start,
        data_end_ms=candles[-1].ts_ms + HOUR_MS,
        exits=exits,
        sizing=sizing,
        limits=limits,
        candles=tuple(candles[first:]),
        regime_history=regime_history,
    )
    if cache is not None and key is not None:
        cache.put(key, result)
    return result
