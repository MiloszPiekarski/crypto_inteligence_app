"""Kalibracja i ocena agentów walk-forward na historii (roadmapa E7, zakres 4 i 6; raport G7p).

1. Panel wszystkich par do granicy danych U (`MarketView(U)`, cechy kodem E5) i skrót danych.
2. Chwile oceny: codziennie o 00:00 UTC, od końca okresu rozgrzewki (domyślnie 365 dni od
   pierwszej świecy) do U − 24 h (wynik każdej prognozy znany w U). Prognozy o 00:00 UTC
   z horyzontem 24 h się nie nakładają.
3. Foldy co `refit_days` dni (okno rozszerzające): parametry foldu dopasowane w chwili jego
   początku T, wyłącznie na wynikach znanych w T (`calibrate.py`); ocena chwil z [T, T + refit).
4. W każdej chwili d: panel obcięty do d → `agent.evaluate` (ten sam kod co na żywo) → walidacja
   dowodu → zapis w Ledgerze (przed faktem: zapis w chwili d, horyzont kończy się w d + 24 h)
   → rozliczenie zwrotem ceny referencyjnej → metryki per agent i per agent × reżim
   (reżim z dowodu agenta Reżim dla tej pary i chwili).
5. Parametry produkcyjne: dopasowanie na całej historii do U; agent z ECE > 0,05 w raporcie
   jest oznaczony jako eksperymentalny (`experimental`).
"""

from __future__ import annotations

import hashlib
import json
import math
import struct
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, cast

from goatcash.agents._impl.agents import Agent, AgentSpec, RiskAgent, RiskForecast, risk_forecast
from goatcash.agents._impl.calibrate import fit_regime, fit_trend, risk_params
from goatcash.agents._impl.derivatives import DerivativesCache, attach_derivatives
from goatcash.agents._impl.derivatives import digest as derivatives_digest
from goatcash.agents._impl.evidence import Evidence, iso, ms_to_dt
from goatcash.agents._impl.panel import (
    DAY_MS,
    HORIZON_MS,
    InsufficientDataError,
    Panel,
    require_unique_bases,
)
from goatcash.agents._impl.params import AgentParams, RegimeParams, RiskParams, TrendParams
from goatcash.agents._impl.registry import build_agents
from goatcash.features.api import MarketView, Pair, RefCandleSource
from goatcash.ledger.api import (
    EXPERIMENTAL_ECE,
    Forecast,
    ForecastKey,
    Ledger,
    Metrics,
    Settlement,
    by_agent_horizon,
    compute_metrics,
    group_metrics,
)

Validator = Callable[[dict[str, Any]], None]


@dataclass(frozen=True, slots=True)
class WalkForwardConfig:
    warmup_days: int = 365
    refit_days: int = 91
    hmm_seeds: tuple[int, ...] = (0, 1, 2)
    hmm_max_iter: int = 200


@dataclass
class Counters:
    evidence: int = 0
    validated: int = 0
    skipped: dict[str, int] = field(default_factory=dict[str, int])
    fit_failures: list[str] = field(default_factory=list[str])

    def skip(self, agent: str) -> None:
        self.skipped[agent] = self.skipped.get(agent, 0) + 1


@dataclass(frozen=True, slots=True)
class Fold:
    start_ms: int
    end_ms: int
    params: AgentParams


@dataclass
class WalkForwardResult:
    data_hash: str
    until_ms: int
    params: AgentParams
    ledger: Ledger
    counters: Counters
    folds: list[Fold]
    days: list[int]

    def settlements(self) -> list[Settlement]:
        return sorted(
            self.ledger.settlements.values(),
            key=lambda s: (s.forecast.key.as_of_ms, s.forecast.key.asset, s.forecast.key.agent),
        )


def data_hash(view: MarketView, pairs: Sequence[Pair]) -> str:
    """SHA-256 świec wszystkich par w widoku (czas i bity OHLCV), w ustalonej kolejności."""
    digest = hashlib.sha256()
    for pair in sorted(pairs):
        bars = view.bars(pair)
        digest.update(f"{pair.base}/{pair.quote}|{bars.height}|".encode())
        for row in bars.iter_rows():
            digest.update(struct.pack("<q5d", int(row[0]), *(float(v) for v in row[1:])))
    return digest.hexdigest()


def _spec(specs: Sequence[AgentSpec], kind: str) -> AgentSpec | None:
    return next((s for s in specs if s.kind == kind), None)


