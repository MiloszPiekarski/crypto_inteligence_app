"""„Co może się stać w ciągu 24 h”: liczby perspektywy ceny dla strony aktywa
(poprawki interfejsu 10.12.2026, punkt 5; opis: `docs/praca/metody.md`, sekcja 6b).

Liczy je API, nie przeglądarka (decyzja D5 karty E12: zero analityki w przeglądarce).
Panel tylko przelicza jednostki (cena = zamknięcie · exp(kwantyl), procent z ułamka).

- **Zakres 80% i szanse ruchu o więcej niż ±5%:** z pięciu kwantyli zwrotu logarytmicznego
  24 h oceny łącznej (5, 25, 50, 75, 95%). Między kwantylami dystrybuanta jest liniowa
  (interpolacja); poza 5% i 95% kształtu ogona nie znamy, więc wynik to tylko granica
  („mniej niż 5%”, „więcej niż 95%”), bez zgadywania.
- **Wahania na tle normy pary:** prognozowane odchylenie zwrotu 24 h agenta Ryzyko
  (`sigma_24h`) względem zmienności dziennej w oknach 30 dni z ostatnich świec dziennych
  (odchylenie z próby zwrotów logarytmicznych kolejnych zamknięć). Norma = mediana okien,
  krotność = sigma / norma, percentyl = odsetek okien o mniejszej zmienności niż sigma.

Funkcje są czyste (bez bazy), z wartościami referencyjnymi liczonymi niezależnie
w `tests/http_api/test_outlook.py`.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Sequence
from datetime import datetime
from typing import Literal

from goatcash.agents.api import Evidence as StoredEvidence
from goatcash.http_api.assessment import DISCLAIMER, MAX_AGE
from goatcash.http_api.schemas import (
    Assessment,
    Chance,
    Outlook,
    PriceRange,
    VolatilityVsNorm,
)

NODES = (0.05, 0.25, 0.5, 0.75, 0.95)
MOVE_THRESHOLD = 0.05
RANGE = (0.1, 0.9)
WINDOW_DAYS = 30
MIN_WINDOWS = 30
DAILY_CANDLES = 200
RISK_AGENT = "risk"
NOTE = (
    "Według modelu, z rozkładu możliwych zmian ceny w 24 h z oceny łącznej: między "
    "kwantylami rozkład jest przybliżony linią prostą, poza 5% i 95% podajemy tylko granicę. "
    "Wahania: prognoza agenta Ryzyko na tle zmienności dziennej tej pary w oknach 30 dni. "
    "To rozkład możliwości, nie pewna prognoza."
)


def valid_quantiles(q: Sequence[float]) -> bool:
    """Pięć skończonych, niemalejących kwantyli."""
    return (
        len(q) == len(NODES)
        and all(math.isfinite(x) for x in q)
        and all(b >= a for a, b in itertools.pairwise(q))
    )


def quantile_at(q: Sequence[float], p: float) -> float:
    """Kwantyl dla prawdopodobieństwa p z [0,05; 0,95] (interpolacja liniowa między węzłami)."""
    if not NODES[0] <= p <= NODES[-1]:
        raise ValueError("p poza [0,05; 0,95]")
    for i in range(1, len(NODES)):
        p0, p1 = NODES[i - 1], NODES[i]
        if p <= p1:
            x0, x1 = q[i - 1], q[i]
            return x0 + (p - p0) / (p1 - p0) * (x1 - x0)
    return q[-1]


def cdf(q: Sequence[float], x: float) -> Chance:
    """P(zwrot ≤ x) z dystrybuanty kawałkami liniowej. Poniżej q05: „mniej niż 5%”,
    powyżej q95: „więcej niż 95%”. Płaski odcinek (dwa równe kwantyle) daje górny koniec."""
    if x < q[0]:
        return Chance(kind="below", p=NODES[0])
    if x > q[-1]:
        return Chance(kind="above", p=NODES[-1])
    p = NODES[0]
    for i in range(1, len(NODES)):
        x0, x1 = q[i - 1], q[i]
        if x >= x1:
            p = NODES[i]
        elif x >= x0:
            p = NODES[i - 1] + (x - x0) / (x1 - x0) * (NODES[i] - NODES[i - 1])
            break
    return Chance(kind="value", p=p)


def complement(c: Chance) -> Chance:
    """1 − P: granica „mniej niż” przechodzi w „więcej niż” i odwrotnie."""
    flip: dict[str, Literal["value", "below", "above"]] = {
        "value": "value",
        "below": "above",
        "above": "below",
    }
    return Chance(kind=flip[c.kind], p=1 - c.p)


def sample_std(x: Sequence[float]) -> float:
    n = len(x)
    mean = sum(x) / n
    return math.sqrt(sum((v - mean) ** 2 for v in x) / (n - 1))


def median(x: Sequence[float]) -> float:
    s = sorted(x)
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2


def volatility_vs_norm(sigma_24h: float, closes: Sequence[float]) -> VolatilityVsNorm | None:
    """Wahania prognozowane na tle zwykłych wahań pary. `closes`: zamknięcia dzienne rosnąco.
    Za mało historii (mniej niż 30 okien 30-dniowych) albo zerowa norma: None."""
    if not (math.isfinite(sigma_24h) and sigma_24h > 0):
        return None
    returns = [math.log(b / a) for a, b in itertools.pairwise(closes) if a > 0 and b > 0]
    windows = [
        sample_std(returns[i - WINDOW_DAYS : i]) for i in range(WINDOW_DAYS, len(returns) + 1)
    ]
    if len(windows) < MIN_WINDOWS:
        return None
    norm = median(windows)
    if not norm > 0:
        return None
    return VolatilityVsNorm(
        sigma_24h=sigma_24h,
        norm=norm,
        ratio=sigma_24h / norm,
        percentile=sum(1 for s in windows if s < sigma_24h) / len(windows),
        window_days=WINDOW_DAYS,
        days=len(closes),
        windows=len(windows),
    )


def risk_sigma(evidence: Sequence[StoredEvidence], now: datetime) -> float | None:
    """`sigma_24h` z aktualnego (≤ 2 h), aktywnego dowodu agenta Ryzyko."""
    for e in evidence:
        if e.agent.name != RISK_AGENT or e.status != "active" or e.as_of < now - MAX_AGE:
            continue
        v = e.facts.get("sigma_24h")
        if isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v):
            return float(v)
    return None


def build(assessment: Assessment, sigma_24h: float | None, closes: Sequence[float]) -> Outlook:
    """Perspektywa z aktualnej oceny (po kontroli `checked_assessment`), sigmy agenta Ryzyko
    i zamknięć dziennych rosnąco."""
    q = assessment.quantiles
    values = None if q is None else [q.q05, q.q25, q.q50, q.q75, q.q95]
    ok = values is not None and valid_quantiles(values)
    price_range = drop = rise = None
    if ok and values is not None:
        price_range = PriceRange(
            p_low=RANGE[0],
            p_high=RANGE[1],
            low=quantile_at(values, RANGE[0]),
            mid=values[2],
            high=quantile_at(values, RANGE[1]),
        )
        # spadek o więcej niż 5%: cena < 0,95 · teraz, czyli zwrot logarytmiczny < ln(0,95)
        drop = cdf(values, math.log(1 - MOVE_THRESHOLD))
        rise = complement(cdf(values, math.log(1 + MOVE_THRESHOLD)))
    return Outlook(
        asset=assessment.asset,
        horizon=assessment.horizon,
        as_of=assessment.as_of,
        assessment_id=assessment.assessment_id,
        move_threshold=MOVE_THRESHOLD,
        range_80=price_range,
        drop=drop,
        rise=rise,
        volatility=None if sigma_24h is None else volatility_vs_norm(sigma_24h, closes),
        note=NOTE,
        disclaimer=DISCLAIMER,
    )
