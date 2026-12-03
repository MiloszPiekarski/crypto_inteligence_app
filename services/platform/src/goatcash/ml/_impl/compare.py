"""Porównanie `ml_forecaster` z agentami E7 i punktami odniesienia (lista „Po G7p”, punkt 4).

Prognozy modelu ze zbioru zamkniętego (`as_of` o 00:00 UTC, okna 24 h rozłączne) są zapisywane
i rozliczane przez Forecast Ledger E7 (`goatcash.ledger.api`: te same definicje Brier,
log-loss, pinball pięciu kwantyli kontraktu, pokrycia q05–q95 i q25–q75, ECE). Rozliczenia
agentów E7 pochodzą z ich walk-forward (`goatcash.agents.api.run_walk_forward`) na tych samych
świecach (ten sam hash świec, sprawdzany przez wywołującego) i dniach. Każdy wiersz
porównuje agenta i model na wspólnych (aktyw, dzień): agent, który w danym dniu nie wydał
dowodu (np. rozgrzewka), nie dostaje przewagi ani kary za ten dzień.

Moduł nie importuje `goatcash.agents` (agent `ml_forecaster` w rejestrze E7 będzie importował
`goatcash.ml.api`); rozliczenia agentów przekazuje skrypt `python -m goatcash.ml`.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from goatcash.features.api import Pair
from goatcash.ledger.api import Forecast, ForecastKey, Metrics, Settlement, compute_metrics, settle
from goatcash.ml._impl.artifact import AGENT_NAME, AGENT_VERSION
from goatcash.ml._impl.labels import DAY_MS
from goatcash.ml._impl.metrics import BRIER_MARGIN, auc, brier_advantage
from goatcash.ml._impl.models import CONTRACT_LEVELS, columns
from goatcash.ml._impl.pipeline import Predictions

HORIZON = "1d"
SECTION = "## 3a. Porównanie z agentami E7 i punktami odniesienia"


def ml_settlements(
    pred: Predictions, pairs: Sequence[Pair], *, version: str = AGENT_VERSION
) -> list[Settlement]:
    """Prognozy modelu z 00:00 UTC zapisane i rozliczone tak, jak Ledger rozlicza agentów."""
    out: list[Settlement] = []
    cols = columns(CONTRACT_LEVELS)
    for i in np.flatnonzero(pred.as_of % DAY_MS == 0).tolist():
        q = tuple(float(v) for v in pred.quantiles[i, cols])
        p = float(pred.p_up[i])
        as_of = int(pred.as_of[i])
        asset = pairs[int(pred.pair_idx[i])].base
        digest = hashlib.sha256(repr((asset, as_of, p, q)).encode()).hexdigest()
        forecast = Forecast(
            key=ForecastKey(AGENT_NAME, version, asset, HORIZON, as_of),
            content_hash=digest,
            recorded_at_ms=as_of,
            p_up=p,
            quantiles=(q[0], q[1], q[2], q[3], q[4]),
            regime="unknown",
            source="walk_forward",
        )
        out.append(settle(forecast, float(pred.ret[i])))
    return out


@dataclass(frozen=True, slots=True)
class Row:
    """Agent E7 i `ml_forecaster` na tych samych (aktyw, dzień)."""

    agent: str
    n: int
    agent_metrics: Metrics
    model_metrics: Metrics
    agent_auc: float | None
    model_auc: float | None


def _key(s: Settlement) -> tuple[str, int]:
    return (s.forecast.key.asset, s.forecast.key.as_of_ms)


def _auc(items: Sequence[Settlement]) -> float | None:
    with_p = [s for s in items if s.forecast.p_up is not None]
    if not with_p:
        return None
    value = auc(
        [float(s.forecast.p_up or 0.0) for s in with_p], [int(s.outcome_up) for s in with_p]
    )
    return None if math.isnan(value) else value


def compare(
    model: Sequence[Settlement], agents: Sequence[Settlement], *, start_ms: int, end_ms: int
) -> list[Row]:
    """Wiersz na agenta E7: metryki agenta i modelu na wspólnych (aktyw, dzień) z [start, end)."""

    def inside(s: Settlement) -> bool:
        k = s.forecast.key
        return k.horizon == HORIZON and start_ms <= k.as_of_ms < end_ms and k.as_of_ms % DAY_MS == 0

    own = {_key(s): s for s in model if inside(s)}
    rows: list[Row] = []
    for name in sorted({s.forecast.key.agent for s in agents} - {AGENT_NAME}):
        theirs = {_key(s): s for s in agents if s.forecast.key.agent == name and inside(s)}
        common = sorted(set(theirs) & set(own))
        if not common:
            continue
        a = [theirs[k] for k in common]
        m = [own[k] for k in common]
        rows.append(
            Row(
                agent=name,
                n=len(common),
                agent_metrics=compute_metrics(a),
                model_metrics=compute_metrics(m),
                agent_auc=_auc(a),
                model_auc=_auc(m),
            )
        )
    return rows


def _f(x: float | None, digits: int = 4) -> str:
    if x is None or not math.isfinite(x):
        return "–"
    return f"{x:.{digits}f}".replace(".", ",")


def _p(x: float | None) -> str:
    if x is None or not math.isfinite(x):
        return "–"
    return f"{100 * x:.1f}%".replace(".", ",")


def render(rows: Sequence[Row], *, data_hash: str, window: str) -> str:
    """Sekcja raportu: tabela agent vs model (Ledger E7) i jawne wnioski o przewadze."""
    out = [
        SECTION,
        "",
        f"Zbiór zamknięty ({window}), prognozy z 00:00 UTC; świece te same co w walk-forward"
        f" agentów E7 (hash `{data_hash}`). Metryki z Forecast Ledger E7 (`goatcash.ledger`),"
        " na wspólnych (aktyw, dzień) agenta i modelu. Agenci skalibrowani walk-forward E7"
        " (parametry z danych znanych na początku foldu).",
        "",
        "| Agent E7 | N | Brier agenta | Brier modelu | log-loss agenta | log-loss modelu |"
        " ECE agenta | ECE modelu | AUC agenta | AUC modelu | pinball agenta | pinball modelu |"
        " pokrycie q05–q95 agent / model | pokrycie q25–q75 agent / model |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        a, m = r.agent_metrics, r.model_metrics
        out.append(
            f"| `{r.agent}` | {r.n} | {_f(a.brier)} | {_f(m.brier)} | {_f(a.log_loss)} |"
            f" {_f(m.log_loss)} | {_f(a.ece)} | {_f(m.ece)} | {_f(r.agent_auc, 3)} |"
            f" {_f(r.model_auc, 3)} | {_f(a.pinball, 5)} | {_f(m.pinball, 5)} |"
            f" {_p(a.coverage_90)} / {_p(m.coverage_90)} |"
            f" {_p(a.coverage_50)} / {_p(m.coverage_50)} |"
        )
    out += [
        "",
        "Wnioski (Brier, niższy = lepszy; przewaga od różnicy"
        f" {_f(BRIER_MARGIN, 3)}, bez testu istotności w ścieżce pracy):",
        "",
    ]
    for r in rows:
        a, m = r.agent_metrics.brier, r.model_metrics.brier
        if a is None or m is None:
            out.append(f"- `{r.agent}`: brak `p_up` (tylko kwantyle), porównanie pinball.")
        elif brier_advantage(m, a):
            out.append(f"- `{r.agent}`: model lepszy o {_f(a - m)} (N = {r.n}).")
        elif m < a:
            out.append(
                f"- `{r.agent}`: **brak przewagi modelu**: różnica {_f(a - m)} poniżej progu"
                f" {_f(BRIER_MARGIN, 3)} ({_f(m)} vs {_f(a)}, N = {r.n})."
            )
        else:
            out.append(f"- `{r.agent}`: **brak przewagi modelu** ({_f(m)} vs {_f(a)}, N = {r.n}).")
    if not rows:
        out.append("- brak wspólnych prognoz agentów E7 i modelu w zbiorze zamkniętym.")
    out.append("")
    return "\n".join(out)
