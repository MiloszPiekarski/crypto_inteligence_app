"""Router backtestu: `POST /v1/backtests` (roadmapa E11, ścieżka pracy; karta E11, D10).

Synchroniczny: wynik w odpowiedzi, bez kolejki i bez zapisu (kolejka arq, limity na konto
i `GET /v1/backtests/{id}` są w ścieżce produktu). Ochrona przed zalaniem API
(`docs/architektura/stride.md`, D): zakres od 1 h do 1096 dni na pełnych godzinach, koniec
nie później niż ostatnia pełna godzina, najwyżej `MAX_CONCURRENT` backtesty naraz w procesie
(kolejne od razu 503 z `Retry-After`), limit czasu `TIME_LIMIT_S` na wywołanie (zapytania
do bazy po 5 s), limit rozmiaru ciała zapytania (`limits.BodyLimit`).

Wynik: przebieg strategii i kup-i-trzymaj z tymi samymi kosztami (metryki z danych
godzinowych), krzywa kapitału co godzinę do 90 dni, dłużej dziennie (o północy UTC i na
końcu), lista transakcji, uwagi w języku opisowym i informacja o braku porady.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import UTC, datetime, timedelta
from functools import cache

from fastapi import APIRouter, HTTPException, Request

from goatcash.backtest.api import (
    AssessmentThreshold,
    BacktestData,
    BacktestResult,
    BacktestTimeoutError,
    NoDataError,
    Run,
    drawdowns,
    history_start_ms,
    run_backtest,
)
from goatcash.features.api import Pair
from goatcash.http_api.assessment import DISCLAIMER
from goatcash.http_api.errors import responses
from goatcash.http_api.market import Reader, asset_model, from_ms
from goatcash.http_api.schemas import (
    HOURLY_CURVE_MAX_DAYS,
    Backtest,
    BacktestCoverage,
    BacktestMetrics,
    BacktestRequest,
    BacktestRun,
    BacktestTrade,
    EquityPoint,
)
from goatcash.marketdata.api import HOUR_MS, AssetInfo, load_universe

log = logging.getLogger("goatcash.api.backtests")
MAX_CONCURRENT = 2
TIME_LIMIT_S = 10.0
RETRY_AFTER_S = "10"
DAY_MS = 24 * HOUR_MS
router = APIRouter(tags=["backtest"])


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


def _ms(value: datetime) -> int:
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
                pnl=t.pnl,
                trade_return=t.ret,
            )
            for t in run.trades
        ],
    )


def _pct(x: float) -> str:
    return f"{x * 100:.2f}".rstrip("0").rstrip(".").replace(".", ",") + "%"


def notes(res: BacktestResult, *, daily: bool) -> list[str]:
    """Uwagi do wyniku w języku opisowym (kontrola `fusion.api.problems` w testach)."""
    out = [
        "Wynik dotyczy danych historycznych i nie mówi, jak strategia zachowa się w przyszłości.",
        (
            "Koszty w wyniku: prowizja "
            f"{_pct(res.costs.taker_fee)} i poślizg {_pct(res.costs.slippage)} "
            "liczone dwa razy na każdą transakcję (na początku i na końcu)."
        ),
        "Wynik odniesienia (cały kapitał w aktywie przez cały zakres) ma te same koszty "
        "i ten sam zakres.",
    ]
    if res.missing_bars:
        word = "świecy" if res.missing_bars == 1 else "świec"
        out.append(f"W zakresie testu brakuje {res.missing_bars} {word} 1 h (luki w danych).")
    run = res.run
    if run.decisions_without_assessment:
        out.append(
            f"Przy {run.decisions_without_assessment} z {run.decisions} decyzji nie było "
            "aktualnej oceny łącznej; strategia była wtedy poza rynkiem."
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
        equity_resolution="1d" if daily else "1h",
        coverage=BacktestCoverage(
            bars=res.bars,
            missing_bars=res.missing_bars,
            history_bars=res.history_bars,
            decisions=res.run.decisions,
            decisions_without_assessment=res.run.decisions_without_assessment,
        ),
        result=run_model(res.run, daily=daily),
        benchmark=run_model(res.benchmark, daily=daily),
        notes=notes(res, daily=daily),
        disclaimer=DISCLAIMER,
    )


@router.post(
    "/backtests",
    summary="Backtest strategii",
    operation_id="runBacktest",
    responses=responses(400, 404, 413, 422, 503),
)
def run_backtest_endpoint(body: BacktestRequest, store: Reader, request: Request) -> Backtest:
    """Backtest strategii (kup i trzymaj, przecięcie EMA z opcjonalnym SL/TP, próg oceny
    łącznej E9) na świecach 1 h aktywa: decyzja na zamknięciu świecy, wykonanie na otwarciu
    następnej, koszty: prowizja i stały poślizg. Najwyżej 2 backtesty naraz (kolejne: 503
    z `Retry-After`), limit czasu 10 s. Wynik historyczny w formie informacyjnej; to nie
    jest porada inwestycyjna."""
    source = data(request)
    limit = last_full_hour(request.app.state.clock())
    if body.end > limit:
        raise HTTPException(
            status_code=422,
            detail=f"end: najpóźniej ostatnia pełna godzina ({limit.isoformat()}).",
        )
    asset = store.get_asset(body.asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Nie ma aktywa o tym identyfikatorze.")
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
        start_ms, end_ms = _ms(body.start), _ms(body.end)
        deadline = time.monotonic() + TIME_LIMIT_S
        res = run_backtest(
            source.candles(since_ms=history_start_ms(body.strategy, start_ms)),
            Pair(asset.symbol, quote_symbol()),
            start_ms=start_ms,
            end_ms=end_ms,
            strategy=body.strategy,
            costs=body.costs,
            initial_capital=body.initial_capital,
            assessments=source if isinstance(body.strategy, AssessmentThreshold) else None,
            deadline=deadline,
        )
        return backtest_model(res, body, asset)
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