class _Calibrator:
    """Parametry agentów dopasowane w chwili T z danych znanych w T."""

    def __init__(
        self,
        panel: Panel,
        specs: Sequence[AgentSpec],
        config: WalkForwardConfig,
        z_history: Sequence[tuple[int, float]],
        counters: Counters,
    ) -> None:
        self.panel = panel
        self.specs = specs
        self.config = config
        self.z_history = z_history
        self.counters = counters

    def fit(self, t_ms: int, *, data_hash_value: str, code_version: str) -> AgentParams:
        sub = self.panel.until(t_ms)
        trend: TrendParams | None = None
        risk: RiskParams | None = None
        regime: RegimeParams | None = None
        spec = _spec(self.specs, "trend")
        if spec is not None:
            try:
                trend = fit_trend(sub, spec)
            except ValueError as exc:
                self.counters.fit_failures.append(f"{iso(ms_to_dt(t_ms))} trend: {exc}")
        if _spec(self.specs, "risk") is not None:
            risk = risk_params([z for d, z in self.z_history if d + HORIZON_MS <= t_ms])
        spec = _spec(self.specs, "regime")
        if spec is not None:
            try:
                regime = fit_regime(
                    sub, spec, seeds=self.config.hmm_seeds, max_iter=self.config.hmm_max_iter
                )
            except ValueError as exc:
                self.counters.fit_failures.append(f"{iso(ms_to_dt(t_ms))} regime: {exc}")
        return AgentParams(
            data_hash=data_hash_value,
            cutoff=iso(ms_to_dt(t_ms)),
            code_version=code_version,
            trend=trend,
            risk=risk,
            regime=regime,
        )


def _risk_prepass(
    panel: Panel, pairs: Sequence[Pair], spec: AgentSpec | None, days: Sequence[int]
) -> tuple[dict[tuple[Pair, int], RiskForecast], list[tuple[int, float]]]:
    """Prognozy σ_24h agenta Ryzyko w każdej chwili (pamięć agenta) i z = r / σ do mnożników.

    Ta sama funkcja `risk_forecast` co w agencie; pamięć tylko oszczędza ponowne dopasowanie
    GARCH w tej samej chwili na tych samych danych (panel walk-forward jest jeden).
    """
    sigma: dict[tuple[Pair, int], RiskForecast] = {}
    z: list[tuple[int, float]] = []
    if spec is None:
        return sigma, z
    for day in days:
        sub = panel.until(day)
        for pair in pairs:
            try:
                hist, i = sub.current(pair)
                fc = risk_forecast(hist, i, spec)
            except InsufficientDataError:
                continue
            sigma[(pair, day)] = fc
            s = fc.sigma_24h
            full = panel.history(pair)
            j = full.index_at(day)
            r = full.forward_log_returns()[j] if j >= 0 else math.nan
            if math.isfinite(float(r)):
                z.append((day, float(r) / s))
    return sigma, z


def _evaluate_day(  # noqa: PLR0913, PLR0917 (stan przebiegu przekazany jawnie)
    sub: Panel,
    pairs: Sequence[Pair],
    agents: Sequence[Agent],
    ledger: Ledger,
    counters: Counters,
    validate: Validator | None,
) -> None:
    """Dowody wszystkich agentów w chwili `sub.as_of_ms` i zapis prognoz w Ledgerze."""
    day = sub.as_of_ms
    for pair in pairs:
        produced: list[Evidence] = []
        for agent in agents:
            try:
                ev = agent.evaluate(sub, pair)
            except InsufficientDataError:
                counters.skip(agent.name)
                continue
            counters.evidence += 1
            if validate is not None:
                validate(ev.to_contract())
                counters.validated += 1
            produced.append(ev)
        regime = next(
            (e.regime_view for e in produced if e.agent.name == "regime" and e.regime_view),
            "unknown",
        )
        for ev in produced:
            q = ev.quantiles
            ledger.record(
                Forecast(
                    key=ForecastKey(ev.agent.name, ev.agent.version, ev.asset, ev.horizon, day),
                    content_hash=ev.content_hash(),
                    recorded_at_ms=day,
                    p_up=ev.p_up,
                    quantiles=None if q is None else q.as_tuple(),
                    regime=regime,
                    source="walk_forward",
                )
            )


