"""Sygnały transakcyjne (E19a, pkt 9; ADR-0011): plan „kup / sprzedaj, wejście, stop, cele,
zamknij najpóźniej” albo „Brak sygnału”.

- `GET /v1/signals`: sygnały aktywne i otwarte, typy sygnałów ze statusem strażnika;
- `GET /v1/signals/history`: dziennik (najnowsze pierwsze) i wynik łączny rozliczonych;
- `GET /v1/assets/{asset_id}/signal`: sygnał waluty albo powód braku.

Sygnał w API ma zawsze pewność ≥ 0,60 i oczekiwany wynik > 0 (warunek właściciela; ten sam
warunek jest w bazie i w schemacie odpowiedzi). Odczyt kontem `goatcash_api` (tylko odczyt).
"""

from __future__ import annotations

import functools
import logging
import threading
import time
from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from goatcash.http_api.assessment import DISCLAIMER, MAX_AGE
from goatcash.http_api.errors import responses
from goatcash.http_api.market import AssetId, Reader
from goatcash.http_api.schemas import (
    AssetSignal,
    CarrySignal,
    CarryTypeInfo,
    CarryYear,
    ConfidenceBand,
    ConfidentForecast,
    ConfidentMonth,
    DisabledReason,
    FundingBandOut,
    FundingForecast,
    FundingSignOut,
    FutureChart,
    FutureCheck,
    FutureLevel,
    FutureRegimeCheck,
    MacroEventOut,
    QuarterlyLedger,
    QuarterlyLedgerEntry,
    QuarterlyPlan,
    ShadowHypothesis,
    ShadowLeg,
    ShadowMode,
    ShadowWeek,
    SignalHistory,
    SignalsNow,
    SignalTypeInfo,
    TouchChance,
    TradeSignal,
)
from goatcash.marketdata.api import load_universe
from goatcash.signals.api import (
    CARRY_ENTER_WINDOW_MS,
    CARRY_RECENT_MIN_N,
    FUTURE_CANDLES,
    FUTURE_SLACK_MS,
    MAX_MODEL_AGE_MS,
    PATH_LEVELS,
    TOUCH_GRID,
    TRAIN_EVERY_MS,
    WINDOW,
    Band,
    CarryConfig,
    CarryStore,
    FundingReader,
    FundingService,
    FundingView,
    FuturePaths,
    LedgerEntry,
    LiveStat,
    PostgresQuarterlyLedger,
    QuarterlyReader,
    QuarterlyView,
    Settled,
    ShadowConfig,
    SignalReader,
    StoredCarry,
    StoredDecision,
    StoredSignal,
    TypesConfig,
    confident,
    load_carry,
    load_funding,
    load_future_check,
    load_quarterlies,
    load_regime_check,
    load_shadow,
    load_types,
    quarterly_views,
    read_guard,
    reasons,
    shadow_decisions,
    shadow_outcome,
    simulate,
    spec_of,
    sprt_state,
    stored_config,
)

router = APIRouter(tags=["signals"])
CHECK_DELAY = timedelta(minutes=5)  # worker liczy sygnały 5 min po pełnej godzinie


def no_edge(cfg: TypesConfig) -> str:
    """Powód „Brak sygnału” z okresem testu z `types.json` (nie wpisanym na sztywno; audyt B1)."""
    period = (
        f"poza próbą od {cfg.period_from:%d.%m.%Y} do {cfg.period_to:%d.%m.%Y}"
        if cfg.period_from is not None and cfg.period_to is not None
        else "poza próbą"
    )
    return (
        "Brak sygnału kierunku: żaden typ sygnału „kup” albo „sprzedaj” nie przeszedł "
        "strażnika przewagi. W teście "
        f"{period} (walk-forward, po kosztach, jedna transakcja na parę jak na żywo) sygnały "
        "z pewnością modelu co najmniej 60% nie trafiały w co najmniej 60% przypadków, "
        "trafiały rzadziej, niż obiecywał model, albo nie dawały zysku stabilnie w czasie. "
        "Nie pokazujemy prognoz w okolicy 50%."
    )


NO_SIGNAL_NOW = (
    "Brak sygnału: model nie widzi teraz dla tej waluty pewności co najmniej 60% "
    "z dodatnim oczekiwanym wynikiem po kosztach."
)
NOTE = (
    "Sygnał powstaje tylko przy skalibrowanej szansie „cel przed stopem” co najmniej 60% "
    "i dodatnim oczekiwanym wyniku po kosztach (prowizja i poślizg). Każdy sygnał jest "
    "zapisany przed faktem i rozliczony po świecach; typ bez przewagi jest wyłączany."
)


def reader(request: Request) -> SignalReader:
    found: SignalReader | None = getattr(request.app.state, "signals", None)
    if found is None:
        raise HTTPException(status_code=503, detail="Sygnały nie są skonfigurowane.")
    return found


Signals = Annotated[SignalReader, Depends(reader)]


# Konfiguracje z plików pakietu (niemutowalne dataclassy, plik nie zmienia się w działającym
# procesie): wczytane raz zamiast przy każdym żądaniu (profil beta10 rozmowy 09, 25.12.2026:
# parsowanie TOML uniwersum 8,7% i JSON typów 2,7% czasu procesu api).
_load_types = functools.cache(load_types)
_load_universe = functools.cache(load_universe)


def types_config(request: Request) -> TypesConfig:
    cfg: TypesConfig | None = getattr(request.app.state, "signal_types", None)
    return cfg if cfg is not None else _load_types()


def next_check(now: datetime) -> datetime:
    hour = now.replace(minute=0, second=0, microsecond=0)
    candidate = hour + CHECK_DELAY
    return candidate if candidate > now else hour + timedelta(hours=1) + CHECK_DELAY


