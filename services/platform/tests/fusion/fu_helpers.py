"""Wspólne narzędzia testów fuzji (E9, bramka G9p): syntetyczne prognozy poza próbą.

Prognozy agentów są rozliczane prawdziwym Ledgerem E7 (`settle`), więc fuzja dostaje te same
obiekty co w raporcie na danych staging. Sygnał: zwrot 24 h r = σ_r (0,3 s + ε), gdzie s to
ukryty sygnał dnia; agent `trend` widzi s wyraźnie, `historical` i `ml_forecaster` słabiej,
`regime` to szum wokół 0,5 (odchylenie 0,1: nigdy nie ma przewagi). Punkty odniesienia:
`baseline_50` = 0,5 i `baseline_freq` = częstość wzrostów aktywa przed dniem (wygładzona).
Kwantyle: `risk` (rozkład normalny ze zmiennością dnia), `historical` i `ml_forecaster`
(przesunięte i węższe).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import replace

import numpy as np

from goatcash.fusion.api import (
    EvidenceIn,
    FusionParams,
    Quantiles5,
    Row,
    load_rules,
    load_templates,
)
from goatcash.ledger.api import DAY_MS, Forecast, ForecastKey, Settlement, settle

T0 = 1_672_531_200_000  # 2023-01-01T00:00:00Z
ASSETS: tuple[str, ...] = ("BTC", "ETH", "SOL")
Z5 = (-1.6448536269514722, -0.6744897501960817, 0.0, 0.6744897501960817, 1.6448536269514722)
REGIMES = ("trend_up", "trend_down", "range", "high_volatility", "crisis")


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def forecast(  # noqa: PLR0913 (pola prognozy jawnie)
    agent: str,
    asset: str,
    day: int,
    *,
    p: float | None = None,
    q: Quantiles5 | None = None,
    regime: str = "unknown",
) -> Forecast:
    return Forecast(
        key=ForecastKey(agent, "t", asset, "1d", day),
        content_hash=f"{agent}:{asset}:{day}",
        recorded_at_ms=day,
        p_up=p,
        quantiles=q,
        regime=regime,
        source="walk_forward",
    )


def quantiles(center: float, scale: float) -> Quantiles5:
    v = [center + scale * z for z in Z5]
    return (v[0], v[1], v[2], v[3], v[4])


def synthetic_settlements(
    *, days: int = 500, assets: Sequence[str] = ASSETS, seed: int = 0, start: int = T0
) -> list[Settlement]:
    rng = np.random.default_rng(seed)
    out: list[Settlement] = []
    ups = dict.fromkeys(assets, 0)
    for d in range(days):
        day = start + d * DAY_MS
        for k, asset in enumerate(assets):
            s = float(rng.standard_normal())
            vol = 0.02 * (1.0 + 0.5 * abs(float(rng.standard_normal())))
            ret = vol * (0.3 * s + float(rng.standard_normal()))
            regime = "crisis" if rng.random() < 0.05 else REGIMES[int(rng.integers(0, 4))]
            freq = (ups[asset] + 50) / (d + 100)  # częstość z wygładzeniem (stabilna)
            items = [
                forecast("baseline_50", asset, day, p=0.5, regime=regime),
                forecast("baseline_freq", asset, day, p=freq, regime=regime),
                forecast("trend", asset, day, p=_sigmoid(0.8 * s), regime=regime),
                forecast(
                    "regime", asset, day, p=0.5 + 0.1 * float(rng.standard_normal()), regime=regime
                ),
                forecast(
                    "historical",
                    asset,
                    day,
                    p=_sigmoid(0.3 * s + 0.4 * float(rng.standard_normal())),
                    q=quantiles(0.002 * s, 0.8 * vol),
                    regime=regime,
                ),
                forecast("risk", asset, day, q=quantiles(0.0, vol), regime=regime),
            ]
            # model ML: brak prognoz w pierwszych 60 dniach (jak start walidacji foldów E8)
            if d >= 60 + k:
                items.append(
                    forecast(
                        "ml_forecaster",
                        asset,
                        day,
                        p=_sigmoid(0.5 * s + 0.3 * float(rng.standard_normal())),
                        q=quantiles(0.004 * s, 0.9 * vol),
                    )
                )
            out.extend(settle(f, ret) for f in items)
            ups[asset] += 1 if ret > 0 else 0
    return out


def rows_with(rows: Sequence[Row], *, from_day: int, change: Mapping[str, float]) -> list[Row]:
    """Kopia wierszy, w której od dnia `from_day` agenci z `change` mają inne `p_up`
    (wartość 1 − p, czyli odwrócony kierunek), a zwrot zmienia znak."""
    out: list[Row] = []
    for r in rows:
        if r.day < from_day:
            out.append(r)
            continue
        p = dict(r.p)
        for a in change:
            if a in p:
                p[a] = 1.0 - p[a]
        q = {a: (v[0] * 2, v[1] * 2, v[2], v[3] * 2, v[4] * 2) for a, v in r.q.items()}
        ret = -r.ret
        out.append(replace(r, p=p, q=q, ret=ret, y=1 if ret > 0 else 0))
    return out


def params(  # noqa: PLR0913 (parametry testowe jawnie)
    *,
    method: str = "fusion",
    best: str = "trend",
    weights: Mapping[str, float] | None = None,
    quantile_weights: Mapping[str, float] | None = None,
    var: float = 0.05,
    js: float = 0.02,
) -> FusionParams:
    return FusionParams(
        data_hash="0" * 64,
        cutoff="2026-12-01T00:00:00Z",
        code_version="test",
        run="test",
        method=method,  # type: ignore[arg-type]
        best_agent=best,
        weights=dict(weights if weights is not None else {"trend": 1.0, "ml_forecaster": 0.5}),
        iso_x=(0.0, 1.0),
        iso_y=(0.0, 1.0),
        quantile_weights=dict(
            quantile_weights
            if quantile_weights is not None
            else {"risk": 1.0, "ml_forecaster": 2.0, "historical": 0.0}
        ),
        climatology=(-0.05, -0.01, 0.0, 0.01, 0.05),
        quantile_offsets={"q25-q75": 0.001, "q05-q95": 0.002},
        thresholds={"var_95": var, "disagreement_js": js},
        threshold_period="2023-01-01T00:00:00Z – 2024-01-01T00:00:00Z",
    )


def evidence(  # noqa: PLR0913 (pola dowodu jawnie)
    agent: str,
    as_of: int,
    *,
    p: float | None = None,
    q: Quantiles5 | None = None,
    regime: str | None = None,
    horizon: str = "1d",
) -> EvidenceIn:
    return EvidenceIn(
        agent=agent,
        evidence_id=f"{agent}-{as_of}",
        as_of_ms=as_of,
        horizon=horizon,
        p_up=p,
        quantiles=q,
        regime_view=regime,
    )


def full_evidence(as_of: int) -> list[EvidenceIn]:
    """Komplet aktualnych dowodów (7 agentów z rejestru E7 i E8)."""
    return [
        evidence("baseline_50", as_of, p=0.5),
        evidence("baseline_freq", as_of, p=0.48),
        evidence("trend", as_of, p=0.56),
        evidence("regime", as_of, p=0.49, regime="range"),
        evidence("historical", as_of, p=0.51, q=quantiles(0.0, 0.02)),
        evidence("risk", as_of, q=quantiles(0.0, 0.025)),
        evidence("ml_forecaster", as_of, p=0.52, q=quantiles(0.001, 0.018)),
    ]


AGENTS: tuple[str, ...] = tuple(e.agent for e in full_evidence(0))
RULES = load_rules()
TEMPLATES = load_templates(r.code for r in RULES.rules)
