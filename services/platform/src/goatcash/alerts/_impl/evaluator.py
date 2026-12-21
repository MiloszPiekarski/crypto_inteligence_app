"""Ewaluator reguł alertów z histerezą (roadmapa E13, zakres 2; inwentaryzacja E13-2).

Wejście to migawka aktywa (`Snapshot`: cena, reżim, ocena fuzji, Indeks Gotowości, niezgoda,
anomalia, poziomy, newsy) z chwili `at_ms` i zapisany stan reguł (`RuleState`). Wyjście to
odpalone alerty (`Triggered`) z deterministycznym kluczem zdarzenia (`dedup_key`) i nowy stan.
Funkcja jest czysta: ten sam stan i ta sama migawka dają te same alerty, więc ponowne
przetworzenie migawki po restarcie workera daje ten sam klucz (UNIQUE `alert_events.dedup_key`
odrzuca duplikat), a stan i zdarzenie zapisuje się w jednej transakcji (`store.py`).

Reguły są indeksowane po aktywie (słownik aktywo → reguły, karta E13: „żeby nie sprawdzać
wszystkich”); reguły bez aktywa (`news` dla watchlisty) trafiają do indeksu każdego aktywa
z watchlisty właściciela reguły.

Semantyka (decyzja asystenta, zgoda ogólna właściciela 16.12.2026, `docs/produkt/stan/08.md`):
reguła progowa odpala przy **przejściu** przez próg (pierwsza obserwacja tylko ustawia stan,
także gdy cena już jest za progiem), jak alerty „crossing” w aplikacjach giełdowych; potem
czeka, aż wartość wróci poza pas histerezy. Okres wyciszenia (`cooldown`) blokuje ponowne
odpalenie tej samej reguły; reguła progowa zostaje wtedy uzbrojona i odpali po wyciszeniu,
jeśli warunek nadal trwa. Reguła zmiany stanu (reżim, kierunek, anomalia) w czasie
wyciszenia zapisuje nowy stan bez alertu: ta zmiana nie odpali później (recenzja PR 1, U5).
"""

from __future__ import annotations

import hashlib
import math
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from goatcash.alerts._impl.rules import (
    DEFAULT_DISAGREEMENT_BAND,
    DEFAULT_INDEX_BAND,
    DEFAULT_PRICE_BAND,
    FLIP_MARGIN,
    Rule,
)


@dataclass(frozen=True, slots=True)
class NewsItem:
    news_id: str
    importance: int
    title: str


@dataclass(frozen=True, slots=True)
class Snapshot:
    asset: str
    at_ms: int
    price: float | None = None
    regime: str | None = None
    p_up: float | None = None
    index: float | None = None
    disagreement: float | None = None
    anomaly: bool | None = None
    support: float | None = None
    resistance: float | None = None
    news: tuple[NewsItem, ...] = ()


@dataclass(frozen=True, slots=True)
class RuleState:
    armed: bool | None = None  # reguły progowe; None = jeszcze bez obserwacji
    last: str | None = None  # reguły zmian stanu: ostatni reżim, kierunek, anomalia
    fired_ms: int | None = None

    def as_json(self) -> dict[str, object]:
        return {"armed": self.armed, "last": self.last, "fired_ms": self.fired_ms}

    @staticmethod
    def from_json(raw: Mapping[str, object] | None) -> RuleState:
        if not raw:
            return RuleState()
        armed, last, fired = raw.get("armed"), raw.get("last"), raw.get("fired_ms")
        return RuleState(
            armed if isinstance(armed, bool) else None,
            last if isinstance(last, str) else None,
            fired if isinstance(fired, int) and not isinstance(fired, bool) else None,
        )


@dataclass(frozen=True, slots=True)
class Triggered:
    rule: Rule
    asset: str
    at_ms: int
    dedup_key: str
    kind: str
    value: float | str | None

    @property
    def user_id(self) -> str:
        return self.rule.user_id


def _ok(x: float | None) -> bool:
    return x is not None and math.isfinite(x)


def _threshold(
    state: RuleState, x: float, level: float, above: bool, band: float
) -> tuple[bool, bool]:
    """Zwraca (warunek spełniony teraz i reguła uzbrojona, nowe uzbrojenie). Pierwsza obserwacja
    tylko uzbraja (gdy warunek nie jest spełniony) albo rozbraja (gdy już jest)."""
    met = x >= level if above else x <= level
    back = x < level - band if above else x > level + band
    if state.armed is None:
        return False, not met
    if state.armed:
        return met, not met
    return False, back


def _direction(p_up: float, previous: str | None) -> str | None:
    if p_up >= 0.5 + FLIP_MARGIN:
        return "up"
    if p_up <= 0.5 - FLIP_MARGIN:
        return "down"
    return previous  # w pasie wokół 0,5 kierunek się nie zmienia (histereza)


def _cooling(rule: Rule, state: RuleState, now_ms: int) -> bool:
    return state.fired_ms is not None and now_ms - state.fired_ms < rule.cooldown_s * 1000


Result = tuple[list[Triggered], RuleState]
THRESHOLD_TYPES = frozenset({"price", "level", "index", "disagreement", "depeg"})


def _fire(
    rule: Rule, snap: Snapshot, before: RuleState, after: RuleState, value: float | str | None
) -> Result:
    if _cooling(rule, before, snap.at_ms):
        # wyciszenie: reguła progowa zostaje uzbrojona (odpali po wyciszeniu)
        keep = replace(after, armed=True) if after.armed is False else after
        return [], replace(keep, fired_ms=before.fired_ms)
    key = f"{rule.public_id}:{snap.at_ms}"
    trig = Triggered(rule, snap.asset, snap.at_ms, key, rule.condition.type, value)
    return [trig], replace(after, fired_ms=snap.at_ms)


