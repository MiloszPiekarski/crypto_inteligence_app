"""Strażnik ryzyka: zwykły kod z prawem weta nad każdą decyzją (Mózg AI, krok M4, BA1).

Zasady (specyfikacja „Strażnik ryzyka”, `testy.md` 3c zasada 13, ADR-0014):
- `approve` to czysta funkcja: te same dane dają tę samą odpowiedź. Zwraca zgodę z wielkością
  pozycji albo odmowę z powodami, a w obu przypadkach nowy stan, który wywołujący zapisuje.
- Brak danych = odmowa (`None` nigdy nie znaczy „w porządku”); zły typ, NaN i nieskończoność
  = odmowa z nazwą pola (`risk.problems`).
- Strażnik tylko zmniejsza: ryzyko z karty jest przycinane do limitów, nigdy podnoszone.
- Ryzyko pozycji = strata przy stopie z najgorszego wejścia w strefie, razem z kosztem wejścia
  i wyjścia. Luka przez stop może dać większą stratę: to miara raportowa, nie niezmiennik (M21).
- Zatrzaski: dzienny limit trzyma do końca dnia UTC także po odrobieniu straty, obsunięcie 15%
  i ręczne zatrzymanie trzymają do `resume` właściciela, anomalia rynku przez czas wyciszenia.
  Liczone w `approve` od nowa na obowiązujących limitach, więc zaostrzenie działa od razu.
  Stan to zwykły obiekt: trwały zapis i to, kto może wołać `resume`, pilnuje warstwa wyżej.
- Prawdziwych zleceń tu nie ma: tryby to `shadow` i `paper`; prawdziwy handel to E14.

Moduł zależy tylko od biblioteki standardowej (executor importuje `bot_core.api`).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import ROUND_CEILING, ROUND_DOWN, Decimal, localcontext

from goatcash.bot_core._impl.limits import LimitBook, Limits
from goatcash.bot_core._impl.risk import (
    DAY_MS,
    ZERO,
    GuardState,
    Halt,
    MarketState,
    OpenPosition,
    OrderCard,
    Resume,
    coin_of,
    problems,
)

HALF = Decimal("0.5")
ONE = Decimal(1)


@dataclass(frozen=True, slots=True)
class Reason:
    code: str
    text: str


@dataclass(frozen=True, slots=True)
class Approval:
    approved: bool
    qty: Decimal
    notional: Decimal
    planned_risk: Decimal
    vetoes: tuple[Reason, ...]  # powody odmowy (puste przy zgodzie)
    trims: tuple[Reason, ...]  # co zmniejszyło pozycję
    state: GuardState  # stan po tej decyzji (nowe zatrzaski); wywołujący go zapisuje


# --- stan ---------------------------------------------------------------------------------


def on_equity(state: GuardState, equity: Decimal, now_ms: int, book: LimitBook) -> GuardState:
    """Nowa wycena kapitału. Nowy dzień UTC startuje od wyższej z dwóch wycen (ostatniej znanej
    i pierwszej nowej): strata z przerwy w pracy liczy się do nowego dnia, a zysk z przerwy nie
    osłabia limitu. Wycena spóźniona (starsza niż ostatnia) nie zaczyna nowego dnia i może
    kapitał tylko obniżyć."""
    if now_ms < state.equity_at_ms and _finite(equity):
        equity = min(state.equity, equity)
    updated = replace(state, equity=equity)
    if problems(updated):
        raise ValueError(f"zła wycena kapitału albo stan: {problems(updated)}")
    day = now_ms // DAY_MS
    if day > state.day:
        start = max(state.equity, equity)
        updated = replace(updated, day=day, day_start=start, daily_tripped=False)
    updated = replace(
        updated,
        equity_at_ms=max(state.equity_at_ms, now_ms),
        peak=max(state.peak, equity),
    )
    return _latch(updated, book.at(now_ms).active)


def _finite(value: object) -> bool:
    return isinstance(value, Decimal) and value.is_finite()


def _latch(state: GuardState, limits: Limits) -> GuardState:
    if state.day_start <= 0 or state.peak <= 0:  # dzień zaczęty bez kapitału
        return replace(state, daily_tripped=True, observation=True)
    return replace(
        state,
        daily_tripped=state.daily_tripped or state.day_loss >= limits.daily_loss,
        observation=state.observation or state.drawdown >= limits.drawdown_stop,
    )


def on_cash_flow(state: GuardState, amount: Decimal) -> GuardState:
    """Wpłata (dodatnia) albo wypłata to nie wynik: procent straty dnia i obsunięcia zostaje."""
    if problems(state) or not _finite(amount) or state.equity <= 0 or state.equity + amount <= 0:
        raise ValueError("przepływ gotówki wymaga dodatniego kapitału przed i po")
    after = state.equity + amount
    with localcontext(rounding=ROUND_CEILING):  # zaokrąglenie nie może zmniejszyć straty
        peak = state.peak * after / state.equity
        day_start = state.day_start * after / state.equity
    return replace(state, equity=after, peak=peak, day_start=day_start)


def on_market(
    state: GuardState, market: MarketState, now_ms: int, book: LimitBook
) -> tuple[GuardState, tuple[Reason, ...]]:
    """Wyłącznik anomalii: wykryta anomalia blokuje nowe pozycje w tym samym cyklu i przez
    `anomaly_cooldown_ms` po ostatnim wykryciu. Złe pole rynku to odmowa, ale anomalii
    szukamy dalej w pozostałych polach."""
    bad = problems(market)
    if bad:
        market = replace(market, **dict.fromkeys(bad))
    limits = book.at(now_ms).active
    found = _anomalies(market, limits)
    if found:
        until = max(state.anomaly_until_ms, now_ms + limits.anomaly_cooldown_ms)
        state = replace(state, anomaly_until_ms=until)
    return state, (*found, _bad_input("rynek", bad)) if bad else found


def tighten_stops(state: GuardState, now_ms: int) -> bool:
    """Czy trwa wyciszenie po anomalii, w którym zacieśniamy stopy otwartych pozycji."""
    return now_ms < state.anomaly_until_ms


def halt(state: GuardState, reason: str, by: str, now_ms: int, *, flatten: bool) -> GuardState:
    """Zatrzymanie jednym ruchem, od razu. Drugie zatrzymanie może tylko dołożyć zamknięcie."""
    if state.halt is not None:
        flatten = flatten or state.halt.flatten
        return replace(state, halt=replace(state.halt, flatten=flatten))
    return replace(state, halt=Halt(reason, by, now_ms, flatten))


def resume(state: GuardState, by: str, now_ms: int, *, accept_drawdown: bool) -> GuardState:
    """Świadoma decyzja właściciela: zdejmuje ręczne zatrzymanie. Tryb Obserwacja po obsunięciu
    zdejmuje tylko `accept_drawdown`; dopiero wtedy szczyt kapitału liczy się od nowa. Samo
    „zatrzymaj i wznów” nie kasuje więc połowy ryzyka. Dzienny limit i anomalia zostają."""
    done = Resume(by, now_ms, accept_drawdown)
    if not (state.observation and accept_drawdown):
        return replace(state, halt=None, resumed=done)
    if state.equity <= 0:
        raise ValueError("bez kapitału nie ma czego wznawiać")
    return replace(state, halt=None, observation=False, peak=state.equity, resumed=done)


# --- wielkość pozycji ---------------------------------------------------------------------


def quarter_kelly(lower_r: Decimal, std_r: Decimal) -> Decimal:
    """¼ Kelly z dolnej granicy wyniku i rozrzutu wyników w R: ułamek kapitału ryzykowany
    na 1 R = ¼ × dolna granica / wariancja. Bez przewagi (dolna granica ≤ 0) zero."""
    if not lower_r.is_finite() or not std_r.is_finite() or std_r <= 0 or lower_r <= 0:
        return ZERO
    try:
        return lower_r / (4 * std_r * std_r)
    except ArithmeticError:
        return ZERO


# --- decyzja ------------------------------------------------------------------------------


def approve(  # noqa: PLR0913
    card: OrderCard,
    *,
    positions: Sequence[OpenPosition],
    market: MarketState,
    state: GuardState,
    book: LimitBook,
    now_ms: int,
) -> Approval:
    """Zgoda albo weto. `positions` musi zawierać także zlecenia czekające na wypełnienie
    (`reservation`). Złe dane wejściowe dają samą listę złych pól; przy dobrych danych odmowa
    podaje wszystkie powody naraz, a „za mała pozycja” pojawia się dopiero bez innych powodów.

    Zwrócony stan zapisujemy tylko wtedy, gdy zapisany w międzyczasie się nie zmienił (porównaj
    i zamień): inaczej decyzja policzona przed zatrzymaniem skasowałaby zatrzymanie."""
    bad = problems(state)
    if bad:
        return _veto([_bad_input("stan", bad)], state)
    # Najpierw zatrzaski, potem karta: zła karta nie może ukryć krachu ani straty dnia.
    limits = book.at(now_ms).active
    state = _latch(state, limits)
    state, anomalies = on_market(state, market, now_ms, book)
    broken = _broken(card, positions, market, state)
    if broken:
        return _veto(broken, state)
    vetoes = [
        *_state_vetoes(state, limits, now_ms),
        *anomalies,
        *_data_vetoes(market, limits),
        *_card_vetoes(card, now_ms),
        *_coin_vetoes(card, limits),
        *_portfolio_vetoes(card, positions, limits),
    ]
    if vetoes:
        return _veto(vetoes, state)
    qty, trims = _size(card, positions, state, limits)
    if qty <= 0 or qty * card.entry_low < card.min_notional:
        small = Reason("size", "po limitach pozycja mniejsza niż minimalne zlecenie giełdy")
        return _veto([*trims, small], state)
    notional, risk = qty * card.entry_high, qty * _unit_risk(card)
    return Approval(True, qty, notional, risk, (), tuple(trims), state)


def reservation(card: OrderCard, approval: Approval) -> OpenPosition:
    """Pozycja do doliczenia do portfela zaraz po zgodzie, przed wypełnieniem zlecenia."""
    if not approval.approved:
        raise ValueError("rezerwacja tylko dla karty ze zgodą strażnika")
    return OpenPosition(
        symbol=card.symbol,
        direction=card.direction,
        notional=approval.notional,
        planned_risk=approval.planned_risk,
        beta_btc=card.beta_btc,
        group=card.group,
    )


def _veto(reasons: Sequence[Reason], state: GuardState) -> Approval:
    return Approval(False, ZERO, ZERO, ZERO, tuple(reasons), (), state)


def _bad_input(what: str, names: Sequence[str]) -> Reason:
    return Reason("input", f"{what}: zła wartość pola {', '.join(names)}")


def _broken(
    card: OrderCard, positions: Sequence[OpenPosition], market: MarketState, state: GuardState
) -> list[Reason]:
    out = [
        _bad_input(what, bad)
        for what, bad in (
            ("karta", problems(card)),
            ("rynek", problems(market)),
            *((f"pozycja {i + 1}", problems(p)) for i, p in enumerate(positions)),
        )
        if bad
    ]
    if out:
        return out
    if any(p.notional < 0 or p.planned_risk < 0 for p in positions):
        out.append(Reason("input", "portfel ma ujemną wartość pozycji albo ujemne ryzyko"))
    if state.equity <= 0:
        out.append(Reason("equity", "brak kapitału"))
    return out


def _state_vetoes(state: GuardState, limits: Limits, now_ms: int) -> list[Reason]:
    out: list[Reason] = []
    if state.halt is not None:
        out.append(Reason("halt", f"zatrzymane: {state.halt.reason}"))
    if state.observation:
        out.append(Reason("drawdown", "obsunięcie: tryb Obserwacja do decyzji właściciela"))
    age = now_ms - state.equity_at_ms
    if state.day != now_ms // DAY_MS or not 0 <= age <= limits.max_equity_age_ms:
        out.append(Reason("equity_stale", "brak świeżej wyceny kapitału"))
    if state.daily_tripped:
        out.append(Reason("daily_loss", "dzienny limit straty: bez nowych pozycji do jutra (UTC)"))
    if now_ms < state.anomaly_until_ms:
        out.append(Reason("cooldown", "wyciszenie po anomalii rynku"))
    return out


def _anomalies(market: MarketState, limits: Limits) -> tuple[Reason, ...]:
    out: list[Reason] = []
    move, stable = market.btc_move_15m, market.stablecoin_price
    if move is not None and abs(move) > limits.btc_move_15m:
        out.append(Reason("btc_move", f"ruch BTC > {limits.btc_move_15m:.1%} w 15 min"))
    if stable is not None and abs(stable - 1) > limits.depeg:
        out.append(Reason("depeg", "stablecoin odkleił się od 1 USD"))
    if market.exchange_ok is False:
        out.append(Reason("exchange", "giełda zgłasza problem"))
    return tuple(out)


def _data_vetoes(market: MarketState, limits: Limits) -> list[Reason]:
    out: list[Reason] = []
    age = market.data_age_ms
    if age is None or age < 0:
        out.append(Reason("data_age", "wiek danych nieznany"))
    elif age > limits.max_data_age_ms:
        out.append(Reason("data_age", f"dane starsze niż {limits.max_data_age_ms / 1000:g} s"))
    if market.btc_move_15m is None or market.stablecoin_price is None or market.exchange_ok is None:
        out.append(Reason("market_unknown", "brak ceny BTC, stablecoina albo stanu giełdy"))
    return out


def _card_vetoes(card: OrderCard, now_ms: int) -> list[Reason]:
    out: list[Reason] = []
    if (card.mode == "shadow") != (card.klass == "Obserwacja"):
        out.append(Reason("class", "tryb cienia tylko dla Obserwacji, papierowy tylko dla A i B"))
    if now_ms >= card.valid_until_ms:
        out.append(Reason("expired", "karta straciła ważność"))
    if not card.exchange_stop:
        out.append(Reason("stop_order", "stop musi być złożony na giełdzie razem z wejściem"))
    if not _levels_ok(card):
        out.append(Reason("levels", "poziomy karty w złej kolejności (stop, wejście, cele)"))
    if card.risk_fraction <= 0:
        out.append(Reason("no_risk", "proszone ryzyko nie jest dodatnie"))
    if card.cost_fraction < 0 or card.lot_step <= 0 or card.min_notional < 0:
        out.append(Reason("input", "koszt, krok ilości albo minimalne zlecenie poza zakresem"))
    return out


def _levels_ok(card: OrderCard) -> bool:
    if not (ZERO < card.entry_low <= card.entry_high and card.stop > 0 and card.targets):
        return False
    if card.direction == "long":
        return card.stop < card.entry_low and all(t > card.entry_high for t in card.targets)
    return card.stop > card.entry_high and all(ZERO < t < card.entry_low for t in card.targets)


def _coin_vetoes(card: OrderCard, limits: Limits) -> list[Reason]:
    q, out = card.quality, list[Reason]()
    if not q.in_universe:
        out.append(Reason("universe", f"{card.symbol} spoza listy dozwolonych par"))
    if q.volume_24h_usd is None or q.volume_24h_usd < limits.min_volume_usd:
        out.append(Reason("liquidity", "za mały albo nieznany dzienny obrót"))
    if q.listed_days is None or q.listed_days < limits.min_listed_days:
        out.append(Reason("age", "coin notowany za krótko albo nie wiadomo od kiedy"))
    if q.volume_credible is not True:
        out.append(Reason("volume_quality", "obrót niewiarygodny albo niesprawdzony"))
    return out


def _portfolio_vetoes(
    card: OrderCard, positions: Sequence[OpenPosition], limits: Limits
) -> list[Reason]:
    out: list[Reason] = []
    if len(positions) >= limits.max_positions:
        out.append(Reason("max_positions", f"otwartych pozycji {len(positions)}"))
    coin = coin_of(card.symbol)
    if any(coin_of(p.symbol) == coin for p in positions):
        # Jedna pozycja na coin: seria kart nie ominie 0,5% ryzyka ani nie stanie przeciw sobie.
        out.append(Reason("coin_open", f"na {coin} jest już pozycja albo zlecenie"))
    return out


def _unit_risk(card: OrderCard) -> Decimal:
    """Strata na jednostkę przy stopie, z najgorszego wejścia w strefie i z kosztami liczonymi
    od najwyższej z cen (short wychodzi drożej, niż wszedł)."""
    return abs(card.worst_entry - card.stop) + max(card.entry_high, card.stop) * card.cost_fraction


def _market_beta(beta: Decimal) -> Decimal:
    """Beta nie zmniejsza ekspozycji: oszacowanie poniżej 1 (także ujemne) liczymy jako 1."""
    return max(ONE, beta)


def _size(
    card: OrderCard, positions: Sequence[OpenPosition], state: GuardState, limits: Limits
) -> tuple[Decimal, list[Reason]]:
    equity, part = state.equity, ONE
    trims: list[Reason] = []
    if state.drawdown >= limits.drawdown_reduce:
        part *= HALF
        trims.append(Reason("drawdown_half", "obsunięcie: połowa ryzyka na transakcję"))
    if card.klass != "A":
        part *= HALF
        trims.append(Reason("class_half", "bez klasy A: połowa pozycji"))

    same_side = [p for p in positions if p.direction == card.direction]
    # nieznana grupa (karty albo pozycji) liczy się do każdej grupy
    group = [p for p in positions if None in {p.group, card.group} or p.group == card.group]
    beta_used = sum((p.notional * _market_beta(p.beta_btc) for p in same_side), ZERO)
    open_risk = sum((p.planned_risk for p in positions), ZERO)
    grouped = sum((p.notional for p in group), ZERO)
    gross = sum((p.notional for p in positions), ZERO)
    unit, price, beta = _unit_risk(card), card.entry_high, _market_beta(card.beta_btc)
    # największa ilość dozwolona przez każdy limit z osobna; wygrywa najmniejsza
    caps = (
        ("risk_per_trade", "ryzyko na transakcję", part * limits.risk_per_trade * equity / unit),
        ("open_risk", "suma ryzyka pozycji", (limits.open_risk * equity - open_risk) / unit),
        ("coin_exposure", "jeden coin", limits.coin_exposure * equity / price),
        ("group_exposure", "grupa coinów", (limits.group_exposure * equity - grouped) / price),
        ("market_exposure", "rynek", (limits.market_exposure * equity - beta_used) / price / beta),
        ("leverage", "dźwignia", (limits.leverage * equity - gross) / price),
    )
    wanted = part * card.risk_fraction * equity / unit
    qty = min(wanted, *(cap for _, _, cap in caps))
    if qty < wanted:  # w powodach tylko limit, który naprawdę wyznaczył wielkość
        trims += [Reason(code, f"limit: {name}") for code, name, cap in caps if cap == qty]
    if qty <= 0:
        return ZERO, trims
    steps = (qty / card.lot_step).to_integral_value(rounding=ROUND_DOWN)
    return steps * card.lot_step, trims
