"""Wydajność agentów (bramka G7; tabela testów E7: „wszyscy agenci dla 150 par ≤ 60 s po
`features.ready`”).

Tak jak worker po zdarzeniu: panel wszystkich 150 par z `MarketView` (cechy kodem E5 z pełnej
historii, 17 520 h = 2 lata na parę, jak dane stagingu od 2023 r.), kontrola Data Quality
i każdy aktywny agent z rejestru dla każdej pary. Czas mierzony od budowy panelu do ostatniego
dowodu (bez zapisu do bazy: ten sprawdza test bazy), z doczytaniem fundingu i OI z pamięci
i dołożeniem ich do ocenianej pary (agent Derivatives, recenzja PR 2, W3). Model ML wymaga
artefaktu (testy E8).

Test trwa ok. minuty (generowanie danych), więc biegnie tylko z `GOATCASH_PERF_TEST=1`
(cel `make agents-performance-test`, bramka G7), nie w każdym przebiegu pytest.
"""

from __future__ import annotations

import os
import time

import pytest
from ag_helpers import T0, H, bars_from_returns, noise_returns, source, spec

from goatcash.agents.api import (
    NORMAL_RISK,
    AgentParams,
    DataQualityAgent,
    DerivativesCache,
    InMemoryDerivativesSource,
    InsufficientDataError,
    Panel,
    attach_pair,
    build_agents,
    fit_regime,
    fit_trend,
    load_registry,
)
from goatcash.features.api import MarketView, Pair

N_PAIRS = 150
HOURS = 17_520
LIMIT_S = 60.0

pytestmark = pytest.mark.skipif(
    os.environ.get("GOATCASH_PERF_TEST") != "1",
    reason="test wydajności: make agents-performance-test",
)


def test_all_agents_150_pairs_within_60_s() -> None:
    pairs = [Pair(f"P{i:03d}", "USDT") for i in range(N_PAIRS)]
    data = {
        p: bars_from_returns(noise_returns(HOURS, seed=i, sigma=0.008), seed=i)
        for i, p in enumerate(pairs)
    }
    src = source(data)
    end = T0 + HOURS * H
    # parametry kalibracji z kilku par (czas kalibracji nie wlicza się do pomiaru)
    calib = Panel.from_view(MarketView(src, end), pairs[:4])
    params = AgentParams(
        data_hash="perf",
        cutoff="perf",
        code_version="perf",
        trend=fit_trend(calib, spec("trend")),
        risk=NORMAL_RISK,
        regime=fit_regime(calib, spec("regime"), seeds=(0,), max_iter=30),
    )
    built = build_agents(load_registry(), params, pairs)
    assert set(built.disabled) == {"ml_forecaster", "ml_forecaster_4h", "ml_forecaster_7d"}
    dq = DataQualityAgent()
    # funding co 8 h (OKX i Bybit) i OI co godzinę (3 dni) dla każdej pary, jak w bazie
    deriv: dict[tuple[str, str, str, str], list[tuple[int, float]]] = {}
    for i, p in enumerate(pairs):
        for ex in ("okx", "bybit"):
            deriv[("funding_rates", ex, p.base, "USDT")] = [
                (end - k * 8 * H, 0.0001 * ((k + i) % 7 - 3)) for k in range(1200)
            ]
            deriv[("open_interest", ex, p.base, "USDT")] = [
                (end - k * H, 1000.0 + k) for k in range(72)
            ]
    cache = DerivativesCache(InMemoryDerivativesSource(deriv), "USDT")
    start = time.perf_counter()
    panel = Panel.from_view(MarketView(src, end), pairs)
    cache.refresh(end)  # jak worker: raz na chwilę as_of
    evidence = 0
    for pair in pairs:
        one = attach_pair(panel, pair, cache)  # jak worker: tylko oceniana para
        hist, i = one.current(pair)
        assert dq.check(hist, i).ok
        for agent in built.agents:
            try:
                agent.evaluate(one, pair)
                evidence += 1
            except InsufficientDataError:
                pass
    elapsed = time.perf_counter() - start
    print(f"150 par × {len(built.agents)} agentów: {evidence} dowodów w {elapsed:.1f} s")
    assert evidence >= 0.95 * N_PAIRS * len(built.agents)
    assert elapsed <= LIMIT_S