def _ms(dt: datetime) -> int:
    return round(dt.timestamp() * 1000)


def _dt(ms: int | None) -> datetime | None:
    return None if ms is None else datetime.fromtimestamp(ms / 1000, UTC)


def trade_signal(s: StoredSignal) -> TradeSignal:
    return TradeSignal(
        signal_id=UUID(s.public_id),
        asset=s.asset,
        quote=s.quote,
        side=s.side,
        signal_type=s.signal_type,
        horizon_hours=spec_of(s.signal_type).hours,
        type_status="potwierdzony" if s.type_status == "potwierdzony" else "testowy",
        as_of=datetime.fromtimestamp(s.as_of_ms / 1000, UTC),
        price=s.price,
        entry_low=s.entry_low,
        entry_high=s.entry_high,
        stop=s.stop,
        target1=s.target1,
        target2=s.target2,
        entry_valid_until=datetime.fromtimestamp(s.entry_valid_until_ms / 1000, UTC),
        close_by=datetime.fromtimestamp(s.close_by_ms / 1000, UTC),
        confidence=s.confidence,
        expected_net=s.expected_net,
        status=s.status,
        entry_at=_dt(s.entry_ms),
        entry_price=s.entry_price,
        exit_at=_dt(s.exit_ms),
        exit_price=s.exit_price,
        net=s.net,
        recorded_at=_dt(s.created_ms),
    )


def type_infos(cfg: TypesConfig, settled: Sequence[StoredSignal]) -> list[SignalTypeInfo]:
    out: list[SignalTypeInfo] = []
    for t in cfg.types:
        live = [
            x
            for s in settled
            if s.signal_type == t.key and s.side == t.side
            if (x := s.settled()) is not None
        ]
        wf = t.walk_forward
        out.append(
            SignalTypeInfo(
                signal_type=t.key,
                side=t.side,
                horizon_hours=t.spec.hours,
                k=t.spec.k,
                status=t.live_status(live).value,
                walk_forward_n=wf.n,
                walk_forward_hit_rate=min(max(wf.hit_rate, 0.0), 1.0),
                walk_forward_mean_net=wf.mean_net,
                walk_forward_months=wf.months,
                walk_forward_months_positive=wf.months_positive,
                walk_forward_mean_p=min(max(wf.mean_p, 0.0), 1.0),
                disabled_reasons=list(reasons(wf)),
                live_settled=len(live),
                live_hit_rate=sum(x.hit for x in live) / len(live) if live else None,
                live_mean_net=sum(x.net for x in live) / len(live) if live else None,
            )
        )
    return out


# Rozliczone sygnały i statystyki typów z bazy w pamięci przez `STATS_TTL_S` (profil beta10
# rozmowy 09, 25.12.2026: `settled_all()` i `type_infos` przy każdym żądaniu dawały 82,6% czasu
# procesu api i p95 w sekundach). Sygnały rozlicza worker raz na godzinę, więc minuta opóźnienia
# nie zmienia wyników na stronie. Jedno przeliczenie naraz (blokada): przy ok. 100 żądaniach/s
# wygasły wpis nie uruchamia stu równoległych odczytów tej samej tabeli. Czytnik bez bazy
# (atrapa w testach, bez `connection`) jest tani i czytany wprost, jak stan strażnika prognoz.
STATS_TTL_S = 60.0
_STATS_LOCK = threading.Lock()


def settled_stats(
    request: Request, cfg: TypesConfig, data: SignalReader
) -> tuple[list[StoredSignal], list[SignalTypeInfo]]:
    """`(data.settled_all(), type_infos(cfg, …))`, dla czytnika z bazy z cache `STATS_TTL_S`."""
    if getattr(data, "connection", None) is None:
        settled = data.settled_all()
        return settled, type_infos(cfg, settled)
    state = request.app.state
    key = (id(cfg), id(data))
    with _STATS_LOCK:
        cache = cast(
            tuple[float, tuple[int, int], list[StoredSignal], list[SignalTypeInfo]] | None,
            getattr(state, "signal_stats_cache", None),
        )
        now = time.monotonic()
        if cache is not None and cache[1] == key and now - cache[0] < STATS_TTL_S:
            return cache[2], cache[3]
        settled = data.settled_all()
        infos = type_infos(cfg, settled)
        state.signal_stats_cache = (now, key, settled, infos)
        return settled, infos


GUARD_TTL_S = 300.0  # stan strażnika prognoz liczy worker co godzinę (S14)
_log = logging.getLogger("goatcash.signals")


GUARD_RETRY_S = 60.0  # po błędzie odczytu kolejna próba najwcześniej po minucie (W1)
UNAVAILABLE: dict[tuple[int, str], LiveStat] = {}  # znacznik: stan strażnika nieznany