def _measure(rule: Rule, snap: Snapshot) -> tuple[float | None, float | None, bool, float]:
    """(wartość, próg, czy „powyżej”, pas histerezy) reguły progowej."""
    c = rule.condition
    if c.type == "price":
        level = c.value or 0.0
        frac = c.hysteresis if c.hysteresis is not None else DEFAULT_PRICE_BAND
        return snap.price, c.value, c.op != "below", frac * level
    if c.type == "level":
        above = c.which == "resistance"
        lvl = snap.resistance if above else snap.support
        frac = c.hysteresis if c.hysteresis is not None else DEFAULT_PRICE_BAND
        return snap.price, lvl, above, frac * (lvl or 0.0)
    if c.type == "index":
        band = c.hysteresis if c.hysteresis is not None else DEFAULT_INDEX_BAND
        return snap.index, c.value, c.op != "below", band
    if c.type == "disagreement":
        frac = c.hysteresis if c.hysteresis is not None else DEFAULT_DISAGREEMENT_BAND
        return snap.disagreement, c.value, True, frac * (c.value or 0.0)
    # depeg: odległość ceny od 1 USD
    x = abs(snap.price - 1.0) if snap.price is not None and _ok(snap.price) else None
    return x, c.value, True, (c.value or 0.0) / 2


def _eval_threshold(rule: Rule, snap: Snapshot, state: RuleState) -> Result:
    x, level, above, band = _measure(rule, snap)
    if x is None or level is None or not _ok(x) or not _ok(level):
        return [], state  # brak danych: bez zmiany stanu
    met, armed = _threshold(state, x, level, above, band)
    new = replace(state, armed=armed)
    return _fire(rule, snap, state, new, x) if met else ([], new)


def _eval_change(rule: Rule, snap: Snapshot, state: RuleState) -> Result:
    """Reguły zmian stanu: reżim, kierunek oceny, anomalia (pierwsza obserwacja tylko zapisuje
    stan)."""
    c = rule.condition
    if c.type == "regime":
        now: str | None = snap.regime
        fires = now is not None and state.last is not None and now != state.last
        fires = fires and (c.to is None or now == c.to)
    elif c.type == "flip":
        if snap.p_up is None or not _ok(snap.p_up):
            return [], state
        now = _direction(snap.p_up, state.last)
        fires = state.last is not None and now is not None and now != state.last
    else:  # anomaly
        now = None if snap.anomaly is None else ("1" if snap.anomaly else "0")
        fires = state.last == "0" and now == "1"
    if now is None:
        return [], state
    new = replace(state, last=now)
    value = None if c.type == "anomaly" else now
    return _fire(rule, snap, state, new, value) if fires else ([], new)


MAX_TITLE = 300


def news_key(rule: Rule, n: NewsItem) -> str:
    """Klucz zdarzenia newsa o stałej długości: identyfikator newsa (np. adres URL) przez
    SHA-256, żeby długi identyfikator nie łamał limitu klucza w bazie i nie cofał całego zapisu
    przebiegu (recenzja PR 1, W4)."""
    digest = hashlib.sha256(n.news_id.encode()).hexdigest()[:32]
    return f"{rule.public_id}:news:{digest}"


def _eval_news(rule: Rule, snap: Snapshot, state: RuleState) -> Result:
    """Każde ważne zdarzenie raz (klucz z identyfikatorem newsa), bez wyciszenia."""
    least = rule.condition.min_importance or 3
    out = [
        Triggered(rule, snap.asset, snap.at_ms, news_key(rule, n), "news", n.title[:MAX_TITLE])
        for n in snap.news
        if n.importance >= least
    ]
    return out, (replace(state, fired_ms=snap.at_ms) if out else state)


def evaluate_rule(rule: Rule, snap: Snapshot, state: RuleState) -> Result:
    """Jedna reguła na jednej migawce. Brak danych potrzebnych regule = bez zmian stanu."""
    t = rule.condition.type
    if t in THRESHOLD_TYPES:
        return _eval_threshold(rule, snap, state)
    if t == "news":
        return _eval_news(rule, snap, state)
    return _eval_change(rule, snap, state)


class Evaluator:
    """Reguły aktywne zindeksowane po aktywie (z watchlistą dla reguł bez aktywa)."""

    def __init__(
        self, rules: Iterable[Rule], watchlists: Mapping[str, frozenset[str]] | None = None
    ) -> None:
        self.index: dict[str, list[Rule]] = defaultdict(list)
        wl = watchlists or {}
        for r in rules:
            if not r.active:
                continue
            if r.asset is not None:
                self.index[r.asset].append(r)
            else:
                for a in wl.get(r.user_id, frozenset()):
                    self.index[a].append(r)

    def rules_for(self, asset: str) -> Sequence[Rule]:
        return self.index.get(asset, ())

    def evaluate(
        self, snap: Snapshot, states: Mapping[int, RuleState]
    ) -> tuple[list[Triggered], dict[int, RuleState]]:
        """Alerty i zmienione stany reguł tego aktywa (tylko reguły z indeksu aktywa).

        Stan reguły bez aktywa (watchlista) jest wspólny dla wszystkich aktywów: to reguła
        `news`, której stan służy tylko do znacznika ostatniego odpalenia."""
        fired: list[Triggered] = []
        changed: dict[int, RuleState] = {}
        for r in self.rules_for(snap.asset):
            before = states.get(r.rule_id, RuleState())
            out, after = evaluate_rule(r, snap, before)
            fired += out
            if after != before:
                changed[r.rule_id] = after
        return fired, changed
