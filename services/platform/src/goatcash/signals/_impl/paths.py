"""Wykresy przyszłości i kalkulator stopu (ADR-0011, E19b, pkt 6 i 7; krok S3).

Symulacja ścieżek ceny na H godzin (24 h albo 168 h) z historii pary, bez modelu kierunku:

- zwroty logarytmiczne 1 h z ostatnich `WINDOW_H` = 720 godzin (30 dni), wycentrowane
  (średnia 0: wykres pokazuje rozrzut, nie kierunek);
- zmienność bieżąca: EWMA kwadratów zwrotów (λ = 0,94, RiskMetrics) na całej dostępnej
  historii; zwroty z okna przeskalowane przez σ_EWMA / σ_okna (zamiast GARCH z karty E19b:
  jeden parametr bez dopasowania, stabilny na krótkiej historii; decyzja asystenta, zgoda
  ogólna właściciela 13.12.2026);
- `N_SIMS` = 2000 ścieżek bootstrapem (losowanie godzin ze zwracaniem, stałe ziarno z chwili
  ostatniej świecy, więc wynik jest powtarzalny); kwantyle ceny w każdym kroku (5, 25, 50,
  75, 95%), `N_SHOWN` = 100 ścieżek do rysowania, szansa dotknięcia poziomów (najniższa cena
  w horyzoncie ≤ cena · (1 − x) albo najwyższa ≥ cena · (1 + x)) dla siatki `TOUCH_GRID`;
- z `highs` i `lows` każda wylosowana godzina niesie też swój knot (najwyższą i najniższą cenę
  względem poprzedniego zamknięcia, przeskalowane tak samo), więc dotknięcie liczy się
  z knotów, jak stop na giełdzie; bez nich tylko z zamknięć, co zaniża szansę o 4–7 pkt proc.
  (audyt 14.12.2026, W2).

Funkcja jest czysta (wejście: zamknięcia rosnąco), wartości referencyjne liczy test.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from importlib.resources import files
from typing import Any, cast

import numpy as np

WINDOW_H = 720
EWMA_LAMBDA = 0.94
N_SIMS = 2000
N_SHOWN = 100
LEVELS = (0.05, 0.25, 0.5, 0.75, 0.95)
TOUCH_GRID = (0.005, 0.01, 0.02, 0.03, 0.05, 0.075, 0.1, 0.15, 0.2, 0.3)
HOUR_MS = 3_600_000


@dataclass(frozen=True, slots=True)
class FuturePaths:
    hours: int
    step_hours: int
    price: float
    sigma_h: float  # σ 1 h po skalowaniu (EWMA)
    steps: tuple[int, ...]  # godziny od teraz (0 … H co step)
    quantiles: tuple[tuple[float, ...], ...]  # [poziom][krok], ceny
    paths: tuple[tuple[float, ...], ...]  # [ścieżka][krok], ceny
    touch_down: tuple[float, ...]  # P(min ≤ cena·(1−x)) dla TOUCH_GRID
    touch_up: tuple[float, ...]  # P(max ≥ cena·(1+x))


def ewma_sigma(returns: np.ndarray, lam: float = EWMA_LAMBDA) -> float:
    """σ EWMA: v_t = λ·v_{t−1} + (1−λ)·r_t², start od wariancji z próby pierwszych 24 zwrotów."""
    if returns.shape[0] < 24:  # noqa: PLR2004
        raise ValueError("za mało zwrotów")
    v = float(np.var(returns[:24], ddof=1))
    for r in returns[24:]:
        v = lam * v + (1 - lam) * float(r) ** 2
    return math.sqrt(v)


def _hour_moves(
    arr: np.ndarray,
    ts_ms: Sequence[int] | None,
    highs: Sequence[float] | None,
    lows: Sequence[float] | None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Zwroty zamknięć 1 h oraz knot w górę i w dół względem poprzedniego zamknięcia (bez
    knotów: część dodatnia i ujemna zwrotu); bez godzin po luce, gdy podano `ts_ms`."""
    log_c = np.log(arr)
    r_all = np.diff(log_c)
    if highs is not None and lows is not None:
        hi = np.asarray(highs, dtype=np.float64)
        lo = np.asarray(lows, dtype=np.float64)
        if hi.shape != arr.shape or lo.shape != arr.shape:
            raise ValueError("highs, lows i closes różnej długości")
        if not (np.all(np.isfinite(hi)) and np.all(np.isfinite(lo)) and np.all(lo > 0)):
            raise ValueError("knot nieskończony albo ≤ 0")
        # knot godziny względem poprzedniego zamknięcia, nie mniej niż sam zwrot zamknięcia
        u_all = np.maximum(np.log(hi[1:]) - log_c[:-1], np.maximum(r_all, 0.0))
        d_all = np.minimum(np.log(lo[1:]) - log_c[:-1], np.minimum(r_all, 0.0))
    else:
        u_all = np.maximum(r_all, 0.0)
        d_all = np.minimum(r_all, 0.0)
    if ts_ms is not None:
        ts = np.asarray(ts_ms, dtype=np.int64)
        if ts.shape[0] != arr.shape[0]:
            raise ValueError("ts_ms i closes różnej długości")
        keep = np.diff(ts) == HOUR_MS
        r_all, u_all, d_all = r_all[keep], u_all[keep], d_all[keep]
    return r_all, u_all, d_all


