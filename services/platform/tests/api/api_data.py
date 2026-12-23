"""Dane syntetyczne testów API (E6): cena referencyjna 1h trzech aktywów z lukami.

- BTC: 10 pełnych dni od 2026-01-05 00:00 UTC bez luk;
- ETH: te same dni, ale bez świecy 2026-01-07 05:00 (okres 4h 04:00-08:00 i cały
  2026-01-07 niepełne) i bez ostatniej doby poza ostatnią świecą (wolumen 24 h = null);
- SOL: 30 świec, ostatnia doba niepełna;
- DOGE: aktywo bez świec (jest na liście aktywów, nie ma go w przeglądzie).
Ceny to liczby dziesiętne z 8 miejscami po przecinku (jak z giełd), deterministyczne.
"""

from __future__ import annotations

import random
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

import schemathesis
from fastapi import FastAPI
from hypothesis import strategies as st
from schemathesis.specs.openapi import checks as openapi_checks

from goatcash.agents.api import AgentRef, Evidence, InMemoryAnalysisReader, Quantiles
from goatcash.backtest.api import AssessmentPoint, InMemoryAssessmentSource, InMemoryBacktestData
from goatcash.features.api import InMemoryRefSource, Pair
from goatcash.fusion.api import (
    EvidenceIn,
    FusionParams,
    InMemoryAssessmentReader,
    StoredAssessment,
    build_assessment,
    load_rules,
    load_templates,
    payload,
)
from goatcash.http_api.limits import MAX_BODY_BYTES, TOO_LARGE
from goatcash.ledger.api import Forecast, ForecastKey, Settlement, settle
from goatcash.llm.api import (
    Gateway,
    InMemoryNarrativeStore,
    MemoryGuard,
    NarrationJob,
    Narrator,
    load_config,
    universe_validator,
)
from goatcash.marketdata.api import HOUR_MS, InMemoryReader, RefCandle, asset_public_id
from goatcash.signals.api import (
    BarrierSpec,
    InMemorySignalStore,
    Plan,
    StoredSignal,
    from_plan,
    make_plan,
)

QUOTE = "USDT"
NAMES = {"BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana", "DOGE": "Dogecoin", "USDT": "Tether"}
START_MS = int(datetime(2026, 1, 5, tzinfo=UTC).timestamp() * 1000)
DAYS = 10
ETH_MISSING_MS = int(datetime(2026, 1, 7, 5, tzinfo=UTC).timestamp() * 1000)
DQ = {"BTC": ["ok", "ok"], "ETH": ["ok", "degraded"], "SOL": ["stale", "ok"]}
Q8 = Decimal("0.00000001")


def _series(base: str, start_ms: int, hours: int, rng: random.Random) -> list[RefCandle]:
    price = Decimal(rng.randint(50, 50_000))
    out: list[RefCandle] = []
    for i in range(hours):
        o = price
        c = (o * Decimal(1 + rng.uniform(-0.02, 0.02))).quantize(Q8)
        h = (max(o, c) * Decimal(1 + rng.uniform(0, 0.01))).quantize(Q8)
        low = (min(o, c) * Decimal(1 - rng.uniform(0, 0.01))).quantize(Q8)
        v = Decimal(rng.randint(0, 10**9)) / 1000
        out.append(
            RefCandle(
                base,
                QUOTE,
                "1h",
                start_ms + i * HOUR_MS,
                o,
                h,
                low,
                c,
                v,
                ("okx", "bybit"),
                "median",
            )
        )
        price = c
    return out


def refs() -> list[RefCandle]:
    rng = random.Random(20261128)
    btc = _series("BTC", START_MS, DAYS * 24, rng)
    eth = [r for r in _series("ETH", START_MS, DAYS * 24, rng) if r.ts_ms != ETH_MISSING_MS]
    last = START_MS + (DAYS * 24 - 1) * HOUR_MS
    eth = [r for r in eth if r.ts_ms < last - 23 * HOUR_MS or r.ts_ms == last]
    sol = _series("SOL", START_MS + 5 * 24 * HOUR_MS, 30, rng)
    return btc + eth + sol


def reader() -> InMemoryReader:
    return InMemoryReader(QUOTE, NAMES, refs(), DQ)


