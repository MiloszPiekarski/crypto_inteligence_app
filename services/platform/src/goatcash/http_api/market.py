"""Router modułu marketdata: endpointy rynkowe tylko do odczytu (roadmapa E6, ścieżka pracy).

`GET /v1/assets`, `/v1/assets/{asset_id}`, `/v1/assets/{asset_id}/candles` (decyzja D1:
ścieżka z kontraktu E2) i `/v1/market/overview`. Dane z `MarketReader` (moduł
marketdata); router tylko tłumaczy je na modele kontraktu.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, cast
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request

from goatcash.features.api import indicator_series
from goatcash.fusion.api import AssessmentReader, StoredAssessment
from goatcash.http_api import cursor as cursors
from goatcash.http_api.assessment import DISCLAIMER, MAX_AGE, overview_assessment
from goatcash.http_api.errors import responses
from goatcash.http_api.schemas import (
    Asset,
    Candle,
    DqStatus,
    IndicatorPoint,
    Indicators,
    MarketOverview,
    OverviewItem,
    Page,
    Timeframe,
)
from goatcash.marketdata.api import HOUR_MS, AssetInfo, Bar, MarketReader, asset_public_id
from goatcash.marketdata.api import OverviewRow as Row

log = logging.getLogger("goatcash.api.market")
EXAMPLE_ASSET = str(asset_public_id("BTC"))
AssetId = Annotated[
    UUID, Path(description="publiczny identyfikator aktywa", examples=[EXAMPLE_ASSET])
]
Cursor = Annotated[
    str | None,
    Query(
        description=(
            "kursor następnej strony: nieprzezroczysty, tylko wartość `next_cursor` z poprzedniej "
            "strony tego samego zasobu; inny kursor daje 400"
        ),
        max_length=200,
    ),
]


def reader(request: Request) -> MarketReader:
    found: MarketReader | None = request.app.state.reader
    if found is None:
        raise HTTPException(status_code=503, detail="Dane rynkowe nie są skonfigurowane.")
    return found


Reader = Annotated[MarketReader, Depends(reader)]
router = APIRouter(tags=["market"])


EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def from_ms(ts_ms: int) -> datetime:
    return EPOCH + timedelta(milliseconds=ts_ms)


def dec(value: Decimal) -> str:
    """Liczba dziesiętna jako tekst bez notacji wykładniczej (wzór `Decimal` w kontrakcie)."""
    return format(value, "f")


def asset_model(a: AssetInfo) -> Asset:
    return Asset(id=a.public_id, symbol=a.symbol, name=a.name)


def candle_model(b: Bar) -> Candle:
    return Candle(
        ts=from_ms(b.ts_ms),
        open=dec(b.open),
        high=dec(b.high),
        low=dec(b.low),
        close=dec(b.close),
        volume=dec(b.volume),
    )


@router.get(
    "/assets",
    summary="Lista aktywów",
    operation_id="listAssets",
    responses=responses(400, 422, 503),
)
def list_assets(
    store: Reader,
    cursor: Cursor = None,
    limit: Annotated[int, Query(ge=1, le=200, description="liczba elementów na stronie")] = 50,
) -> Page[Asset]:
    """Aktywa obsługiwane przez platformę (rosnąco po symbolu), paginacja kursorowa."""
    after = None if cursor is None else cursors.decode_symbol(cursor)
    rows = store.list_assets(after, limit + 1)
    nxt = cursors.encode("assets", "", rows[limit - 1].symbol) if len(rows) > limit else None
    return Page[Asset](items=[asset_model(a) for a in rows[:limit]], next_cursor=nxt)


@router.get(
    "/assets/{asset_id}",
    summary="Aktywo",
    operation_id="getAsset",
    responses=responses(404, 422, 503),
)
def get_asset(asset_id: AssetId, store: Reader) -> Asset:
    """Szczegóły jednego aktywa."""
    found = store.get_asset(asset_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Nie ma aktywa o tym identyfikatorze.")
    return asset_model(found)


@router.get(
    "/assets/{asset_id}/candles",
    summary="Świece referencyjne aktywa",
    operation_id="listCandles",
    responses=responses(400, 404, 422, 503),
)
def list_candles(
    asset_id: AssetId,
    timeframe: Annotated[Timeframe, Query(description="interwał świec")],
    store: Reader,
    cursor: Cursor = None,
    limit: Annotated[int, Query(ge=1, le=200, description="liczba elementów na stronie")] = 200,
) -> Page[Candle]:
    """Świece ceny referencyjnej (mediana giełd) od najnowszej.

    4h i 1d to pełne okresy UTC ze świec 1h; okres z brakującą świecą 1h nie jest zwracany.
    """
    if store.get_asset(asset_id) is None:
        raise HTTPException(status_code=404, detail="Nie ma aktywa o tym identyfikatorze.")
    scope = f"{asset_id}:{timeframe}"
    before = None if cursor is None else cursors.decode_ts(scope, cursor)
    bars = store.candles(asset_id, timeframe, before, limit + 1)
    last = bars[limit - 1] if len(bars) > limit else None
    nxt = None if last is None else cursors.encode("candles", scope, str(last.ts_ms))
    return Page[Candle](items=[candle_model(b) for b in bars[:limit]], next_cursor=nxt)


# Rozgrzewka wskaźników: EMA 50 po 500 świecach różni się od wartości liczonej od początku
# historii o (49/51)^500 ≈ 2e-9 odchylenia startowego, czyli mniej niż 1e-9 ceny
# (test `test_warmup_window_matches_full_history`).
INDICATOR_WARMUP = 500
TIMEFRAME_HOURS = {"1h": 1, "4h": 4, "1d": 24}


@router.get(
    "/assets/{asset_id}/indicators",
    summary="Wskaźniki na wykres ceny",
    operation_id="listIndicators",
    responses=responses(404, 422, 503),
)
def list_indicators(
    asset_id: AssetId,
    timeframe: Annotated[Timeframe, Query(description="interwał świec")],
    store: Reader,
    limit: Annotated[int, Query(ge=1, le=200, description="liczba ostatnich świec")] = 200,
) -> Indicators:
    """EMA 20 i 50, wstęgi Bollingera (20, 2) i RSI 14 dla ostatnich świec, od najnowszej.

    Te same wzory co cechy `fs-1p` (E5), liczone na świecach wybranego interwału; po luce
    w świecach wskaźniki startują od nowa, a wartość przed końcem okna to null.
    """
    if store.get_asset(asset_id) is None:
        raise HTTPException(status_code=404, detail="Nie ma aktywa o tym identyfikatorze.")
    bars = store.candles(asset_id, timeframe, None, limit + INDICATOR_WARMUP)
    points = indicator_series(
        [(b.ts_ms, float(b.close)) for b in reversed(bars)],
        TIMEFRAME_HOURS[timeframe] * HOUR_MS,
    )
    return Indicators(
        timeframe=timeframe,
        warmup=max(0, len(bars) - limit),
        items=[
            IndicatorPoint(
                ts=from_ms(p.ts_ms),
                ema_20=p.ema_20,
                ema_50=p.ema_50,
                bb_middle=p.bb_middle,
                bb_upper=p.bb_upper,
                bb_lower=p.bb_lower,
                rsi_14=p.rsi_14,
            )
            for p in reversed(points[-limit:])
        ],
    )


def overview_item(
    row: Row, stored: StoredAssessment | None = None, now: datetime | None = None
) -> OverviewItem:
    change = None
    if row.close_24h_ago is not None and row.close_24h_ago > 0:
        change = float(row.close / row.close_24h_ago - 1)
    return OverviewItem(
        asset=asset_model(row.asset),
        ts=from_ms(row.ts_ms),
        close=dec(row.close),
        change_24h=change,
        volume_24h=None if row.volume_24h is None else dec(row.volume_24h),
        dq_status=cast(DqStatus | None, row.dq_status),
        assessment=None if now is None else overview_assessment(stored, now),
    )


@router.get(
    "/market/overview",
    summary="Przegląd rynku",
    operation_id="getMarketOverview",
    responses=responses(503),
)
def market_overview(store: Reader, request: Request) -> MarketOverview:
    """Ostatnia cena, zmiana i wolumen 24 h, status jakości danych i ostatnia ocena (E9: szansa
    wzrostu w 24 h, poziom ryzyka) każdego aktywa; informacja o braku porady (`disclaimer`)."""
    found: AssessmentReader | None = getattr(request.app.state, "assessments", None)
    now = request.app.state.clock()
    latest: dict[str, StoredAssessment] = {}
    if found is not None:
        try:
            # dolna granica = reguła wieku oceny (starsza i tak nie byłaby pokazana)
            latest = found.latest_all("1d", since=now - MAX_AGE)
        except psycopg.Error as exc:
            # ocena jest dodatkiem przeglądu: błąd odczytu ocen nie wywraca cen (recenzja E9, U3)
            log.error("przegląd rynku bez ocen: %s", type(exc).__name__)
    return MarketOverview(
        items=[overview_item(r, latest.get(r.asset.symbol), now) for r in store.overview()],
        disclaimer=DISCLAIMER,
    )
