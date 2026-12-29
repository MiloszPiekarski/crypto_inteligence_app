"""Router backtestu: `POST /v1/backtests` (roadmapa E11, ścieżka pracy; karta E11, D10),
od ścieżki produktu (rozmowa 06) także pełny DSL (wyjścia, wielkość pozycji, limity, short,
RSI, rebalans), wyniki per reżim, eksport CSV (`POST /v1/backtests/csv`), szablony
(`GET /v1/strategies/templates`) i cache wyników identycznych konfiguracji w procesie.

Synchroniczny: wynik w odpowiedzi, bez zapisu (dłuższe backtesty zalogowanych: kolejka
`backtest_jobs`, E11-7; decyzja w `docs/produkt/stan/06.md`). Ochrona przed zalaniem API
(`docs/architektura/stride.md`, D): zakres od 1 h do 1096 dni na pełnych godzinach, koniec
nie później niż ostatnia pełna godzina, najwyżej `MAX_CONCURRENT` backtesty naraz łącznie
(część na każdy proces api, `WEB_CONCURRENCY`)
(kolejne od razu 503 z `Retry-After`), limit czasu `TIME_LIMIT_S` na wywołanie razem
z czytaniem danych (czekanie na połączenie i zapytania do bazy, każde najwyżej 5 s; audyt
E11, P2), limit rozmiaru ciała zapytania (`limits.BodyLimit`).

Wynik: przebieg strategii i kup-i-trzymaj z tymi samymi kosztami (metryki z danych
godzinowych, od pierwszej do ostatniej świecy w zakresie), krzywa kapitału co godzinę do
90 dni, dłużej dziennie (o północy UTC i na końcu), lista transakcji (najwyżej
`MAX_TRADES_LISTED` pierwszych), uwagi w języku opisowym i informacja o braku porady.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from functools import cache
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response

from goatcash.backtest.api import (
    TEMPLATES,
    AssessmentThreshold,
    BacktestData,
    BacktestResult,
    BacktestTimeoutError,
    NoDataError,
    ResultCache,
    Run,
    data_start_ms,
    drawdowns,
    equity_csv,
    regime_report,
    run_backtest,
    strategy_direction,
    trades_csv,
)
from goatcash.features.api import Pair
from goatcash.http_api.assessment import DISCLAIMER
from goatcash.http_api.auth import limited
from goatcash.http_api.errors import responses
from goatcash.http_api.market import Reader, asset_model, from_ms
from goatcash.http_api.schemas import (
    HOURLY_CURVE_MAX_DAYS,
    MAX_TRADES_LISTED,
    Backtest,
    BacktestCoverage,
    BacktestMetrics,
    BacktestRegime,
    BacktestRequest,
    BacktestRun,
    BacktestTrade,
    EquityPoint,
    StrategyTemplate,
    StrategyTemplates,
)
from goatcash.marketdata.api import HOUR_MS, AssetInfo, load_universe

log = logging.getLogger("goatcash.api.backtests")
MAX_CONCURRENT = 2
TIME_LIMIT_S = 10.0
SHORT_NOTE = (
    "Pozycje krótkie są liczone bez fundingu i kosztu pożyczki aktywa (tylko prowizja "
    "i poślizg), więc wynik pozycji krótkich może być lepszy niż w rzeczywistości."
)
RETRY_AFTER_S = "10"
DAY_MS = 24 * HOUR_MS
router = APIRouter(tags=["backtest"])
RESULTS = ResultCache()
# Mniej transakcji = wynik niepewny (uczciwość wyników: liczba niezależnych zdarzeń obok wyniku)
FEW_TRADES = 30  # wyniki identycznych konfiguracji i danych (E11-7)


@cache
def quote_symbol() -> str:
    return load_universe().quote.symbol


def data(request: Request) -> BacktestData:
    """Źródło danych sprawdzane w funkcji endpointu, po walidacji ciała (niepoprawne ciało
    daje 422 także wtedy, gdy dane nie są skonfigurowane)."""
    found: BacktestData | None = getattr(request.app.state, "backtests", None)
    if found is None:
        raise HTTPException(status_code=503, detail="Dane backtestu nie są skonfigurowane.")
    return found


def slots(request: Request) -> threading.BoundedSemaphore:
    return request.app.state.backtest_slots


def ms(value: datetime) -> int:
    return round(value.timestamp() * 1000)


def last_full_hour(now: datetime) -> datetime:
    return now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def curve(run: Run, *, daily: bool) -> list[EquityPoint]:
    """Krzywa kapitału z obsunięciem; dziennie: punkty o północy UTC, pierwszy i ostatni."""
    dd = drawdowns(run.equity)
    last = len(run.times_ms) - 1
    return [
        EquityPoint(ts=from_ms(t), equity=run.equity[i], drawdown=dd[i])
        for i, t in enumerate(run.times_ms)
        if not daily or i in (0, last) or t % DAY_MS == 0
    ]


def run_model(run: Run, *, daily: bool) -> BacktestRun:
    m = run.metrics
    return BacktestRun(
        final_capital=run.final_capital,
        metrics=BacktestMetrics(
            total_return=m.total_return,
            cagr=m.cagr,
            volatility=m.volatility,
            sharpe=m.sharpe,
            sortino=m.sortino,
            max_drawdown=m.max_drawdown,
            max_drawdown_duration_hours=m.max_drawdown_duration_hours,
            win_rate=m.win_rate,
            profit_factor=m.profit_factor,
            exposure=m.exposure,
            trades=m.trades,
        ),
        equity=curve(run, daily=daily),
        trades=[
            BacktestTrade(
                entry_ts=from_ms(t.entry_bar_ms),
                entry_price=t.entry_price,
                entry_fill=t.entry_fill,
                exit_ts=from_ms(t.exit_bar_ms),
                exit_price=t.exit_price,
                exit_fill=t.exit_fill,
                exit_reason=t.exit_reason,
                quantity=t.quantity,
                side=t.side,
                pnl=t.pnl,
                trade_return=t.ret,
            )
            for t in run.trades[:MAX_TRADES_LISTED]
        ],
    )


def _utc(ms: int) -> str:
    return from_ms(ms).strftime("%Y-%m-%d %H:%M UTC")


def _pct(x: float) -> str:
    return f"{x * 100:.2f}".rstrip("0").rstrip(".").replace(".", ",") + "%"


def _missing_note(res: BacktestResult) -> str:
    """Braki świec rozdzielone na godziny przed pierwszą świecą w bazie, luki w okresie
    z danymi i godziny po ostatniej świecy (drugi audyt E11, U13: aktywo notowane od
    później albo świeca jeszcze niezapisana to nie luka w danych)."""
    before = (res.data_start_ms - res.start_ms) // HOUR_MS
    after = (res.end_ms - res.data_end_ms) // HOUR_MS
    inside = res.missing_bars - before - after
    parts = [
        f"{count} {where}"
        for count, where in (
            (before, "przed pierwszą świecą w bazie"),
            (inside, "w lukach w okresie z danymi"),
            (after, "po ostatniej świecy w bazie"),
        )
        if count
    ]
    word = "świecy" if res.missing_bars == 1 else "świec"
    return f"W zakresie testu brakuje {res.missing_bars} {word} 1 h: {', '.join(parts)}."


def notes(res: BacktestResult, *, daily: bool) -> list[str]:
    """Uwagi do wyniku w języku opisowym (kontrola `fusion.api.problems` w testach)."""
    out = [
        "Wynik dotyczy danych historycznych i nie mówi, jak strategia zachowa się w przyszłości.",
        (
            "Koszty w wyniku: prowizja "
            f"{_pct(res.costs.taker_fee)} i poślizg {_pct(res.costs.slippage)} "
            "liczone dwa razy na każdą transakcję (na początku i na końcu)."
        ),
        "Wynik odniesienia (cały kapitał w aktywie przez cały okres z danymi) ma te same "
        "koszty i ten sam okres.",
    ]
    if res.data_start_ms > res.start_ms or res.data_end_ms < res.end_ms:
        out.append(
            "Krzywa kapitału i metryki obejmują okres z danymi: od "
            f"{_utc(res.data_start_ms)} do {_utc(res.data_end_ms)} (zakres testu: od "
            f"{_utc(res.start_ms)} do {_utc(res.end_ms)})."
        )
    if res.history_bars < res.history_needed:
        out.append(
            f"Przed początkiem testu jest {res.history_bars} z {res.history_needed} świec 1 h "
            "historii potrzebnej wskaźnikom; na początku testu wskaźniki są liczone "
            "z krótszej historii i mogą różnić się od wartości przy pełnej historii."
        )
    if res.missing_bars:
        out.append(_missing_note(res))
    run = res.run
    if len(run.trades) < FEW_TRADES:
        out.append(
            f"Wynik opiera się na {len(run.trades)} transakcjach; przy mniej niż {FEW_TRADES} "
            "niezależnych transakcjach metryki (trafność, profit factor, Sharpe) są bardzo "
            "niepewne i łatwo o przypadek (docs/produkt/jakosc-wynikow.md)."
        )
    if strategy_direction(res.strategy) != "long":
        out.append(SHORT_NOTE)
    if run.entries_without_size:
        out.append(
            f"{run.entries_without_size} sygnałów wejścia pominięto: przed nimi było za mało "
            "historii do policzenia zmienności (wielkość pozycji według zmienności)."
        )
    if run.halted_ms is not None:
        why = (
            "likwidacja pozycji krótkiej (kapitał spadłby do zera)"
            if run.trades and run.trades[-1].exit_reason == "liquidation"
            else "wyłącznik obsunięcia kapitału"
        )
        out.append(f"Od {_utc(run.halted_ms)} strategia nie handluje: {why}.")
    if run.decisions_without_assessment:
        out.append(
            f"Przy {run.decisions_without_assessment} z {run.decisions} decyzji nie było "
            "aktualnej oceny łącznej z kierunkiem (brak oceny albo ocena bez p_up); "
            "strategia była wtedy poza rynkiem."
        )
    shown = len(run.trades[:MAX_TRADES_LISTED])
    if len(run.trades) > shown:
        out.append(
            f"Lista transakcji pokazuje {shown} pierwszych z {len(run.trades)}; metryki "
            "obejmują wszystkie transakcje."
        )
    if daily:
        out.append(
            f"Krzywa kapitału jest pokazana dziennie (zakres dłuższy niż {HOURLY_CURVE_MAX_DAYS} "
            "dni); metryki są liczone z danych godzinowych."
        )
    return out


def backtest_model(res: BacktestResult, body: BacktestRequest, asset: AssetInfo) -> Backtest:
    daily = body.end - body.start > timedelta(days=HOURLY_CURVE_MAX_DAYS)
    return Backtest(
        asset=asset_model(asset),
        quote=res.pair.quote,
        start=from_ms(res.start_ms),
        end=from_ms(res.end_ms),
        strategy=res.strategy,
        costs=res.costs,
        initial_capital=res.initial_capital,
        exits=res.exits,
        sizing=res.sizing,
        limits=res.limits,
        equity_resolution="1d" if daily else "1h",
        coverage=BacktestCoverage(
            bars=res.bars,
            missing_bars=res.missing_bars,
            history_bars=res.history_bars,
            history_bars_needed=res.history_needed,
            data_start=from_ms(res.data_start_ms),
            data_end=from_ms(res.data_end_ms),
            decisions=res.run.decisions,
            decisions_without_assessment=res.run.decisions_without_assessment,
            entries_without_size=res.run.entries_without_size,
            halted_at=None if res.run.halted_ms is None else from_ms(res.run.halted_ms),
        ),
        result=run_model(res.run, daily=daily),
        benchmark=run_model(res.benchmark, daily=daily),
        regimes=[
            BacktestRegime(
                regime=r.regime,
                hours=r.hours,
                strategy_return=r.strategy_return,
                benchmark_return=r.benchmark_return,
                trades=r.trades,
                win_rate=r.win_rate,
            )
            for r in regime_report(res)
        ],
        notes=notes(res, daily=daily),
        disclaimer=DISCLAIMER,
    )


@router.post(
    "/backtests",
    summary="Backtest strategii",
    operation_id="runBacktest",
    responses=responses(400, 401, 403, 404, 413, 422, 429, 503),
    dependencies=[Depends(limited("backtest", login=False))],
)
def run_backtest_endpoint(body: BacktestRequest, store: Reader, request: Request) -> Backtest:
    """Backtest strategii DSL (kup i trzymaj, przecięcie EMA, RSI, próg oceny łącznej E9,
    rebalans; wyjścia SL, TP, trailing stop, limit czasu; wielkość pozycji; limity; pozycje
    krótkie) na świecach 1 h aktywa: decyzja na zamknięciu świecy, wykonanie na otwarciu
    następnej, koszty: prowizja i stały poślizg. Najwyżej 2 backtesty naraz (kolejne: 503
    z `Retry-After`), limit czasu 10 s, limit liczby zapytań na godzinę per IP i (z tokenem)
    per użytkownik: 429 z `Retry-After`, nagłówki `RateLimit-Policy` i `RateLimit`. Wynik
    historyczny w formie informacyjnej; to nie jest porada inwestycyjna."""
    res, asset = _execute(body, store, request)
    return backtest_model(res, body, asset)


@router.post(
    "/backtests/csv",
    summary="Backtest strategii: eksport CSV",
    operation_id="exportBacktestCsv",
    responses={
        **responses(400, 401, 403, 404, 413, 422, 429, 503),
        200: {"content": {"text/csv": {"schema": {"type": "string"}}}, "description": "CSV"},
    },
    response_class=Response,
    dependencies=[Depends(limited("backtest", login=False))],
)
def export_backtest_csv(
    body: BacktestRequest,
    store: Reader,
    request: Request,
    table: Literal["trades", "equity"] = Query(
        default="trades",
        description="trades: wszystkie transakcje z reżimem wejścia; equity: krzywa kapitału "
        "co godzinę (strategia i kup-i-trzymaj) z reżimem",
    ),
) -> Response:
    """Ten sam backtest co `POST /v1/backtests` (te same limity), wynik jako CSV (UTF-8,
    separator przecinek, liczby w zapisie Pythona). To nie jest porada inwestycyjna."""
    res, asset = _execute(body, store, request)
    text = trades_csv(res) if table == "trades" else equity_csv(res)
    name = f"backtest-{asset.symbol.lower()}-{table}.csv"
    return Response(
        content=text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get(
    "/strategies/templates",
    summary="Szablony strategii",
    operation_id="listStrategyTemplates",
    responses=responses(429),
)
def strategy_templates() -> StrategyTemplates:
    """Szablony strategii DSL do `POST /v1/backtests`: 5 strategii referencyjnych i przykłady
    łączenia bloków. Parametry to punkt startu do prób, nie rekomendacja."""
    return StrategyTemplates(
        templates=[
            StrategyTemplate(
                id=t.id,
                name=t.name,
                description=t.description,
                strategy=t.strategy,
                exits=t.exits,
                sizing=t.sizing,
                limits=t.limits,
                reference=t.reference,
            )
            for t in TEMPLATES
        ],
        disclaimer=DISCLAIMER,
    )


def tested_asset(body: BacktestRequest, store: Reader, request: Request) -> AssetInfo:
    """Aktywo z zapytania; koniec testu najpóźniej o ostatniej pełnej godzinie."""
    limit = last_full_hour(request.app.state.clock())
    if body.end > limit:
        raise HTTPException(
            status_code=422,
            detail=f"end: najpóźniej ostatnia pełna godzina ({limit.isoformat()}).",
        )
    asset = store.get_asset(body.asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Nie ma aktywa o tym identyfikatorze.")
    return asset


def compute(
    body: BacktestRequest, asset: AssetInfo, source: BacktestData, deadline: float
) -> BacktestResult:
    """Sam backtest (bez warstwy HTTP): endpoint synchroniczny i worker kolejki (E11-7)
    liczą tak samo. Rzuca `NoDataError` i `BacktestTimeoutError`."""
    start_ms, end_ms = ms(body.start), ms(body.end)
    return run_backtest(
        source.candles(since_ms=data_start_ms(body.strategy, start_ms, body.sizing)),
        Pair(asset.symbol, quote_symbol()),
        start_ms=start_ms,
        end_ms=end_ms,
        strategy=body.strategy,
        costs=body.costs,
        initial_capital=body.initial_capital,
        assessments=source if isinstance(body.strategy, AssessmentThreshold) else None,
        deadline=deadline,
        exits=body.exits,
        sizing=body.sizing,
        limits=body.limits,
        cache=RESULTS,
    )


def _execute(
    body: BacktestRequest, store: Reader, request: Request
) -> tuple[BacktestResult, AssetInfo]:
    deadline = time.monotonic() + TIME_LIMIT_S  # także czekanie na miejsce w bazie
    source = data(request).until(deadline)
    asset = tested_asset(body, store, request)
    with running(request, asset):
        return compute(body, asset, source, deadline), asset


@contextmanager
def running(request: Request, asset: AssetInfo) -> Generator[None]:
    """Miejsce na jeden backtest (najwyżej `MAX_CONCURRENT` naraz) i jego błędy jako odpowiedzi."""
    gate = slots(request)
    if not gate.acquire(blocking=False):
        raise HTTPException(
            status_code=503,
            detail=(
                f"Trwają już {MAX_CONCURRENT} backtesty; "
                f"ponowna próba możliwa za {RETRY_AFTER_S} s."
            ),
            headers={"Retry-After": RETRY_AFTER_S},
        )
    try:
        yield
    except NoDataError:
        raise HTTPException(
            status_code=422, detail="Brak świec referencyjnych aktywa w zakresie testu."
        ) from None
    except BacktestTimeoutError:
        log.warning("backtest %s przekroczył limit %s s", asset.symbol, TIME_LIMIT_S)
        raise HTTPException(
            status_code=503,
            detail=f"Backtest przekroczył limit czasu {TIME_LIMIT_S:g} s.",
            headers={"Retry-After": RETRY_AFTER_S},
        ) from None
    finally:
        gate.release()