def forecast_live(request: Request) -> dict[tuple[int, str], LiveStat] | None:
    """Stan strażnika prognoz z dziennika (S14, decyzja S32; tabela `forecast_guard`), w pamięci
    przez `GUARD_TTL_S`; bez dziennika (testy bez bazy) None: prognozy tylko z testu. Błąd
    odczytu: ostatni znany stan, a bez niego `UNAVAILABLE` (prognozy z pewnością ukryte, żeby
    prognoza wyłączona przez strażnika nie wróciła przy awarii; recenzja S14, W1); po błędzie
    kolejna próba najwcześniej po `GUARD_RETRY_S`."""
    src = getattr(request.app.state, "signals", None)
    if src is None:
        return None
    conn = getattr(src, "connection", None)
    fn = getattr(src, "forecast_guard", None)
    if conn is None and fn is None:
        return None
    state = request.app.state
    cache = cast(
        tuple[float, dict[tuple[int, str], LiveStat]] | None,
        getattr(state, "forecast_guard_cache", None),
    )
    failed = cast(float | None, getattr(state, "forecast_guard_failed", None))
    now = time.monotonic()
    if cache is not None and now - cache[0] < GUARD_TTL_S:
        return cache[1]
    if failed is not None and now - failed < GUARD_RETRY_S:
        return UNAVAILABLE if cache is None else cache[1]
    try:
        if conn is not None:
            value = read_guard(conn, int(state.clock().timestamp() * 1000))
        else:
            value = cast(dict[tuple[int, str], LiveStat], fn())  # pyright: ignore[reportOptionalCall]
    except Exception as exc:
        _log.warning("api: stan strażnika prognoz niedostępny: %s", type(exc).__name__)
        state.forecast_guard_failed = now
        return UNAVAILABLE if cache is None else cache[1]
    state.forecast_guard_cache = (now, value)
    state.forecast_guard_failed = None
    return value


def _band(b: Band) -> ConfidenceBand:
    live = b.live
    return ConfidenceBand(
        level=b.level,
        low=b.low,
        high=b.high,
        measured=b.measured,
        cases=b.cases,
        worst_year=b.worst_year,
        months=b.months,
        live_cases=None if live is None else live.cases,
        live_hits=None if live is None else live.hits,
        live_days=None if live is None else live.days,
    )


def _hidden(c: ConfidentForecast) -> ConfidentForecast:
    """Bez stanu strażnika (W1): żadnej prognozy z pewnością, z powodem na stronie."""
    lists = ("bands", "floors", "ceilings", "touch_floors", "touch_ceilings")
    shown = sum(len(getattr(c, k)) for k in lists)
    empty: dict[str, object] = {k: [] for k in lists}
    month = c.month
    if month is not None:
        m_shown = sum(len(getattr(month, k)) for k in lists)
        month = month.model_copy(update={**empty, "omitted": month.omitted + m_shown})
    return c.model_copy(
        update={**empty, "omitted": c.omitted + shown, "month": month, "live_unavailable": True}
    )


def _confident(
    f: FuturePaths, now_ms: int, live: dict[tuple[int, str], LiveStat] | None = None
) -> ConfidentForecast:
    if live is UNAVAILABLE:
        return _hidden(_confident(f, now_ms, None))
    v = confident(f, now_ms, live)
    return ConfidentForecast(
        bands=[_band(b) for b in v.bands],
        floors=[_band(b) for b in v.floors],
        ceilings=[_band(b) for b in v.ceilings],
        touch_floors=[_band(b) for b in v.touch_floors],
        touch_ceilings=[_band(b) for b in v.touch_ceilings],
        month=None
        if v.month is None
        else ConfidentMonth(
            horizon_hours=720,
            bands=[_band(b) for b in v.month.bands],
            floors=[_band(b) for b in v.month.floors],
            ceilings=[_band(b) for b in v.month.ceilings],
            touch_floors=[_band(b) for b in v.month.touch_floors],
            touch_ceilings=[_band(b) for b in v.month.touch_ceilings],
            omitted=v.month.omitted,
            live_omitted=v.month.live_omitted,
            months=v.month.months,
        ),
        omitted=v.omitted,
        volatility_regime=cast(
            Literal["bardzo_niskie", "niskie", "zwykle", "wysokie", "bardzo_wysokie"] | None,
            v.regime,
        ),
        volatility_higher=v.vol_higher,
        volatility_accuracy=v.vol_accuracy,
        volatility_cases=v.vol_cases,
        period_from=v.period_from,
        period_to=v.period_to,
        macro_event=None
        if v.macro_event is None
        else MacroEventOut(
            kind=cast(Literal["FOMC", "CPI"], v.macro_event.kind), at=_ms_dt(v.macro_event.at_ms)
        ),
        macro_unknown=v.macro_unknown,
        macro_omitted=v.macro_omitted,
        live_omitted=v.live_omitted,
    )


def _ms_dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, UTC)


def quarterly_plans(request: Request, base: str | None = None) -> list[QuarterlyPlan]:
    """Plany kontraktów kwartalnych (S12a) z najnowszych cen w bazie; pusto bez czytnika, bez
    świeżych cen albo przy błędzie odczytu (log: reszta odpowiedzi działa)."""
    reader: QuarterlyReader | None = getattr(request.app.state, "quarterly", None)
    if reader is None:
        return []
    try:
        cfgs = getattr(request.app.state, "quarterly_cfg", None) or load_quarterlies()
    except Exception:
        logging.getLogger("goatcash.http_api").exception("kontrakty kwartalne: konfiguracja")
        return []
    request.app.state.quarterly_cfg = cfgs
    out: list[QuarterlyPlan] = []
    for cfg in cfgs:  # błąd jednej giełdy nie ukrywa planów drugiej (S25)
        try:
            now_ms = int(request.app.state.clock().timestamp() * 1000)
            since = now_ms - 6 * 3_600_000
            rows = reader.latest(_load_universe().quote.symbol, cfg.exchange, since)
            views = quarterly_views(cfg, rows, now_ms)
            out += [_quarterly(cfg, v) for v in views if base is None or v.base == base]
        except Exception:
            logging.getLogger("goatcash.http_api").exception(
                "kontrakty kwartalne %s: odczyt nieudany", cfg.exchange
            )
    return out


