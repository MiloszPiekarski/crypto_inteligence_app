"""Panel „Co może się stać w ciągu 24 h” z gęstych kwantyli w koszyku wahań (S27d, decyzja S47;
pomiar `docs/praca/raport-sygnaly-s27c-pomiar.md`, pkt 3, wariant K3; wynik
`docs/praca/raport-sygnaly-s27d.md`).

Kwantyle z = zwrot 24 h / σ_24h agenta Ryzyko na siatce 0,5–99,5% osobno dla godziny decyzji
UTC i koszyka wahań (σ_EWMA 1 h na tle mediany wahań dobowych z 30 dni, jak w sygnałach):
σ i koszyk mają rytm dobowy, a panel liczy się o każdej godzinie (niezależna recenzja
21.12.2026, K1: kwantyle tylko z 00:00 UTC dawały o 12:00 zakres 75,8% w koszyku „wysokie”).
Szanse ruchu o więcej niż 5% przez mapę izotoniczną osobno dla spadku i wzrostu w koszyku
(dopasowaną poza dniami FOMC/CPI). Liczbę podajemy tylko tam, gdzie test ją potwierdził:
od 3% do 12,5% (w każdym koszyku i grupie godzin w ±3 pkt); poniżej 3% „mniej niż 3%”; od
12,5% tylko granica „ponad X%” potwierdzona w koszyku i stronie (10% albo 5%), bo wyższe
liczby wzrostu bywały w teście zawyżone ponad 3 pkt; w dni z publikacją FOMC/CPI bez szans.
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
CAP = 0.125  # od tej szansy bez liczby, tylko granica z `outlook_bounds` (recenzja W1)
HIGH_BOUND = 0.10  # „ponad 10%” (domyślna granica)

Knots = tuple[tuple[float, ...], tuple[float, ...]]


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


def outlook_z(bucket: str | None, hour: int = 0) -> tuple[float, ...] | None:
    """Kwantyle z godziny decyzji UTC i koszyka (na poziomach `OUTLOOK_LEVELS`); None bez
    koszyka albo mapy."""
    if bucket is None:
        return None
    by_hour = cast(dict[str, Any], _doc()["by_hour"]).get(str(hour % 24), {})
    cell = cast(dict[str, Any], by_hour).get(bucket)
    if cell is None:
        return None
    z = tuple(float(v) for v in cell)
    return z if len(z) == len(OUTLOOK_LEVELS) else None


def outlook_knots(bucket: str | None) -> tuple[Knots, Knots] | None:
    """Mapy izotoniczne koszyka (spadek, wzrost): węzły x, y; None bez koszyka albo mapy."""
    m = cast(dict[str, Any], _doc().get("chance_maps", {})).get(bucket or "")
    if not m:
        return None

    def knots(side: str) -> Knots:
        return tuple(float(v) for v in m[side]["x"]), tuple(float(v) for v in m[side]["y"])

    return knots("drop"), knots("rise")


def outlook_bounds(bucket: str | None) -> tuple[float, float]:
    """Granice „ponad X%” (spadek, wzrost) potwierdzone w teście w koszyku (recenzja D1)."""
    m = cast(dict[str, Any], _doc().get("above_bound", {})).get(bucket or "", {})
    return float(m.get("drop", HIGH_BOUND)), float(m.get("rise", HIGH_BOUND))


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


def _bounded(p: float, above: float) -> Prob:
    if p < FLOOR:
        return Prob("below", FLOOR)
    if p >= CAP:
        return Prob("above", above)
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
    knots: tuple[Knots, Knots] | None = None,
    above: tuple[float, float] = (HIGH_BOUND, HIGH_BOUND),
) -> OutlookChances:
    """Zakres i szanse z kwantyli z (godzina, koszyk), σ_24h agenta Ryzyko, map izotonicznych
    koszyka `knots` (spadek, wzrost) i granic `above` (funkcja mierzona skryptem
    `ml/sygnaly/s27d_panel.py`)."""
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
        p_drop = float(np.interp(p_drop, knots[0][0], knots[0][1]))
        p_rise = float(np.interp(p_rise, knots[1][0], knots[1][1]))
    return OutlookChances(low, mid, high, _bounded(p_drop, above[0]), _bounded(p_rise, above[1]))
