"""Metryki backtestu (roadmapa E11, ścieżka pracy, punkt 4).

Definicje (decyzja asystenta, zgoda ogólna właściciela 04.12.2026; karta E11, D6;
`docs/praca/metody.md`, sekcja 7):

- zwroty okresowe r_i = E_i / E_{i−1} − 1 z krzywej kapitału co świecę 1 h (pierwszy punkt:
  kapitał początkowy w chwili początku testu);
- annualizacja: 8760 okresów 1 h w roku (rynek działa 24/7), stopa wolna od ryzyka 0;
- zwrot całkowity E_N / E_0 − 1; CAGR (E_N / E_0)^(1/lata) − 1, lata = godziny testu / 8760
  (None dla testu krótszego niż 30 dni);
- zmienność = odchylenie standardowe próby (n − 1) zwrotów · √8760;
- Sharpe = średnia zwrotów / odchylenie standardowe próby · √8760 (konwencja empyrical);
- Sortino = średnia zwrotów / √(średnia min(r, 0)²) · √8760 (odchylenie w dół jak w empyrical);
- maks. obsunięcie = min_t (E_t / max_{s ≤ t} E_s − 1); czas trwania = najdłuższy okres od
  szczytu do pierwszego powrotu kapitału do tego szczytu (albo do końca testu);
- trafność = udział zamkniętych transakcji z zyskiem netto > 0 (po kosztach); profit factor =
  suma zysków / |suma strat| (null bez strat);
- ekspozycja = udział świec testu z otwartą pozycją po wypełnieniach na otwarciu świecy.

Wartość nieokreślona (np. Sharpe przy zerowej zmienności, trafność bez transakcji) = None.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from goatcash.marketdata.api import HOUR_MS

PERIODS_PER_YEAR = 8760
CAGR_MIN_HOURS = 30 * 24


@dataclass(frozen=True, slots=True)
class Metrics:
    total_return: float
    cagr: float | None
    volatility: float | None
    sharpe: float | None
    sortino: float | None
    max_drawdown: float
    max_drawdown_duration_hours: int
    win_rate: float | None
    profit_factor: float | None
    exposure: float
    trades: int


def period_returns(equity: Sequence[float]) -> list[float]:
    """Zwroty okresowe; po kapitale 0 (likwidacja pozycji krótkiej, potem bez handlu) zwrot 0."""
    return [
        equity[i] / equity[i - 1] - 1.0 if equity[i - 1] > 0 else 0.0 for i in range(1, len(equity))
    ]


def _mean(xs: Sequence[float]) -> float:
    return math.fsum(xs) / len(xs)


def _stdev(xs: Sequence[float]) -> float | None:
    if len(xs) < 2:  # noqa: PLR2004 (odchylenie próby wymaga dwóch wartości)
        return None
    m = _mean(xs)
    return math.sqrt(math.fsum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def total_return(equity: Sequence[float]) -> float:  # kapitał początkowy > 0 (run_backtest)
    return equity[-1] / equity[0] - 1.0


def cagr(equity: Sequence[float], hours: int) -> float | None:
    """None dla testu krótszego niż 30 dni (przeliczenie krótkiego okresu na rok daje liczby
    bez znaczenia, np. +10% w 2 h → ~10^207%) i gdy wynik nie mieści się w float."""
    if hours < CAGR_MIN_HOURS:
        return None
    ratio = equity[-1] / equity[0]
    if ratio <= 0:
        return -1.0
    try:
        return ratio ** (PERIODS_PER_YEAR / hours) - 1.0
    except OverflowError:
        return None


def volatility(returns: Sequence[float]) -> float | None:
    sd = _stdev(returns)
    return None if sd is None else sd * math.sqrt(PERIODS_PER_YEAR)


def sharpe(returns: Sequence[float]) -> float | None:
    sd = _stdev(returns)
    if sd is None or sd == 0:
        return None
    return _mean(returns) / sd * math.sqrt(PERIODS_PER_YEAR)


def sortino(returns: Sequence[float]) -> float | None:
    if not returns:
        return None
    downside = math.sqrt(math.fsum(min(r, 0.0) ** 2 for r in returns) / len(returns))
    if downside == 0:
        return None
    return _mean(returns) / downside * math.sqrt(PERIODS_PER_YEAR)


def drawdowns(equity: Sequence[float]) -> list[float]:
    """Obsunięcie w każdym punkcie: E_t / max_{s ≤ t} E_s − 1 (≤ 0)."""
    out: list[float] = []
    peak = -math.inf
    for e in equity:
        peak = max(peak, e)
        out.append(e / peak - 1.0 if peak > 0 else 0.0)
    return out


def max_drawdown(times_ms: Sequence[int], equity: Sequence[float]) -> tuple[float, int]:
    """(maks. obsunięcie, najdłuższy czas trwania obsunięcia w godzinach)."""
    worst = 0.0
    longest = 0
    peak = equity[0]
    peak_t = times_ms[0]
    under = False  # kapitał poniżej ostatniego szczytu
    for t, e in zip(times_ms, equity, strict=True):
        if e >= peak:
            if under:
                longest = max(longest, t - peak_t)
            under = False
            peak, peak_t = e, t
        else:
            under = True
            worst = min(worst, e / peak - 1.0)
    if under:
        longest = max(longest, times_ms[-1] - peak_t)
    return worst, longest // HOUR_MS


def win_rate(pnls: Sequence[float]) -> float | None:
    return None if not pnls else sum(1 for p in pnls if p > 0) / len(pnls)


def profit_factor(pnls: Sequence[float]) -> float | None:
    gains = math.fsum(p for p in pnls if p > 0)
    losses = -math.fsum(p for p in pnls if p < 0)
    return None if losses == 0 else gains / losses


def compute(
    times_ms: Sequence[int],
    equity: Sequence[float],
    pnls: Sequence[float],
    *,
    exposure: float,
) -> Metrics:
    r = period_returns(equity)
    dd, dd_hours = max_drawdown(times_ms, equity)
    return Metrics(
        total_return=total_return(equity),
        cagr=cagr(equity, (times_ms[-1] - times_ms[0]) // HOUR_MS),
        volatility=volatility(r),
        sharpe=sharpe(r),
        sortino=sortino(r),
        max_drawdown=dd,
        max_drawdown_duration_hours=dd_hours,
        win_rate=win_rate(pnls),
        profit_factor=profit_factor(pnls),
        exposure=exposure,
        trades=len(pnls),
    )
