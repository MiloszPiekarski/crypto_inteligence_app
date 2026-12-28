"""Reguły alertów użytkowników (roadmapa E13, zakres 1; inwentaryzacja E13-1).

Reguła to warunek na jednym aktywie (albo na każdym aktywie z watchlisty, gdy `asset` jest
pusty, tylko dla zdarzeń: newsy). Warunek zapisany w `alert_rules.condition` (jsonb), walidowany
tutaj przed zapisem (API) i przy odczycie (worker: zła reguła jest pomijana, nie wywraca
przebiegu). Typy (karta E13, „Typy reguł”):

- `price`: cena przekracza próg (`op`: `above` albo `below`, `value` > 0);
- `level`: cena przekracza wsparcie albo opór z agenta poziomów (`which`: `support` albo
  `resistance`);
- `regime`: zmiana reżimu rynku (opcjonalnie tylko na wskazany `to`);
- `flip`: odwrócenie kierunku oceny fuzji (z „wzrost” na „spadek” i odwrotnie);
- `index`: Indeks Gotowości powyżej albo poniżej progu (`op`, `value` w 0–100);
- `disagreement`: niezgoda agentów (dywergencja Jensena-Shannona) powyżej progu (`value` 0–1);
- `anomaly`: anomalia danych albo rynku dla aktywa (powód ryzyka oceny E9 z `ANOMALY_REASONS`:
  dane niedostępne albo obniżonej jakości, panika na rynku);
- `news`: ważne zdarzenie z newsów dla aktywa (`min_importance` 1–5);
- `depeg`: odejście ceny stablecoina od 1 USD o więcej niż `value` (np. 0.01 = 1%).

Histereza (zakres 2): reguła progowa odpala przy przejściu przez próg i nie odpala ponownie,
dopóki warunek nie wróci poza pas histerezy (`hysteresis`, domyślnie 0,5% ceny, 2 punkty
Indeksu, 20% progu niezgody, połowa progu depegu). Reguły zdarzeń (`regime`, `flip`, `anomaly`)
odpalają na zmianę stanu; `news` raz na zdarzenie.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, cast

RuleType = Literal[
    "price", "level", "regime", "flip", "index", "disagreement", "anomaly", "news", "depeg"
]
RULE_TYPES: tuple[RuleType, ...] = (
    "price",
    "level",
    "regime",
    "flip",
    "index",
    "disagreement",
    "anomaly",
    "news",
    "depeg",
)
REGIMES = ("trend_up", "trend_down", "range", "high_volatility", "crisis")  # agents Regime
DEFAULT_PRICE_BAND = 0.005  # 0,5% ceny
DEFAULT_INDEX_BAND = 2.0  # punkty Indeksu Gotowości (0–100)
DEFAULT_DISAGREEMENT_BAND = 0.2  # ułamek progu
REGIME_PL = {
    "trend_up": "trend wzrostowy",
    "trend_down": "trend spadkowy",
    "range": "konsolidacja",
    "high_volatility": "wysoka zmienność",
    "crisis": "kryzys",
}
ANOMALY_REASONS = frozenset({"dq_niedostepne", "dq_obnizona", "panika"})  # risk.yaml
FLIP_MARGIN = 0.05  # kierunek „wzrost” od p_up ≥ 0,55, „spadek” od p_up ≤ 0,45
MAX_RULES_PER_USER = 100
MAX_IMPORTANCE = 5
MIN_COOLDOWN_S = 60
MAX_COOLDOWN_S = 7 * 24 * 3600


class RuleError(ValueError):
    """Warunek reguły niezgodny ze schematem (komunikat po polsku, bez danych użytkownika)."""


@dataclass(frozen=True, slots=True)
class Condition:
    type: RuleType
    op: Literal["above", "below"] | None = None
    value: float | None = None
    which: Literal["support", "resistance"] | None = None
    to: str | None = None
    min_importance: int | None = None
    hysteresis: float | None = None

    def as_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {"type": self.type}
        for k in ("op", "value", "which", "to", "min_importance", "hysteresis"):
            v = getattr(self, k)
            if v is not None:
                out[k] = v
        return out


@dataclass(frozen=True, slots=True)
class Rule:
    rule_id: int
    public_id: str
    user_id: str
    asset: str | None
    condition: Condition
    cooldown_s: int = 3600
    active: bool = True
    language: str = "pl"


def _num(raw: Mapping[str, Any], key: str, lo: float, hi: float) -> float:
    v = raw.get(key)
    if isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v):
        raise RuleError(f"pole {key}: wymagana liczba")
    if not lo <= float(v) <= hi:
        raise RuleError(f"pole {key}: poza zakresem {lo}–{hi}")
    return float(v)


def _op(raw: Mapping[str, Any]) -> Literal["above", "below"]:
    op = raw.get("op")
    if op not in ("above", "below"):
        raise RuleError("pole op: above albo below")
    return op  # type: ignore[return-value]


_ALLOWED: dict[str, set[str]] = {
    "price": {"op", "value", "hysteresis"},
    "level": {"which", "hysteresis"},
    "regime": {"to"},
    "flip": set(),
    "index": {"op", "value", "hysteresis"},
    "disagreement": {"value", "hysteresis"},
    "anomaly": set(),
    "news": {"min_importance"},
    "depeg": {"value"},
}


def parse_condition(raw: Any) -> Condition:  # noqa: PLR0911, PLR0912 (jeden przypadek na typ)
    """Walidacja warunku (API przed zapisem, worker przy odczycie). Nieznane pola są błędem
    (literówka w polu nie może dać reguły, która nigdy nie odpali)."""
    if not isinstance(raw, Mapping):
        raise RuleError("warunek: wymagany obiekt")
    raw = cast(Mapping[str, Any], raw)
    t = raw.get("type")
    if t not in RULE_TYPES:
        raise RuleError(f"pole type: jedno z {', '.join(RULE_TYPES)}")
    extra = set(raw) - {"type"} - _ALLOWED[t]
    if extra:
        raise RuleError(f"nieznane pola: {', '.join(sorted(extra))}")
    band = raw.get("hysteresis")
    if t == "price":
        h = None if band is None else _num(raw, "hysteresis", 0.0, 0.2)
        return Condition("price", op=_op(raw), value=_num(raw, "value", 1e-12, 1e12), hysteresis=h)
    if t == "level":
        which = raw.get("which")
        if which not in ("support", "resistance"):
            raise RuleError("pole which: support albo resistance")
        h = None if band is None else _num(raw, "hysteresis", 0.0, 0.2)
        return Condition("level", which=which, hysteresis=h)
    if t == "regime":
        to = raw.get("to")
        if to is not None and to not in REGIMES:
            raise RuleError(f"pole to: jedno z {', '.join(REGIMES)}")
        return Condition("regime", to=to)
    if t == "index":
        h = None if band is None else _num(raw, "hysteresis", 0.0, 20.0)
        return Condition("index", op=_op(raw), value=_num(raw, "value", 0.0, 100.0), hysteresis=h)
    if t == "disagreement":
        h = None if band is None else _num(raw, "hysteresis", 0.0, 0.9)
        return Condition("disagreement", value=_num(raw, "value", 0.01, 1.0), hysteresis=h)
    if t == "news":
        imp = raw.get("min_importance", 3)
        if isinstance(imp, bool) or not isinstance(imp, int) or not 1 <= imp <= MAX_IMPORTANCE:
            raise RuleError("pole min_importance: liczba całkowita 1–5")
        return Condition("news", min_importance=imp)
    if t == "depeg":
        return Condition("depeg", value=_num(raw, "value", 0.001, 0.5))
    return Condition(t)


def needs_asset(c: Condition) -> bool:
    """Tylko `news` może dotyczyć całej watchlisty (pusty `asset`)."""
    return c.type != "news"


def describe(c: Condition, asset: str | None) -> str:  # noqa: PLR0911 (jeden opis na typ)
    """Krótki opis reguły po polsku (lista reguł, treść alertu)."""
    a = asset or "watchlista"
    if c.type == "price":
        return f"{a}: cena {'powyżej' if c.op == 'above' else 'poniżej'} {c.value:g}"
    if c.type == "level":
        return f"{a}: cena przebija {'opór' if c.which == 'resistance' else 'wsparcie'}"
    if c.type == "regime":
        return f"{a}: zmiana reżimu" + (f" na {REGIME_PL.get(c.to, c.to)}" if c.to else "")
    if c.type == "flip":
        return f"{a}: odwrócenie kierunku oceny"
    if c.type == "index":
        return f"{a}: Indeks Gotowości {'powyżej' if c.op == 'above' else 'poniżej'} {c.value:g}"
    if c.type == "disagreement":
        return f"{a}: niezgoda agentów powyżej {c.value:g}"
    if c.type == "anomaly":
        return f"{a}: anomalia danych albo rynku"
    if c.type == "news":
        return f"{a}: ważny news (waga ≥ {c.min_importance})"
    return f"{a}: odejście od 1 USD o więcej niż {100 * (c.value or 0):g}%"
