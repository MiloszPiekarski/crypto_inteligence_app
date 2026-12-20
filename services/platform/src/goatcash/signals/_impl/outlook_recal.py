"""Panel „Co może się stać w ciągu 24 h” z gęstych kwantyli w koszyku wahań (S27d, decyzja S47;
pomiar `docs/praca/raport-sygnaly-s27c-pomiar.md`, pkt 3, wariant K3; wynik
`docs/praca/raport-sygnaly-s27d.md`).

Dawniej zakres „8 na 10” i szanse ruchu o więcej niż 5% powstawały z pięciu kwantyli oceny
łącznej, liniowo między nimi: zakres obejmował w teście 86% dni zamiast 80%, a szanse ruchu
były zawyżone o 4,5–6,2 pkt. Teraz: kwantyle z = zwrot 24 h / σ_24h agenta Ryzyko na siatce
0,5–99,5% osobno w koszyku wahań (σ_EWMA 1 h na tle mediany wahań dobowych z 30 dni, jak
w sygnałach), zmierzone na świecach Binance; szanse dodatkowo przez mapę izotoniczną (wspólną
dla spadku i wzrostu, dopasowaną poza dniami FOMC/CPI). W dni z publikacją FOMC/CPI szans ruchu
nie podajemy (w teście były wyraźnie niższe od każdej prognozy). Liczbę podajemy tylko tam,
gdzie test ją potwierdził: poniżej 3% tylko „mniej niż 3%” (wzrost przy szansie poniżej 1%
zdarzał się w teście w 1,6% dni), a powyżej 20% tylko „ponad 10%”
(szanse wzrostu powyżej 20% były w teście zawyżone o 6 pkt i więcej, a prawdziwa częstość
powyżej 10% we wszystkich koszykach).
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from typing import Any, Literal, cast

import numpy as np

from goatcash.signals._impl.paths import WINDOW_H, bucket_of, ewma_sigma, hour_moves

OUTLOOK_LEVELS: tuple[float, ...] = (0.005, *(k / 100 for k in range(1, 100)), 0.995)
MOVE = 0.05
RANGE = (0.1, 0.9)
FLOOR = 0.03  # poniżej: „mniej niż 3%”
CAP = 0.20  # powyżej: bez liczby, tylko granica HIGH_BOUND
HIGH_BOUND = 0.10  # „ponad 10%”


@dataclass(frozen=True, slots=True)
class Prob:
    """Szansa: wartość albo granica („mniej niż” p, „więcej niż” p)."""

    kind: Literal["value", "below", "above"]
    p: float


@dataclass(frozen=True, slots=True)
class OutlookChances:
    """Zakres 80% (zwroty logarytmiczne 24 h) i szanse ruchu o więcej niż 5%; szanse None
    w dni z publikacją FOMC/CPI."""

    low: float
    mid: float
    high: float
    drop: Prob | None
    rise: Prob | None


@cache
def _doc() -> dict[str, Any]:
    text = files("goatcash.signals").joinpath("config/outlook_recal.json").read_text("utf-8")
    return cast(dict[str, Any], json.loads(text))


def outlook_z(bucket: str | None) -> tuple[float, ...] | None:
    """Kwantyle z koszyka (na poziomach `OUTLOOK_LEVELS`); None bez koszyka albo mapy."""
    if bucket is None:
        return None
    cell = cast(dict[str, Any], _doc()["by_bucket"]).get(bucket)
    if cell is None:
        return None
    z = tuple(float(v) for v in cell["z"])
    return z if len(z) == len(OUTLOOK_LEVELS) else None


def outlook_knots() -> tuple[tuple[float, ...], tuple[float, ...]] | None:
    """Mapa izotoniczna surowej szansy na zmierzoną (węzły x, y); None bez mapy."""
    m = cast(dict[str, Any] | None, _doc().get("chance_map"))
    if not m:
        return None
    return tuple(float(v) for v in m["x"]), tuple(float(v) for v in m["y"])


def outlook_check() -> dict[str, Any]:
    """Wynik testu 2024–2026 (blok „checked” konfiguracji, liczony skryptem S27d)."""
    return cast(dict[str, Any], _doc()["checked"])


def outlook_bucket(closes: Sequence[float], ts_ms: Sequence[int] | None = None) -> str | None:
    """Koszyk wahań z zamknięć 1 h rosnąco (jak w `simulate`): σ_EWMA 1 h na tle mediany
    wahań dobowych z ostatnich 30 dób; None przy za krótkiej historii albo zerowej zmienności."""
    arr = np.asarray(closes, dtype=np.float64)
    if arr.shape[0] < 2 or not np.all(np.isfinite(arr)) or np.any(arr <= 0):  # noqa: PLR2004
        return None
    r_all, _, _ = hour_moves(arr, ts_ms, None, None)
    if r_all.shape[0] < WINDOW_H:
        return None
    vol_median = float(np.median(r_all[-WINDOW_H:].reshape(-1, 24).std(axis=1, ddof=1)))
    return bucket_of(ewma_sigma(r_all), vol_median, cast(list[float], _doc()["bucket_edges"]))


def _bounded(p: float) -> Prob:
    if p < FLOOR:
        return Prob("below", FLOOR)
    if p > CAP:
        return Prob("above", HIGH_BOUND)
    return Prob("value", p)


def raw_chances(z: Sequence[float] | np.ndarray, sigma_24h: float) -> tuple[float, float]:
    """Surowe P(zwrot < ln 0,95) i P(zwrot > ln 1,05) z dystrybuanty empirycznej z."""
    zz = np.asarray(z, dtype=np.float64)
    lv = np.asarray(OUTLOOK_LEVELS)
    p_drop = float(np.interp(math.log(1 - MOVE) / sigma_24h, zz, lv, left=0.0, right=1.0))
    p_rise = 1.0 - float(np.interp(math.log(1 + MOVE) / sigma_24h, zz, lv, left=0.0, right=1.0))
    return p_drop, p_rise


def outlook_chances(
    z: Sequence[float],
    sigma_24h: float,
    *,
    macro: bool,
    knots: tuple[Sequence[float], Sequence[float]] | None = None,
) -> OutlookChances:
    """Zakres i szanse z kwantyli z koszyka, σ_24h agenta Ryzyko i mapy izotonicznej `knots`
    (funkcja mierzona skryptem `ml/sygnaly/s27d_panel.py`)."""
    if not (math.isfinite(sigma_24h) and sigma_24h > 0):
        raise ValueError("σ_24h nieskończona albo ≤ 0")
    zz = np.asarray(z, dtype=np.float64)
    lv = np.asarray(OUTLOOK_LEVELS)
    if zz.shape != lv.shape or not np.all(np.isfinite(zz)) or np.any(np.diff(zz) < 0):
        raise ValueError("kwantyle z niepoprawne")
    low, mid, high = (float(np.interp(p, lv, zz)) * sigma_24h for p in (RANGE[0], 0.5, RANGE[1]))
    if macro:
        return OutlookChances(low, mid, high, None, None)
    p_drop, p_rise = raw_chances(zz, sigma_24h)
    if knots is not None:
        x, y = np.asarray(knots[0]), np.asarray(knots[1])
        p_drop, p_rise = (float(np.interp(p, x, y)) for p in (p_drop, p_rise))
    return OutlookChances(low, mid, high, _bounded(p_drop), _bounded(p_rise))