def backtest_points() -> list[AssessmentPoint]:
    """Oceny BTC co godzinę przez dni 2–8 (zapis 5 min po `as_of`), `p_up` zmienia się co
    12 h między 0,6 i 0,45; dzień 5 bez ocen (luka: decyzje bez aktualnej oceny)."""
    out: list[AssessmentPoint] = []
    for i in range(2 * 24, 8 * 24):
        if 5 * 24 <= i < 6 * 24:
            continue
        t = START_MS + i * HOUR_MS
        out.append(AssessmentPoint(t, t + 300_000, 0.6 if (i // 12) % 2 == 0 else 0.45))
    return out


def backtest_data() -> InMemoryBacktestData:
    """Dane backtestu = te same świece co czytnik rynku (zapis godzinę po początku świecy)."""
    candles = refs()
    ingested = {(r.base, r.quote, r.ts_ms): r.ts_ms + HOUR_MS for r in candles}
    return InMemoryBacktestData(
        InMemoryRefSource.from_ref_candles(candles, ingested_at_ms=ingested),
        InMemoryAssessmentSource({Pair("BTC", QUOTE): backtest_points()}),
    )


class Failing:
    """Czytnik, którego baza nie odpowiada (albo który ma błąd w kodzie)."""

    def __init__(self, exc: Exception) -> None:
        self.exc = exc

    def list_assets(self, after: str | None, limit: int) -> Any:
        raise self.exc

    def get_asset(self, public_id: UUID) -> Any:
        raise self.exc

    def candles(self, public_id: UUID, timeframe: Any, before_ms: int | None, limit: int) -> Any:
        raise self.exc

    def overview(self) -> Any:
        raise self.exc


# Endpointy E7 (od PR 2 E7) i E9 (ocena, od PR 2 E9) działają: Schemathesis sprawdza wszystkie.
POSITIVE_DATA_ACCEPTANCE = cast(Any, openapi_checks.positive_data_acceptance)  # pyright: ignore[reportUnknownMemberType]
NEGATIVE_DATA_REJECTION = cast(Any, openapi_checks.negative_data_rejection)  # pyright: ignore[reportUnknownMemberType]
LATER_STAGES: set[str] = set()
KNOWN_ASSETS = [str(asset_public_id(s)) for s in sorted(NAMES) if s != QUOTE]
AGENT_NAMES = ["trend", "risk", "regime", "historical", "baseline_50", "baseline_freq", "nieznany"]
DAY_MS = 24 * HOUR_MS
EVIDENCE_DAYS = 40


def _dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


def _evidence(agent: str, asset: str, as_of_ms: int, rng: random.Random) -> Evidence:
    p_up = None if agent == "risk" else round(rng.uniform(0.3, 0.7), 6)
    s = rng.uniform(0.02, 0.05)
    quantiles = (
        Quantiles(q05=-1.645 * s, q25=-0.674 * s, q50=0.0, q75=0.674 * s, q95=1.645 * s)
        if agent in {"risk", "historical"}
        else None
    )
    return Evidence(
        evidence_id=UUID(int=rng.getrandbits(128) | (0x7 << 76)),
        agent=AgentRef(name=agent, version="1.0.0"),
        model_version=None,
        asset=asset,
        horizon="1d",
        as_of=_dt(as_of_ms),
        data_cutoff=_dt(as_of_ms),
        p_up=0.5 if agent == "baseline_50" else p_up,
        quantiles=quantiles,
        regime_view="range" if agent == "regime" else None,
        facts={"probe": round(rng.uniform(0, 1), 6), "method": agent},
        invalidation="Dowód traci ważność po 24 h.",
        status="active",
    )


def analysis() -> InMemoryAnalysisReader:
    """Dowody (dwie chwile na aktywo, ostatnia wygrywa) i rozliczenia 40 dni o 00:00 UTC
    oraz dodatkowych godzin (prognozy nakładające się) dla agentów i punktów odniesienia."""
    rng = random.Random(20261201)
    evidence: list[Evidence] = []
    for asset in ("BTC", "ETH", "SOL"):
        for as_of in (START_MS + 8 * DAY_MS, START_MS + 9 * DAY_MS):
            evidence.extend(_evidence(a, asset, as_of, rng) for a in AGENT_NAMES[:-1])
    settled: list[Settlement] = []
    regimes = ["trend_up", "trend_down", "range", "high_volatility", "crisis", "unknown"]
    for day in range(EVIDENCE_DAYS):
        for hour in (0, 6, 13):
            as_of = START_MS - EVIDENCE_DAYS * DAY_MS + day * DAY_MS + hour * HOUR_MS
            for asset in ("BTC", "ETH"):
                r = rng.gauss(0.001, 0.03)
                regime = regimes[(day + hour) % len(regimes)]
                for agent in AGENT_NAMES[:-1]:
                    ev = _evidence(agent, asset, as_of, rng)
                    q = ev.quantiles
                    forecast = Forecast(
                        ForecastKey(agent, "1.0.0", asset, "1d", as_of),
                        ev.content_hash(),
                        as_of,
                        ev.p_up,
                        None if q is None else q.as_tuple(),
                        regime,
                        "live",
                    )
                    settled.append(settle(forecast, r))
    return InMemoryAnalysisReader(evidence, settled, {"trend": 2})


RULES = load_rules()
TEMPLATES = load_templates(r.code for r in RULES.rules)
FUSION = FusionParams(
    data_hash="0" * 64,
    cutoff="2026-01-01T00:00:00Z",
    code_version="test",
    run="test",
    method="fusion",
    best_agent="trend",
    weights={"trend": 1.0, "historical": 0.4},
    iso_x=(0.0, 1.0),
    iso_y=(0.0, 1.0),
    quantile_weights={"risk": 1.0, "historical": 0.5},
    climatology=(-0.05, -0.01, 0.0, 0.01, 0.05),
    quantile_offsets={"q25-q75": 0.001, "q05-q95": 0.002},
    thresholds={"var_95": 0.05, "disagreement_js": 0.01},
    threshold_period="2025-01-01T00:00:00Z – 2026-01-01T00:00:00Z",
)
FALLBACK = replace(FUSION, method="best_agent", best_agent="regime")


def stored_assessment(
    asset: str, as_of_ms: int, rng: random.Random, *, params: FusionParams, dq: str | None
) -> StoredAssessment:
    """Ocena zbudowana prawdziwym kodem E9 (fuzja, ryzyko, szablony) z dowodów syntetycznych."""
    return assessment_with_evidence(asset, as_of_ms, rng, params=params, dq=dq)[0]


def assessment_with_evidence(
    asset: str, as_of_ms: int, rng: random.Random, *, params: FusionParams, dq: str | None
) -> tuple[StoredAssessment, list[Evidence]]:
    """Ocena (jak `stored_assessment`) i dowody, z których powstała (narracje, G10p)."""
    ev = [_evidence(a, asset, as_of_ms, rng) for a in AGENT_NAMES[:-1]]
    items = [
        EvidenceIn(
            agent=e.agent.name,
            evidence_id=str(e.evidence_id),
            as_of_ms=as_of_ms,
            horizon="1d",
            p_up=e.p_up,
            quantiles=None if e.quantiles is None else e.quantiles.as_tuple(),
            regime_view=e.regime_view,
        )
        for e in ev
        if e.agent.name != "regime"  # brak aktualnego dowodu Reżimu: adnotacja i brak kierunku
        or params is FUSION
    ]
    a = build_assessment(
        asset,
        as_of_ms,
        items,
        dq,
        params=params,
        rules=RULES,
        templates=TEMPLATES,
        expected_agents=AGENT_NAMES[:-1],
    )
    assert a is not None
    body = payload(
        a,
        assessment_id=UUID(int=rng.getrandbits(128) | (0x7 << 76)),
        quote=QUOTE,
        evidence_ids=a.evidence_ids,
    )
    reasons = [
        {"code": r.code, "severity": r.severity, "input": r.input, "value": r.value,
         "threshold": r.threshold}
        for r in a.risk.reasons
    ]  # fmt: skip
    return StoredAssessment(body, reasons), ev


def _signal(pair: str, side: str, as_of_ms: int, confidence: float) -> StoredSignal:
    plan = make_plan(
        pair,
        "long" if side == "long" else "short",
        BarrierSpec(24, 1.0),
        as_of_ms=as_of_ms,
        price=100.0,
        sigma_h=0.01,
        confidence=confidence,
    )
    assert isinstance(plan, Plan)
    return from_plan(
        plan, quote=QUOTE, model_version="test", type_status="testowy", now_ms=as_of_ms
    )


def signal_rows() -> list[StoredSignal]:
    """Sygnały E19a do testów API: aktywny (BTC), zamknięty na celu (ETH) i na stopie (SOL)."""
    now = START_MS + 9 * DAY_MS
    active = _signal("BTC/USDT", "long", now, 0.66)
    tp = _signal("ETH/USDT", "long", now - 3 * DAY_MS, 0.71)
    tp = replace(
        tp,
        status="closed_tp",
        entry_ms=tp.as_of_ms,
        entry_price=tp.entry_high,
        exit_ms=tp.as_of_ms + 5 * HOUR_MS,
        exit_price=tp.target1,
        net=0.045,
    )
    sl = _signal("SOL/USDT", "short", now - 2 * DAY_MS, 0.62)
    sl = replace(
        sl,
        status="closed_sl",
        entry_ms=sl.as_of_ms,
        entry_price=sl.entry_low,
        exit_ms=sl.as_of_ms + 7 * HOUR_MS,
        exit_price=sl.stop,
        net=-0.052,
    )
    return [active, tp, sl]


def insert_signals(conn: Any) -> None:
    """Te same sygnały w tabeli `signals` (test API na Postgresie)."""
    for s in signal_rows():
        conn.execute(
            "INSERT INTO signals (public_id, asset_id, quote_asset_id, side, signal_type, "
            "model_version, type_status, as_of, price, entry_low, entry_high, stop, target1, "
            "target2, entry_valid_until, close_by, confidence, expected_net, status, entry_at, "
            "entry_price, exit_at, exit_price, net, created_at) SELECT %s, a.asset_id, "
            "q.asset_id, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
            "%s, %s, %s, %s "
            "FROM assets a, assets q WHERE a.symbol = %s AND q.symbol = %s",
            (
                s.public_id, s.side, s.signal_type, s.model_version, s.type_status,
                _dt(s.as_of_ms), s.price, s.entry_low, s.entry_high, s.stop, s.target1,
                s.target2, _dt(s.entry_valid_until_ms), _dt(s.close_by_ms), s.confidence,
                s.expected_net, s.status, None if s.entry_ms is None else _dt(s.entry_ms),
                s.entry_price, None if s.exit_ms is None else _dt(s.exit_ms), s.exit_price,
                s.net, _dt(s.as_of_ms), s.asset, s.quote,
            ),
        )  # fmt: skip


def signals() -> InMemorySignalStore:
    store = InMemorySignalStore()
    for s in signal_rows():
        store.rows[s.public_id] = s
    return store


def clock() -> datetime:
    """Zegar aplikacji w testach ocen: godzina po ostatniej ocenie (ocena aktualna, wiek
    poniżej 2 h; drugi audyt E9, P1)."""
    return _dt(START_MS + 9 * DAY_MS + HOUR_MS)


def _assessment_cases() -> list[tuple[StoredAssessment, list[Evidence]]]:
    rng = random.Random(20261203)
    last = START_MS + 9 * DAY_MS
    return [
        assessment_with_evidence("BTC", last - DAY_MS, rng, params=FUSION, dq="ok"),
        assessment_with_evidence("BTC", last, rng, params=FUSION, dq="ok"),
        assessment_with_evidence("ETH", last, rng, params=FALLBACK, dq="degraded"),
    ]


def assessment_cases() -> list[tuple[StoredAssessment, list[Evidence]]]:
    """Oceny z `assessments()` z dowodami, z których powstały (czat, G10p)."""
    return _assessment_cases()


def assessments() -> InMemoryAssessmentReader:
    """Oceny: BTC (fuzja, dwie chwile, ostatnia wygrywa), ETH (reguła awaryjna bez aktualnego
    dowodu najlepszego agenta: brak oceny kierunku), SOL bez oceny."""
    return InMemoryAssessmentReader([s for s, _ in _assessment_cases()])


def narratives() -> InMemoryNarrativeStore:
    """Narracje (szablony, bez klucza LLM) ostatnich ocen z `assessments()`: BTC i ETH; SOL bez
    oceny, więc i bez narracji (G10p)."""
    cases = _assessment_cases()
    store = InMemoryNarrativeStore()
    for asset in ("BTC", "ETH"):
        stored, evidence = cases[1] if asset == "BTC" else cases[2]
        job = NarrationJob(
            narrator=Narrator(Gateway(None, load_config(), MemoryGuard()), universe_validator()),
            store=store,
            assessments=InMemoryAssessmentReader([stored]),
            evidence=lambda a, h, ev=evidence: ev,
            names=NAMES,
            clock=clock,
        )
        assert job.run(asset) == 2
    return store


BACKTEST_STRATEGIES: list[dict[str, object]] = [
    {"type": "buy_and_hold"},
    {"type": "ema_cross"},
    {"type": "ema_cross", "fast": 3, "slow": 8, "stop_loss": 0.01, "take_profit": 0.02},
    {"type": "assessment_threshold", "enter_above": 0.52, "exit_below": 0.48},
    {"type": "rsi", "period": 5, "direction": "long_short"},
    {"type": "rebalance", "weight": 0.6, "every_hours": 12},
]
# Zapytania odrzucane regułą spoza schematu JSON (pełne godziny, zakres, zegar, dane,
# zależności pól strategii): wtedy wyłączamy tylko sprawdzenie „poprawne dane przyjęte”.
BACKTEST_RULES = (
    "pełną godziną UTC",
    "end musi być po start",
    "zakres testu najwyżej",
    "najpóźniej ostatnia pełna godzina",
    "Brak świec referencyjnych",
    "Nie ma aktywa",
    "musi być mniejszy",
    # spójność bloków DSL (`backtest.api.check_plan`, rozmowa 06)
    "rebalans ma własny udział",
    "w jednym miejscu",
    "wymaga stałego SL",
    "TP pozycji krótkiej",
)


def backtest_bodies() -> st.SearchStrategy[dict[str, object]]:
    """Ciała z istniejącym aktywem i zakresem w danych (do ostatniej pełnej godziny zegara)."""
    last = 9 * 24 + 1  # godziny od START_MS do ostatniej pełnej godziny `clock()`

    def build(
        start: int, length: int, asset: str, strategy: dict[str, object]
    ) -> dict[str, object]:
        return {
            "asset_id": asset,
            "start": _dt(START_MS + start * HOUR_MS).isoformat(),
            "end": _dt(START_MS + min(start + length, last) * HOUR_MS).isoformat(),
            "strategy": strategy,
        }

    return st.builds(
        build,
        st.integers(0, last - 1),
        st.integers(1, last),
        st.sampled_from(KNOWN_ASSETS),
        st.sampled_from(BACKTEST_STRATEGIES),
    )


def conformance_schema(app: FastAPI) -> Any:
    """Specyfikacja aplikacji dla Schemathesis, bez endpointu E9 (ocena).

    Losowy UUID prawie zawsze daje 404, więc bez haka kod za sprawdzeniem aktywa (świece
    z interwałem, limitem i kursorem) byłby prawie nietestowany: połowa przypadków dostaje
    identyfikator istniejącego aktywa (także DOGE bez świec), reszta zostaje losowa; dla
    metryk agenta połowa przypadków dostaje nazwę agenta z rejestru (i jedną nieznaną).
    """
    loaded: Any = schemathesis.openapi.from_asgi("/openapi.json", app)
    schema: Any = loaded.exclude(operation_id=sorted(LATER_STAGES))

    @schema.hook
    def before_generate_body(context: Any, strategy: st.SearchStrategy[Any]) -> Any:  # pyright: ignore[reportUnusedFunction]
        if str(context.operation.path) in ("/v1/backtests", "/v1/backtests/csv"):
            return st.one_of(strategy, backtest_bodies())
        return strategy

    @schema.hook
    def before_generate_path_parameters(context: Any, strategy: st.SearchStrategy[Any]) -> Any:  # pyright: ignore[reportUnusedFunction]
        path = str(context.operation.path)
        if "{name}" in path:
            return st.one_of(strategy, st.sampled_from(AGENT_NAMES).map(lambda n: {"name": n}))
        if "{asset_id}" not in path:
            return strategy
        return st.one_of(strategy, st.sampled_from(KNOWN_ASSETS).map(lambda i: {"asset_id": i}))

    return schema


ALERT_RULES = (
    "condition:",
    "asset:",
    "endpoint:",
    "nieznana strefa czasowa",
    "ciche godziny",
    "podaj ids albo all",
    "podaj co najmniej jedno pole",
    "pole nie może być puste",
)
PROFILE_RULES = (
    "nieznana strefa czasowa",
    "pole nie może być puste",
    "podaj co najmniej jedno pole",
    "nazwa bez znaków sterujących",
)


def validate(case: Any) -> None:
    """Wszystkie sprawdzenia Schemathesis; wyjątki: nieprzezroczysty kursor i reguły backtestu
    spoza schematu JSON (`BACKTEST_RULES`: tylko zapytanie odrzucone jedną z nich).

    Kursor (opis parametru w specyfikacji) to tylko `next_cursor` wydany przez serwer; inny
    tekst jest odrzucany jako 400 w formacie RFC 9457, choć pasuje do typu `string`. Wtedy
    wyłączamy tylko sprawdzenie „poprawne dane przyjęte” (pozostałe działają, a treść
    błędu musi być błędem kursora).
    """
    response = case.call()
    excluded: list[Any] = []
    if response.status_code == 400 and "cursor" in (case.query or {}):
        assert response.json()["detail"] == "Niepoprawny kursor paginacji."
        excluded = [POSITIVE_DATA_ACCEPTANCE]
    path = str(case.path)
    if (path.startswith("/v1/backtests") or path.startswith("/v1/me/strategies")) and (
        response.status_code in (404, 422)
    ):
        detail = str(response.json().get("detail"))
        if any(rule in detail for rule in BACKTEST_RULES):
            excluded = [POSITIVE_DATA_ACCEPTANCE]
    if (
        path == "/v1/me/watchlist"
        and response.status_code == 422
        and "nieznane aktywo" in str(response.json().get("detail"))
    ):
        # Losowy UUID aktywa pasuje do schematu, ale aktywa nie ma (reguła poza schematem).
        excluded = [POSITIVE_DATA_ACCEPTANCE]
    if (
        path == "/v1/me"
        and case.method.upper() == "PATCH"
        and response.status_code == 422
        and any(rule in str(response.json().get("detail")) for rule in PROFILE_RULES)
    ):
        # Reguły profilu spoza schematu JSON (pełny E6): strefa z listy IANA, pole jawnie
        # `null` tam, gdzie nie wolno, co najmniej jedno pole, nazwa bez znaków sterujących.
        excluded = [POSITIVE_DATA_ACCEPTANCE]
    if path.startswith("/v1/alerts") and (
        response.status_code in (400, 403, 404, 409)
        or (
            response.status_code == 422
            and any(rule in str(response.json().get("detail")) for rule in ALERT_RULES)
        )
    ):
        # Reguły alertów spoza schematu JSON (E13): warunek reguły (`parse_condition`), aktywo
        # spoza bazy, adres push spoza znanych usług, strefa IANA i ciche godziny parą,
        # `ids` albo `all`; losowy token wypisania (400 zły format, 403 zły podpis, 404 kanał
        # nie istnieje) i identyfikator reguły lub kanału, którego nie ma (404).
        excluded = [POSITIVE_DATA_ACCEPTANCE]
    if response.status_code == 413:
        # Limit ciała (middleware przed aplikacją, udokumentowany 413): treść nie jest
        # oceniana, więc sprawdzenia „dane przyjęte/odrzucone” nie dotyczą; tylko ciało
        # naprawdę większe niż limit może dostać 413.
        assert response.json()["detail"] == TOO_LARGE
        body = response.request.body or b""
        assert len(body.encode() if isinstance(body, str) else body) > MAX_BODY_BYTES
        excluded = [POSITIVE_DATA_ACCEPTANCE, NEGATIVE_DATA_REJECTION]
    case.validate_response(response, excluded_checks=excluded)