def _quarterly(cfg: Any, v: QuarterlyView) -> QuarterlyPlan:
    return QuarterlyPlan(
        asset=v.base,
        exchange=cfg.exchange,
        contract_type=cfg.contract_type,
        contract=v.contract,
        expiry=_ms_dt(v.expiry_ms),
        as_of=_ms_dt(v.as_of_ms),
        spot=v.spot,
        future=v.future,
        days=v.days,
        premium=v.premium,
        locked=v.locked,
        annual=v.annual,
        signal=v.signal,
        no_signal=v.no_signal,
        threshold_annual=cfg.threshold_annual,
        min_days=cfg.min_days,
        max_days=cfg.max_days,
        cost=cfg.cost,
        test_entries=cfg.test_entries,
        test_contracts=cfg.test_contracts,
        test_positive=cfg.test_positive,
        test_mean=cfg.test_mean,
        test_min=cfg.test_min,
        test_worst_short=cfg.test_worst_short,
        test_exit_gap=cfg.test_exit_gap,
        test_from=cfg.period_from,
        test_to=cfg.period_to,
        exit_in_window=cfg.exit_in_window,
    )


def funding_out(v: FundingView) -> FundingForecast:
    return FundingForecast(
        exchange="bybit",
        last_rate=v.last_rate,
        last_at=_ms_dt(v.last_ms),
        next_at=_ms_dt(v.next_ms),
        interval_hours=8,  # funding_forecast daje widok tylko dla 8 h (recenzja S10b, W1)
        regime=cast(Literal["ujemny", "niski", "bazowy", "wysoki"], v.regime),
        bands=[FundingBandOut(**asdict(b)) for b in v.bands],
        sign=None if v.sign is None else FundingSignOut(**asdict(v.sign)),
        sign_omitted=v.sign_omitted,
        omitted=v.omitted,
        period_from=v.period_from,
        period_to=v.period_to,
    )


_FUNDING_INIT = threading.Lock()


def asset_funding(request: Request, symbol: str) -> FundingForecast | None:
    """Prognoza fundingu (S10b) albo None: bez czytnika, danych, świeżości, 90 dni historii albo
    pomiaru. Każdy błąd (odczyt, kalibracja, schemat) nie psuje wykresu przyszłości: log, None
    (recenzja S10b, W3)."""
    try:
        service: FundingService | None = getattr(request.app.state, "funding_service", None)
        if service is None:
            reader: FundingReader | None = getattr(request.app.state, "funding", None)
            if reader is None:
                return None
            with _FUNDING_INIT:  # jedna usługa przy równoczesnych pierwszych żądaniach (D6')
                service = getattr(request.app.state, "funding_service", None)
                if service is None:
                    service = FundingService(reader, load_funding(), _load_universe().quote.symbol)
                    request.app.state.funding_service = service
        now: datetime = request.app.state.clock()
        v = service.forecast(symbol, int(now.timestamp() * 1000))
        return None if v is None else funding_out(v)
    except Exception:
        logging.getLogger("goatcash.http_api").exception("funding: prognoza nieudana")
        return None


def _period(cfg: TypesConfig) -> dict[str, Any]:
    if cfg.period_from is None or cfg.period_to is None:
        raise HTTPException(status_code=503, detail="Brak okresu testu w konfiguracji typów.")
    return {
        "walk_forward_from": cfg.period_from,
        "walk_forward_to": cfg.period_to,
        "min_signals": WINDOW,
    }


def _enabled(infos: Sequence[SignalTypeInfo]) -> int:
    return sum(1 for i in infos if i.status != "wyłączony")


CARRY_NOTE = (
    "Carry: kup walutę na spot i sprzedaj kontrakt wieczysty na tę samą ilość (ruch ceny "
    "się znosi), zarabia dodatni funding; sygnał tylko przy skalibrowanej szansie wyniku po "
    "kosztach > 0 co najmniej 60%."
)


CARRY_REFRESH_S = 600.0  # S11: nowy trening z bazy widać najpóźniej po 10 min


def _carry_package(request: Request) -> CarryConfig | None:
    """Konfiguracja z pakietu (raz na proces); zła = None (recenzja S9, W7)."""
    cfg: CarryConfig | Literal[False] | None = getattr(request.app.state, "carry_pkg", None)
    if cfg is None:
        try:
            cfg, _ = load_carry()
        except Exception:
            logging.getLogger("goatcash.http_api").exception("carry: konfiguracja nie wczytana")
            cfg = False
        request.app.state.carry_pkg = cfg
    return cfg or None


def _carry_latest(request: Request, store: CarryStore) -> CarryConfig | None:
    """Najnowszy trening z bazy (S11, decyzja S30), sprawdzany jak w workerze (status z wyniku
    testu, wersja cech); błąd odczytu albo kontroli = None (strona działa dalej)."""
    try:
        m = store.latest_model()
        return None if m is None else stored_config(m)
    except Exception:
        logging.getLogger("goatcash.http_api").exception("carry: trening z bazy nie wczytany")
        return None


def carry_state(request: Request) -> tuple[CarryConfig | None, CarryStore | None]:
    """Konfiguracja carry: nowszy z pakietu i z ostatniego treningu w bazie (odświeżana co
    `CARRY_REFRESH_S`; test może ją podać w `app.state.carry_cfg`) i dziennik; bez dziennika
    albo konfiguracji: (None, None)."""
    store: CarryStore | None = getattr(request.app.state, "carry", None)
    if store is None:
        return None, None
    fixed: CarryConfig | None = getattr(request.app.state, "carry_cfg", None)
    if fixed is not None:
        return fixed, store
    cached = cast(
        tuple[float, CarryConfig | None] | None, getattr(request.app.state, "carry_live", None)
    )
    if cached is not None and time.monotonic() - cached[0] < CARRY_REFRESH_S:
        return (cached[1], store) if cached[1] is not None else (None, None)
    options = [c for c in (_carry_package(request), _carry_latest(request, store)) if c]
    # data treningu z przyszłości nie wygrywa z poprawnym modelem (recenzja S11, D5)
    limit = _now_ms(request) + FUTURE_SLACK_MS
    options = [c for c in options if c.trained_ms <= limit] or options
    cfg = max(options, key=lambda c: c.trained_ms) if options else None
    request.app.state.carry_live = (time.monotonic(), cfg)
    return (cfg, store) if cfg is not None else (None, None)


