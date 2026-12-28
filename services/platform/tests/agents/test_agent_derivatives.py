"""Agent Derivatives i dane derywatów (bramka G7; karta E7, punkt 3: funding, OI, przegrzanie).

- wyrównanie do siatki godzin bez zaglądania w przyszłość (punkt z chwilą po as_of i za stary
  punkt nie są widoczne), średnia fundingu giełd i suma OI według reguł modułu;
- odczyt przyrostowy: punkt dopisany później z wcześniejszą chwilą (w zapasie 2 dni) trafia
  do pamięci, historia starsza niż okno odpada;
- z-score kroczący = przeliczenie ręczne;
- właściwość: gdy po wysokim fundingu cena zwykle spada, przy wysokim fundingu p_up < 0,5;
  przegrzanie longów przy skrajnym fundingu, rosnącym OI i rosnącej cenie;
- point-in-time: dowód z panelu obciętego do t = dowód z danych do t.
"""

from __future__ import annotations

import math
import random

import numpy as np
import pytest
from ag_helpers import (
    BTC,
    T0,
    H,
    bars_from_returns,
    check_evidence,
    panel_at,
    same_content,
    source,
    spec,
)

from goatcash.agents.api import (
    DerivativesAgent,
    DerivativesCache,
    InMemoryDerivativesSource,
    InsufficientDataError,
    Panel,
    align_last,
    attach_derivatives,
    pair_series,
    rolling_zscore,
)
from goatcash.features.api import RefBar

DAY = 24 * H


def test_align_last_point_in_time_and_age() -> None:
    """Punkt z chwilą ts jest widoczny od wiersza as_of ≥ ts + 1 h (dostępność w bazie,
    ta sama reguła na żywo i w walk-forward); wiek liczony od tej granicy."""
    first = T0
    pts = [(T0 + 2 * H, 1.0), (T0 + 2 * H + 1, 2.0), (T0 + 20 * H, 3.0)]
    out = align_last(pts, first, 24, 9 * H)
    assert math.isnan(out[0])
    assert math.isnan(out[2])  # punkt z chwili as_of jeszcze niewidoczny
    assert out[3] == 1.0  # godzinę później jest
    assert out[4] == 2.0  # punkt 1 ms po T0 + 2 h widoczny od wiersza 4
    assert out[12] == 2.0
    assert math.isnan(out[13])  # granica T0 + 12 h: ostatni punkt sprzed > 9 h
    assert math.isnan(out[20])
    assert out[21] == 3.0


def _cache(
    rows: dict[tuple[str, str, str, str], list[tuple[int, float]]], now: int
) -> DerivativesCache:
    cache = DerivativesCache(InMemoryDerivativesSource(rows), "USDT")
    cache.refresh(now)
    return cache


def test_pair_series_average_and_sum_rules() -> None:
    now = T0 + 10 * H
    rows = {
        ("funding_rates", "okx", "BTC", "USDT"): [(T0, 0.001)],
        ("funding_rates", "bybit", "BTC", "USDT"): [(T0, 0.003), (T0 + 8 * H, 0.005)],
        ("open_interest", "okx", "BTC", "USDT"): [(T0 + k * H, 100.0) for k in range(5)],
        ("open_interest", "bybit", "BTC", "USDT"): [(T0 + k * H, 50.0) for k in range(10)],
    }
    funding, oi = pair_series(_cache(rows, now), "BTC", T0, 10)
    assert math.isnan(funding[0])  # dostępność po 1 h
    assert funding[1] == pytest.approx(0.002)
    assert funding[9] == pytest.approx((0.001 + 0.005) / 2)
    assert oi[5] == 150.0
    assert math.isnan(oi[8])  # OKX bez punktu w 2 h: suma byłaby z jednej giełdy
    only_bybit = {k: v for k, v in rows.items() if k[1] == "bybit"}
    _, oi2 = pair_series(_cache(only_bybit, now), "BTC", T0, 10)
    assert oi2[8] == 50.0  # OKX bez historii: suma z jednej giełdy


