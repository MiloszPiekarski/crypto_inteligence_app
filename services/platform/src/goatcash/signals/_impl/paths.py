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
  w horyzoncie ≤ cena · (1 − x) albo najwyższa ≥ cena · (1 + x)) dla siatki `TOUCH_GRID`.

Funkcja jest czysta (wejście: zamknięcia rosnąco), wartości referencyjne liczy test.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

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


def simulate(
    closes: Sequence[float], hours: int, *, seed: int, ts_ms: Sequence[int] | None = None
) -> FuturePaths:
    """Ścieżki z zamknięć 1 h rosnąco (ostatnie = cena teraz). Z `ts_ms` (początki świec)
    zwroty tylko między kolejnymi godzinami (zwrot przez lukę pominięty)."""
    if hours not in (24, 168):
        raise ValueError("horyzont 24 h albo 168 h")
    arr = np.asarray(closes, dtype=np.float64)
    if not np.all(np.isfinite(arr)) or np.any(arr <= 0):
        raise ValueError("cena nieskończona albo ≤ 0")
    r_all = np.diff(np.log(arr))
    if ts_ms is not None:
        ts = np.asarray(ts_ms, dtype=np.int64)
        if ts.shape[0] != arr.shape[0]:
            raise ValueError("ts_ms i closes różnej długości")
        r_all = r_all[np.diff(ts) == HOUR_MS]
    if r_all.shape[0] < WINDOW_H:
        raise ValueError("za mało świec (30 dni)")
    window = r_all[-WINDOW_H:]
    window = window - window.mean()
    sd = float(window.std(ddof=1))
    if not sd > 0:
        raise ValueError("zerowa zmienność")
    sigma = ewma_sigma(r_all)
    scaled = window * (sigma / sd)
    rng = np.random.default_rng(seed)
    draws = scaled[rng.integers(0, scaled.shape[0], size=(N_SIMS, hours))]
    log_paths = np.concatenate([np.zeros((N_SIMS, 1)), np.cumsum(draws, axis=1)], axis=1)
    price = float(arr[-1])
    prices = price * np.exp(log_paths)
    step = 1 if hours == 24 else 4  # noqa: PLR2004
    idx = np.arange(0, hours + 1, step)
    q = np.quantile(prices[:, idx], LEVELS, axis=0)
    low = prices.min(axis=1)
    high = prices.max(axis=1)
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