def _now_ms(request: Request) -> int:
    return int(request.app.state.clock().timestamp() * 1000)


def carry_signal(c: StoredCarry) -> CarrySignal:
    return CarrySignal(
        signal_id=UUID(c.public_id),
        asset=c.asset,
        quote=c.quote,
        exchange="okx" if c.exchange == "okx" else "bybit",
        type_status="potwierdzony" if c.type_status == "potwierdzony" else "testowy",
        as_of=datetime.fromtimestamp(c.as_of_ms / 1000, UTC),
        hours=c.hours,
        enter_until=datetime.fromtimestamp((c.as_of_ms + CARRY_ENTER_WINDOW_MS) / 1000, UTC),
        close_by=datetime.fromtimestamp(c.close_by_ms / 1000, UTC),
        confidence=c.confidence,
        expected_net=c.expected_net,
        price=c.price,
        premium_entry=c.premium_entry,
        status=c.status,
        funding_sum=c.funding_sum,
        premium_exit=c.premium_exit,
        net=c.net,
        closed_at=_dt(c.closed_ms),
        recorded_at=_dt(c.created_ms),
    )


def carry_type_info(cfg: CarryConfig, store: CarryStore, now_ms: int) -> CarryTypeInfo:
    live = [
        Settled(hit=(c.net or 0) > 0, net=float(c.net or 0), confidence=c.confidence)
        for c in store.settled_all()
    ]
    wf = cfg.walk_forward
    return CarryTypeInfo(
        exchange="okx" if cfg.exchange == "okx" else "bybit",
        hours=cfg.hours,
        cost=cfg.cost,
        status=cfg.live_status(live, now_ms=now_ms).value,
        walk_forward_n=wf.n,
        walk_forward_hit_rate=min(max(wf.hit_rate, 0.0), 1.0),
        walk_forward_mean_net=wf.mean_net,
        walk_forward_months=wf.months,
        walk_forward_months_positive=wf.months_positive,
        walk_forward_mean_p=min(max(wf.mean_p, 0.0), 1.0),
        disabled_reasons=[
            *reasons(wf),
            *cast(list[DisabledReason], cfg.extra_reasons(now_ms)),
        ],
        walk_forward_from=cfg.period_from,
        walk_forward_to=cfg.period_to,
        recent_n=int(cfg.recent["n"]),
        recent_hit_rate=float(cfg.recent["hit_rate"]),
        recent_mean_net=float(cfg.recent["mean_net"]),
        entry_1h_recent_n=int(cfg.entry_1h_recent["n"]),
        entry_1h_recent_hit_rate=min(max(float(cfg.entry_1h_recent["hit_rate"]), 0.0), 1.0),
        entry_1h_recent_mean_net=float(cfg.entry_1h_recent["mean_net"]),
        trained_at=cfg.trained_at,
        retrain_days=TRAIN_EVERY_MS // 86_400_000,
        max_model_age_days=MAX_MODEL_AGE_MS // 86_400_000,
        recent_min_n=CARRY_RECENT_MIN_N,
        by_year=[
            CarryYear(
                year=int(y),
                n=int(v["n"]),
                hit_rate=float(v["hit_rate"]),
                mean_net=float(v["mean_net"]),
            )
            for y, v in sorted(cfg.by_year.items())
        ],
        live_settled=len(live),
        live_hit_rate=sum(x.hit for x in live) / len(live) if live else None,
        live_mean_net=sum(x.net for x in live) / len(live) if live else None,
    )


def _carry_enabled(info: CarryTypeInfo | None) -> int:
    return 0 if info is None or info.status == "wyłączony" else 1


def _note(cfg: TypesConfig, infos: Sequence[SignalTypeInfo], carry: CarryTypeInfo | None) -> str:
    base = NOTE if _enabled(infos) else no_edge(cfg)
    return f"{base} {CARRY_NOTE}" if _carry_enabled(carry) else base


@router.get(
    "/signals",
    summary="Sygnały teraz",
    operation_id="listSignals",
    responses=responses(503),
)
def list_signals(data: Signals, request: Request) -> SignalsNow:
    """Sygnały aktywne (czekają na wejście) i otwarte oraz typy sygnałów ze statusem.

    To nie jest porada inwestycyjna (pole `disclaimer`).
    """
    now: datetime = request.app.state.clock()
    cfg = types_config(request)
    _, infos = settled_stats(request, cfg, data)
    ccfg, cstore = carry_state(request)
    ctype = (
        None if ccfg is None or cstore is None else carry_type_info(ccfg, cstore, _now_ms(request))
    )
    return SignalsNow(
        as_of=now,
        signals=[trade_signal(s) for s in data.current() if s.live(_ms(now))],
        carry=[] if cstore is None else [carry_signal(c) for c in cstore.open()],
        carry_type=ctype,
        quarterly=quarterly_plans(request),
        types=infos,
        enabled_types=_enabled(infos) + _carry_enabled(ctype),
        next_check=next_check(now),
        note=_note(cfg, infos, ctype),
        **_period(cfg),
        disclaimer=DISCLAIMER,
    )