class _MutableSource:
    """Źródło, którego punkty test zmienia między odczytami (dopisane później)."""

    def __init__(self, rows: dict[tuple[str, str, str, str], list[tuple[int, float]]]) -> None:
        self.rows = rows

    def since(
        self, table: str, quote: str, exchange: str, since_ms: int
    ) -> dict[str, list[tuple[int, float]]]:
        return InMemoryDerivativesSource(self.rows).since(table, quote, exchange, since_ms)


def test_cache_incremental_with_late_point_and_window() -> None:
    rows: dict[tuple[str, str, str, str], list[tuple[int, float]]] = {
        ("funding_rates", "okx", "ETH", "USDT"): [(T0 + 100 * DAY, 0.001)],
    }
    src = _MutableSource(rows)
    cache = DerivativesCache(src, "USDT", lookback_days={"funding_rates": 30, "open_interest": 0})
    cache.refresh(T0 + 101 * DAY)
    assert cache.points("funding_rates", "okx", "ETH") == [(T0 + 100 * DAY, 0.001)]
    # punkt zapisany później z chwilą sprzed ostatniego odczytu (w zapasie 2 dni)
    src.rows[("funding_rates", "okx", "ETH", "USDT")] = sorted(
        [(T0 + 99 * DAY, 0.002), (T0 + 100 * DAY, 0.001), (T0 + 102 * DAY, 0.003)]
    )
    cache.refresh(T0 + 103 * DAY)
    assert [p[1] for p in cache.points("funding_rates", "okx", "ETH")] == [0.002, 0.001, 0.003]
    assert cache.points("open_interest", "okx", "ETH") == []  # tabela pominięta
    cache.refresh(T0 + 135 * DAY)  # okno 30 dni: stare punkty odpadają przy odczycie pary
    src.rows[("funding_rates", "okx", "ETH", "USDT")].append((T0 + 134 * DAY, 0.004))
    cache.refresh(T0 + 135 * DAY)
    assert [p[1] for p in cache.points("funding_rates", "okx", "ETH")] == [0.004]


def test_rolling_zscore_equals_hand_formula() -> None:
    rng = np.random.default_rng(3)
    x = rng.normal(0.0, 1.0, 300)
    x[[5, 50, 51, 200]] = math.nan
    z = rolling_zscore(x, 40, 20)
    for i in range(300):
        w = x[max(0, i - 39) : i + 1]
        w = w[np.isfinite(w)]
        if not math.isfinite(x[i]) or w.shape[0] < 20:
            assert math.isnan(z[i])
            continue
        assert z[i] == pytest.approx((x[i] - w.mean()) / w.std(), abs=1e-9)


N = 24 * 200


def _market(
    seed: int, *, hot_tail: bool
) -> tuple[list[RefBar], dict[tuple[str, str, str, str], list[tuple[int, float]]]]:
    """Funding co 8 h; okresy wysokiego fundingu (co 10 dni po 2 dni), po których cena spada."""
    rng = random.Random(seed)
    returns: list[float] = []
    funding: list[tuple[int, float]] = []
    for i in range(N):
        day = i // 24
        hot = day % 10 in {3, 4} or (hot_tail and i >= N - 24)
        if i % 8 == 0:
            funding.append(
                (
                    T0 + (i + 1) * H,
                    (0.003 if hot_tail and i >= N - 24 else 0.0015 if hot else 0.0001)
                    + rng.gauss(0, 0.00003),
                )
            )
        drift = -0.002 if hot else 0.0003
        returns.append(rng.gauss(drift, 0.004))
    if hot_tail:
        for k in range(N - 24, N):
            returns[k] = abs(returns[k]) * 0.3  # cena rośnie przy skrajnym fundingu
    bars = bars_from_returns(returns, seed=seed, wick=0.001)
    oi = [(T0 + (i + 1) * H, 1000.0 + i) for i in range(N - 30, N)]
    rows = {
        ("funding_rates", "okx", "BTC", "USDT"): funding,
        ("open_interest", "okx", "BTC", "USDT"): oi,
    }
    return bars, rows


