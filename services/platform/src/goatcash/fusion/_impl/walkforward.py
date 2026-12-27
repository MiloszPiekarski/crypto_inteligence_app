"""Walk-forward fuzji na prognozach agentów poza próbą (roadmapa E9, punkty 1–4; decyzje
właściciela 03.12.2026: P1–P6, P4 źródło prognoz).

Wejście: rozliczenia (Forecast Ledger) prognoz poza próbą z 00:00 UTC (okna 24 h rozłączne):
agenci E7 z walk-forward E7 (parametry foldu z danych znanych na jego początku) i `ml_forecaster`
z walidacji foldów E8 i zbioru zamkniętego modelu rozwojowego (nigdy z artefaktu produkcyjnego).
Wiersz = (aktyw, dzień) z prognozami wszystkich agentów i zwrotem 24 h.

Warstwy ochrony przed zaglądaniem w przyszłość (każda z osobnym testem w G9p):
1. **wybór agentów (P1)** i **najlepszy agent (P3)** w foldzie od T tylko z wierszy
   z wynikiem znanym w T (dzień + 24 h ≤ T);
2. **wagi rdzenia** tylko z części uczącej: wiersze z wynikiem znanym przed początkiem
   fragmentu kalibracji (dzień + 24 h ≤ początek kalibracji);
3. **kalibracja izotoniczna i korekta conformal** tylko na fragmencie kalibracji (ostatnie
   20% dni znanych w T), rozłącznym z częścią uczącą;
4. **wagi kwantyli i klimatologia** tylko z części uczącej;
5. **progi ryzyka (P5)** tylko z okresu rozgrzewki (wynik znany przed pierwszym foldem),
   którego raport nie ocenia;
6. **ocena** dnia d w foldzie [T, T + 91 dni) parametrami dopasowanymi w T ≤ d.

Reguła P1: agent z `p_up` (bez punktów odniesienia) wchodzi do fuzji, gdy na wspólnych
wierszach jego Brier jest niższy od Briera `baseline_freq` o co najmniej 0,001 (próg przewagi
z E8) przy co najmniej 30 wierszach. Reguła P3: najlepszy agent = wybrany regułą P1 o
najniższym Brierze; gdy nikt nie przekracza progu, najlepszy = `baseline_freq`. Decyzja
o regule awaryjnej: Brier fuzji większy niż Brier najlepszego agenta (wybieranego walk-forward
tak samo) na wspólnych wierszach ocenianych → ocena łączna = najlepszy agent.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from goatcash.fusion._impl.assessment import (
    BASELINES,
    REFERENCE,
    RISK_AGENT,
    FusionParams,
    Method,
    agents_disagreement,
    risk_var,
)
from goatcash.fusion._impl.core import (
    INTERVAL_KEYS,
    INTERVALS,
    Disagreement,
    FusionModel,
    Quantiles5,
    apply_offsets,
    fit_calibration,
    fit_pool,
    logit,
    median_quantiles,
    pool,
)
from goatcash.fusion._impl.risk import RiskInputs, RiskRules, assess_risk
from goatcash.ledger.api import (
    DAY_MS,
    MIN_SETTLED,
    QUANTILE_LEVELS,
    Forecast,
    ForecastKey,
    Metrics,
    Settlement,
    compute_metrics,
    pinball,
    settle,
)
from goatcash.ml.api import BRIER_MARGIN, conformal_offset

HORIZON = "1d"
HORIZON_MS = DAY_MS
FUSION = "fusion"
BEST = "best_agent_wf"
RET_TOLERANCE = 1e-12
# Status DQ historycznych chwil nie jest zapisany (tabela `dq_status` ma stan bieżący), więc
# raport walk-forward ocenia ryzyko bez reguł DQ (wejście „ok”); reguły DQ sprawdza tabela
# przypadków G9p, a na żywo worker podaje prawdziwy status.
HISTORICAL_DQ = "ok"


@dataclass(frozen=True, slots=True)
class FusionConfig:
    warmup_days: int = 365
    refit_days: int = 91
    cal_share: float = 0.2
    margin: float = BRIER_MARGIN
    min_rows: int = MIN_SETTLED
    threshold_quantile: float = 0.9


@dataclass(frozen=True, slots=True)
class Row:
    asset: str
    day: int  # as_of, 00:00 UTC
    ret: float  # zwrot logarytmiczny 24 h (Ledger)
    y: int
    p: Mapping[str, float]
    q: Mapping[str, Quantiles5]
    regime: str | None


def build_rows(settlements: Sequence[Settlement]) -> list[Row]:
    """Wiersze (aktyw, dzień 00:00 UTC) z rozliczeń 24 h; jeden zwrot na wiersz."""
    groups: dict[tuple[str, int], list[Settlement]] = {}
    for s in settlements:
        k = s.forecast.key
        if k.horizon != HORIZON or k.as_of_ms % DAY_MS:
            continue
        groups.setdefault((k.asset, k.as_of_ms), []).append(s)
    rows: list[Row] = []
    for (asset, day), items in sorted(groups.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        ret = items[0].realized_return
        # etykieta z Ledgera (`outcome_up`: wzrost = zwrot > 0, także przy zwrocie 0), jedna
        # definicja z rozliczeniem metryk agentów (trzeci audyt E9, W17)
        y = int(items[0].outcome_up)
        if any(abs(s.realized_return - ret) > RET_TOLERANCE for s in items):
            raise ValueError(f"{asset} {day}: różne zwroty tej samej chwili u różnych agentów")
        p: dict[str, float] = {}
        q: dict[str, Quantiles5] = {}
        for s in items:
            name = s.forecast.key.agent
            if name in p or name in q:
                raise ValueError(f"{asset} {day}: dwie prognozy agenta {name}")
            if s.forecast.p_up is not None:
                p[name] = s.forecast.p_up
            if s.forecast.quantiles is not None:
                q[name] = s.forecast.quantiles
        regime = next((s.forecast.regime for s in items if s.forecast.regime != "unknown"), None)
        rows.append(Row(asset, day, ret, y, p, q, regime))
    return rows


def known(rows: Sequence[Row], t_ms: int) -> list[Row]:
    """Wiersze z wynikiem znanym w chwili t (dzień + 24 h ≤ t)."""
    return [r for r in rows if r.day + HORIZON_MS <= t_ms]


# ---------------------------------------------------------------- wybór agentów (P1, P3)


@dataclass(frozen=True, slots=True)
class AgentStat:
    agent: str
    n: int
    brier: float
    brier_reference: float

    @property
    def advantage(self) -> float:
        return self.brier_reference - self.brier


def agent_stats(rows: Sequence[Row], candidates: Sequence[str]) -> dict[str, AgentStat]:
    """Brier agenta i `baseline_freq` na wspólnych wierszach."""
    out: dict[str, AgentStat] = {}
    for a in candidates:
        both = [r for r in rows if a in r.p and REFERENCE in r.p]
        if not both:
            continue
        b_a = math.fsum((r.p[a] - r.y) ** 2 for r in both) / len(both)
        b_ref = math.fsum((r.p[REFERENCE] - r.y) ** 2 for r in both) / len(both)
        out[a] = AgentStat(a, len(both), b_a, b_ref)
    return out


def select_agents(stats: Mapping[str, AgentStat], config: FusionConfig) -> tuple[str, ...]:
    """Reguła P1: przewaga nad `baseline_freq` ≥ próg przy co najmniej `min_rows` wierszach."""
    return tuple(
        a
        for a, s in sorted(stats.items())
        if s.n >= config.min_rows and s.advantage >= config.margin
    )


def best_agent(stats: Mapping[str, AgentStat], selected: Sequence[str]) -> str:
    """Reguła P3: najniższy Brier wśród wybranych regułą P1; bez nich `baseline_freq`."""
    if not selected:
        return REFERENCE
    return min(selected, key=lambda a: (stats[a].brier, a))


# ---------------------------------------------------------------- dopasowanie w chwili T


def split_known(rows: Sequence[Row], cal_share: float) -> tuple[list[Row], list[Row], int]:
    """Część ucząca i fragment kalibracji (ostatnie `cal_share` dni), rozłączne w czasie."""
    days = sorted({r.day for r in rows})
    if not days:
        raise ValueError("brak wierszy znanych w chwili dopasowania")
    n_cal = max(1, math.ceil(cal_share * len(days)))
    cal_start = days[-n_cal]
    fit = [r for r in rows if r.day + HORIZON_MS <= cal_start]
    cal = [r for r in rows if r.day >= cal_start]
    return fit, cal, cal_start


def complete(rows: Sequence[Row], agents: Sequence[str]) -> list[Row]:
    return [r for r in rows if all(a in r.p for a in agents)]


def fit_weights(rows: Sequence[Row], selected: Sequence[str], min_rows: int) -> dict[str, float]:
    full = complete(rows, selected)
    if not selected or len(full) < min_rows:
        return {}
    z = np.array([[logit(r.p[a]) for a in selected] for r in full], dtype=np.float64)
    y = np.array([r.y for r in full], dtype=np.int8)
    return dict(zip(selected, fit_pool(z, y), strict=True))


def climatology(rows: Sequence[Row]) -> Quantiles5:
    if not rows:
        raise ValueError("brak wierszy do klimatologii")
    q = np.quantile(np.array([r.ret for r in rows]), QUANTILE_LEVELS)
    return (float(q[0]), float(q[1]), float(q[2]), float(q[3]), float(q[4]))


def quantile_weights(
    rows: Sequence[Row], agents: Sequence[str], clim: Quantiles5, min_rows: int
) -> dict[str, float]:
    """Waga 1/pinball agenta, gdy jest lepszy od klimatologii na tych samych wierszach."""
    out: dict[str, float] = {}
    for a in agents:
        own = [r for r in rows if a in r.q]
        if len(own) < min_rows:
            out[a] = 0.0
            continue
        pin_a = math.fsum(pinball(r.q[a], r.ret) for r in own) / len(own)
        pin_c = math.fsum(pinball(clim, r.ret) for r in own) / len(own)
        out[a] = 1.0 / pin_a if pin_a < pin_c else 0.0
    return out


def base_quantiles(
    q: Mapping[str, Quantiles5], weights: Mapping[str, float], clim: Quantiles5
) -> Quantiles5 | None:
    """Mediana ważona agentów z wagą; bez agenta z wagą > 0: klimatologia."""
    if not any(w > 0.0 for w in weights.values()):
        return clim
    return median_quantiles(q, weights)


def conformal_offsets(
    rows: Sequence[Row], weights: Mapping[str, float], clim: Quantiles5
) -> dict[str, float]:
    lo: dict[str, list[float]] = {k: [] for k in INTERVAL_KEYS}
    hi: dict[str, list[float]] = {k: [] for k in INTERVAL_KEYS}
    r: list[float] = []
    for row in rows:
        base = base_quantiles(row.q, weights, clim)
        if base is None:
            continue
        r.append(row.ret)
        for (i_lo, i_hi, _), key in zip(INTERVALS, INTERVAL_KEYS, strict=True):
            lo[key].append(base[i_lo])
            hi[key].append(base[i_hi])
    ret = np.array(r, dtype=np.float64)
    return {
        key: conformal_offset(np.array(lo[key]), np.array(hi[key]), ret, alpha)
        for (_, _, alpha), key in zip(INTERVALS, INTERVAL_KEYS, strict=True)
    }


@dataclass(frozen=True, slots=True)
class Fitted:
    t_ms: int
    stats: Mapping[str, AgentStat]
    selected: tuple[str, ...]
    best: str
    weights: Mapping[str, float]
    iso_x: tuple[float, ...]
    iso_y: tuple[float, ...]
    quantile_weights: Mapping[str, float]
    climatology: Quantiles5
    offsets: Mapping[str, float]
    n_fit: int
    n_cal: int
    cal_start: int

    @property
    def model(self) -> FusionModel:
        return FusionModel(dict(self.weights), self.iso_x, self.iso_y)

    def direction(self, p: Mapping[str, float]) -> float | None:
        weighted = [a for a, w in self.weights.items() if w > 0.0]
        if weighted and not any(a in p for a in weighted):
            return None
        return self.model.predict(p)

    def quantiles(self, q: Mapping[str, Quantiles5]) -> Quantiles5 | None:
        base = base_quantiles(q, self.quantile_weights, self.climatology)
        return None if base is None else apply_offsets(base, self.offsets)


def fit_at(
    rows: Sequence[Row],
    t_ms: int,
    *,
    candidates: Sequence[str],
    quantile_agents: Sequence[str],
    config: FusionConfig,
) -> Fitted:
    """Parametry fuzji w chwili T wyłącznie z wierszy z wynikiem znanym w T."""
    seen = known(rows, t_ms)
    stats = agent_stats(seen, candidates)
    selected = select_agents(stats, config)
    best = best_agent(stats, selected)
    fit, cal, cal_start = split_known(seen, config.cal_share)
    weights = fit_weights(fit, selected, config.min_rows)
    weighted = [a for a, w in weights.items() if w > 0.0]
    cal_rows = complete(cal, weighted)
    if not cal_rows:
        raise ValueError("pusty fragment kalibracji fuzji")
    iso_x, iso_y = fit_calibration([pool(r.p, weights) for r in cal_rows], [r.y for r in cal_rows])
    clim = climatology(fit)
    qw = quantile_weights(fit, quantile_agents, clim, config.min_rows)
    offsets = conformal_offsets(cal, qw, clim)
    return Fitted(
        t_ms=t_ms,
        stats=stats,
        selected=selected,
        best=best,
        weights=weights,
        iso_x=iso_x,
        iso_y=iso_y,
        quantile_weights=qw,
        climatology=clim,
        offsets=offsets,
        n_fit=len(fit),
        n_cal=len(cal_rows),
        cal_start=cal_start,
    )


# ---------------------------------------------------------------- progi ryzyka (P5)


def row_disagreement(row: Row) -> Disagreement | None:
    return agents_disagreement(row.p)


def row_var(row: Row) -> float | None:
    return risk_var(row.q.get(RISK_AGENT))


def risk_thresholds(rows: Sequence[Row], quantile: float) -> dict[str, float]:
    """90. percentyl VaR 95% agenta Ryzyko i niezgody (JS) w wierszach okresu rozgrzewki."""
    var = [v for r in rows if (v := row_var(r)) is not None]
    js = [d.js for r in rows if (d := row_disagreement(r)) is not None]
    if not var or not js:
        raise ValueError("brak danych okresu rozgrzewki do progów ryzyka")
    return {
        "var_95": float(np.quantile(np.array(var), quantile)),
        "disagreement_js": float(np.quantile(np.array(js), quantile)),
    }


# ---------------------------------------------------------------- przebieg


@dataclass(frozen=True, slots=True)
class Scored:
    """Wiersz oceniany w walk-forward (dzień d, parametry z początku foldu T ≤ d)."""

    row: Row
    fold: int
    fused: float | None
    best: str
    best_p: float | None
    quantiles: Quantiles5 | None
    disagreement: Disagreement | None
    risk_level: str
    risk_codes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Comparison:
    agent: str
    n: int
    brier_agent: float
    brier_fusion: float


@dataclass
class FusionResult:
    config: FusionConfig
    until_ms: int
    rows: list[Row]
    candidates: tuple[str, ...]
    quantile_agents: tuple[str, ...]
    eval_start_ms: int
    thresholds: dict[str, float]
    threshold_rows: int
    folds: list[Fitted]
    scored: list[Scored]
    production: Fitted
    method: Method
    decision_n: int
    decision_brier_fusion: float | None
    decision_brier_best: float | None
    comparisons: list[Comparison] = field(default_factory=list[Comparison])

    def settlements(self, which: str) -> list[Settlement]:
        """Rozliczenia ocen walk-forward (`fusion` albo `best_agent_wf`) przez Ledger E7."""
        out: list[Settlement] = []
        for s in self.scored:
            p = s.fused if which == FUSION else s.best_p
            if p is None:
                continue
            q = s.quantiles if which == FUSION else None
            forecast = Forecast(
                key=ForecastKey(which, "walk_forward", s.row.asset, HORIZON, s.row.day),
                content_hash=f"{which}:{s.row.asset}:{s.row.day}",
                recorded_at_ms=s.row.day,
                p_up=p,
                quantiles=q,
                regime=s.row.regime or "unknown",
                source="walk_forward",
            )
            out.append(settle(forecast, s.row.ret))
        return out

    def metrics(self, which: str) -> Metrics:
        return compute_metrics(self.settlements(which))


def candidates_of(rows: Sequence[Row]) -> tuple[str, ...]:
    return tuple(sorted({a for r in rows for a in r.p} - set(BASELINES)))


def quantile_agents_of(rows: Sequence[Row]) -> tuple[str, ...]:
    return tuple(sorted({a for r in rows for a in r.q}))


def score(
    row: Row,
    fold: int,
    fitted: Fitted,
    rules: RiskRules,
    thresholds: Mapping[str, float],
) -> Scored:
    dis = row_disagreement(row)
    risk = assess_risk(
        RiskInputs(HISTORICAL_DQ, row.regime, row_var(row), None if dis is None else dis.js),
        rules,
        thresholds,
    )
    return Scored(
        row=row,
        fold=fold,
        fused=fitted.direction(row.p),
        best=fitted.best,
        best_p=row.p.get(fitted.best),
        quantiles=fitted.quantiles(row.q),
        disagreement=dis,
        risk_level=risk.level,
        risk_codes=tuple(r.code for r in risk.reasons),
    )


def compare_all(scored: Sequence[Scored]) -> list[Comparison]:
    """Brier każdego agenta (także punktów odniesienia) i fuzji na wspólnych wierszach."""
    agents = sorted({a for s in scored for a in s.row.p} | {BEST})
    out: list[Comparison] = []
    for a in agents:
        pairs: list[tuple[float, float, int]] = []
        for s in scored:
            pa = s.best_p if a == BEST else s.row.p.get(a)
            if pa is not None and s.fused is not None:
                pairs.append((pa, s.fused, s.row.y))
        if pairs:
            n = len(pairs)
            out.append(
                Comparison(
                    a,
                    n,
                    math.fsum((pa - y) ** 2 for pa, _, y in pairs) / n,
                    math.fsum((pf - y) ** 2 for _, pf, y in pairs) / n,
                )
            )
    return out


def decide(scored: Sequence[Scored]) -> tuple[Method, int, float, float]:
    """Reguła awaryjna (karta E9, punkt 2): na wspólnych ocenianych wierszach Brier fuzji
    większy niż Brier najlepszego agenta (P3, walk-forward) → ocena łączna = najlepszy agent."""
    both = [(s.fused, s.best_p, s.row.y) for s in scored]
    pairs = [(f, b, y) for f, b, y in both if f is not None and b is not None]
    if not pairs:
        raise ValueError("brak wspólnych ocen fuzji i najlepszego agenta w walk-forward")
    b_f = math.fsum((f - y) ** 2 for f, _, y in pairs) / len(pairs)
    b_b = math.fsum((b - y) ** 2 for _, b, y in pairs) / len(pairs)
    return ("fusion" if b_f <= b_b else "best_agent"), len(pairs), b_f, b_b


def run_fusion(
    settlements: Sequence[Settlement],
    *,
    until_ms: int,
    rules: RiskRules,
    config: FusionConfig | None = None,
    log: Callable[[str], None] | None = None,
) -> FusionResult:
    """Walk-forward fuzji na rozliczeniach Ledgera (wiersze z `build_rows`)."""
    return run_on_rows(
        build_rows(settlements), until_ms=until_ms, rules=rules, config=config, log=log
    )


def run_on_rows(  # noqa: PLR0913 (progi ryzyka z zewnątrz dla ablacji)
    rows: Sequence[Row],
    *,
    until_ms: int,
    rules: RiskRules,
    config: FusionConfig | None = None,
    log: Callable[[str], None] | None = None,
    thresholds: Mapping[str, float] | None = None,
) -> FusionResult:
    """`thresholds`: progi ryzyka podane z zewnątrz (ablacje E9-4: te same progi z pełnego
    zestawu agentów dla każdej koalicji; progi nie zmieniają `p_up`, tylko poziom ryzyka)."""
    cfg = config or FusionConfig()
    rows = sorted(rows, key=lambda r: (r.day, r.asset))
    if not rows:
        raise ValueError("brak prognoz poza próbą")
    candidates = candidates_of(rows)
    q_agents = quantile_agents_of(rows)
    first = rows[0].day
    last = rows[-1].day
    eval_start = first + cfg.warmup_days * DAY_MS
    if eval_start > last:
        raise ValueError("za krótka historia prognoz poza próbą na rozgrzewkę fuzji")
    warm = known(rows, eval_start)
    thresholds = (
        dict(thresholds)
        if thresholds is not None
        else risk_thresholds(warm, cfg.threshold_quantile)
    )
    starts = list(range(eval_start, last + 1, cfg.refit_days * DAY_MS))
    folds: list[Fitted] = []
    scored: list[Scored] = []
    for k, start in enumerate(starts):
        end = starts[k + 1] if k + 1 < len(starts) else last + DAY_MS
        fitted = fit_at(rows, start, candidates=candidates, quantile_agents=q_agents, config=cfg)
        folds.append(fitted)
        scored.extend(score(r, k, fitted, rules, thresholds) for r in rows if start <= r.day < end)
        if log:
            log(f"fuzja: fold {k + 1}/{len(starts)}, wybrani agenci: {list(fitted.selected)}")
    method, n_both, b_f, b_b = decide(scored)
    production = fit_at(rows, until_ms, candidates=candidates, quantile_agents=q_agents, config=cfg)
    return FusionResult(
        config=cfg,
        until_ms=until_ms,
        rows=rows,
        candidates=candidates,
        quantile_agents=q_agents,
        eval_start_ms=eval_start,
        thresholds=thresholds,
        threshold_rows=len(warm),
        folds=folds,
        scored=scored,
        production=production,
        method=method,
        decision_n=n_both,
        decision_brier_fusion=b_f,
        decision_brier_best=b_b,
        comparisons=compare_all(scored),
    )


def production_params(  # noqa: PLR0913 (opis przebiegu jawnie)
    result: FusionResult,
    *,
    data_hash: str,
    cutoff: str,
    code_version: str,
    run: str,
    threshold_period: str,
) -> FusionParams:
    f = result.production
    return FusionParams(
        data_hash=data_hash,
        cutoff=cutoff,
        code_version=code_version,
        run=run,
        method=result.method,
        best_agent=f.best,
        weights=dict(f.weights),
        iso_x=f.iso_x,
        iso_y=f.iso_y,
        quantile_weights=dict(f.quantile_weights),
        climatology=f.climatology,
        quantile_offsets={k: f.offsets[k] for k in INTERVAL_KEYS},
        thresholds=dict(result.thresholds),
        threshold_period=threshold_period,
        extra={"selected": list(f.selected), "n_fit": f.n_fit, "n_cal": f.n_cal},
    )
