"""Forecast Ledger i Evaluator (roadmapa E7, zakres w ścieżce pracy 4).

1. **Zapis przed faktem:** prognoza trafia do Ledgera ze skrótem SHA-256 treści dowodu
   (`content_hash`) i chwilą zapisu `recorded_at`. Ledger odrzuca zapis po końcu horyzontu
   (`recorded_at ≥ as_of + horyzont`) i drugi zapis tego samego klucza (agent, wersja, aktyw,
   horyzont, as_of) z inną treścią; ten sam zapis drugi raz jest bez skutku (idempotencja).
2. **Rozliczenie po horyzoncie:** wynik y = 1, gdy zwrot logarytmiczny ceny referencyjnej
   od `as_of` do `as_of + 24 h` jest dodatni (r > 0), inaczej 0; rozliczenie tylko po końcu
   horyzontu i tylko przy znanych obu cenach (brak ceny = prognoza nierozliczalna, osobno
   liczona, nigdy pomijana po cichu). Przed rozliczeniem Evaluator sprawdza, że skrót treści
   się nie zmienił.
3. **Metryki pojedynczej prognozy:** Brier (p − y)², log-loss −[y ln p + (1 − y) ln(1 − p)]
   z p obciętym do [ε, 1 − ε], ε = 1e−15 (dokładnie: −ln max(p, ε), −ln max(1 − p, ε)),
   pinball (średnia straty kwantylowej pięciu kwantyli), trafienie przedziałów q05–q95
   (nominalnie 90%) i q25–q75 (50%).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Literal

HORIZON_MS: Mapping[str, int] = {
    "1h": 3_600_000,
    "4h": 4 * 3_600_000,
    "1d": 24 * 3_600_000,
    "7d": 7 * 24 * 3_600_000,
}
QUANTILE_LEVELS: tuple[float, ...] = (0.05, 0.25, 0.50, 0.75, 0.95)
LOG_LOSS_EPS = 1e-15
Source = Literal["live", "walk_forward"]


class LedgerError(ValueError):
    """Zapis albo rozliczenie łamiące zasady Ledgera (po fakcie, zmieniona treść)."""


@dataclass(frozen=True, slots=True)
class ForecastKey:
    agent: str
    agent_version: str
    asset: str
    horizon: str
    as_of_ms: int


@dataclass(frozen=True, slots=True)
class Forecast:
    """Prognoza zapisana w Ledgerze (treść jako skrót, liczby potrzebne do rozliczenia)."""

    key: ForecastKey
    content_hash: str
    recorded_at_ms: int
    p_up: float | None
    quantiles: tuple[float, float, float, float, float] | None
    regime: str  # reżim w chwili prognozy (agent Reżim), "unknown", gdy nieznany
    source: Source

    @property
    def due_ms(self) -> int:
        return self.key.as_of_ms + HORIZON_MS[self.key.horizon]


@dataclass(frozen=True, slots=True)
class Settlement:
    forecast: Forecast
    realized_return: float
    outcome_up: bool
    brier: float | None
    log_loss: float | None
    pinball: float | None
    covered_90: bool | None
    covered_50: bool | None


def brier(p: float, y: int) -> float:
    return (p - y) ** 2


def log_loss(p: float, y: int) -> float:
    """−ln p (wzrost) albo −ln(1 − p) (brak wzrostu), z prawdopodobieństwem obciętym do ε.

    Odpowiada obcięciu p do [ε, 1 − ε] w arytmetyce dokładnej; 1 − p liczone wprost jest
    dokładne dla p ≥ 0,5 (lemat Sterbenza), więc nie tracimy cyfr przy p bliskim 1, jak przy
    obcięciu do float(1 − ε) (wykryte testem 200 prognoz referencyjnych).
    """
    return -math.log(max(p, LOG_LOSS_EPS)) if y == 1 else -math.log(max(1.0 - p, LOG_LOSS_EPS))


def pinball(quantiles: Iterable[float], r: float) -> float:
    """Średnia strata kwantylowa L_τ(r, q) = max(τ (r − q), (τ − 1)(r − q)) pięciu kwantyli."""
    losses = [
        max(tau * (r - q), (tau - 1.0) * (r - q))
        for tau, q in zip(QUANTILE_LEVELS, quantiles, strict=True)
    ]
    return math.fsum(losses) / len(losses)


def settle(forecast: Forecast, realized_return: float) -> Settlement:
    if not math.isfinite(realized_return):
        raise LedgerError("zwrot nieskończony albo nieznany")
    y = 1 if realized_return > 0 else 0
    p = forecast.p_up
    q = forecast.quantiles
    return Settlement(
        forecast=forecast,
        realized_return=realized_return,
        outcome_up=bool(y),
        brier=None if p is None else brier(p, y),
        log_loss=None if p is None else log_loss(p, y),
        pinball=None if q is None else pinball(q, realized_return),
        covered_90=None if q is None else q[0] <= realized_return <= q[4],
        covered_50=None if q is None else q[1] <= realized_return <= q[3],
    )


@dataclass
class Ledger:
    """Ledger w pamięci (E7 PR 1; zapis w Postgresie w PR 2 ma te same zasady)."""

    forecasts: dict[ForecastKey, Forecast] = field(default_factory=dict[ForecastKey, Forecast])
    settlements: dict[ForecastKey, Settlement] = field(
        default_factory=dict[ForecastKey, Settlement]
    )
    unsettleable: dict[ForecastKey, str] = field(default_factory=dict[ForecastKey, str])

    def record(self, forecast: Forecast) -> Forecast:
        if forecast.recorded_at_ms >= forecast.due_ms:
            raise LedgerError(f"{forecast.key}: zapis po końcu horyzontu (po fakcie)")
        if forecast.p_up is None and forecast.quantiles is None:
            raise LedgerError(f"{forecast.key}: prognoza bez p_up i bez kwantyli")
        existing = self.forecasts.get(forecast.key)
        if existing is not None:
            if existing.content_hash != forecast.content_hash:
                raise LedgerError(f"{forecast.key}: ten sam klucz, inna treść prognozy")
            return existing
        self.forecasts[forecast.key] = forecast
        return forecast

    def due(self, now_ms: int) -> list[Forecast]:
        """Prognozy po końcu horyzontu, jeszcze nierozliczone."""
        return sorted(
            (
                f
                for k, f in self.forecasts.items()
                if f.due_ms <= now_ms and k not in self.settlements and k not in self.unsettleable
            ),
            key=lambda f: (f.key.as_of_ms, f.key.agent, f.key.asset),
        )

    def settle_due(
        self,
        now_ms: int,
        realized: Mapping[tuple[str, int, int], float],
        content_hashes: Mapping[ForecastKey, str] | None = None,
    ) -> list[Settlement]:
        """Rozlicza prognozy po horyzoncie zwrotami `realized[(asset, as_of, due)]`.

        `content_hashes`: skróty treści dowodów odczytane w chwili rozliczenia (np. z tabeli
        dowodów); różnica względem zapisu = błąd (treść zmieniona po zapisie).
        """
        done: list[Settlement] = []
        for f in self.due(now_ms):
            if content_hashes is not None and content_hashes.get(f.key) != f.content_hash:
                raise LedgerError(f"{f.key}: treść dowodu zmieniona po zapisie prognozy")
            r = realized.get((f.key.asset, f.key.as_of_ms, f.due_ms))
            if r is None or not math.isfinite(r):
                self.unsettleable[f.key] = "brak ceny w as_of albo w as_of + horyzont"
                continue
            s = settle(f, r)
            self.settlements[f.key] = s
            done.append(s)
        return done
