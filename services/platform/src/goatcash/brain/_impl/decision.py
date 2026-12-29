"""Silnik decyzji: okazje jednego cyklu → karty decyzji (Mózg AI, krok M4, BA2).

`decide_cycle` to czysta funkcja: ten sam `CycleInput` daje te same karty, więc każdą decyzję da się
odtworzyć z dziennika (`journal`). Kolejność:
1. klasa tylko z `decide_class` (bez dowodu przewagi zawsze Obserwacja, czyli tryb cienia);
2. kontrole silnika: wiek okazji i reżimu, reżim dozwolony dla rodziny i kierunku, short
   tylko na kontraktach, poziomy po zaokrągleniu do kroku ceny;
3. najlepsze okazje pierwsze (klasa, dolna granica wyniku, potem nazwa), a wolnych miejsc
   i ekspozycji pilnuje strażnik: każda karta przechodzi przez `bot_core.api.approve`
   z portfelem powiększonym o karty zaakceptowane wcześniej w tym samym cyklu.

Plan jest taki, jaki mierzy laboratorium (`labels.label_r`, wariant `limit`, M61): limit po
cenie odniesienia na 60 pełnych minut od pierwszej minuty po decyzji, stop skanera, jeden cel.
Cele częściowe i stop odsunięty od
oczywistego poziomu wejdą tu dopiero razem z etykietą, bo inaczej dolna granica wyniku na
karcie opisywałaby inną transakcję (ADR-0014, BA-9).

Złe dane jednej okazji to błąd przy budowie `Opportunity` (skaner pomija ją i zapisuje błąd),
a nie awaria całego cyklu. Brakujące i nieskończone liczby rynku trafiają do strażnika, który
odmawia z powodem.

Karta w trybie cienia nie jest sygnałem: `describe` podpisuje ją „wirtualne, bez dowodu
przewagi” i nie używa słów „kup / sprzedaj”.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Context, Decimal, localcontext
from types import MappingProxyType
from typing import Literal

from goatcash.bot_core.api import (
    Approval,
    CoinQuality,
    GuardState,
    LimitBook,
    MarketState,
    OpenPosition,
    OrderCard,
    Reason,
    approve,
    on_market,
    quarter_kelly,
    reservation,
)
from goatcash.brain._impl.classes import Assessment, ClassThresholds, Verdict
from goatcash.brain._impl.proven import Horizon, decide_class, is_proven, setup_key

Direction = Literal["long", "short"]
RegimeName = Literal["calm_up", "hot_up", "range", "down", "panic"]
HoldEvent = Literal["hack", "outage", "delisting", "depeg"]
MINUTE_MS = 60_000

ENTRY_VALID_MS = 60 * MINUTE_MS  # okno limitu jak w etykiecie (M61)
LATENCY_MS = 500  # opóźnienie zlecenia jak w etykiecie (`label_r`)
# Rodziny z wyjściem na raty (BA-18): puste, dopóki badanie nie pokaże, że taki plan jest lepszy.
SCALED_FAMILIES: frozenset[str] = frozenset()
MAX_SIGNAL_AGE_MS = 3 * MINUTE_MS
MAX_REGIME_AGE_MS = 120 * MINUTE_MS  # reżim liczy się co godzinę; dwa braki z rzędu = nieznany
MAX_HOLD_MS, MAX_HOLDS = 360 * MINUTE_MS, 5  # wstrzymanie coina po newsie (część 3 BA6)
MAX_PLAN_CHANGE = Decimal("0.05")  # ile krok ceny może zmienić ryzyko i zysk w R
_SMALLEST, _LARGEST = Decimal("1e-15"), Decimal("1e15")  # ceny poza tym zakresem to błąd danych
SURE_REGIME = Decimal("0.90")  # poniżej tego dopasowania stan rynku jest niepewny: połowa ryzyka
HALF = Decimal("0.5")

EVENT_NAMES: Mapping[HoldEvent, str] = MappingProxyType(
    {
        "hack": "włamanie",
        "outage": "awaria sieci",
        "delisting": "wycofanie z giełdy",
        "depeg": "utrata kursu przez stablecoina",
    }
)
REGIME_NAMES: Mapping[str, str] = MappingProxyType(
    {
        "calm_up": "spokojny wzrost",
        "hot_up": "przegrzany wzrost",
        "range": "rynek boczny",
        "down": "spadek",
        "panic": "panika",
    }
)
FAMILY_NAMES: Mapping[str, str] = MappingProxyType(
    {
        "breakout": "wybicie z zakresu",
        "mean_reversion": "powrót do średniej",
        "squeeze": "wyjście ze ściśnięcia",
        "carry": "zbieranie fundingu",
    }
)
# Reżimy, w których rodzina może wystawić okazję w danym kierunku. Panika: nic nowego.
ALLOWED_REGIMES: Mapping[tuple[str, str], frozenset[str]] = MappingProxyType(
    {
        ("breakout", "long"): frozenset({"calm_up"}),
        ("breakout", "short"): frozenset({"down"}),
        ("mean_reversion", "long"): frozenset({"range"}),
        ("mean_reversion", "short"): frozenset({"range"}),
        ("squeeze", "long"): frozenset({"calm_up", "range"}),
        ("squeeze", "short"): frozenset({"down", "range"}),
        ("carry", "long"): frozenset({"calm_up", "range", "down"}),
        ("carry", "short"): frozenset({"calm_up", "hot_up", "range"}),
    }
)
_RANK = {"A": 0, "B": 1, "Obserwacja": 2}


@dataclass(frozen=True, slots=True)
class Regime:
    name: RegimeName
    match: Decimal  # jak długo nazwa się utrzymuje, 0–1; to nie jest prawdopodobieństwo trafienia
    known_ms: int  # koniec ostatniej godziny, z której policzono reżim
    model: str  # wersja i skrót reguł, które go policzyły

    def __post_init__(self) -> None:
        if self.name not in REGIME_NAMES:
            raise ValueError(f"nieznany reżim: {self.name}")
        c: object = self.match
        if type(c) is not Decimal or not c.is_finite() or not 0 <= c <= 1:
            raise ValueError(f"dopasowanie reżimu musi być liczbą od 0 do 1, jest {c}")


@dataclass(frozen=True, slots=True)
class Opportunity:
    """Kandydat skanera z oceną modeli i danymi instrumentu. `assessment=None`: brak oceny."""

    exchange: str
    market: Literal["spot", "perp"]
    symbol: str
    family: str
    horizon: Horizon
    direction: Direction
    decided_ms: int
    reference: Decimal
    stop: Decimal
    target_r: Decimal
    max_minutes: int
    assessment: Assessment | None
    model: str | None  # `<setup_key>@<wersja>` modelu, który policzył ocenę
    std_r: Decimal | None  # rozrzut wyników w R (do ¼ Kelly)
    cost_fraction: Decimal
    beta_btc: Decimal
    group: str | None
    price_step: Decimal
    lot_step: Decimal
    min_notional: Decimal
    quality: CoinQuality

    def __post_init__(self) -> None:
        key = setup_key(self.family, self.horizon)
        if self.direction not in {"long", "short"}:
            raise ValueError(f"nieznany kierunek: {self.direction}")
        if self.market not in {"spot", "perp"}:
            raise ValueError(f"nieznany rynek: {self.market}")
        for name in ("reference", "stop", "target_r", "price_step"):
            if not _in_range(getattr(self, name)):
                raise ValueError(f"{self.symbol}: {name} spoza zakresu: {getattr(self, name)}")
        if bad := self._bad_types():
            raise ValueError(f"{self.symbol}: zły typ pól: {', '.join(bad)}")
        if self.std_r is not None and not _in_range(self.std_r):
            raise ValueError(f"{self.symbol}: std_r spoza zakresu: {self.std_r}")
        if type(self.max_minutes) is not int or self.max_minutes <= 0:
            raise ValueError(f"{self.symbol}: limit czasu musi być dodatni")
        if (self.assessment is None) is not (self.model is None):
            raise ValueError(f"{self.symbol}: ocena i wersja modelu muszą być podane razem")
        if self.model is not None and not re.fullmatch(re.escape(key) + r"@\S+", self.model):
            raise ValueError(f"{self.symbol}: model {self.model} nie ocenia setupu {key}")
        if self.assessment is not None and (bad := _bad_assessment(self.assessment)):
            raise ValueError(f"{self.symbol}: zła ocena modelu: {', '.join(bad)}")

    def _bad_types(self) -> list[str]:
        """Zły typ odrzuca tę jedną okazję przy budowie, a nie cały cykl przy zapisie."""
        wanted: dict[str, type] = {
            "exchange": str,
            "symbol": str,
            "decided_ms": int,
            "cost_fraction": Decimal,
            "beta_btc": Decimal,
            "lot_step": Decimal,
            "min_notional": Decimal,
            "quality": CoinQuality,
        }
        bad = [name for name, kind in wanted.items() if type(getattr(self, name)) is not kind]
        if self.group is not None and type(self.group) is not str:
            bad.append("group")
        return bad


def _in_range(value: object) -> bool:
    return type(value) is Decimal and value.is_finite() and _SMALLEST <= value <= _LARGEST


def _bad_assessment(a: Assessment) -> list[str]:
    hit: object = a.hit_rate
    ok = {
        "lower_r": type(a.lower_r) is float and math.isfinite(a.lower_r),
        "agree": type(a.agree) is int and 0 <= a.agree <= ClassThresholds().n_models,
        "known": type(a.known) is bool,
        "similar": type(a.similar) is int and a.similar >= 0,
        "healthy": type(a.healthy) is bool,
        "hit_rate": hit is None or (type(hit) is float and 0 <= hit <= 1),
    }
    return [name for name, good in ok.items() if not good]


@dataclass(frozen=True, slots=True)
class NewsHold:
    """Zakaz nowych pozycji na jednym coinie po groźnym newsie. Umie tylko odjąć zgodę.

    Granice pilnuje typ, a nie autor wstrzymania, bo tytuł newsa może być fałszywy."""

    symbol: str
    event: HoldEvent
    from_ms: int
    until_ms: int

    def __post_init__(self) -> None:
        if not 0 < self.until_ms - self.from_ms <= MAX_HOLD_MS:
            raise ValueError(f"wstrzymanie {self.symbol}: od 1 ms do 6 h")


@dataclass(frozen=True, slots=True)
class CycleInput:
    """Wszystko, od czego zależą decyzje jednego cyklu; nic poza tym nie wpływa na wynik."""

    now_ms: int
    regime: Regime | None
    market: MarketState
    guard: GuardState
    book: LimitBook
    positions: tuple[OpenPosition, ...]  # razem ze zleceniami czekającymi na wypełnienie
    opportunities: tuple[Opportunity, ...]
    holds: tuple[NewsHold, ...] = ()

    def __post_init__(self) -> None:
        if len(self.holds) > MAX_HOLDS or len({h.symbol for h in self.holds}) != len(self.holds):
            raise ValueError(f"wstrzymania: najwyżej {MAX_HOLDS} coinów, każdy raz")


@dataclass(frozen=True, slots=True)
class DecisionCard:
    """Karta decyzji. `approval=None`: odrzucił silnik, strażnik nie był pytany.

    Karta A albo B bez dowodu przewagi nie powstanie, także zbudowana ręcznie (BA-5)."""

    exchange: str
    market: Literal["spot", "perp"]
    family: str
    horizon: Horizon
    klass: Literal["A", "B", "Obserwacja"]
    class_reasons: tuple[str, ...]
    order: OrderCard
    order_type: Literal["limit"]
    enter_from_ms: int  # pierwsza pełna minuta po decyzji: zgoda nie działa wstecz
    max_minutes: int  # od wypełnienia
    regime: Regime | None
    assessment: Assessment | None
    model: str | None
    rejections: tuple[Reason, ...]
    approval: Approval | None

    def __post_init__(self) -> None:
        if self.klass != self.order.klass:
            raise ValueError(f"klasa karty {self.klass}, a zlecenia {self.order.klass}")
        if self.klass != "Obserwacja" and not is_proven(self.family, self.horizon):
            raise ValueError(f"klasa {self.klass} dla rodziny bez dowodu: {self.family}")
        if (self.order.mode == "shadow") is not (self.klass == "Obserwacja"):
            raise ValueError(f"tryb {self.order.mode} przy klasie {self.klass}")
        if bool(self.rejections) is not (self.approval is None):
            raise ValueError("karta ma mieć albo powody silnika, albo odpowiedź strażnika")

    @property
    def accepted(self) -> bool:
        return self.approval is not None and self.approval.approved


@dataclass(frozen=True, slots=True)
class CycleOutput:
    cards: tuple[DecisionCard, ...]
    guard: GuardState  # zapis tylko metodą „porównaj i zamień” (N2)
    idle: tuple[Reason, ...]  # dlaczego w tym cyklu nie ma żadnej nowej pozycji


def decide_cycle(cycle: CycleInput) -> CycleOutput:
    """Karty dla wszystkich okazji cyklu, od najlepszej, i stan strażnika po cyklu."""
    with localcontext(Context(prec=28)):  # wynik nie zależy od ustawień wywołującego
        return _decide(cycle)


def guard_refusals(
    positions: Sequence[OpenPosition],
    market: MarketState,
    state: GuardState,
    book: LimitBook,
    now_ms: int,
) -> dict[str, str]:
    """Kod i tekst każdej odmowy, którą strażnik dałby teraz okazji bez żadnej wady (światła na
    ekranie). Oddaje same powody: zgoda na próbną okazję nigdy stąd nie wychodzi.

    Limit, który przyciął tę maleńką okazję (0,5% kapitału), też jest odmową: strażnik zaokrągla
    pozycje w dół, więc limit zapełnia się do 99,9%, a w taką resztkę żadne zlecenie się nie mieści.
    """
    out: dict[str, str] = {}
    sides: tuple[tuple[Direction, int, int], ...] = (("long", 99, 102), ("short", 101, 98))
    for direction, stop, target in sides:
        probe = OrderCard(
            symbol="PROBE-USDT",
            direction=direction,
            mode="shadow",
            klass="Obserwacja",
            entry_low=Decimal(100),
            entry_high=Decimal(100),
            stop=Decimal(stop),
            targets=(Decimal(target),),
            risk_fraction=Decimal("0.0001"),
            cost_fraction=Decimal(0),
            beta_btc=Decimal(1),
            group="probe",
            valid_until_ms=now_ms + ENTRY_VALID_MS,
            exchange_stop=True,
            lot_step=Decimal("1e-9"),
            min_notional=Decimal(0),
            quality=CoinQuality(True, Decimal("1e15"), 100_000, volume_credible=True),
        )
        answer = approve(
            probe, positions=positions, market=market, state=state, book=book, now_ms=now_ms
        )
        short = [r for r in answer.trims if r.code not in {"class_half", "drawdown_half"}]
        out |= {reason.code: reason.text for reason in (*answer.vetoes, *short)}
    return out


def _decide(cycle: CycleInput) -> CycleOutput:
    # Krach zapamiętujemy także w cyklu bez okazji.
    state, anomalies = on_market(cycle.guard, cycle.market, cycle.now_ms, cycle.book)
    positions = list(cycle.positions)
    judged = [(o, decide_class(o.family, o.horizon, o.assessment)) for o in cycle.opportunities]
    cards: list[DecisionCard] = []
    for opp, verdict in sorted(judged, key=_priority):
        order = _order(opp, verdict, cycle)
        rejections = _engine_rejections(opp, order, cycle)
        approval: Approval | None = None
        if not rejections:
            approval = approve(
                order,
                positions=positions,
                market=cycle.market,
                state=state,
                book=cycle.book,
                now_ms=cycle.now_ms,
            )
            state = approval.state
            if approval.approved:
                positions.append(reservation(order, approval))
        cards.append(
            DecisionCard(
                exchange=opp.exchange,
                market=opp.market,
                family=opp.family,
                horizon=opp.horizon,
                klass=verdict.klass,
                class_reasons=verdict.reasons,
                order=order,
                order_type="limit",
                enter_from_ms=_enter_from(max(opp.decided_ms, cycle.now_ms)),
                max_minutes=opp.max_minutes,
                regime=cycle.regime,
                assessment=opp.assessment,
                model=opp.model,
                rejections=rejections,
                approval=approval,
            )
        )
    return CycleOutput(tuple(cards), state, _idle(cards, anomalies, state))


def _priority(judged: tuple[Opportunity, Verdict]) -> tuple[int, float, str, str]:
    """Od najlepszej. Ta sama para może przyjść kilka razy (świece 1 min i 1 h, dwie giełdy):
    strażnik wpuści jedną, a `repr` ustala kolejność przy remisie niezależnie od skanera."""
    opp, verdict = judged
    lower = -math.inf if opp.assessment is None else opp.assessment.lower_r
    return _RANK[verdict.klass], -lower, opp.symbol, repr(opp)


def _enter_from(decided_ms: int) -> int:
    """Początek pierwszej pełnej minuty po decyzji i opóźnieniu, jak `labels._open_position`."""
    return -(-(decided_ms + LATENCY_MS) // MINUTE_MS) * MINUTE_MS


def _to_step(price: Decimal, step: Decimal, *, up: bool) -> Decimal:
    rounding = ROUND_CEILING if up else ROUND_FLOOR
    return (price / step).to_integral_value(rounding=rounding) * step


def _order(opp: Opportunity, verdict: Verdict, cycle: CycleInput) -> OrderCard:
    """Plan transakcji w krokach ceny giełdy. Limit nie jest łatwiejszy do wypełnienia niż
    w planie, a stop i cel leżą nie bliżej niż w planie. Odległość wejścia od stopu może się
    przez to zmienić w obie strony; dużą zmianę odrzuca `_engine_rejections`, a strażnik
    liczy ryzyko z zaokrąglonych cen."""
    long = opp.direction == "long"
    distance = opp.reference - opp.stop if long else opp.stop - opp.reference
    target = opp.reference + opp.target_r * distance * (1 if long else -1)
    aims = [target]
    if opp.family in SCALED_FAMILIES:
        aims = [(opp.reference + target) / 2, target]
    entry = _to_step(opp.reference, opp.price_step, up=not long)
    return OrderCard(
        symbol=opp.symbol,
        direction=opp.direction,
        mode="shadow" if verdict.klass == "Obserwacja" else "paper",
        klass=verdict.klass,
        entry_low=entry,
        entry_high=entry,
        stop=_to_step(opp.stop, opp.price_step, up=not long),
        targets=tuple(_to_step(aim, opp.price_step, up=long) for aim in aims),
        risk_fraction=_risk(opp, verdict, cycle),
        cost_fraction=opp.cost_fraction,
        beta_btc=opp.beta_btc,
        group=opp.group,
        valid_until_ms=_enter_from(opp.decided_ms) + ENTRY_VALID_MS,
        exchange_stop=True,
        lot_step=opp.lot_step,
        min_notional=opp.min_notional,
        quality=opp.quality,
    )


def _risk(opp: Opportunity, verdict: Verdict, cycle: CycleInput) -> Decimal:
    """Klasa A i B: ¼ Kelly z dolnej granicy. Tryb cienia nie ma przewagi, więc Kelly dałby
    zero i niczego byśmy nie zmierzyli: stałe ryzyko z limitu. Niepewny reżim: połowa, liczona
    po przycięciu do limitu, bo inaczej przy dużym Kelly nic by nie zmniejszyła."""
    limit = cycle.book.at(cycle.now_ms).active.risk_per_trade
    risk = limit
    if verdict.klass != "Obserwacja" and opp.assessment is not None:
        lower = Decimal(repr(opp.assessment.lower_r))
        risk = quarter_kelly(lower, opp.std_r) if opp.std_r is not None else Decimal(0)
        risk = min(risk, limit)
    if _unsure(cycle.regime):
        risk *= HALF
    return risk


def _unsure(regime: Regime | None) -> bool:
    return regime is None or regime.match < SURE_REGIME


def _engine_rejections(opp: Opportunity, order: OrderCard, cycle: CycleInput) -> tuple[Reason, ...]:
    out: list[Reason] = []
    age = cycle.now_ms - opp.decided_ms
    if not 0 <= age <= MAX_SIGNAL_AGE_MS:
        out.append(Reason("signal_age", "okazja sprzed zbyt wielu minut albo z przyszłości"))
    if cycle.regime is None:
        out.append(Reason("regime_unknown", "reżim rynku nieznany"))
    elif cycle.regime.name not in ALLOWED_REGIMES[opp.family, opp.direction]:
        name = REGIME_NAMES[cycle.regime.name]
        out.append(Reason("regime", f"{FAMILY_NAMES[opp.family]} nie działa w reżimie: {name}"))
    if cycle.regime is not None and not 0 <= cycle.now_ms - cycle.regime.known_ms <= (
        MAX_REGIME_AGE_MS
    ):
        out.append(Reason("regime_age", "reżim rynku policzony zbyt dawno albo z przyszłości"))
    if opp.market == "spot" and (opp.direction == "short" or opp.family == "carry"):
        out.append(Reason("market", "tej transakcji nie da się zrobić na rynku spot"))
    out += [
        Reason("news_hold", f"coin wstrzymany po newsie: {EVENT_NAMES[h.event]}")
        for h in cycle.holds
        if h.symbol == opp.symbol and h.from_ms <= cycle.now_ms < h.until_ms
    ]
    out += _level_problems(opp, order)
    return tuple(out)


def _level_problems(opp: Opportunity, order: OrderCard) -> list[Reason]:
    sign = 1 if opp.direction == "long" else -1
    risk = (order.entry_low - order.stop) * sign
    planned = (opp.reference - opp.stop) * sign
    if risk <= 0 or planned <= 0:
        return [Reason("levels", "stop po złej stronie wejścia")]
    reward = (order.targets[-1] - order.entry_low) * sign / risk
    if (
        abs(risk / planned - 1) > MAX_PLAN_CHANGE
        or abs(reward / opp.target_r - 1) > MAX_PLAN_CHANGE
    ):
        return [Reason("price_step", "krok ceny na giełdzie za bardzo zmienia plan transakcji")]
    return []


def _idle(
    cards: list[DecisionCard], anomalies: tuple[Reason, ...], state: GuardState
) -> tuple[Reason, ...]:
    if any(c.accepted for c in cards):
        return ()
    if not cards:
        # bez okazji nikt nie pyta strażnika, a właściciel ma widzieć, że portfel stoi
        blocked = [
            reason
            for on, reason in (
                (state.halt is not None, Reason("halt", "portfel zatrzymany")),
                (state.observation, Reason("drawdown", "obsunięcie: tryb Obserwacja")),
                (state.daily_tripped, Reason("daily_loss", "dzienny limit straty")),
            )
            if on
        ]
        return (
            *anomalies,
            *blocked,
            Reason("no_opportunity", "skanery nie zgłosiły żadnej okazji"),
        )
    return (*anomalies, Reason("all_rejected", f"odrzucone wszystkie okazje: {len(cards)}"))


# --- karta po ludzku ----------------------------------------------------------------------


def describe(card: DecisionCard) -> str:
    """Tekst karty z tych samych pól co JSON. Bez dowodu przewagi: bez „kup / sprzedaj”.
    Jedyna liczba nazywana pewnością to pewność przewagi (ADR-0012, W1), więc przy stanie rynku
    liczby nie ma. Odmowa jest w nagłówku, a słowo „KUPNO” tylko przy zgodzie strażnika."""
    with localcontext(Context(prec=28)):
        return "\n".join(_lines(card))


def _head(card: DecisionCard) -> str:
    o = card.order
    side = "w górę" if o.direction == "long" else "w dół"
    start = f"{o.symbol}: " if card.accepted else f"{o.symbol}: BEZ TRANSAKCJI, "
    if card.klass == "Obserwacja":
        return f"{start}ruch {side} · wirtualne, bez dowodu przewagi"
    if not card.accepted:
        return f"{start}ruch {side} · klasa {card.klass}"
    order = "KUPNO (long)" if o.direction == "long" else "SPRZEDAŻ (short)"
    return f"{start}{order} · klasa {card.klass}"


def _lines(card: DecisionCard) -> list[str]:
    o = card.order
    market = "rynek: nieznany"
    if card.regime is not None:
        market = f"rynek: {REGIME_NAMES[card.regime.name]}"
        if _unsure(card.regime):
            market += " (niepewny)"
    lines = [
        _head(card),
        f"Powód zgłoszenia: {FAMILY_NAMES[card.family]}, {market}",
        f"Plan: wejście {_num(o.entry_low)} (limit ważny {ENTRY_VALID_MS // MINUTE_MS} min), "
        f"stop {_num(o.stop)}, cel {', '.join(_num(t) for t in o.targets)}, najdłużej "
        f"{card.max_minutes // 60} h {card.max_minutes % 60} min",
    ]
    if len(o.targets) > 1:
        lines.append(
            "Przy pierwszym celu zamyka się połowa (w dół do kroku ilości giełdy), "
            "a stop reszty idzie za ceną"
        )
    if card.approval is not None and card.approval.approved:
        a = card.approval
        loss = f"{a.planned_risk:.2f}".replace(".", ",")
        lines.append(f"Strażnik: zgoda, ilość {_num(a.qty)}, strata przy stopie {loss}")
        if _unsure(card.regime):
            lines.append("Limit ryzyka o połowę niższy, bo stan rynku jest niepewny")
        lines += [f"Zmniejszone: {r.text}" for r in a.trims]
    else:
        vetoes = card.approval.vetoes if card.approval is not None else card.rejections
        lines += [f"Powód odmowy: {r.text}" for r in vetoes]
    return lines + [f"Klasa: {r}" for r in card.class_reasons]


def _num(value: Decimal) -> str:
    return f"{value.normalize():f}".replace(".", ",")
