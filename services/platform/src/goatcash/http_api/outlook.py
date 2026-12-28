"""„Co może się stać w ciągu 24 h”: liczby perspektywy ceny dla strony aktywa
(poprawki interfejsu 10.12.2026, punkt 5; S27d, decyzja S47: `docs/praca/raport-sygnaly-s27d.md`).

Liczy je API, nie przeglądarka (decyzja D5 karty E12: zero analityki w przeglądarce).
Panel tylko przelicza jednostki (cena = zamknięcie · exp(zwrot), procent z ułamka).

- **Zakres 80% i szanse ruchu o więcej niż ±5% (S27d):** kwantyle z = zwrot 24 h / σ_24h
  agenta Ryzyko w koszyku wahań pary, zmierzone na świecach Binance (siatka 0,5–99,5%), szanse
  przez mapę izotoniczną (`goatcash.signals.api.outlook_chances`). Dawniej z pięciu kwantyli
  oceny łącznej, liniowo między nimi: zakres obejmował w teście 86% dni zamiast 80%, a szanse
  były zawyżone o 4,5–6,2 pkt. Bez świeżej prognozy Ryzyka albo koszyka wahań: bez liczb
  (zamiast niezmierzonych kwantyli innego agenta). W dni z publikacją FOMC/CPI bez szans.
- **Wahania na tle normy pary:** prognozowane odchylenie zwrotu 24 h agenta Ryzyko
  (`sigma_24h`) względem zmienności dziennej w oknach 30 dni z ostatnich świec dziennych
  (odchylenie z próby zwrotów logarytmicznych kolejnych zamknięć). Norma = mediana okien,
  krotność = sigma / norma, percentyl = odsetek okien o mniejszej zmienności niż sigma.

Funkcje są czyste (bez bazy), z wartościami referencyjnymi liczonymi niezależnie
w `tests/api/test_api_outlook.py`.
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
    OutlookCheck,
    PriceRange,
    VolatilityVsNorm,
)
from goatcash.signals.api import outlook_bounds, outlook_chances, outlook_check, outlook_knots

MOVE_THRESHOLD = 0.05
RANGE = (0.1, 0.9)
WINDOW_DAYS = 30
MIN_WINDOWS = 30
DAILY_CANDLES = 200
HOURLY_CANDLES = 2000  # koszyk wahań: σ_EWMA 1 h i mediana wahań dobowych z 30 dni
RISK_AGENT = "risk"
NOTE = (
    "Z prognozy wahań agenta Ryzyko i z tego, jak w przeszłości zmieniała się cena przy "
    "podobnych wahaniach (20 par, Binance). Liczbę szansy podajemy tylko tam, gdzie test ją "
    "potwierdził; w dni z publikacją FOMC albo CPI szans nie podajemy. Wahania: prognoza "
    "agenta Ryzyko na tle zmienności dziennej tej pary w oknach 30 dni. To rozkład "
    "możliwości, nie pewna prognoza."
)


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


def build(  # noqa: PLR0913 (ocena, σ, ceny i trzy parametry panelu)
    assessment: Assessment,
    sigma_24h: float | None,
    closes: Sequence[float],
    *,
    z: Sequence[float] | None,
    macro: bool,
    bucket: str | None = None,
) -> Outlook:
    """Perspektywa z aktualnej oceny (po kontroli `checked_assessment`; tylko identyfikator
    i czas), σ_24h agenta Ryzyko, kwantyli z godziny i koszyka wahań (`outlook_z`), map i granic
    koszyka `bucket` i zamknięć dziennych rosnąco. `macro`: w ciągu 24 h publikacja FOMC/CPI
    albo horyzont poza kalendarzem."""
    price_range = drop = rise = check = None
    hidden: Literal["macro", "no_range"] | None = "no_range"
    if sigma_24h is not None and z is not None:
        c = outlook_chances(
            z, sigma_24h, macro=macro, knots=outlook_knots(bucket), above=outlook_bounds(bucket)
        )
        # dni FOMC/CPI: w teście zakres obejmował ok. 75% zamiast 80%, a szanse były zawyżone,
        # więc bez zakresu i bez szans (recenzja S27d; liczba tylko tam, gdzie test potwierdził)
        if not macro:
            price_range = PriceRange(
                p_low=RANGE[0], p_high=RANGE[1], low=c.low, mid=c.mid, high=c.high
            )
        hidden = "macro" if c.drop is None or c.rise is None else None
        if c.drop is not None and c.rise is not None:
            drop = Chance(kind=c.drop.kind, p=c.drop.p)
            rise = Chance(kind=c.rise.kind, p=c.rise.p)
        check = OutlookCheck.model_validate(outlook_check())
    return Outlook(
        asset=assessment.asset,
        horizon=assessment.horizon,
        as_of=assessment.as_of,
        assessment_id=assessment.assessment_id,
        move_threshold=MOVE_THRESHOLD,
        range_80=price_range,
        drop=drop,
        rise=rise,
        chances_hidden=hidden,
        checked=check,
        volatility=None if sigma_24h is None else volatility_vs_norm(sigma_24h, closes),
        note=NOTE,
        disclaimer=DISCLAIMER,
    )
