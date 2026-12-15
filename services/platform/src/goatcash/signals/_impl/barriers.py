"""Etykieta trzech barier: co padnie pierwsze, cel, stop czy koniec czasu (ADR-0011, E19a, pkt 1).

Chwila decyzji T = zamknięcie świecy 1 h o indeksie `i` (świece w kolejności czasu, bez luk).
Wejście po cenie otwarcia świecy `i + 1`. Zmienność σ = odchylenie standardowe (n − 1)
zwrotów logarytmicznych zamknięć z ostatnich `VOL_WINDOW` świec do `i` włącznie, przeskalowane
do horyzontu: σ_H = σ · √H. Bariery symetryczne (decyzja S5): long: cel = wejście · e^(k·σ_H),
stop = wejście · e^(−k·σ_H); short odwrotnie. Świece `i + 1 … i + H` po kolei: dotknięcie stopu
(także gdy ta sama świeca dotyka celu) = stop, dotknięcie celu = cel; inaczej koniec czasu
z wyjściem na zamknięciu świecy `i + H` (decyzja S6, jak silnik E11: stop przed celem).
Świeca otwierająca się za stopem (luka) = wyjście po cenie otwarcia, nie stopu (audyt D8).

Wynik netto = zwrot logarytmiczny w kierunku transakcji − koszty dwóch stron transakcji
(prowizja taker 0,1% i poślizg 0,05% na stronę). Etykieta jest znana w chwili zamknięcia świecy
wyjścia (`known_ms`): trening może jej użyć tylko, gdy `known_ms` ≤ początek walidacji.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]
Side = Literal["long", "short"]
SIDES: tuple[Side, Side] = ("long", "short")

HOUR_MS = 3_600_000
VOL_WINDOW = 168  # świece 1 h do zmienności (7 dni)
TAKER_FEE = 0.001
SLIPPAGE = 0.0005
ROUND_TRIP_COST = 2 * (TAKER_FEE + SLIPPAGE)  # w jednostkach zwrotu logarytmicznego (przybliżenie)

# Wynik: 1 = cel pierwszy, 0 = stop pierwszy, 2 = koniec czasu, −1 = nieznany (za mało danych).
TP, SL, TIME, UNKNOWN = 1, 0, 2, -1


@dataclass(frozen=True, slots=True)
class BarrierSpec:
    """Horyzont w godzinach i odległość barier w wielokrotnościach σ_H."""

    hours: int
    k: float

    def __post_init__(self) -> None:
        if self.hours < 1 or not (self.k > 0 and math.isfinite(self.k)):
            raise ValueError("horyzont ≥ 1 h i k > 0")

    @property
    def key(self) -> str:
        return f"H{self.hours}_k{self.k:g}"


@dataclass(frozen=True, slots=True)
class Labels:
    """Etykiety dla każdej świecy decyzji (indeks = indeks świecy zamkniętej w T)."""

    outcome: npt.NDArray[np.int8]
    net: FloatArray  # wynik netto (NaN, gdy nieznany)
    exit_idx: IntArray  # indeks świecy wyjścia (−1, gdy nieznany)
    known_ms: IntArray  # chwila, od której etykieta jest znana (−1, gdy nieznana)


def calendar_month(ms: IntArray) -> IntArray:
    """Miesiąc kalendarzowy UTC (liczba miesięcy od 1970-01) chwili w ms; kryterium „miesiące
    z zyskiem” strażnika liczy miesiące kalendarzowe, nie przedziały 30-dniowe (audyt D3)."""
    return ms.astype("datetime64[ms]").astype("datetime64[M]").astype(np.int64)


def hourly_sigma(close: FloatArray, window: int = VOL_WINDOW) -> FloatArray:
    """σ zwrotów logarytmicznych 1 h z `window` ostatnich zwrotów do świecy `i` włącznie
    (NaN, gdy zwrotów jest mniej niż `window`)."""
    n = close.shape[0]
    out = np.full(n, np.nan)
    if n <= window:
        return out
    r = np.diff(np.log(close))  # r[j] = zwrot świecy j + 1
    windows = np.lib.stride_tricks.sliding_window_view(r, window)
    out[window:] = windows.std(axis=1, ddof=1)
    return out


def barrier_prices(
    entry: float, sigma_h: float, spec: BarrierSpec, side: Side
) -> tuple[float, float]:
    """(cel, stop) dla wejścia, σ godzinowej i strony."""
    d = spec.k * sigma_h * math.sqrt(spec.hours)
    if side == "long":
        return entry * math.exp(d), entry * math.exp(-d)
    return entry * math.exp(-d), entry * math.exp(d)


def label(  # noqa: PLR0913 (kolumny świec)
    ts: IntArray,
    open_: FloatArray,
    high: FloatArray,
    low: FloatArray,
    close: FloatArray,
    *,
    spec: BarrierSpec,
    side: Side,
) -> Labels:
    """Etykiety trzech barier dla każdej świecy (wektorowo, krok po kroku horyzontu)."""
    n = close.shape[0]
    if not (ts.shape[0] == open_.shape[0] == high.shape[0] == low.shape[0] == n):
        raise ValueError("kolumny świec różnej długości")
    if n > 1 and not np.all(np.diff(ts) == HOUR_MS):
        raise ValueError("siatka świec 1 h nieciągła")
    outcome = np.full(n, UNKNOWN, dtype=np.int8)
    net = np.full(n, np.nan)
    exit_idx = np.full(n, -1, dtype=np.int64)
    known = np.full(n, -1, dtype=np.int64)
    sigma = hourly_sigma(close)
    idx: IntArray = np.arange(n, dtype=np.int64)
    ok: npt.NDArray[np.bool_] = np.isfinite(sigma) & (idx + spec.hours < n)
    cc: IntArray = idx[ok]
    m = int(cc.shape[0])
    if m == 0:
        return Labels(outcome, net, exit_idx, known)
    entry = open_[cc + 1]
    d = spec.k * sigma[cc] * math.sqrt(spec.hours)
    sign = 1.0 if side == "long" else -1.0
    tp = entry * np.exp(sign * d)
    sl = entry * np.exp(-sign * d)
    res = np.full(m, UNKNOWN, dtype=np.int8)
    exit_px = np.full(m, np.nan)
    ex = np.full(m, -1, dtype=np.int64)
    for j in range(1, spec.hours + 1):
        b: IntArray = cc + j
        pending = res == UNKNOWN
        if side == "long":
            hit_sl, hit_tp = low[b] <= sl, high[b] >= tp
        else:
            hit_sl, hit_tp = high[b] >= sl, low[b] <= tp
        m_sl = pending & hit_sl
        m_tp = pending & ~hit_sl & hit_tp
        # Luka przez stop (świeca otwiera się za stopem): wyjście po otwarciu, gorzej niż stop
        # (audyt 14.12.2026, D8). Cel bez zmian (zlecenie z limitem nie daje lepszej ceny).
        gap_px = np.minimum(open_[b], sl) if side == "long" else np.maximum(open_[b], sl)
        res[m_sl], exit_px[m_sl], ex[m_sl] = SL, gap_px[m_sl], b[m_sl]
        res[m_tp], exit_px[m_tp], ex[m_tp] = TP, tp[m_tp], b[m_tp]
    timeout = res == UNKNOWN
    res[timeout] = TIME
    ex[timeout] = cc[timeout] + spec.hours
    exit_px[timeout] = close[ex[timeout]]
    outcome[cc] = res
    net[cc] = sign * np.log(exit_px / entry) - ROUND_TRIP_COST
    exit_idx[cc] = ex
    known[cc] = ts[ex] + HOUR_MS
    return Labels(outcome, net, exit_idx, known)