@router.get(
    "/signals/history",
    summary="Dziennik sygnałów",
    operation_id="listSignalHistory",
    responses=responses(422, 503),
)
def signal_history(
    data: Signals,
    request: Request,
    limit: Annotated[int, Query(ge=1, le=500, description="liczba sygnałów")] = 100,
) -> SignalHistory:
    """Sygnały od najnowszego z rozliczeniem i wynik łączny wszystkich rozliczonych.

    To nie jest porada inwestycyjna (pole `disclaimer`).
    """
    cfg = types_config(request)
    _, cstore = carry_state(request)
    settled, infos = settled_stats(request, cfg, data)
    results = [x for s in settled if (x := s.settled()) is not None]
    hits = sum(1 for x in results if x.hit)
    total = sum(x.net for x in results)
    return SignalHistory(
        signals=[trade_signal(s) for s in data.history(limit)],
        settled=len(results),
        hits=hits,
        hit_rate=hits / len(results) if results else None,
        total_net=total,
        mean_net=total / len(results) if results else None,
        first_settled_at=(
            _dt(min(s.as_of_ms for s in settled if s.settled() is not None)) if results else None
        ),
        carry=[] if cstore is None else [carry_signal(c) for c in cstore.history(limit)],
        types=infos,
        **_period(cfg),
        disclaimer=DISCLAIMER,
    )


@router.get(
    "/assets/{asset_id}/signal",
    summary="Sygnał waluty",
    operation_id="getAssetSignal",
    responses=responses(404, 422, 503),
)
def asset_signal(asset_id: AssetId, store: Reader, data: Signals, request: Request) -> AssetSignal:
    """Plan transakcji waluty (aktywny albo otwarty sygnał) albo „Brak sygnału” z powodem.

    To nie jest porada inwestycyjna (pole `disclaimer`).
    """
    asset = store.get_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Nie ma aktywa o tym identyfikatorze.")
    now: datetime = request.app.state.clock()
    cfg = types_config(request)
    _, infos = settled_stats(request, cfg, data)
    enabled = _enabled(infos)
    ccfg, cstore = carry_state(request)
    ctype = (
        None if ccfg is None or cstore is None else carry_type_info(ccfg, cstore, _now_ms(request))
    )
    carry_now = (
        None
        if cstore is None
        else next((c for c in cstore.open() if c.asset == asset.symbol), None)
    )
    current = next(
        (s for s in data.current() if s.asset == asset.symbol and s.live(_ms(now))), None
    )
    closed = data.last_closed_for(asset.symbol)
    reason = None if current is not None else (NO_SIGNAL_NOW if enabled else no_edge(cfg))
    return AssetSignal(
        asset=asset.symbol,
        signal=None if current is None else trade_signal(current),
        signal_type_info=None
        if current is None
        else next(
            (i for i in infos if i.signal_type == current.signal_type and i.side == current.side),
            None,
        ),
        reason=reason,
        last_closed=None if closed is None else trade_signal(closed),
        carry=None if carry_now is None else carry_signal(carry_now),
        quarterly=quarterly_plans(request, asset.symbol),
        enabled_types=enabled + _carry_enabled(ctype),
        min_signals=WINDOW,
        next_check=next_check(now),
        disclaimer=DISCLAIMER,
    )


FUTURE_NOTE = (
    "Możliwe ścieżki ceny z historii tej pary: zwroty godzinowe z ostatnich 30 dni losowane "
    "na nowo (2000 symulacji), przeskalowane do bieżącej zmienności. To rozrzut możliwych "
    "cen, nie prognoza kierunku; środek wykresu to obecna cena, a nie oczekiwanie wzrostu "
    "ani spadku. Szansa dotknięcia: jak często w symulacjach cena choć raz doszła do poziomu."
)
HOUR = timedelta(hours=1)


SHADOW_TITLES = {
    "momentum_ranking_7d": "Ranking momentum na tydzień: kup 4 pary z najwyższym zwrotem "
    "z 21 dni, sprzedaj 4 z najniższym",
    "short_24h_s15": "Short na 24 h z modelu: decyzja codziennie o 06:00 UTC, short po otwarciu "
    "świecy 07:00 par, które model ocenia na co najmniej 0,55 (to ocena modelu, nie pewność: "
    "w przebiegu kontrolnym takie pary trafiały w 2023–2024 r. w 45%, w 2025–2026 r. w 57%)",
    "stablecoin_7d_s19": "Kup BTC i ETH na 7 dni po nagłym wzroście podaży stablecoinów: decyzja "
    "codziennie o 00:00 UTC, gdy wzrost podaży z 30 dni jest w górnych 20% z ostatniego roku "
    "(najbliższy kandydat fabryki S19: w teście 2024–2026 r. 38 razy, trafione 58%, średnio "
    "+1,8% po kosztach, ale bez dowodu po korekcie na liczbę sprawdzonych pomysłów)",
}
SHADOW_RECENT = 12
SHADOW_NOTE = (
    "Tryb cienia: hipotezy zapisane przed testem (preregistracja) i obserwowane na żywo. "
    "To nie są sygnały: pary decyzji w toku nie są pokazywane (widać tylko ich liczbę), a wynik "
    "obserwacji nie jest "
    "obietnicą. Potwierdzenie w teście sekwencyjnym nie włącza sygnałów bez decyzji "
    "właściciela i niezależnej recenzji. Brak danych liczy się jak pudło. Przy jednej "
    "decyzji na tydzień test zwykle trwa ok. 3 lata (symulacja: mediana 158 tygodni, gdy "
    "hipoteza trafia w 60% tygodni, 112 tygodni do odrzucenia, gdy w 50%). Hipoteza dzienna "
    "(short na 24 h) liczy tylko dni, w których model ocenił którąś parę na co najmniej 0,55: "
    "w przebiegu kontrolnym 69 dni w 4 lata (ok. 17 w roku), więc jej test też potrwa latami. "
    "Hipoteza stablecoinów decyduje ok. 13 razy w roku (bez nakładania się 7-dniowych "
    "pozycji), więc jej rozstrzygnięcie zajmie wiele lat."
)


