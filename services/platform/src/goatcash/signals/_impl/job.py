"""Zadanie sygnałów w workerze (ADR-0011, E19a, pkt 8; decyzje S9, S10).

Co godzinę (w pętli procesu worker, obok Evaluatora E7):
1. rozlicza nierozliczone sygnały: stan liczony od nowa z planu i wszystkich zamkniętych
   świec 1 h od `as_of` (`settle`), zapis tylko przy zmianie;
2. dla typów, które strażnik przewagi dopuszcza (status z `types.json` i z rozliczeń na
   żywo, `SignalType.live_status`), liczy pewność modelu typu dla każdej pary, buduje plany
   (`make_plan`: pewność ≥ 0,60 i oczekiwany wynik > 0), wybiera (`select`: jedna transakcja
   na parę, najwyżej 3 w tym samym kierunku) i zapisuje przed faktem.

Bez włączonych typów (stan po S0) krok 2 nic nie robi: strona pokazuje „Brak sygnału”.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Protocol

import numpy as np

from goatcash.signals._impl.barriers import HOUR_MS, VOL_WINDOW, hourly_sigma
from goatcash.signals._impl.catalog import SignalType, TypesConfig
from goatcash.signals._impl.governor import Status
from goatcash.signals._impl.plan import Plan, make_plan, select
from goatcash.signals._impl.settle import CLOSED, STALE_MS, expire, settle
from goatcash.signals._impl.store import SignalStore, StoredSignal, from_plan

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Market:
    """Cena zamknięcia i σ 1 h pary w chwili decyzji."""

    price: float
    sigma_h: float


class Predictor(Protocol):
    """Pewność modelu typu dla par w chwili `as_of_ms` (klucz: para `BASE/QUOTE`)."""

    def confidences(self, t: SignalType, as_of_ms: int) -> Mapping[str, float]: ...

    def market(self, as_of_ms: int) -> Mapping[str, Market]: ...


@dataclass
class RunResult:
    settled: int = 0
    unchanged: int = 0
    candidates: int = 0
    written: int = 0
    statuses: dict[str, str] = field(default_factory=lambda: {})
    # sygnały nowe i ze zmienionym stanem (powiadomienia E19c)
    changed: list[StoredSignal] = field(default_factory=lambda: [])


def market_from_closes(
    closes: Sequence[float], ts_ms: Sequence[int] | None = None
) -> Market | None:
    """Ostatnie zamknięcie i σ zwrotów 1 h z `VOL_WINDOW` ostatnich zwrotów (jak etykieta).
    Z `ts_ms` (początki świec): luka w oknie σ = brak rynku, bo zwrot przez lukę to kilka godzin
    liczonych jako jedna, a etykieta i trening liczą σ tylko na ciągłych świecach (audyt D6)."""
    if len(closes) < VOL_WINDOW + 1:
        return None
    if ts_ms is not None:
        ts = np.asarray(ts_ms[-(VOL_WINDOW + 1) :], dtype=np.int64)
        if len(ts_ms) != len(closes) or not np.all(np.diff(ts) == HOUR_MS):
            return None
    arr = np.asarray(closes[-(VOL_WINDOW + 1) :], dtype=np.float64)
    if not np.all(np.isfinite(arr)) or np.any(arr <= 0):
        return None
    sigma = float(hourly_sigma(arr)[-1])
    if not math.isfinite(sigma) or sigma <= 0:
        return None
    return Market(float(arr[-1]), sigma)


class SignalJob:
    def __init__(
        self,
        store: SignalStore,
        types: TypesConfig,
        predictor: Predictor | None,
        *,
        quote: str,
    ) -> None:
        self.store = store
        self.types = types
        self.predictor = predictor
        self.quote = quote

    def settle_all(self, now_ms: int, changed: list[StoredSignal] | None = None) -> tuple[int, int]:
        settled = unchanged = 0
        for s in self.store.unsettled():
            bars = self.store.bars(s.asset, s.quote, s.as_of_ms, now_ms)
            pos = settle(s.initial(), bars)
            if pos.status not in CLOSED and now_ms >= s.close_by_ms + STALE_MS:
                pos = expire(pos, bars)  # luka w świecach: rozliczenie z tego, co jest
            new = s.with_position(pos)
            if new != s:
                self.store.update(new)
                settled += 1
                if changed is not None:
                    changed.append(new)
            else:
                unchanged += 1
        return settled, unchanged

    def statuses(self) -> dict[tuple[str, str], Status]:
        return {
            (t.key, t.side): t.live_status(self.store.settled_of(t.key, t.side))
            for t in self.types.types
        }

    def candidates(self, as_of_ms: int, statuses: Mapping[tuple[str, str], Status]) -> list[Plan]:
        if self.predictor is None:
            return []
        enabled = [t for t in self.types.types if statuses[(t.key, t.side)] is not Status.DISABLED]
        if not enabled:
            return []
        markets = self.predictor.market(as_of_ms)
        plans: list[Plan] = []
        for t in enabled:
            for pair, p in self.predictor.confidences(t, as_of_ms).items():
                m = markets.get(pair)
                if m is None:
                    continue
                plan = make_plan(
                    pair,
                    t.side,
                    t.spec,
                    as_of_ms=as_of_ms,
                    price=m.price,
                    sigma_h=m.sigma_h,
                    confidence=p,
                )
                if isinstance(plan, Plan):
                    plans.append(plan)
        return plans

    def run(self, now_ms: int) -> RunResult:
        """Krok workera; `now_ms` = teraz. Chwila decyzji = ostatnia pełna godzina."""
        as_of_ms = now_ms // HOUR_MS * HOUR_MS
        res = RunResult()
        res.settled, res.unchanged = self.settle_all(now_ms, res.changed)
        statuses = self.statuses()
        res.statuses = {f"{k}_{s}": v.value for (k, s), v in statuses.items()}
        plans = self.candidates(as_of_ms, statuses)
        res.candidates = len(plans)
        open_now = self.store.unsettled()
        busy = [f"{s.asset}/{s.quote}" for s in open_now]
        for plan in select(plans, busy, [s.side for s in open_now]):
            t = self.types.find(plan.spec.key, plan.side)
            assert t is not None  # noqa: S101 (plan pochodzi z typu z konfiguracji)
            assert t.model is not None  # noqa: S101 (włączony typ ma model)
            stored = from_plan(
                plan,
                quote=self.quote,
                model_version=t.model.artifact_id,
                type_status=statuses[(t.key, t.side)].value,
                now_ms=now_ms,
            )
            if self.store.insert(stored, now_ms=now_ms):
                res.written += 1
                res.changed.append(stored)
        return res
