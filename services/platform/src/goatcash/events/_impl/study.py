"""Event study: nadwyżkowe stopy zwrotu względem modelu rynku (E10a-5, roadmapa E10a pkt 5;
bramka G10a: „event study = ręczne przeliczenie”, zgodność do 1e-9).

Model rynku (MacKinlay 1997): w oknie estymacji przed zdarzeniem zwrot aktywa to
`r_i = α + β·r_m + ε` (MNK na zwrotach logarytmicznych świec o stałym kroku; `r_m`: zwrot
rynku, np. BTC albo indeks). Nadwyżkowa stopa zwrotu w świecy po zdarzeniu to
`AR_t = r_i,t − (α + β·r_m,t)`, a skumulowana po horyzoncie `h` to `CAR(h) = Σ AR_t` dla świec
od chwili zdarzenia do `h`. Okno estymacji kończy się przed świecą zdarzenia (z luką
`gap`), więc samo zdarzenie nie przesuwa α i β; horyzont wymaga pełnych świec (brak świecy
w oknie = brak wyniku zamiast podmiany).

Tylko dane: bez zaglądania w przyszłość poza horyzont (wynik dla `h` zależy wyłącznie od
świec do `t0 + h`).
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Bar:
    """Zamknięcie świecy (początek w ms UTC)."""

    ts_ms: int
    close: float


@dataclass(frozen=True, slots=True)
class MarketModel:
    alpha: float
    beta: float
    n: int  # liczba zwrotów w oknie estymacji
    resid_sd: float  # odchylenie standardowe reszt (z próby, n − 2)


@dataclass(frozen=True, slots=True)
class Study:
    """Wynik dla jednego zdarzenia: model, CAR po horyzontach (None: za mało świec) i surowy
    zwrot aktywa po horyzontach (do porównania „ile już w cenie”)."""

    model: MarketModel
    car: Mapping[int, float | None]
    raw: Mapping[int, float | None]


MIN_ESTIMATION = 30  # mniej zwrotów w oknie estymacji = model niewiarygodny, brak wyniku


def log_returns(bars: Sequence[Bar], step_ms: int) -> dict[int, float]:
    """Zwroty logarytmiczne kolejnych świec (klucz: początek świecy, której zamknięcie kończy
    zwrot); tylko pary oddalone dokładnie o `step_ms` i z dodatnimi cenami."""
    out: dict[int, float] = {}
    for a, b in itertools.pairwise(bars):
        if b.ts_ms - a.ts_ms == step_ms and a.close > 0 and b.close > 0:
            out[b.ts_ms] = math.log(b.close / a.close)
    return out


def fit_market_model(asset: Sequence[float], market: Sequence[float]) -> MarketModel | None:
    """MNK `asset = α + β·market`; None przy za krótkiej albo stałej serii rynku."""
    n = len(asset)
    if n != len(market) or n < MIN_ESTIMATION:
        return None
    mx = math.fsum(market) / n
    my = math.fsum(asset) / n
    sxx = math.fsum((x - mx) ** 2 for x in market)
    if sxx <= 0:
        return None
    sxy = math.fsum((x - mx) * (y - my) for x, y in zip(market, asset, strict=True))
    beta = sxy / sxx
    alpha = my - beta * mx
    sse = math.fsum((y - alpha - beta * x) ** 2 for x, y in zip(market, asset, strict=True))
    return MarketModel(alpha, beta, n, math.sqrt(sse / (n - 2)))


def event_study(  # noqa: PLR0913 (wszystko po nazwie)
    asset: Sequence[Bar],
    market: Sequence[Bar],
    t0_ms: int,
    *,
    step_ms: int,
    horizons_steps: Sequence[int],
    estimation_steps: int,
    gap_steps: int = 1,
) -> Study | None:
    """Event study zdarzenia w chwili `t0_ms` (początek świecy zdarzenia, wyrównany do
    `step_ms`). Okno estymacji: `estimation_steps` zwrotów kończących się `gap_steps` świec
    przed `t0`. Horyzont `h` (w świecach): zwroty świec `t0 … t0 + (h − 1)·step`, czyli od
    zamknięcia świecy przed zdarzeniem do zamknięcia `h` świec później."""
    ra, rm = log_returns(asset, step_ms), log_returns(market, step_ms)
    end = t0_ms - gap_steps * step_ms  # ostatni zwrot okna estymacji kończy się przed `end`
    keys = [end - k * step_ms for k in range(estimation_steps, 0, -1)]
    est = [(ra[k], rm[k]) for k in keys if k in ra and k in rm]
    model = fit_market_model([a for a, _ in est], [m for _, m in est])
    if model is None:
        return None
    car: dict[int, float | None] = {}
    raw: dict[int, float | None] = {}
    for h in horizons_steps:
        window = [t0_ms + k * step_ms for k in range(h)]
        if all(k in ra and k in rm for k in window):
            car[h] = math.fsum(ra[k] - (model.alpha + model.beta * rm[k]) for k in window)
            raw[h] = math.fsum(ra[k] for k in window)
        else:
            car[h], raw[h] = None, None
    return Study(model, car, raw)