def _shadow_rows(request: Request, hypothesis: str) -> list[StoredDecision] | None:
    """Decyzje z dziennika trybu cienia (S16); None: dziennik niedostępny."""
    src = getattr(request.app.state, "signals", None)
    conn = getattr(src, "connection", None)
    fn = getattr(src, "shadow_decisions", None)
    try:
        if conn is not None:
            return shadow_decisions(conn, hypothesis)
        if fn is not None:
            return cast(list[StoredDecision], fn(hypothesis))
    except Exception as exc:
        _log.warning("api: dziennik trybu cienia niedostępny: %s", type(exc).__name__)
    return None


def _shadow_week(x: StoredDecision, now_ms: int) -> ShadowWeek:
    d = x.decision
    ret = {(g.asset, g.side): g.ret for g in x.legs}
    return ShadowWeek(
        made_at=_ms_dt(d.made_ms),
        due_at=_ms_dt(d.due_ms),
        status=cast(Literal["hit", "miss", "void"], shadow_outcome(x, now_ms)),
        net=x.net,
        legs=[
            ShadowLeg(
                asset=p.asset,
                side=cast(Literal["long", "short"], p.side),
                score=p.score,
                ret=ret.get((p.asset, p.side)),
            )
            for p in d.picks
        ],
    )


def _shadow_hypothesis(
    cfg: ShadowConfig, name: str, rows: Sequence[StoredDecision], requires: str | None,
    now_ms: int,
) -> ShadowHypothesis:  # fmt: skip
    version = cfg.version_of(name)
    rows = [x for x in rows if x.decision.version == version]  # inna wersja: inna hipoteza
    st = sprt_state(cfg.sprt, rows, now_ms=now_ms, version=version)
    settled = [x for x in rows if shadow_outcome(x, now_ms) != "open"]
    return ShadowHypothesis(
        hypothesis=name,
        version=version,
        title=SHADOW_TITLES.get(name, name),
        active=requires is None,
        requires=requires,
        status="nieuruchomiona" if requires is not None else st.status,  # pyright: ignore[reportArgumentType]
        since=_ms_dt(rows[0].decision.made_ms) if rows else None,
        settled=st.weeks,
        hits=st.hits,
        void=st.void,
        open=len(rows) - len(settled),
        llr=st.llr,
        upper=cfg.sprt.upper,
        lower=cfg.sprt.lower,
        decided_at=None if st.decided_ms is None else _ms_dt(st.decided_ms),
        recent=[_shadow_week(x, now_ms) for x in reversed(settled[-SHADOW_RECENT:])],
    )


@router.get(
    "/signals/shadow",
    summary="Tryb cienia",
    operation_id="getShadowMode",
    responses=responses(503),
)
def shadow_mode(request: Request) -> ShadowMode:
    """Preregistrowane hipotezy kierunkowe obserwowane na żywo bez sygnałów (S16): wynik
    obserwacji, stan testu sekwencyjnego i ostatnie rozliczone decyzje.

    To nie jest porada inwestycyjna (pole `disclaimer`).
    """
    cfg = load_shadow()
    now = _now_ms(request)
    available = True
    hyps: list[ShadowHypothesis] = []
    active = [r.hypothesis for r in (cfg.ranking, cfg.model, cfg.stable) if r is not None]
    for name in active:
        rows = _shadow_rows(request, name)
        available = available and rows is not None
        if rows is not None:  # bez dziennika bez zer udających stan (recenzja S16, W5)
            hyps.append(_shadow_hypothesis(cfg, name, rows, None, now))
    hyps += [_shadow_hypothesis(cfg, p.hypothesis, [], p.requires, now) for p in cfg.pending]
    return ShadowMode(
        available=available,
        version=cfg.version,
        preregistered=date.fromisoformat(cfg.preregistered),
        document=cfg.document,
        family=cfg.family,
        p0=cfg.sprt.p0,
        p1=cfg.sprt.p1,
        alpha=cfg.sprt.alpha,
        beta=cfg.sprt.beta,
        hypotheses=hyps,
        note=SHADOW_NOTE,
        disclaimer=DISCLAIMER,
    )


QUARTERLY_LEDGER_LIMIT = 200
QUARTERLY_LEDGER_NOTE = (
    "Każdy sygnał „kontrakt z datą wygaśnięcia” zapisujemy przed faktem (z cen świecy "
    "zamkniętej najwyżej 2 h wcześniej) i rozliczamy po wygaśnięciu na zamknięciu spotu "
    "i kontraktu z ostatniej godziny przed wygaśnięciem (przybliżenie ceny rozliczenia giełdy). "
    "Wynik na nominał jednej nogi po kosztach; brak cen po wygaśnięciu: wpis nierozliczony."
)


def _quarterly_entries(request: Request) -> list[LedgerEntry] | None:
    """Wpisy dziennika kwartalnego (S26b); None: dziennik niedostępny."""
    src = getattr(request.app.state, "signals", None)
    conn = getattr(src, "connection", None)
    fn = getattr(src, "quarterly_entries", None)
    try:
        if conn is not None:
            return PostgresQuarterlyLedger(conn).entries(QUARTERLY_LEDGER_LIMIT)
        if fn is not None:
            return cast(list[LedgerEntry], fn(QUARTERLY_LEDGER_LIMIT))
    except Exception as exc:
        _log.warning("api: dziennik kwartalny niedostępny: %s", type(exc).__name__)
    return None