def _evidence(
    bars: list[RefBar], rows: dict[tuple[str, str, str, str], list[tuple[int, float]]], t: int
):
    panel = panel_at(source({BTC: bars}), t, [BTC])
    cache = DerivativesCache(
        InMemoryDerivativesSource(rows), "USDT", {"funding_rates": 400, "open_interest": 3}
    )
    cache.refresh(t)
    return check_evidence(
        DerivativesAgent(spec("derivatives")).evaluate(attach_derivatives(panel, cache), BTC)
    )


@pytest.mark.parametrize("seed", range(5))
def test_high_funding_bucket_predicts_down_and_overheat(seed: int) -> None:
    bars, rows = _market(seed, hot_tail=True)
    ev = _evidence(bars, rows, T0 + N * H)
    assert ev.facts["bucket"] == "high"
    assert ev.p_up is not None
    assert ev.p_up < 0.5
    assert ev.facts["overheat"] == "longs"
    assert float(ev.facts["oi_change_24h"]) > 0


def test_no_funding_no_evidence() -> None:
    bars, _ = _market(1, hot_tail=False)
    panel = panel_at(source({BTC: bars}), T0 + N * H, [BTC])
    with pytest.raises(InsufficientDataError):
        DerivativesAgent(spec("derivatives")).evaluate(panel, BTC)


def test_point_in_time_truncated_equals_full() -> None:
    bars, rows = _market(2, hot_tail=False)
    end = T0 + N * H
    full_panel = panel_at(source({BTC: bars}), end, [BTC])
    cache = DerivativesCache(
        InMemoryDerivativesSource(rows), "USDT", {"funding_rates": 400, "open_interest": 3}
    )
    cache.refresh(end)
    full: Panel = attach_derivatives(full_panel, cache)
    agent = DerivativesAgent(spec("derivatives"))
    rng = random.Random(7)
    checked = 0
    for _ in range(25):
        t = T0 + rng.randint(60 * 24, N - 1) * H
        cut_rows = {k: [p for p in v if p[0] <= t] for k, v in rows.items()}
        cut_bars = [b for b in bars if b.ts_ms + H <= t]
        try:
            a = _evidence(cut_bars, cut_rows, t)
        except InsufficientDataError:
            a = None
        try:
            b = check_evidence(agent.evaluate(full.until(t), BTC))
        except InsufficientDataError:
            b = None
        assert (a is None) == (b is None)
        if a is not None and b is not None:
            # OI: okno pamięci 3 dni w obu drogach; fakty o OI mogą się różnić tylko poza nim
            assert same_content(a, b) or {k for k in a.facts if k not in b.facts} | {
                k for k in b.facts if k not in a.facts
            } <= {"open_interest", "oi_change_24h"}
            assert a.p_up == b.p_up
            checked += 1
    assert checked > 15


def test_daily_full_reload_picks_up_backfilled_history() -> None:
    """Recenzja PR 2, W1: punkt dopisany wstecz poza zapasem 2 dni (uzupełnianie historii
    albo para nadrabiająca po przerwie) trafia do pamięci najpóźniej po dobie."""
    key = ("funding_rates", "bybit", "SOL", "USDT")
    src = _MutableSource({key: [(T0 + 100 * DAY, 0.001)]})
    cache = DerivativesCache(src, "USDT", lookback_days={"funding_rates": 30, "open_interest": 0})
    cache.refresh(T0 + 101 * DAY)
    src.rows[key] = [(T0 + 90 * DAY, 0.009), (T0 + 100 * DAY, 0.001)]
    cache.refresh(T0 + 101 * DAY + H)  # przyrostowo: 90. dzień poza zapasem
    assert [p[1] for p in cache.points(*key[:3])] == [0.001]
    cache.refresh(T0 + 102 * DAY)  # doba od pełnego odczytu
    assert [p[1] for p in cache.points(*key[:3])] == [0.009, 0.001]
