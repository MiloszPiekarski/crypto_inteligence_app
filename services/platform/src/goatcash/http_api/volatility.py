"""Prognoza wahań „jutro spokojniej czy burzliwiej” (krok S27b, decyzja S47).

`GET /v1/assets/{asset_id}/volatility`: decyzja na dziś z dziennika `volatility_ledger` (zapis
przed 00:15 UTC), wynik tej pary w preregistrowanym teście i stan strażnika na żywo. Twierdzenie
pokazujemy tylko, gdy para i strona przeszły test, model jest aktualny, a strażnik go nie
wyłączył (`docs/praca/raport-sygnaly-s27b.md`). To prognoza wahań, nie kierunku ceny.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Literal, cast

from fastapi import APIRouter, HTTPException, Request

from goatcash.http_api.assessment import DISCLAIMER
from goatcash.http_api.errors import responses
from goatcash.http_api.market import AssetId, Reader
from goatcash.http_api.schemas import VolatilityForecast, VolatilityLive, VolatilityTest
from goatcash.signals.api import (
    SIDE_NAME,
    LedgerRow,
    PostgresVolatilityStore,
    VolatilityConfig,
    fitted_day,
    live_state,
    load_volatility,
)

router = APIRouter(tags=["signals"])
_log = logging.getLogger("goatcash.signals")
DAY_S = 86_400

State = Literal[
    "prognoza", "abstencja", "para_bez_zaliczenia", "brak_decyzji", "model_nieaktualny",
    "wylaczona",
]  # fmt: skip


def _day(d: int) -> datetime:
    return datetime.fromtimestamp(d * DAY_S, UTC)


def volatility_rows(request: Request, since_day: int) -> list[LedgerRow] | None:
    """Wiersze dziennika od `since_day`; None: dziennik niedostępny."""
    src = getattr(request.app.state, "signals", None)
    conn = getattr(src, "connection", None)
    fn = getattr(src, "volatility_rows", None)
    try:
        if conn is not None:
            return PostgresVolatilityStore(conn).rows(since_day)
        if fn is not None:
            return cast(list[LedgerRow], fn(since_day))
    except Exception as exc:
        _log.warning("api: dziennik prognoz wahań niedostępny: %s", type(exc).__name__)
    return None


def _now_day(request: Request) -> int:
    """Dzień UTC z zegara aplikacji (ten sam co w innych trasach sygnałów, testy go podmieniają)."""
    now: datetime = request.app.state.clock()
    return int(now.timestamp()) // DAY_S


def forecast(
    cfg: VolatilityConfig, symbol: str, rows: list[LedgerRow], day: int
) -> VolatilityForecast:
    """Odpowiedź z konfiguracji, dziennika (wszystkie pary) i dnia UTC `day`."""
    live = live_state(cfg, rows)
    mine = [r for r in rows if r.asset == symbol and r.target_day == day]
    d = mine[0] if mine else None
    state: State
    if live.status == "wyłączony":
        state = "wylaczona"
    elif day - fitted_day(cfg, rows) > cfg.max_model_age_days:
        state = "model_nieaktualny"  # worker dopasowuje co 30 dni (S27f): wersja z dziennika
    elif d is None:
        state = "brak_decyzji"
    elif d.side is None:
        state = "abstencja"
    elif not cfg.shown(symbol, d.side):
        state = "para_bez_zaliczenia"
    else:
        state = "prognoza"
    side = d.side if d is not None and state == "prognoza" else None
    name = SIDE_NAME[side] if side is not None else None
    test = None
    effect = None
    if name is not None:
        t = cfg.pairs.get(symbol, {}).get(name)
        test = VolatilityTest(
            period_from=_day(cfg.test_from_day).date(),
            period_to=_day(cfg.test_to_day).date(),
            n=t.n if t else 0,
            accuracy=t.accuracy if t else None,
        )
        effect = float(cfg.aggregate[name]["effect_median_ratio"])
    return VolatilityForecast(
        asset=symbol,
        state=state,
        target_day=_day(d.target_day).date() if d is not None else None,
        made_at=datetime.fromtimestamp(d.made_at_ms / 1000, UTC) if d is not None else None,
        side=cast(Literal["spokojniej", "burzliwiej"] | None, name),
        range_yesterday=d.r_today if d is not None else None,
        effect_median_ratio=effect,
        test=test,
        live=VolatilityLive(
            days=live.days,
            statements=live.statements,
            hits=live.hits,
            status=live.status,
            reason=live.reason,
        ),
        # wersja pokazanej decyzji; bez decyzji najnowsza z dziennika (recenzja S27f, D7)
        model_version=d.version if d is not None and d.version else f"s27b-{fitted_day(cfg, rows)}",
        disclaimer=DISCLAIMER,
    )


@router.get(
    "/assets/{asset_id}/volatility",
    summary="Jutro spokojniej czy burzliwiej",
    operation_id="getAssetVolatility",
    responses=responses(404, 422, 503),
)
def asset_volatility(asset_id: AssetId, store: Reader, request: Request) -> VolatilityForecast:
    """Prognoza wahań na dzień UTC (S27b): zakres ceny mniejszy albo większy niż wczoraj.

    Prognoza wahań, nie kierunku ceny. To nie jest porada inwestycyjna (pole `disclaimer`).
    """
    asset = store.get_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Nie ma aktywa o tym identyfikatorze.")
    try:
        cfg = load_volatility()
    except Exception as exc:
        _log.warning("api: konfiguracja prognozy wahań: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Prognoza wahań chwilowo niedostępna.") from exc
    rows = volatility_rows(request, cfg.live_from_day)  # stały początek (recenzja S27b, W2)
    if rows is None:
        raise HTTPException(status_code=503, detail="Dziennik prognoz wahań niedostępny.")
    return forecast(cfg, asset.symbol, rows, _now_day(request))
