"""Etykiety 24 h (roadmapa E8, zakres 1 ścieżki pracy), od E8 pełnego także 4 h i 7 d:
zwrot logarytmiczny i kierunek (wzór niżej z 24 h zastąpionym horyzontem).

Wiersz pary w chwili `as_of = t` (świeca kończąca się w t zamknięta) ma etykietę

    r(t) = ln(c(t + 24 h) / c(t)),    y(t) = 1, gdy r(t) > 0, inaczej 0,

gdzie c(t) to zamknięcie świecy ceny referencyjnej (`candles_ref`) kończącej się w chwili t.
Etykieta jest znana dopiero w chwili `t + 24 h` (`label_known_at`); brak którejkolwiek
świecy (luka) = brak etykiety (NaN), bez interpolacji. Kierunek jak w Ledgerze E7
(`y = 1` tylko dla r > 0).
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from goatcash.marketdata.api import HOUR_MS

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]

HORIZON_HOURS = 24
HORIZON_MS = HORIZON_HOURS * HOUR_MS
DAY_MS = 24 * HOUR_MS
# Definicja etykiety w hashu zbioru: zmiana wzoru albo horyzontu = inny zbiór.
LABEL_DEFINITION = "r=ln(c[t+24h]/c[t]) z candles_ref 1h; y=1 gdy r>0; znana w t+24h; rev 1"
# E8 pełne (rozmowa 04, E8-1): horyzonty modelu ML jak w kontrakcie Evidence v1.
HORIZON_HOURS_BY_NAME: dict[str, int] = {"4h": 4, "1d": 24, "7d": 168}


def horizon_name(hours: int) -> str:
    for name, h in HORIZON_HOURS_BY_NAME.items():
        if h == hours:
            return name
    raise ValueError(f"nieobsługiwany horyzont modelu ML: {hours} h")


def label_definition(hours: int = HORIZON_HOURS) -> str:
    """Definicja etykiety horyzontu; dla 24 h dokładnie `LABEL_DEFINITION` (ten sam skrót
    zbioru co przed E8 pełnym, więc przypięty artefakt 24 h pozostaje odtwarzalny)."""
    horizon_name(hours)
    if hours == HORIZON_HOURS:
        return LABEL_DEFINITION
    return f"r=ln(c[t+{hours}h]/c[t]) z candles_ref 1h; y=1 gdy r>0; znana w t+{hours}h; rev 1"


def forward_log_returns(close: FloatArray, horizon: int = HORIZON_HOURS) -> FloatArray:
    """r_i = ln(close[i + horizon] / close[i]) na ciągłej siatce godzin (NaN przy braku)."""
    out = np.full(close.shape[0], np.nan)
    if close.shape[0] > horizon:
        with np.errstate(invalid="ignore", divide="ignore"):
            out[:-horizon] = np.log(close[horizon:] / close[:-horizon])
    out[~np.isfinite(out)] = np.nan
    return out


def direction(returns: FloatArray) -> npt.NDArray[np.int8]:
    """Kierunek: 1 dla r > 0, 0 dla r ≤ 0 (wiersze bez etykiety odrzuca zbiór)."""
    return (returns > 0).astype(np.int8)


def label_known_at(as_of_ms: IntArray, hours: int = HORIZON_HOURS) -> IntArray:
    """Chwila, od której etykieta jest znana (koniec horyzontu)."""
    return as_of_ms + hours * HOUR_MS
