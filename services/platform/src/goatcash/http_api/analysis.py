"""Router dowodów, agentów i ocen: E7 (dowody, agenci, metryki), E9 (ocena aktywa).

- `GET /v1/assets/{asset_id}/evidence`: ostatni dowód każdego agenta dla aktywa (kontrakt
  Evidence v1), paginacja kursorowa po (agent, horyzont).
- `GET /v1/agents`: rejestr agentów z wersją, opisem, statusem (eksperymentalny: ECE > 0,05
  w raporcie walk-forward) i wersją parametrów.
- `GET /v1/agents/{name}/metrics`: metryki Forecast Ledgera na żywo (prognozy o 00:00 UTC
  bez nakładania i wszystkie godzinowe, z adnotacją) i z raportu walk-forward, z oznaczeniem
  źródła (decyzja właściciela 1.12.2026), porównanie z `baseline_50` i `baseline_freq`;
  dla `ml_forecaster` blok walk-forward z przebiegu `fusion-report` (decyzja 03.12.2026, P10).
- `GET /v1/assets/{asset_id}/explanation` (rozszerzenie E8, G8p2): „Dlaczego?”: top 5 udziałów
  SHAP kierunku i mediany z faktów ostatniego dowodu `ml_forecaster` (`explanation.py`).
- `GET /v1/assets/{asset_id}/narrative` (rozszerzenie 07.12.2026, G10p): Narrator i Adwokat
  diabła do ostatniej oceny, z tabeli `narratives` (tekst powstaje w workerze, `narrative.py`).
- `GET /v1/assets/{asset_id}/assessment` (E9): ostatnia ocena aktywa (fuzja albo reguła
  awaryjna, kwantyle, ryzyko z powodami, komunikaty, niezgoda, brakujący agenci); każda
  odpowiedź z oceną zawiera informację o braku porady (F-37).
- `GET /v1/assets/{asset_id}/outlook` (poprawki interfejsu 10.12.2026): „Co może się stać
  w ciągu 24 h”: zakres 80%, szanse ruchu o więcej niż ±5% i wahania na tle normy pary,
  z aktualnej oceny, dowodu agenta Ryzyko i świec dziennych (`outlook.py`).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request

from goatcash.agents.api import (
    AgentParams,
    AgentSpec,
    AnalysisReader,
    MlConfig,
    MlForecasterAgent,
    load_ml_config,
    load_ml_walkforward,
    load_params,
    load_registry,
    load_walkforward_report,
)
from goatcash.fusion.api import AssessmentReader
from goatcash.http_api import cursor as cursors
from goatcash.http_api import explanation as explanations
from goatcash.http_api import narrative as narratives
from goatcash.http_api import outlook as outlooks
from goatcash.http_api.assessment import MAX_AGE, checked_assessment
from goatcash.http_api.errors import responses
from goatcash.http_api.market import EPOCH, AssetId, Cursor, Reader
from goatcash.http_api.schemas import (
    Agent,
    AgentMetrics,
    Assessment,
    AssetNarrative,
    BrierPoint,
    CalibrationBin,
    Evidence,
    ForecastExplanation,
    Horizon,
    MetricsBlock,
    Outlook,
    Page,
    RegimeMetrics,
)
from goatcash.ledger.api import (
    DAY_MS,
    MIN_SETTLED,
    Metrics,
    Settlement,
    compute_metrics,
    group_metrics,
    non_overlapping,
)
from goatcash.llm.api import EVERY_H, narrated
from goatcash.signals.api import macro_event_in, outlook_bucket, outlook_z

router = APIRouter(tags=["analysis"])
Limit = Annotated[int, Query(ge=1, le=200, description="liczba elementów na stronie")]
AgentName = Annotated[
    str,
    Path(
        description="nazwa agenta z rejestru", pattern=r"^[a-z][a-z0-9_]{0,40}$", examples=["trend"]
    ),
]
BASELINES = ("baseline_50", "baseline_freq")


def analysis(request: Request) -> AnalysisReader:
    found: AnalysisReader | None = getattr(request.app.state, "analysis", None)
    if found is None:
        raise HTTPException(status_code=503, detail="Dane analizy nie są skonfigurowane.")
    return found


Analysis = Annotated[AnalysisReader, Depends(analysis)]


@router.get(
    "/assets/{asset_id}/evidence",
    summary="Dowody agentów dla aktywa",
    operation_id="listEvidence",
    responses=responses(400, 404, 422, 503),
)
def list_evidence(  # noqa: PLR0913, PLR0917 (parametry zapytania i zależności)
    asset_id: AssetId,
    store: Reader,
    data: Analysis,
    horizon: Annotated[Horizon | None, Query(description="filtr horyzontu")] = None,
    cursor: Cursor = None,
    limit: Limit = 50,
) -> Page[Evidence]:
    """Ostatni dowód każdego agenta dla aktywa (kontrakt Evidence v1), alfabetycznie po agencie."""
    asset = store.get_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Nie ma aktywa o tym identyfikatorze.")
    scope = f"{asset_id}:{horizon or ''}"
    after = None if cursor is None else cursors.decode_agent_key(scope, cursor)
    items = list(data.latest_evidence(asset.symbol, horizon))
    if after is not None:
        items = [e for e in items if f"{e.agent.name}:{e.horizon}" > after]
    page = items[:limit]
    nxt = None
    if len(items) > limit:
        last = page[-1]
        nxt = cursors.encode("evidence", scope, f"{last.agent.name}:{last.horizon}")
    return Page[Evidence](
        items=[Evidence.model_validate(e.to_contract()) for e in page], next_cursor=nxt
    )


def narrative_reader(request: Request) -> narratives.NarrativeReader:
    found: narratives.NarrativeReader | None = getattr(request.app.state, "narratives", None)
    if found is None:
        raise HTTPException(status_code=503, detail="Narracje nie są skonfigurowane.")
    return found


Narratives = Annotated[narratives.NarrativeReader, Depends(narrative_reader)]


@router.get(
    "/assets/{asset_id}/narrative",
    summary="Narracja i kontrargument do oceny aktywa",
    operation_id="getNarrative",
    responses=responses(404, 422, 503),
)
def get_narrative(
    asset_id: AssetId, store: Reader, data: Narratives, request: Request
) -> AssetNarrative:
    """Opis ostatniej oceny aktywa (Narrator) i najmocniejszy kontrargument (Adwokat diabła),
    z odnośnikami do dowodów agentów. Tekst modelu językowego albo szablonu platformy (pole
    `source`), sprawdzony walidatorem liczb i nazw aktywów.

    Wyniki analizy w formie informacyjnej; to nie jest porada inwestycyjna (pole `disclaimer`).
    """
    asset = store.get_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Nie ma aktywa o tym identyfikatorze.")
    now = request.app.state.clock()
    stored = assessments(request).latest(asset.symbol, narratives.HORIZON, since=now - MAX_AGE)
    current = None if stored is None else checked_assessment(stored, now)
    if stored is None or current is None:
        raise HTTPException(status_code=404, detail="Brak aktualnej narracji tego aktywa.")
    # Narracja oceny sprzed najwyżej `EVERY_H` godzin (reguła workera `due`), więc okno odczytu
    # = EVERY_H + MAX_AGE; czy opisuje bieżącą ocenę, rozstrzyga `narratives.current_rows`.
    rows = data.latest(
        asset.symbol, narratives.HORIZON, since=now - MAX_AGE - timedelta(hours=EVERY_H)
    )
    found = narratives.build(asset.symbol, narratives.current_rows(rows, narrated(stored)))
    if found is None:
        raise HTTPException(status_code=404, detail="Brak aktualnej narracji tego aktywa.")
    return found


@router.get(
    "/assets/{asset_id}/explanation",
    summary="Wyjaśnienie prognozy modelu ML (SHAP)",
    operation_id="getExplanation",
    responses=responses(404, 422, 503),
)
def get_explanation(
    asset_id: AssetId, store: Reader, data: Analysis, request: Request
) -> ForecastExplanation:
    """„Dlaczego?”: które cechy najbardziej przesunęły prognozę 24 h modelu `ml_forecaster`
    (top 5 wartości Shapleya dla kierunku i mediany zwrotu), z aktualnego dowodu.

    Wyniki analizy w formie informacyjnej; to nie jest porada inwestycyjna (pole `disclaimer`).
    """
    asset = store.get_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Nie ma aktywa o tym identyfikatorze.")
    latest = [
        e
        for e in data.latest_evidence(asset.symbol, explanations.HORIZON)
        if e.agent.name == explanations.ML_AGENT
    ]
    found = None if not latest else explanations.build(latest[0], request.app.state.clock())
    if found is None:
        raise HTTPException(
            status_code=404, detail="Brak aktualnego wyjaśnienia prognozy modelu dla tego aktywa."
        )
    return found


def assessments(request: Request) -> AssessmentReader:
    found: AssessmentReader | None = getattr(request.app.state, "assessments", None)
    if found is None:
        raise HTTPException(status_code=503, detail="Oceny nie są skonfigurowane.")
    return found


Assessments = Annotated[AssessmentReader, Depends(assessments)]


@router.get(
    "/assets/{asset_id}/assessment",
    summary="Bieżąca ocena aktywa",
    operation_id="getAssessment",
    responses=responses(404, 422, 503),
)
def get_assessment(
    asset_id: AssetId,
    store: Reader,
    data: Assessments,
    request: Request,
    horizon: Annotated[Horizon, Query(description="horyzont oceny")] = "1d",
) -> Assessment:
    """Ostatnia ocena aktywa po fuzji dowodów (E9): kierunek, scenariusze, ryzyko, komunikaty.

    Wyniki analizy w formie informacyjnej; to nie jest porada inwestycyjna (pole `disclaimer`).
    """
    asset = store.get_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Nie ma aktywa o tym identyfikatorze.")
    now = request.app.state.clock()
    stored = data.latest(asset.symbol, horizon, since=now - MAX_AGE)
    found = None if stored is None else checked_assessment(stored, now)
    if found is None:
        raise HTTPException(
            status_code=404, detail="Brak aktualnej oceny tego aktywa dla horyzontu."
        )
    return found


@router.get(
    "/assets/{asset_id}/outlook",
    summary="Perspektywa ceny na 24 h",
    operation_id="getOutlook",
    responses=responses(404, 422, 503),
)
def get_outlook(
    asset_id: AssetId, store: Reader, data: Assessments, analysis: Analysis, request: Request
) -> Outlook:
    """„Co może się stać w ciągu 24 h”: zakres zmiany ceny (80%), szanse spadku i wzrostu
    o więcej niż 5% oraz wahania na tle normy pary (metody: `docs/praca/metody.md`, 6b).

    Wyniki analizy w formie informacyjnej; to nie jest porada inwestycyjna (pole `disclaimer`).
    """
    asset = store.get_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Nie ma aktywa o tym identyfikatorze.")
    now = request.app.state.clock()
    stored = data.latest(asset.symbol, "1d", since=now - MAX_AGE)
    current = None if stored is None else checked_assessment(stored, now)
    if current is None:
        raise HTTPException(
            status_code=404, detail="Brak aktualnej oceny tego aktywa dla horyzontu."
        )
    sigma = outlooks.risk_sigma(analysis.latest_evidence(asset.symbol, "1d"), now)
    bars = [] if sigma is None else store.candles(asset_id, "1d", None, outlooks.DAILY_CANDLES)
    hourly = (
        []
        if sigma is None
        else list(reversed(store.candles(asset_id, "1h", None, outlooks.HOURLY_CANDLES)))
    )
    bucket = outlook_bucket([float(b.close) for b in hourly], [b.ts_ms for b in hourly])
    now_ms = int(now.timestamp() * 1000)
    event, beyond = macro_event_in(now_ms, 24)
    # godzina decyzji UTC: kwantyle z tej godziny (recenzja S27d, K1: rytm dobowy σ i koszyka)
    hour = (now_ms // 3_600_000) % 24
    return outlooks.build(
        current,
        sigma,
        [float(b.close) for b in reversed(bars)],
        z=outlook_z(bucket, hour),
        macro=event is not None or beyond,
        bucket=bucket,
    )


def _status(spec: AgentSpec, params: AgentParams | None, ml: MlConfig) -> str:
    if spec.kind == MlForecasterAgent.kind:
        # Model ML (E8): status z przypiętego artefaktu (config/ml_forecaster.json); brak
        # przypięcia = disabled, ECE > 0,05 w raporcie G8p = experimental.
        if ml.artifact_id is None:
            return "disabled"
        return "experimental" if ml.experimental else "active"
    if spec.calibrated and (params is None or params.section_json(spec.kind) is None):
        return "disabled"
    if params is not None and params.experimental.get(spec.name):
        return "experimental"
    return "active"


@router.get("/agents", summary="Rejestr agentów", operation_id="listAgents")
def list_agents() -> list[Agent]:
    """Agenci analityczni z wersjami, horyzontami, statusem i wersją parametrów (E7)."""
    params = load_params()
    ml = load_ml_config()
    out: list[Agent] = []
    for spec in load_registry():
        version = None
        if spec.calibrated and params is not None:
            version = params.section_version(spec.kind)
        if spec.kind == MlForecasterAgent.kind:
            version = ml.artifact_id
        out.append(
            Agent(
                name=spec.name,
                version=spec.version,
                description=spec.description,
                horizons=cast(list[Horizon], list(spec.horizons)),
                kind=spec.kind,
                calibrated=spec.calibrated,
                status=cast(Any, _status(spec, params, ml)),
                model_version=version,
            )
        )
    return out


def _baseline_brier(
    settled: Sequence[Settlement], keys: set[tuple[str, int]], baseline: str
) -> float | None:
    values = [
        s.brier
        for s in settled
        if s.forecast.key.agent == baseline
        and s.brier is not None
        and (s.forecast.key.asset, s.forecast.key.as_of_ms) in keys
    ]
    return None if not values else sum(values) / len(values)


def _block(
    metrics: Metrics, regimes: list[RegimeMetrics], b50: float | None, bf: float | None
) -> MetricsBlock:
    return MetricsBlock(
        n=metrics.n,
        enough=metrics.enough,
        brier=metrics.brier,
        log_loss=metrics.log_loss,
        ece=metrics.ece,
        pinball=metrics.pinball,
        coverage_90=metrics.coverage_90,
        coverage_50=metrics.coverage_50,
        brier_baseline_50=b50,
        brier_baseline_freq=bf,
        experimental=metrics.experimental,
        calibration=[
            CalibrationBin(bin=b.index, n=b.n, mean_p=b.mean_p, freq_up=b.freq_up)
            for b in metrics.bins
        ],
        by_regime=regimes,
    )


def live_block(name: str, settled: Sequence[Settlement]) -> MetricsBlock:
    """Metryki agenta i punktów odniesienia na tych samych (aktyw, as_of) z prognozą p_up."""
    own = [s for s in settled if s.forecast.key.agent == name]
    keys = {(s.forecast.key.asset, s.forecast.key.as_of_ms) for s in own if s.brier is not None}
    regimes = [
        RegimeMetrics(
            regime=cast(Any, str(regime)),
            n=m.n,
            brier=m.brier,
            ece=m.ece,
            coverage_90=m.coverage_90,
        )
        for regime, m in sorted(
            group_metrics(own, lambda s: s.forecast.regime).items(), key=lambda kv: str(kv[0])
        )
    ]
    return _block(
        compute_metrics(own),
        regimes,
        _baseline_brier(settled, keys, "baseline_50"),
        _baseline_brier(settled, keys, "baseline_freq"),
    )


def brier_by_day(name: str, settled: Sequence[Settlement]) -> list[BrierPoint]:
    """Brier w czasie: średnia z prognoz agenta (z p_up) według dnia UTC chwili oceny;
    punkty odniesienia na tych samych (aktywo, as_of), jak w `live_block`."""
    days: dict[int, list[Settlement]] = {}
    for s in settled:
        if s.forecast.key.agent == name and s.brier is not None:
            days.setdefault(s.forecast.key.as_of_ms // DAY_MS, []).append(s)
    out: list[BrierPoint] = []
    for day in sorted(days):
        own = days[day]
        keys = {(s.forecast.key.asset, s.forecast.key.as_of_ms) for s in own}
        metrics = compute_metrics(own)
        if metrics.brier is None:
            continue
        out.append(
            BrierPoint(
                day=(EPOCH + timedelta(days=day)).date().isoformat(),
                n=len(own),
                brier=metrics.brier,
                brier_baseline_50=_baseline_brier(settled, keys, "baseline_50"),
                brier_baseline_freq=_baseline_brier(settled, keys, "baseline_freq"),
            )
        )
    return out


def walk_forward_block(name: str, doc: dict[str, Any]) -> MetricsBlock | None:
    row = next((r for r in doc.get("agents", []) if r.get("agent") == name), None)
    if row is None:
        return None
    m = row["metrics"]
    regimes = [
        RegimeMetrics(
            regime=r["regime"],
            n=r["metrics"]["n"],
            brier=r["metrics"]["brier"],
            ece=r["metrics"]["ece"],
            coverage_90=r["metrics"]["coverage_90"],
        )
        for r in doc.get("by_regime", [])
        if r.get("agent") == name
    ]
    return MetricsBlock(
        n=m["n"],
        enough=m["n"] >= MIN_SETTLED,
        brier=m["brier"],
        log_loss=m["log_loss"],
        ece=m["ece"],
        pinball=m["pinball"],
        coverage_90=m["coverage_90"],
        coverage_50=m["coverage_50"],
        brier_baseline_50=row["brier_baseline_50"],
        brier_baseline_freq=row["brier_baseline_freq"],
        experimental=row["experimental"],
        calibration=[
            CalibrationBin(bin=b["bin"], n=b["n"], mean_p=b["mean_p"], freq_up=b["freq_up"])
            for b in m["bins"]
        ],
        by_regime=regimes,
    )


@router.get(
    "/agents/{name}/metrics",
    summary="Metryki agenta (Forecast Ledger)",
    operation_id="getAgentMetrics",
    responses=responses(404, 422, 503),
)
def agent_metrics(name: AgentName, data: Analysis) -> AgentMetrics:
    """Brier, log-loss, ECE, pinball i pokrycie: na żywo (Ledger) i z walk-forward (E7)."""
    if name not in {s.name for s in load_registry()}:
        raise HTTPException(status_code=404, detail="Nie ma agenta o tej nazwie.")
    settled = data.settlements([name, *BASELINES])
    report = load_walkforward_report()
    period = None
    if report is not None and report.get("first_day") and report.get("last_day"):
        period = f"{report['first_day']} … {report['last_day']}"
    if any(s.name == name and s.kind == MlForecasterAgent.kind for s in load_registry()):
        # Model ML (E8) nie jest w walk-forward E7: blok z przebiegu `fusion-report` (P10).
        block = load_ml_walkforward()
        report = None if block is None else {"agents": [block], "by_regime": []}
        period = None if block is None else str(block["period"])
    return AgentMetrics(
        agent=name,
        horizon="1d",
        min_settled=MIN_SETTLED,
        live=live_block(name, non_overlapping(settled)),
        live_all_hours=live_block(name, settled),
        live_unsettleable=data.unsettleable(name),
        walk_forward=None if report is None else walk_forward_block(name, report),
        walk_forward_period=period,
        brier_by_day=brier_by_day(name, settled),
    )