@router.get(
    "/signals/quarterly-ledger",
    summary="Dziennik kontraktów z datą wygaśnięcia",
    operation_id="getQuarterlyLedger",
    responses=responses(503),
)
def quarterly_ledger(request: Request) -> QuarterlyLedger:
    """Sygnały „kup spot, sprzedaj kontrakt z datą wygaśnięcia” zapisane przed faktem
    i rozliczone po wygaśnięciu (S26b).

    To nie jest porada inwestycyjna (pole `disclaimer`).
    """
    rows = _quarterly_entries(request)
    items = [
        QuarterlyLedgerEntry(
            exchange=e.exchange,  # pyright: ignore[reportArgumentType]
            contract=e.contract,
            base=e.base,
            contract_type=e.contract_type,  # pyright: ignore[reportArgumentType]
            expiry=_ms_dt(e.expiry_ms),
            as_of=_ms_dt(e.as_of_ms),
            recorded_at=_ms_dt(e.created_ms or e.as_of_ms),
            spot=e.spot,
            future=e.future,
            locked=e.locked,
            annual=e.annual,
            status=e.status,  # pyright: ignore[reportArgumentType]
            realized=e.realized,
            settled_at=None if e.settled_ms is None else _ms_dt(e.settled_ms),
        )
        for e in rows or []
    ]
    return QuarterlyLedger(
        available=rows is not None,
        entries=items,
        settled=sum(1 for x in items if x.status == "settled"),
        positive=sum(1 for x in items if x.status == "settled" and (x.realized or 0) > 0),
        void=sum(1 for x in items if x.status == "void"),
        note=QUARTERLY_LEDGER_NOTE,
        disclaimer=DISCLAIMER,
    )


def _r(x: float) -> float:
    """Cena wykresu: 6 cyfr znaczących (rozmiar odpowiedzi; dokładność rysunku)."""
    return float(f"{x:.6g}")


def _regime_check(request: Request, symbol: str, hours: int) -> FutureRegimeCheck | None:
    """Wynik testu w obecnym stanie rynku (S27e): stan z aktywnego, świeżego (≤ 2 h) dowodu
    agenta Reżim. Bez czytnika analiz: None (wynik ogólny). Bez świeżego dowodu albo z nieznanym
    stanem: stan nieznany i `reliable=false` (recenzja 21.12.2026, W4: brak danych → bez szans
    dotknięcia, bo w części stanów myliły się o ponad 3 pkt)."""
    reader = getattr(request.app.state, "analysis", None)
    if reader is None:
        return None
    now = request.app.state.clock()
    regime = next(
        (
            e.regime_view
            for e in reader.latest_evidence(symbol, "1d")
            if e.agent.name == "regime"
            and e.status == "active"
            and e.as_of >= now - MAX_AGE
            and e.regime_view
        ),
        None,
    )
    found = None if regime is None else load_regime_check(hours, regime)
    if found is None:
        return FutureRegimeCheck(regime=None, reliable=False)
    return FutureRegimeCheck.model_validate(asdict(found))


@router.get(
    "/assets/{asset_id}/future",
    summary="Możliwe ścieżki ceny",
    operation_id="getAssetFuture",
    responses=responses(404, 422, 503),
)
def asset_future(
    asset_id: AssetId,
    store: Reader,
    request: Request,
    horizon: Annotated[Literal["24h", "7d"], Query(description="horyzont")] = "24h",
) -> FutureChart:
    """Stożek możliwych cen, przykładowe ścieżki i szanse dotknięcia poziomów (S3).

    To nie jest porada inwestycyjna (pole `disclaimer`).
    """
    asset = store.get_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Nie ma aktywa o tym identyfikatorze.")
    bars = list(reversed(store.candles(asset_id, "1h", None, FUTURE_CANDLES)))
    hours = 24 if horizon == "24h" else 168
    try:
        f = simulate(
            [float(b.close) for b in bars],
            hours,
            seed=bars[-1].ts_ms // 3_600_000 if bars else 0,
            ts_ms=[b.ts_ms for b in bars],
            highs=[float(b.high) for b in bars],
            lows=[float(b.low) for b in bars],
            recalibrate=True,  # S27c: pasma i szanse dotknięcia z mapy koszyka wahań
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=404, detail="Za mało historii cen tej pary (potrzeba 30 dni)."
        ) from exc
    return FutureChart(
        asset=asset.symbol,
        horizon_hours=24 if hours == 24 else 168,  # noqa: PLR2004
        as_of=datetime.fromtimestamp(bars[-1].ts_ms / 1000, UTC) + HOUR,
        step_hours=f.step_hours,
        price=f.price,
        sigma_1h=f.sigma_h,
        steps=list(f.steps),
        quantiles=[
            FutureLevel(p=p, prices=[_r(v) for v in row])
            for p, row in zip(PATH_LEVELS, f.quantiles, strict=True)
        ],
        paths=[[_r(v) for v in p] for p in f.paths],
        touch=[
            TouchChance(move=x, down=d, up=u)
            for x, d, u in zip(TOUCH_GRID, f.touch_down, f.touch_up, strict=True)
        ],
        checked=FutureCheck(**asdict(load_future_check(hours))),
        recalibrated=f.recal_bucket is not None,
        regime_check=_regime_check(request, asset.symbol, hours),
        confident=_confident(f, bars[-1].ts_ms + 3_600_000, forecast_live(request)),
        funding=asset_funding(request, asset.symbol),
        note=FUTURE_NOTE,
        disclaimer=DISCLAIMER,
    )
