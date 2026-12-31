"""Model fazy reakcji i jego ocena walk-forward (E10a-6; roadmapa E10a pkt 6 i test „Jakość
prognoz reakcji”: Brier lepszy od punktu odniesienia „średni ruch danego typu”, ECE ≤ 0,05,
inaczej agent publikuje tylko rozkład odpowiedników, bez kierunku).

Pytanie modelu: czy po szoku (ruch w pierwszym oknie po zdarzeniu) dominuje **kontynuacja**
(dalszy ruch w tę samą stronę w oknie dryfu), czy **odbicie**. Dla typu zdarzenia model zlicza
rozstrzygnięte wcześniej zdarzenia: `P(kontynuacja | typ) = (k + 1) / (n + 2)` (Beta(1, 1)),
z osobnymi licznikami dla szoku większego i mniejszego niż typowy dla typu (przereagowanie
częściej kończy się odbiciem). Punkt odniesienia: odsetek kontynuacji całego typu bez
podziału („średni ruch typu”).

Walk-forward bez wycieku: prognoza dla zdarzenia `i` korzysta tylko ze zdarzeń, których okno
dryfu zakończyło się przed chwilą prognozy (`resolved_ms ≤ ts_i + shock_ms`).
"""

from __future__ import annotations

import statistics
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Outcome:
    ts_ms: int  # chwila zdarzenia
    kind: str
    shock: float  # ruch (CAR) w oknie szoku
    drift: float  # ruch w oknie dryfu po szoku
    resolved_ms: int  # koniec okna dryfu (od tej chwili wynik jest znany)
    shock_ms: int  # długość okna szoku (prognoza powstaje po nim)

    @property
    def continued(self) -> bool:
        return self.shock != 0 and (self.shock > 0) == (self.drift > 0) and self.drift != 0


@dataclass(frozen=True, slots=True)
class Forecast:
    ts_ms: int
    p_model: float
    p_baseline: float
    actual: bool


def _rate(k: int, n: int) -> float:
    return (k + 1) / (n + 2)


MIN_HISTORY = 10
# Najmniej prognoz w ocenie walk-forward, żeby publikować kierunek (decyzja asystenta, zgoda
# ogólna właściciela 16.12.2026): przy 10 koszykach ECE to średnio 10 prognoz na koszyk.
MIN_EVALUATED = 100


def continuation(  # noqa: PLR0913 (wszystko po nazwie)
    history: Sequence[Outcome],
    *,
    kind: str,
    shock: float,
    now_ms: int,
    min_history: int = MIN_HISTORY,
    exclude: Outcome | None = None,
) -> tuple[float, float] | None:
    """`(P(kontynuacja) modelu, P(kontynuacja) punktu odniesienia)` dla szoku `shock`
    zdarzenia typu `kind` w chwili `now_ms` (po oknie szoku), tylko ze zdarzeń
    rozstrzygniętych do `now_ms`; None przy mniej niż `min_history` takich zdarzeniach."""
    past = [p for p in history if p.kind == kind and p.resolved_ms <= now_ms and p is not exclude]
    if len(past) < min_history:
        return None
    typical = statistics.median(abs(p.shock) for p in past)
    big = abs(shock) > typical
    same = [p for p in past if (abs(p.shock) > typical) == big]
    p_model = _rate(sum(p.continued for p in same), len(same))
    p_base = _rate(sum(p.continued for p in past), len(past))
    return p_model, p_base


def walk_forward(outcomes: Sequence[Outcome], min_history: int = MIN_HISTORY) -> list[Forecast]:
    """Prognozy po kolei w czasie; zdarzenie bez `min_history` rozstrzygniętych wcześniej
    zdarzeń tego typu nie dostaje prognozy (agent pokazuje wtedy tylko rozkład)."""
    ordered = sorted(outcomes, key=lambda o: o.ts_ms)
    out: list[Forecast] = []
    for o in ordered:
        p = continuation(
            ordered,
            kind=o.kind,
            shock=o.shock,
            now_ms=o.ts_ms + o.shock_ms,
            min_history=min_history,
            exclude=o,
        )
        if p is not None:
            out.append(Forecast(o.ts_ms, p[0], p[1], o.continued))
    return out


def brier(probs: Sequence[float], actual: Sequence[bool]) -> float:
    return statistics.fmean((p - float(a)) ** 2 for p, a in zip(probs, actual, strict=True))


def ece(probs: Sequence[float], actual: Sequence[bool], bins: int = 10) -> float:
    """Oczekiwany błąd kalibracji: średnia ważona |średnia prognoza − częstość| w koszykach
    o równej szerokości."""
    n = len(probs)
    total = 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, p in enumerate(probs) if lo <= p < hi or (b == bins - 1 and p == 1.0)]
        if idx:
            mean_p = statistics.fmean(probs[i] for i in idx)
            freq = statistics.fmean(float(actual[i]) for i in idx)
            total += len(idx) / n * abs(mean_p - freq)
    return total


@dataclass(frozen=True, slots=True)
class Evaluation:
    n: int
    brier_model: float
    brier_baseline: float
    ece_model: float

    @property
    def publish_direction(self) -> bool:
        """Kierunek tylko przy co najmniej `MIN_EVALUATED` prognozach walk-forward, przewadze
        nad punktem odniesienia i ECE ≤ 0,05 (przy kilku prognozach ECE i Brier nic nie
        mówią)."""
        return (
            self.n >= MIN_EVALUATED
            and self.brier_model < self.brier_baseline
            and self.ece_model <= 0.05  # noqa: PLR2004
        )


def evaluate(forecasts: Sequence[Forecast]) -> Evaluation | None:
    if not forecasts:
        return None
    actual = [f.actual for f in forecasts]
    model = [f.p_model for f in forecasts]
    return Evaluation(
        n=len(forecasts),
        brier_model=brier(model, actual),
        brier_baseline=brier([f.p_baseline for f in forecasts], actual),
        ece_model=ece(model, actual),
    )