def run_walk_forward(  # noqa: PLR0913 (cały przebieg w jednym miejscu, jawnie)
    source: RefCandleSource,
    pairs: Sequence[Pair],
    *,
    until_ms: int,
    specs: Sequence[AgentSpec],
    code_version: str,
    config: WalkForwardConfig | None = None,
    validate: Validator | None = None,
    derivatives: DerivativesCache | None = None,
) -> WalkForwardResult:
    cfg = config or WalkForwardConfig()
    require_unique_bases(pairs)
    if until_ms % DAY_MS:
        raise ValueError("granica danych musi być o 00:00 UTC")
    view = MarketView(source, until_ms)
    digest = data_hash(view, pairs)
    panel = Panel.from_view(view, pairs)
    if derivatives is not None:  # agent Derivatives (E7 pełne): funding do granicy danych
        derivatives.refresh(until_ms)
        panel = attach_derivatives(panel, derivatives)
        digest = hashlib.sha256(f"{digest}|{derivatives_digest(derivatives)}".encode()).hexdigest()
    firsts = [h.first_as_of_ms for h in panel.histories.values() if h.n > 0]
    if not firsts:
        raise ValueError("brak danych")
    first_day = -(-min(firsts) // DAY_MS) * DAY_MS
    eval_start = first_day + cfg.warmup_days * DAY_MS
    last_day = until_ms - HORIZON_MS
    days = list(range(eval_start, last_day + 1, DAY_MS))
    all_days = list(range(first_day, last_day + 1, DAY_MS))
    counters = Counters()
    risk_spec = _spec(specs, "risk")
    sigma_memo, z_history = _risk_prepass(panel, pairs, risk_spec, all_days)
    calibrator = _Calibrator(panel, specs, cfg, z_history, counters)
    ledger = Ledger()
    folds: list[Fold] = []
    starts = list(range(eval_start, last_day + 1, cfg.refit_days * DAY_MS))
    for n, fold_start in enumerate(starts):
        fold_end = starts[n + 1] if n + 1 < len(starts) else last_day + DAY_MS
        params = calibrator.fit(fold_start, data_hash_value=digest, code_version=code_version)
        folds.append(Fold(fold_start, fold_end, params))
        agent_set = build_agents(specs, params, pairs)
        for agent in agent_set.agents:
            if isinstance(agent, RiskAgent):
                agent.cache = sigma_memo
        for day in (d for d in days if fold_start <= d < fold_end):
            _evaluate_day(panel.until(day), pairs, agent_set.agents, ledger, counters, validate)
    realized: dict[tuple[str, int, int], float] = {}
    for pair in pairs:
        hist = panel.history(pair)
        fwd = hist.forward_log_returns()
        for day in days:
            j = hist.index_at(day)
            if j >= 0 and math.isfinite(float(fwd[j])):
                realized[(pair.base, day, day + HORIZON_MS)] = float(fwd[j])
    ledger.settle_due(until_ms, realized)
    final = calibrator.fit(until_ms, data_hash_value=digest, code_version=code_version)
    overall = group_metrics(ledger.settlements.values(), by_agent_horizon)
    experimental = {
        str(k[0]): bool(m.ece > EXPERIMENTAL_ECE)  # type: ignore[index]
        for k, m in overall.items()
        if isinstance(k, tuple) and m.ece is not None
    }
    final = AgentParams(
        data_hash=digest,
        cutoff=iso(ms_to_dt(until_ms)),
        code_version=code_version,
        trend=final.trend,
        risk=final.risk,
        regime=final.regime,
        experimental=experimental,
    )
    return WalkForwardResult(digest, until_ms, final, ledger, counters, folds, days)


# ---------------------------------------------------------------- raport


def _baseline_brier(
    settlements: Sequence[Settlement], agent: str, baseline: str
) -> tuple[float | None, int]:
    """Brier punktu odniesienia na tych samych (aktyw, as_of) co prognozy agenta z p_up."""
    keys = {
        (s.forecast.key.asset, s.forecast.key.as_of_ms)
        for s in settlements
        if s.forecast.key.agent == agent and s.brier is not None
    }
    values = [
        s.brier
        for s in settlements
        if s.forecast.key.agent == baseline
        and s.brier is not None
        and (s.forecast.key.asset, s.forecast.key.as_of_ms) in keys
    ]
    if not values:
        return None, 0
    return math.fsum(values) / len(values), len(values)


def _fmt(value: float | None, digits: int = 4) -> str:
    return "–" if value is None else f"{value:.{digits}f}"


def report(result: WalkForwardResult) -> tuple[str, dict[str, Any]]:
    """Raport Brier/ECE względem punktów odniesienia (markdown i JSON) z przebiegu walk-forward."""
    settled = result.settlements()
    agents = sorted({s.forecast.key.agent for s in settled})
    rows: list[dict[str, Any]] = []
    for agent in agents:
        own = [s for s in settled if s.forecast.key.agent == agent]
        m = compute_metrics(own)
        b50, n50 = _baseline_brier(settled, agent, "baseline_50")
        bfreq, nfreq = _baseline_brier(settled, agent, "baseline_freq")
        rows.append(
            {
                "agent": agent,
                "metrics": _metrics_json(m),
                "brier_baseline_50": b50,
                "brier_baseline_50_n": n50,
                "brier_baseline_freq": bfreq,
                "brier_baseline_freq_n": nfreq,
                "experimental": m.experimental,
            }
        )
    by_regime: list[dict[str, Any]] = []
    grouped = group_metrics(
        settled, lambda s: (s.forecast.key.agent, s.forecast.regime, s.forecast.key.horizon)
    )
    for key, m in sorted(grouped.items(), key=lambda kv: str(kv[0])):
        agent, regime, horizon = cast(tuple[str, str, str], key)
        by_regime.append(
            {"agent": agent, "regime": regime, "horizon": horizon, "metrics": _metrics_json(m)}
        )
    doc: dict[str, Any] = {
        "data_hash": result.data_hash,
        "until": iso(ms_to_dt(result.until_ms)),
        "days": len(result.days),
        "first_day": iso(ms_to_dt(result.days[0])) if result.days else None,
        "last_day": iso(ms_to_dt(result.days[-1])) if result.days else None,
        "folds": [
            {"start": iso(ms_to_dt(f.start_ms)), "end": iso(ms_to_dt(f.end_ms))}
            for f in result.folds
        ],
        "evidence": result.counters.evidence,
        "validated": result.counters.validated,
        "skipped": dict(sorted(result.counters.skipped.items())),
        "fit_failures": list(result.counters.fit_failures),
        "unsettleable": len(result.ledger.unsettleable),
        "agents": rows,
        "by_regime": by_regime,
        "params_hash": hashlib.sha256(result.params.dumps().encode()).hexdigest(),
    }
    doc["report_hash"] = hashlib.sha256(
        json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return _markdown(doc), doc


def _metrics_json(m: Metrics) -> dict[str, Any]:
    return {
        "n": m.n,
        "n_p": m.n_p,
        "brier": m.brier,
        "log_loss": m.log_loss,
        "ece": m.ece,
        "n_q": m.n_q,
        "pinball": m.pinball,
        "coverage_90": m.coverage_90,
        "coverage_50": m.coverage_50,
        "up_rate": m.up_rate,
        "bins": [
            {"bin": b.index, "n": b.n, "mean_p": b.mean_p, "freq_up": b.freq_up} for b in m.bins
        ],
    }


def _markdown(doc: Mapping[str, Any]) -> str:
    lines = [
        "## Raport walk-forward agentów (G7p)",
        "",
        f"Dane do {doc['until']} (skrót `{str(doc['data_hash'])[:16]}`), chwile oceny "
        f"{doc['first_day']} … {doc['last_day']} ({doc['days']} dni, o 00:00 UTC, prognozy "
        f"24 h bez nakładania), foldów: {len(doc['folds'])}.",
        f"Dowody: {doc['evidence']}, zwalidowane schematem Evidence v1: {doc['validated']}; "
        f"nierozliczalne: {doc['unsettleable']}.",
        "",
        "| Agent | N | Brier | log-loss | ECE | Brier baseline_50 | Brier baseline_freq "
        "| pinball | pokrycie 90% | pokrycie 50% | Status |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in doc["agents"]:
        m = row["metrics"]
        status = (
            "–"
            if row["experimental"] is None
            else ("eksperymentalny (ECE > 0,05)" if row["experimental"] else "skalibrowany")
        )
        lines.append(
            f"| {row['agent']} | {m['n']} | {_fmt(m['brier'])} | {_fmt(m['log_loss'])} | "
            f"{_fmt(m['ece'])} | {_fmt(row['brier_baseline_50'])} | "
            f"{_fmt(row['brier_baseline_freq'])} | {_fmt(m['pinball'], 5)} | "
            f"{_fmt(m['coverage_90'], 3)} | {_fmt(m['coverage_50'], 3)} | {status} |"
        )
    lines += [
        "",
        "Per reżim (reżim z dowodu agenta Reżim w tej chwili):",
        "",
        "| Agent | Reżim | N | Brier | ECE | pokrycie 90% |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in doc["by_regime"]:
        m = row["metrics"]
        lines.append(
            f"| {row['agent']} | {row['regime']} | {m['n']} | {_fmt(m['brier'])} | "
            f"{_fmt(m['ece'])} | {_fmt(m['coverage_90'], 3)} |"
        )
    lines += ["", f"Skrót raportu: `{doc['report_hash']}`", ""]
    return "\n".join(lines)