def simulate(  # noqa: PLR0913 (kolumny świec)
    closes: Sequence[float],
    hours: int,
    *,
    seed: int,
    ts_ms: Sequence[int] | None = None,
    highs: Sequence[float] | None = None,
    lows: Sequence[float] | None = None,
) -> FuturePaths:
    """Ścieżki z zamknięć 1 h rosnąco (ostatnie = cena teraz). Z `ts_ms` (początki świec)
    zwroty tylko między kolejnymi godzinami (zwrot przez lukę pominięty); z `highs` i `lows`
    dotknięcie poziomów z knotów świec."""
    if hours not in (24, 168):
        raise ValueError("horyzont 24 h albo 168 h")
    arr = np.asarray(closes, dtype=np.float64)
    if not np.all(np.isfinite(arr)) or np.any(arr <= 0):
        raise ValueError("cena nieskończona albo ≤ 0")
    r_all, u_all, d_all = _hour_moves(arr, ts_ms, highs, lows)
    if r_all.shape[0] < WINDOW_H:
        raise ValueError("za mało świec (30 dni)")
    window = r_all[-WINDOW_H:]
    mean = window.mean()
    window = window - mean
    sd = float(window.std(ddof=1))
    if not sd > 0:
        raise ValueError("zerowa zmienność")
    sigma = ewma_sigma(r_all)
    scale = sigma / sd
    scaled = window * scale
    up_w = (u_all[-WINDOW_H:] - mean) * scale
    down_w = (d_all[-WINDOW_H:] - mean) * scale
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, scaled.shape[0], size=(N_SIMS, hours))
    draws = scaled[pick]
    cum = np.cumsum(draws, axis=1)
    log_paths = np.concatenate([np.zeros((N_SIMS, 1)), cum], axis=1)
    price = float(arr[-1])
    prices = price * np.exp(log_paths)
    step = 1 if hours == 24 else 4  # noqa: PLR2004
    idx = np.arange(0, hours + 1, step)
    q = np.quantile(prices[:, idx], LEVELS, axis=0)
    # najniższa i najwyższa cena w godzinie = poprzednie zamknięcie ścieżki + knot tej godziny
    before = log_paths[:, :-1]
    low = price * np.exp(np.minimum((before + down_w[pick]).min(axis=1), 0.0))
    high = price * np.exp(np.maximum((before + up_w[pick]).max(axis=1), 0.0))
    down = tuple(float((low <= price * (1 - x)).mean()) for x in TOUCH_GRID)
    up = tuple(float((high >= price * (1 + x)).mean()) for x in TOUCH_GRID)
    shown = prices[:N_SHOWN][:, idx]
    return FuturePaths(
        hours=hours,
        step_hours=step,
        price=price,
        sigma_h=sigma,
        steps=tuple(int(i) for i in idx),
        quantiles=tuple(tuple(float(v) for v in row) for row in q),
        paths=tuple(tuple(float(v) for v in row) for row in shown),
        touch_down=down,
        touch_up=up,
    )


@dataclass(frozen=True, slots=True)
class FutureCheck:
    """Sprawdzenie symulacji na prawdziwych świecach (`ml/sygnaly/kalibracja_przyszlosci.py`,
    audyt 14.12.2026, W2; recenzja S24): pokrycie pasm, błąd szans dotknięcia na poziomach do
    5% (tam stoi stop), największe zaniżenie szansy w dół i w górę oraz rzadkie ruchy."""

    period_from: date
    period_to: date
    cases: int
    pairs: int
    coverage_90: float  # odsetek, w którym cena po H była między kwantylami 5 i 95%
    coverage_50: float  # między kwantylami 25 i 75%
    touch_mean_abs_error: float  # średni |przewidziana − zrealizowana| na poziomach do 5%
    down_underestimate_max: float  # największe (zrealizowana − przewidziana), ruch w dół
    up_underestimate_max: float
    rare_predicted: float  # przypadki z przewidzianą szansą < 10%: średnia przewidziana
    rare_realized: float  # … i odsetek, w którym poziom naprawdę został dotknięty


def load_future_check(hours: int) -> FutureCheck:
    text = files("goatcash.signals").joinpath("config/future_check.json").read_text("utf-8")
    doc = cast(dict[str, Any], json.loads(text))
    h = cast(dict[str, Any], doc["horizons"][str(hours)])
    per = cast(dict[str, str], h["period"])
    return FutureCheck(
        period_from=date.fromisoformat(per["from"]),
        period_to=date.fromisoformat(per["to"]),
        cases=int(h["cases"]),
        pairs=int(h["pairs"]),
        coverage_90=float(h["coverage_90"]),
        coverage_50=float(h["coverage_50"]),
        touch_mean_abs_error=float(h["touch_mean_abs_error"]),
        down_underestimate_max=float(h["down_underestimate_max"]),
        up_underestimate_max=float(h["up_underestimate_max"]),
        rare_predicted=float(h["rare_predicted"]),
        rare_realized=float(h["rare_realized"]),
    )
