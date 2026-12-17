"""Router backtestu: `POST /v1/backtests` (roadmapa E11, ścieżka pracy; karta E11, D10).

Synchroniczny: wynik w odpowiedzi, bez kolejki i bez zapisu (kolejka arq, limity na konto
i `GET /v1/backtests/{id}` są w ścieżce produktu). Ochrona przed zalaniem API
(`docs/architektura/stride.md`, D): zakres od 1 h do 1096 dni na pełnych godzinach, koniec
nie później niż ostatnia pełna godzina, najwyżej `MAX_CONCURRENT` backtesty naraz w procesie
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
from datetime import UTC, datetime, timedelta
from functools import cache

from fastapi import APIRouter, Depends, HTTPException, Request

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
from goatcash.http_api.auth import limited
from goatcash.http_api.errors import responses
from goatcash.http_api.market import Reader, asset_model, from_ms
from goatcash.http_api.schemas import (
    HOURLY_CURVE_MAX_DAYS,
    MAX_TRADES_LISTED,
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
    responses=responses(400, 401, 403, 404, 413, 422, 429, 503),
    dependencies=[Depends(limited("backtest", login=False))],
)
def run_backtest_endpoint(body: BacktestRequest, store: Reader, request: Request) -> Backtest:
    """Backtest strategii (kup i trzymaj, przecięcie EMA z opcjonalnym SL/TP, próg oceny
    łącznej E9) na świecach 1 h aktywa: decyzja na zamknięciu świecy, wykonanie na otwarciu
    następnej, koszty: prowizja i stały poślizg. Najwyżej 2 backtesty naraz (kolejne: 503
    z `Retry-After`), limit czasu 10 s, limit liczby zapytań na godzinę per IP i (z tokenem)
    per użytkownik: 429 z `Retry-After`, nagłówki `RateLimit-Policy` i `RateLimit`. Wynik
    historyczny w formie informacyjnej; to nie jest porada inwestycyjna."""
    deadline = time.monotonic() + TIME_LIMIT_S  # także czekanie na miejsce w bazie
    source = data(request).until(deadline)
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
