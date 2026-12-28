"""Biurko papierowe: wirtualne wykonanie kart ze zgodą strażnika (Mózg AI, BA4, tryb cienia).

Czyste funkcje na niezmiennym stanie: te same świece dają ten sam wynik. Stan leży w dzienniku
(`ledger`), więc każdą transakcję da się odtworzyć. Prawdziwych zleceń tu nie ma.

Zasady wypełnień są takie same jak w etykietach laboratorium (`labels.label_r`, wejście
z limitem, M61), bo inaczej wyniku na żywo nie dałoby się porównać z badaniem:
- limit wypełnia się dopiero, gdy cena przejdzie przez niego ściśle, i tylko w oknie zlecenia;
- w minucie wypełnienia liczy się tylko stop, a cel dopiero od następnej (kolejność ruchów
  w minucie jest nieznana, więc zakładamy gorszą);
- stop przed celem; luka przez stop zamyka po cenie otwarcia, czyli gorszej;
- limit czasu liczony od wypełnienia, zamknięcie po ostatniej minucie;
- prowizja maker na wejściu i celu, taker z poślizgiem na stopie i końcu czasu; funding od
  minuty po wejściu do minuty wyjścia włącznie, po cenie otwarcia minuty rozliczenia.
  Stawka, którą giełda podała później, liczy się po tej samej cenie, a gdy transakcja już się
  skończyła, wchodzi jako korekta (`Late`) przez 12 h.

Karta z dwoma celami to wyjście na raty (BA-18, `label_r(exits="scaled")`): przy pierwszym celu
zamyka się `scale_qty`, a stop reszty idzie od następnej minuty 1 R za zamknięciem minuty.

Ponad etykietę (strażnik, nie rodzina):
- zatrzymanie kasuje czekające zlecenia, także w minucie, w której przyszło, a zatrzymanie
  z zamknięciem zamyka też pozycje po otwarciu następnej minuty. Rozkaz zostaje w transakcji,
  więc szybkie wznowienie go nie cofa;
- anomalia rynku od chwili wykrycia kasuje czekające zlecenia („wstrzymanie nowych pozycji”),
  a stop każdej pozycji raz przesuwa na połowę drogi do bieżącej ceny;
- transakcja bez świec przez dobę (coin zniknął z giełdy; zgłasza to pętla) kończy się z powodem
  `gap` po ostatniej znanej cenie, bo inaczej stara wycena blokowałaby handel bez końca.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import ROUND_FLOOR, Decimal
from typing import Literal

from goatcash.bot_core.api import GuardState, OpenPosition, tighten_stops
from goatcash.brain._impl.decision import DecisionCard
from goatcash.brain._impl.labels import Costs

MINUTE_MS = 60_000
HOUR_MS = 60 * MINUTE_MS
LOST_MS = 24 * HOUR_MS  # tyle bez świec i transakcja jest uznana za zgubioną
OWED_MS = 12 * HOUR_MS  # tak długo po rozliczeniu czekamy na jego stawkę
KEEP_FREE_MS = 60 * MINUTE_MS  # dłużej niż najstarsza okazja, jaką przyjmie silnik
# Odcisk wyników wzorca (test liczy go od nowa); wchodzi do wersji silnika w dzienniku.
DESK_RULES = "cfece5588d5c"
ZERO = Decimal(0)
_COSTS = Costs()  # te same stawki co w badaniach
MAKER = Decimal(repr(_COSTS.maker))
SLIPPAGE = Decimal(repr(_COSTS.slippage))
TAKER = Decimal(repr(_COSTS.taker))

End = Literal["target", "stop", "time", "expired", "cancelled", "flatten", "gap"]


@dataclass(frozen=True, slots=True)
class Minute:
    """Zamknięta świeca minuty."""

    symbol: str
    ts_ms: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal

    def __post_init__(self) -> None:
        prices = (self.open, self.high, self.low, self.close)
        if any(type(p) is not Decimal or not p.is_finite() for p in prices):
            raise ValueError(f"{self.symbol}: cena świecy musi być skończoną liczbą")
        if not ZERO < self.low <= min(self.open, self.close):
            raise ValueError(f"{self.symbol}: niemożliwa świeca")
        if self.high < max(self.open, self.close) or self.ts_ms % MINUTE_MS:
            raise ValueError(f"{self.symbol}: niemożliwa świeca")


@dataclass(frozen=True, slots=True)
class Rate:
    """Rozliczenie fundingu; dodatnia stawka = płaci long."""

    symbol: str
    ts_ms: int
    rate: Decimal


@dataclass(frozen=True, slots=True)
class Hour:
    """Pełna godzina, w której mogło być rozliczenie o nieznanej jeszcze stawce."""

    ts_ms: int
    open: Decimal
    signed_qty: Decimal  # pozycja w tej chwili; ujemna dla shorta


@dataclass(frozen=True, slots=True)
class Trade:
    """Zlecenie z limitem (`opened_ms` puste) albo otwarta pozycja."""

    number: int
    exchange: str
    market: Literal["spot", "perp"]
    symbol: str
    family: str
    horizon: Literal["1m", "1h"]
    direction: Literal["long", "short"]
    qty: Decimal  # tyle jeszcze jest
    first_qty: Decimal  # z karty: od niej liczy się R
    entry: Decimal
    stop: Decimal  # bieżący; po anomalii i po pierwszym celu bliżej ceny
    first_stop: Decimal  # z karty: od niego liczy się R
    target: Decimal
    scale_at: Decimal | None  # pierwszy cel; puste = jeden cel
    scale_qty: Decimal  # tyle zamyka się przy pierwszym celu
    planned_risk: Decimal
    beta_btc: Decimal
    group: str | None
    next_ms: int  # pierwsza minuta, której biurko jeszcze nie widziało
    valid_until_ms: int
    max_minutes: int
    maker: Decimal  # koszt strony z limitem, ułamek ceny
    taker: Decimal  # koszt strony po cenie rynkowej razem z poślizgiem
    opened_ms: int | None = None
    mark: Decimal | None = None  # ostatnie zamknięcie minuty
    funding: Decimal = ZERO  # w walucie konta, dodatni = przychód
    hours: tuple[Hour, ...] = ()  # rozliczenia, na których stawkę czekamy
    cancel_ms: int | None = None  # rozkaz skasowania zlecenia od tej chwili
    flatten_ms: int | None = None  # rozkaz zamknięcia pozycji od tej chwili
    scaled: bool = False  # pierwszy cel osiągnięty, stop idzie za ceną
    tightened: bool = False  # stop przesunął strażnik po anomalii
    banked: Decimal = ZERO  # wynik zamkniętej części po kosztach, bez fundingu
    banked_costs: Decimal = ZERO

    @property
    def sign(self) -> int:
        return 1 if self.direction == "long" else -1

    def position(self) -> OpenPosition:
        """To, co widzi strażnik: także zlecenie, które może się jeszcze wypełnić."""
        price = self.entry if self.mark is None or self.opened_ms is None else self.mark
        return OpenPosition(
            symbol=self.symbol,
            direction=self.direction,
            notional=self.qty * price,
            planned_risk=self.planned_risk * self.qty / self.first_qty,
            beta_btc=self.beta_btc,
            group=self.group,
        )

    def unrealized(self) -> Decimal:
        """Wynik otwartej pozycji po kosztach natychmiastowego zamknięcia."""
        if self.opened_ms is None or self.mark is None:
            return ZERO
        return self.result(self.mark, self.taker)[0]

    def result(self, price: Decimal, exit_rate: Decimal) -> tuple[Decimal, Decimal]:
        """Wynik netto i koszty całej transakcji, gdy reszta wychodzi po `price`."""
        net, costs = self._leg(self.qty, price, exit_rate)
        return net + self.banked + self.funding, costs + self.banked_costs

    def one_r(self) -> Decimal:
        return self.first_qty * abs(self.entry - self.first_stop)

    def scale_out(self) -> Trade:
        """Pierwszy cel osiągnięty: część zamknięta z limitem po jego cenie."""
        if self.scale_at is None or self.scaled:
            raise ValueError("ta transakcja nie ma już pierwszego celu")
        net, costs = self._leg(self.scale_qty, self.scale_at, self.maker)
        return replace(
            self, qty=self.qty - self.scale_qty, scaled=True, banked=net, banked_costs=costs
        )

    def _leg(self, qty: Decimal, price: Decimal, exit_rate: Decimal) -> tuple[Decimal, Decimal]:
        costs = qty * (self.entry * self.maker + price * exit_rate)
        return self.sign * qty * (price - self.entry) - costs, costs


@dataclass(frozen=True, slots=True)
class Closed:
    """Zakończone zlecenie: transakcja z wynikiem albo zlecenie bez wypełnienia (same zera)."""

    trade: Trade
    end: End
    at_ms: int  # początek minuty zakończenia
    price: Decimal | None
    costs: Decimal
    net: Decimal
    net_r: Decimal  # wynik w R: 1 R = |wejście − stop z karty| × ilość z karty


@dataclass(frozen=True, slots=True)
class Owed:
    """Zakończona transakcja, której mogło dotyczyć rozliczenie o nieznanej jeszcze stawce."""

    number: int
    symbol: str
    hours: tuple[Hour, ...]


@dataclass(frozen=True, slots=True)
class Late:
    """Korekta wyniku: funding poznany po zamknięciu transakcji."""

    number: int
    ts_ms: int
    amount: Decimal


@dataclass(frozen=True, slots=True)
class Free:
    """Od kiedy coin jest znów wolny: koniec minuty, w której skończyła się transakcja."""

    symbol: str
    from_ms: int


@dataclass(frozen=True, slots=True)
class Desk:
    cash: Decimal  # kapitał bez otwartych pozycji
    trades: tuple[Trade, ...] = ()
    next_number: int = 1
    free: tuple[Free, ...] = ()
    owed: tuple[Owed, ...] = ()

    def allows(self, symbol: str, decided_ms: int) -> bool:
        """Okazja sprzed końca poprzedniej transakcji na tym coinie przepada (M18), więc ta sama
        okazja nie wejdzie drugi raz po szybkim stopie."""
        return all(f.symbol != symbol or decided_ms >= f.from_ms for f in self.free)

    def equity(self) -> Decimal:
        return self.cash + sum((t.unrealized() for t in self.trades), ZERO)

    def positions(self) -> tuple[OpenPosition, ...]:
        return tuple(t.position() for t in self.trades)

    def stopped(self, at_ms: int, *, flatten: bool) -> Desk:
        """Zapisz rozkaz zatrzymania w każdej transakcji; wcześniejszy rozkaz zostaje."""
        return replace(
            self,
            trades=tuple(
                replace(
                    t,
                    cancel_ms=at_ms if t.cancel_ms is None else t.cancel_ms,
                    flatten_ms=at_ms if flatten and t.flatten_ms is None else t.flatten_ms,
                )
                for t in self.trades
            ),
        )


def accept(desk: Desk, cards: Sequence[DecisionCard], slippage: Decimal = SLIPPAGE) -> Desk:
    """Dołóż zlecenia z kart, na które zgodził się strażnik. Stawki kosztów zostają w zleceniu,
    więc późniejsza zmiana cennika nie zmienia trwających transakcji."""
    trades = list(desk.trades)
    number = desk.next_number
    for card in cards:
        if not card.accepted or card.approval is None:
            continue
        order = card.order
        trades.append(
            Trade(
                number=number,
                exchange=card.exchange,
                market=card.market,
                symbol=order.symbol,
                family=card.family,
                horizon=card.horizon,
                direction=order.direction,
                qty=card.approval.qty,
                first_qty=card.approval.qty,
                entry=order.worst_entry,
                stop=order.stop,
                first_stop=order.stop,
                target=order.targets[-1],
                scale_at=order.targets[0] if len(order.targets) > 1 else None,
                scale_qty=_half(card.approval.qty, order.lot_step)
                if len(order.targets) > 1
                else ZERO,
                planned_risk=card.approval.planned_risk,
                beta_btc=order.beta_btc,
                group=order.group,
                next_ms=card.enter_from_ms,
                valid_until_ms=order.valid_until_ms,
                max_minutes=card.max_minutes,
                maker=MAKER,
                taker=TAKER + slippage,
            )
        )
        number += 1
    return replace(desk, trades=tuple(trades), next_number=number)


def _half(qty: Decimal, lot_step: Decimal) -> Decimal:
    """Połowa w dół do kroku ilości giełdy; przy najmniejszej pozycji zero."""
    return (qty / 2 / lot_step).to_integral_value(rounding=ROUND_FLOOR) * lot_step


def advance(  # noqa: PLR0913, PLR0917
    desk: Desk,
    minutes: Sequence[Minute],
    rates: Sequence[Rate],
    guard: GuardState,
    now_ms: int,
    given_up: Sequence[str] = (),
) -> tuple[Desk, tuple[Closed, ...], tuple[Late, ...]]:
    """Przeprowadź zlecenia i pozycje przez nowe minuty. Minuta już widziana jest pomijana.

    Oddaje biurko, zakończone transakcje i korekty wcześniejszych wyników."""
    if any(m.ts_ms + MINUTE_MS > now_ms for m in minutes) or any(r.ts_ms > now_ms for r in rates):
        raise ValueError("świeca albo stawka z przyszłości")
    bars: dict[str, dict[int, Minute]] = {}
    for m in minutes:
        if bars.setdefault(m.symbol, {}).setdefault(m.ts_ms, m) != m:
            raise ValueError(f"{m.symbol}: dwie różne świece tej samej minuty")
    paid: dict[str, dict[int, Rate]] = {}
    for r in rates:
        if paid.setdefault(r.symbol, {}).setdefault(r.ts_ms, r) != r:
            raise ValueError(f"{r.symbol}: dwie różne stawki tej samej chwili")
    kept: list[Trade] = []
    closed: list[Closed] = []
    waiting, late = _settle_late(desk.owed, paid, now_ms)
    cash = desk.cash + sum((x.amount for x in late), ZERO)
    for trade in desk.trades:
        result = _walk(trade, bars.get(trade.symbol, {}), paid.get(trade.symbol, {}))
        if (
            isinstance(result, Trade)
            and trade.symbol in given_up
            and now_ms - result.next_ms > LOST_MS
        ):
            result = _finish(result, "gap", result.next_ms, result.mark, result.taker)
        if isinstance(result, Closed):
            closed.append(result)
            waiting += owed_after(result)
            cash += result.net
            continue
        if tighten_stops(guard, now_ms):
            result = _tightened(result)
        kept.append(result)
    free = {f.symbol: f.from_ms for f in desk.free if f.from_ms > now_ms - KEEP_FREE_MS}
    free |= {c.trade.symbol: c.at_ms + MINUTE_MS for c in closed}
    after = Desk(
        cash=cash,
        trades=tuple(kept),
        next_number=desk.next_number,
        free=tuple(Free(symbol, at) for symbol, at in sorted(free.items())),
        owed=tuple(waiting),
    )
    return after, tuple(closed), late


def owed_after(done: Closed) -> list[Owed]:
    trade = done.trade
    if done.price is None or not trade.hours:
        return []
    return [Owed(trade.number, trade.symbol, trade.hours)]


def _settle_late(
    owed: Sequence[Owed], paid: dict[str, dict[int, Rate]], now_ms: int
) -> tuple[list[Owed], tuple[Late, ...]]:
    """Funding zakończonych transakcji, którego stawkę właśnie poznaliśmy."""
    left: list[Owed] = []
    late: list[Late] = []
    for item in owed:
        rates = paid.get(item.symbol, {})
        due = [h for h in item.hours if h.ts_ms in rates]
        late += [
            Late(item.number, h.ts_ms, -h.signed_qty * rates[h.ts_ms].rate * h.open) for h in due
        ]
        hours = tuple(h for h in item.hours if h not in due and h.ts_ms > now_ms - OWED_MS)
        if hours:
            left.append(replace(item, hours=hours))
    return left, tuple(late)


def _walk(trade: Trade, bars: dict[int, Minute], rates: dict[int, Rate]) -> Trade | Closed:
    for ts in sorted(bars):
        if ts < trade.next_ms:
            continue
        bar = bars[ts]
        if ts > trade.next_ms:
            # Przerwa dłuższa niż historia, którą da się dociągnąć: nie wiadomo, co się działo.
            return _finish(trade, "gap", ts, bar.open, trade.taker)
        after = _minute(trade, bar, rates)
        if isinstance(after, Closed):
            return after
        trade = replace(after, next_ms=ts + MINUTE_MS, mark=bar.close)
    return trade


def _minute(  # noqa: PLR0911
    trade: Trade, bar: Minute, rates: dict[int, Rate]
) -> Trade | Closed:
    ts, long = bar.ts_ms, trade.direction == "long"
    if trade.opened_ms is None:
        # w minucie zatrzymania nie wiadomo, co było pierwsze, więc zlecenie przepada
        stopped = trade.cancel_ms is not None and ts + MINUTE_MS > trade.cancel_ms
        if stopped:
            return _finish(trade, "cancelled", ts, None, ZERO)
        if ts >= trade.valid_until_ms:
            return _finish(trade, "expired", ts, None, ZERO)
        if not (bar.low < trade.entry if long else bar.high > trade.entry):
            return trade
        trade = replace(trade, opened_ms=ts)
        if bar.low <= trade.stop if long else bar.high >= trade.stop:
            return _finish(trade, "stop", ts, trade.stop, trade.taker)
        return _timed(trade, bar)
    trade = _funded(trade, bar, rates)
    if trade.flatten_ms is not None and ts >= trade.flatten_ms:
        return _finish(trade, "flatten", ts, bar.open, trade.taker)
    if bar.open <= trade.stop if long else bar.open >= trade.stop:
        return _finish(trade, "stop", ts, bar.open, trade.taker)
    if bar.low <= trade.stop if long else bar.high >= trade.stop:
        return _finish(trade, "stop", ts, trade.stop, trade.taker)
    best = bar.high if long else bar.low
    if trade.scale_at is not None and not trade.scaled and _past(best, trade.scale_at, long):
        trade = trade.scale_out()
    if _past(best, trade.target, long):
        return _finish(trade, "target", ts, trade.target, trade.maker)
    return _timed(_trailed(trade, bar.close), bar)


def _past(price: Decimal, level: Decimal, long: bool) -> bool:
    return price > level if long else price < level


def _trailed(trade: Trade, close: Decimal) -> Trade:
    """Po pierwszym celu: stop 1 R za zamknięciem minuty, od następnej minuty, tylko bliżej."""
    if not trade.scaled:
        return trade
    behind = close - trade.sign * abs(trade.entry - trade.first_stop)
    pick = max if trade.direction == "long" else min
    return replace(trade, stop=pick(trade.stop, behind))


def _funded(trade: Trade, bar: Minute, rates: dict[int, Rate]) -> Trade:
    if trade.market != "perp":
        return trade
    ts, hours = bar.ts_ms, trade.hours
    if ts % HOUR_MS == 0 or ts in rates:
        hours = (*hours, Hour(ts, bar.open, trade.sign * trade.qty))
    if not hours:
        return trade
    # każda godzina jest rozliczana raz, w chwili, w której poznaliśmy jej stawkę
    paid = sum(
        (rates[h.ts_ms].rate * h.open * h.signed_qty for h in hours if h.ts_ms in rates), ZERO
    )
    return replace(
        trade,
        funding=trade.funding - paid,
        hours=tuple(h for h in hours if h.ts_ms not in rates and h.ts_ms > ts - OWED_MS),
    )


def _timed(trade: Trade, bar: Minute) -> Trade | Closed:
    opened = bar.ts_ms if trade.opened_ms is None else trade.opened_ms
    if bar.ts_ms >= opened + (trade.max_minutes - 1) * MINUTE_MS:
        return _finish(trade, "time", bar.ts_ms, bar.close, trade.taker)
    return trade


def _finish(
    trade: Trade, end: End, at_ms: int, price: Decimal | None, exit_rate: Decimal
) -> Closed:
    if trade.opened_ms is None or price is None:
        return Closed(trade, end, at_ms, None, ZERO, ZERO, ZERO)
    net, costs = trade.result(price, exit_rate)
    return Closed(trade, end, at_ms, price, costs, net, net / trade.one_r())


def _tightened(trade: Trade) -> Trade:
    """Raz: stop na połowę drogi między bieżącym stopem a ceną, nigdy dalej."""
    if trade.opened_ms is None or trade.mark is None or trade.tightened:
        return trade
    pick = max if trade.direction == "long" else min
    stop = pick(trade.stop, (trade.stop + trade.mark) / 2)
    return trade if stop == trade.stop else replace(trade, stop=stop, tightened=True)
