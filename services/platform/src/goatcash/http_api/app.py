"""Aplikacja FastAPI: API v1 bez zapisu danych (roadmapa E6, ścieżka pracy, ADR-0008).

Routery per moduł: system (`/v1/health`), rynek (marketdata, E6), analiza (dowody i metryki
E7, oceny E9) i backtest (`POST /v1/backtests`, E11: obliczenie bez zapisu). Każdy błąd
w formacie RFC 9457, nagłówki bezpieczeństwa na każdej odpowiedzi, CORS tylko dla
`https://app.goatcash.app`.

Dane rynkowe: `create_app(reader=...)` w testach; w procesie api `MarketReader`
w Postgresie z `GOATCASH_DATABASE_URL` (konto `goatcash_api`, tylko odczyt). Bez adresu
bazy endpointy rynkowe zwracają 503, a `/v1/health` działa.

Cache odpowiedzi (`cache.py`): Valkey z `GOATCASH_VALKEY_URL` (albo `valkey=` w testach)
i słuchacz `candle.closed` uruchamiany razem z aplikacją; bez Valkey odpowiedzi idą prosto
z bazy.

Konta (rozszerzenie 07.12.2026, G6p2): weryfikacja JWT z `GOATCASH_AUTH_JWKS_URL`
i `GOATCASH_AUTH_ISSUER` (bez nich endpointy konta 503), dane konta kontem
`goatcash_users` z `GOATCASH_USERS_DATABASE_URL` (hasło w
`GOATCASH_USERS_DATABASE_PASSWORD`), limity zapytań w Valkey (`GOATCASH_VALKEY_URL`).
W testach: `verifier=`, `accounts=`, `ratelimit=`.
"""

import functools
import os
import threading
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import redis
from fastapi import APIRouter, FastAPI
from fastapi.openapi.utils import get_openapi
from redis.backoff import NoBackoff
from redis.retry import Retry

from goatcash.agents.api import AnalysisReader, PostgresAnalysisReader
from goatcash.alerts.api import AlertUserStore
from goatcash.backtest.api import BacktestData, PostgresBacktestData
from goatcash.common.api import package_version
from goatcash.fusion.api import AssessmentReader, PostgresAssessmentReader
from goatcash.http_api import (
    account,
    admin,
    admin_dq,
    alerts,
    analysis,
    backtest_jobs,
    backtests,
    brain,
    brain_desk,
    cache,
    chat,
    datacache,
    errors,
    generator,
    limits,
    market,
    onchain,
    paper,
    readlimit,
    security,
    signals,
    stream_ws,
    volatility,
)
from goatcash.http_api.narrative import NarrativeReader
from goatcash.http_api.schemas import Health
from goatcash.http_api.telemetry import setup_tracing
from goatcash.llm.api import Chat, Generator, PostgresNarrativeStore
from goatcash.marketdata.api import MarketReader, PostgresReader, load_universe
from goatcash.signals.api import (
    CarryStore,
    FundingReader,
    PostgresCarryStore,
    PostgresFundingReader,
    PostgresQuarterlyReader,
    PostgresSignalReader,
    QuarterlyReader,
    SignalReader,
)
from goatcash.users.api import (
    AccountStore,
    Jwks,
    PostgresAccountStore,
    RateLimitStore,
    Verifier,
    http_fetch,
)

system = APIRouter(tags=["system"])
# Wersja zainstalowanego pakietu nie zmienia się w działającym procesie; `importlib.metadata`
# przegląda przy każdym wywołaniu katalog site-packages (profil 25.12.2026: 71% CPU żądania
# `/v1/health`, w które uderzają sprawdzenia zdrowia kontenerów i monitoring).
_version = functools.cache(package_version)


@system.get("/health", summary="Stan procesu api", operation_id="getHealth")
def health() -> Health:
    """Stan procesu i wersja pakietu; nie wymaga uwierzytelnienia ani bazy."""
    return Health(status="ok", version=_version())


def reader_from_env() -> MarketReader | None:
    url = os.environ.get("GOATCASH_DATABASE_URL")
    if not url:
        return None
    return PostgresReader.from_url(url, load_universe().quote.symbol)


# Jedna próba na wywołanie (bez ponowień redis-py): przy awarii Valkey limit czasu
# gniazda jest górną granicą czasu wywołania (#461).
NO_RETRY = Retry(NoBackoff(), 0)


def valkey_from_env(*, listener: bool = False) -> cache.Valkey | None:
    """Klient Valkey z `GOATCASH_VALKEY_URL`. Cache: krótkie limity (wolny albo niedostępny
    Valkey nie spowalnia odpowiedzi z bazy); słuchacz: limit dłuższy niż XREAD BLOCK."""
    url = os.environ.get("GOATCASH_VALKEY_URL")
    if not url:
        return None
    timeout = cache.BLOCK_MS / 1000 + 5 if listener else 0.25
    # Na ścieżce zapytania bez ponowień: redis-py 8 domyślnie ponawia do 10 razy, więc przy
    # awarii Valkey jedno wywołanie trwało 4–10 s mimo limitu 0,25 s (#461, test degradacji
    # E15-6). Słuchacz (osobny wątek) zostaje z domyślnymi ponowieniami.
    extra: dict[str, Any] = {} if listener else {"retry": NO_RETRY}
    client = redis.Redis.from_url(  # pyright: ignore[reportUnknownMemberType]
        url, socket_timeout=timeout, socket_connect_timeout=2 if listener else 0.25, **extra
    )
    return cast(cache.Valkey, client)


def analysis_from_env() -> AnalysisReader | None:
    url = os.environ.get("GOATCASH_DATABASE_URL")
    if not url:
        return None
    return PostgresAnalysisReader.from_url(url)


def assessments_from_env() -> AssessmentReader | None:
    url = os.environ.get("GOATCASH_DATABASE_URL")
    if not url:
        return None
    return PostgresAssessmentReader.from_url(url)


def narratives_from_env() -> PostgresNarrativeStore | None:
    url = os.environ.get("GOATCASH_DATABASE_URL")
    if not url:
        return None
    return PostgresNarrativeStore.from_url(url, read_only=True)


def backtests_from_env() -> BacktestData | None:
    url = os.environ.get("GOATCASH_DATABASE_URL")
    if not url:
        return None
    return PostgresBacktestData.from_url(url)


def signals_from_env() -> SignalReader | None:
    url = os.environ.get("GOATCASH_DATABASE_URL")
    if not url:
        return None
    return PostgresSignalReader.from_url(url)


def carry_from_env() -> CarryStore | None:
    """Dziennik carry tylko do odczytu (konto goatcash_api: SELECT na carry_signals)."""
    url = os.environ.get("GOATCASH_DATABASE_URL")
    if not url:
        return None
    return PostgresCarryStore.from_url(url, read_only=True)


def quarterly_from_env() -> QuarterlyReader | None:
    """Premia kontraktów kwartalnych tylko do odczytu (S12a; konto goatcash_api: SELECT)."""
    url = os.environ.get("GOATCASH_DATABASE_URL")
    if not url:
        return None
    return PostgresQuarterlyReader.from_url(url)


def funding_from_env() -> FundingReader | None:
    """Funding tylko do odczytu (S10b; konto goatcash_api: SELECT na funding_rates)."""
    url = os.environ.get("GOATCASH_DATABASE_URL")
    if not url:
        return None
    return PostgresFundingReader.from_url(url)


def _signals_state(  # noqa: PLR0913 (czytniki sygnałów, carry, kwartalnych, fundingu)
    app: FastAPI,
    *,
    from_env: bool,
    signals: SignalReader | None,
    carry: CarryStore | None,
    quarterly: QuarterlyReader | None,
    funding: FundingReader | None,
) -> None:
    """Ledger sygnałów, dziennik carry, kontrakty kwartalne i funding: atrapy w testach, z env
    w procesie api."""
    app.state.signals = (
        signals if signals is not None else (signals_from_env() if from_env else None)
    )
    app.state.carry = carry if carry is not None else (carry_from_env() if from_env else None)
    app.state.quarterly = (
        quarterly if quarterly is not None else (quarterly_from_env() if from_env else None)
    )
    app.state.funding = (
        funding if funding is not None else (funding_from_env() if from_env else None)
    )


def verifier_from_env() -> Verifier | None:
    jwks_url = os.environ.get("GOATCASH_AUTH_JWKS_URL")
    issuer = os.environ.get("GOATCASH_AUTH_ISSUER")
    if not jwks_url or not issuer:
        return None
    return Verifier(Jwks(http_fetch(jwks_url)), issuer)


def accounts_from_env() -> AccountStore | None:
    url = os.environ.get("GOATCASH_USERS_DATABASE_URL")
    if not url:
        return None
    return PostgresAccountStore.from_url(url, os.environ.get("GOATCASH_USERS_DATABASE_PASSWORD"))


def api_workers() -> int:
    """Liczba procesów api (`WEB_CONCURRENCY`, ta sama zmienna ustawia `uvicorn --workers`)."""
    try:
        return max(1, int(os.environ.get("WEB_CONCURRENCY", "1")))
    except ValueError:
        return 1


def ratelimit_from_env() -> RateLimitStore | None:
    """Klient Valkey limitów: krótki limit czasu (wolny Valkey nie wiesza zapytań)."""
    url = os.environ.get("GOATCASH_VALKEY_URL")
    if not url:
        return None
    client = redis.Redis.from_url(  # pyright: ignore[reportUnknownMemberType]
        url, socket_timeout=0.5, socket_connect_timeout=0.5, retry=NO_RETRY
    )
    return cast(RateLimitStore, client)


def _accounts_state(  # noqa: PLR0913 (zależności kont jawnie)
    app: FastAPI,
    *,
    from_env: bool,
    valkey_from_env_used: bool,
    verifier: Verifier | None,
    accounts: AccountStore | None,
    ratelimit: RateLimitStore | None,
) -> None:
    if verifier is None and from_env:
        verifier = verifier_from_env()
    if accounts is None and from_env:
        accounts = accounts_from_env()
    # Limiter z env tylko wtedy, gdy Valkey też jest z env (atrapa `valkey=` w testach
    # nie łączy się z prawdziwym). Nie `valkey is None`: create_app nadpisuje go z env.
    if ratelimit is None and from_env and valkey_from_env_used:
        ratelimit = ratelimit_from_env()
    app.state.verifier = verifier
    app.state.accounts = accounts
    app.state.ratelimit = ratelimit
    # Staging: limity tylko z adresem od Caddy (recenzja B, ustalenie 5; `auth.client_ip`).
    app.state.require_client_ip = from_env and os.environ.get("GOATCASH_REQUIRE_CLIENT_IP") == "1"


def create_app(  # noqa: PLR0913, PLR0915 (zależności aplikacji jawnie; testy podają atrapy)
    reader: MarketReader | None = None,
    *,
    analysis_reader: AnalysisReader | None = None,
    assessment_reader: AssessmentReader | None = None,
    backtest_data: BacktestData | None = None,
    narrative_reader: NarrativeReader | None = None,
    valkey: cache.Valkey | None = None,
    invalidator: cache.Invalidator | None = None,
    clock: Callable[[], datetime] | None = None,
    verifier: Verifier | None = None,
    accounts: AccountStore | None = None,
    ratelimit: RateLimitStore | None = None,
    chat_agent: Chat | None = None,
    generator_agent: Generator | None = None,
    signal_reader: SignalReader | None = None,
    carry_reader: CarryStore | None = None,
    quarterly_reader: QuarterlyReader | None = None,
    funding_reader: FundingReader | None = None,
    brain_status_dir: Path | None = None,
    alert_users: AlertUserStore | None = None,
    app_origin: str | None = None,
    dq_reader: admin_dq.DqReader | None = None,
    desk_source: brain_desk.DeskSource | None = None,
    backtest_queue: backtest_jobs.JobValkey | None = None,
) -> FastAPI:
    """`valkey` i `invalidator` podają testy; bez nich konfiguracja z `GOATCASH_VALKEY_URL`
    (słuchacz w osobnym wątku startuje i kończy się razem z aplikacją)."""
    started: list[cache.Invalidator] = []
    valkey_from_env_used = valkey is None and invalidator is None
    if valkey_from_env_used:
        valkey = valkey_from_env()
        listener = valkey_from_env(listener=True)
        if valkey is not None and listener is not None:
            invalidator = cache.Invalidator(listener)
            started.append(invalidator)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        for inv in started:
            inv.start()
        yield
        for inv in started:
            inv.stop()
        for state in (
            app.state.reader,
            app.state.analysis,
            app.state.assessments,
            app.state.backtests,
            app.state.accounts,
            app.state.narratives,
            app.state.signals,
            app.state.carry,
            app.state.quarterly,
            app.state.funding,
            getattr(app.state, "funding_service", None),
            app.state.alert_users,
        ):
            close = getattr(state, "close", None)
            if callable(close):
                close()

    app = FastAPI(
        title="GoatCash API",
        version="0.2.0",
        description=(
            "Publiczne API platformy GoatCash bez zapisu danych (ścieżka pracy: E6 dane "
            "rynkowe, E7 dowody agentów i metryki Forecast Ledgera, E9 oceny aktywów, E11 "
            "backtest na danych historycznych). Wyniki analizy w formie informacyjnej; to nie "
            "jest porada inwestycyjna."
        ),
        license_info={"name": "AGPL-3.0-only", "identifier": "AGPL-3.0-only"},
        contact={"name": "GoatCash", "url": "https://goatcash.app"},
        servers=[{"url": "https://api.goatcash.app", "description": "staging (produkcja od E16)"}],
        openapi_tags=[
            {"name": "system", "description": "Stan procesu"},
            {"name": "market", "description": "Dane rynkowe (E6)"},
            {"name": "analysis", "description": "Dowody agentów i oceny (E7, E9)"},
            {"name": "backtest", "description": "Backtest strategii na danych historycznych (E11)"},
            {"name": "account", "description": "Konto: obserwowane, strategie (G6p2)"},
            {"name": "chat", "description": "Czat „Zapytaj rynek” dla zalogowanych (G10p)"},
            {"name": "signals", "description": "Sygnały transakcyjne i ich dziennik (E19a)"},
            {"name": "brain", "description": "Mózg AI: dane zbierane na żywo (E20a, krok M1)"},
            {"name": "onchain", "description": "Skaner tokenów Solana: ocena ryzyka 0–100 (E18)"},
            {"name": "admin", "description": "Panel administratora: konta i audyt (E6)"},
            {"name": "alerts", "description": "Alerty użytkowników i kanały powiadomień (E13)"},
        ],
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    # Zegar aplikacji (wiek oceny E9, drugi audyt E9 P1); testy podają stały.
    app.state.clock = clock if clock is not None else (lambda: datetime.now(UTC))
    app.state.reader = reader if reader is not None else reader_from_env()
    # Dane analizy z bazy tylko wtedy, gdy także dane rynkowe są z bazy (proces api); test
    # z czytnikiem w pamięci bez czytnika analizy dostaje 503, a nie połączenie z bazą.
    if analysis_reader is not None:
        app.state.analysis = analysis_reader
    else:
        app.state.analysis = analysis_from_env() if reader is None else None
    # Cache danych z bazy w procesie api (E15, beta10 26.12.2026): tylko czytniki z bazy, nie
    # z testów; świece unieważnia słuchacz `candle.closed`, dowody wygasają po minucie.
    if reader is None and app.state.reader is not None:
        app.state.reader = datacache.CachedMarketReader(app.state.reader, invalidator)
    if analysis_reader is None and app.state.analysis is not None:
        app.state.analysis = datacache.CachedAnalysisReader(app.state.analysis)
    if assessment_reader is not None:
        app.state.assessments = assessment_reader
    else:
        app.state.assessments = assessments_from_env() if reader is None else None
    if narrative_reader is not None:
        app.state.narratives = narrative_reader
    else:
        app.state.narratives = narratives_from_env() if reader is None else None
    if backtest_data is not None:
        app.state.backtests = backtest_data
    else:
        app.state.backtests = backtests_from_env() if reader is None else None
    _signals_state(
        app,
        from_env=reader is None,
        signals=signal_reader,
        carry=carry_reader,
        quarterly=quarterly_reader,
        funding=funding_reader,
    )
    # Mózg AI (M39): pliki stanu zbierania z wolumenu tylko do odczytu; test podaje katalog.
    app.state.brain_status_dir = (
        brain_status_dir
        if brain_status_dir is not None
        else (brain.status_dir_from_env() if reader is None else None)
    )
    # Backtesty synchroniczne (CPU): MAX_CONCURRENT łącznie, więc na proces api część
    # (`WEB_CONCURRENCY`, E15 N3); przy dwóch procesach po jednym.
    workers = api_workers() if reader is None else 1
    app.state.api_workers = workers
    app.state.backtest_slots = threading.BoundedSemaphore(
        max(1, backtests.MAX_CONCURRENT // workers)
    )
    # Kolejka backtestów (E11-7): atrapa w testach, w procesie api ten sam klient Valkey co
    # cache (krótkie limity czasu, bez ponowień); bez Valkey endpointy kolejki dają 503.
    app.state.backtest_jobs = (
        backtest_queue
        if backtest_queue is not None
        else (cast(backtest_jobs.JobValkey, valkey) if valkey_from_env_used else None)
    )
    # Konta: atrapy w testach; w procesie api z env tylko wtedy, gdy dane rynkowe są z bazy.
    _accounts_state(
        app,
        from_env=reader is None,
        valkey_from_env_used=valkey_from_env_used,
        verifier=verifier,
        accounts=accounts,
        ratelimit=ratelimit,
    )
    # Alerty E13: atrapa w testach; w procesie api z env (konto goatcash_users) jak konta.
    app.state.alert_users = (
        alert_users
        if alert_users is not None
        else (alerts.alert_users_from_env() if reader is None else None)
    )
    # Czat (G10p): atrapa w testach; w procesie api z env tylko z bazą (jak konta).
    app.state.chat = (
        chat_agent if chat_agent is not None else (chat.chat_from_env() if reader is None else None)
    )
    app.state.generator = (
        generator_agent
        if generator_agent is not None
        else (generator.generator_from_env() if reader is None else None)
    )
    v1 = APIRouter(prefix="/v1")
    v1.include_router(system)
    v1.include_router(market.router)
    v1.include_router(analysis.router)
    v1.include_router(backtests.router)
    v1.include_router(backtest_jobs.router)
    v1.include_router(account.router)
    v1.include_router(paper.router)
    v1.include_router(chat.router)
    v1.include_router(generator.router)
    v1.include_router(signals.router)
    v1.include_router(volatility.router)
    v1.include_router(onchain.router)
    v1.include_router(brain.router)
    v1.include_router(admin.router)
    v1.include_router(brain_desk.router)
    v1.include_router(alerts.router)
    v1.include_router(stream_ws.router)
    # podgląd DQ w panelu administratora (karta E6 pkt 9; baza rynkowa jak `reader`)
    app.state.dq_reader = dq_reader if dq_reader is not None else admin_dq.dq_from_env()
    # Ekran Mózgu AI (BA8): osobne konto bazy goatcash_desk, bez adresu ekran jest wyłączony
    app.state.brain_desk = desk_source if desk_source is not None else brain_desk.desk_from_env()
    # Miejsca strumienia wspólne dla procesów api (`--workers`, E15 N3): ten sam klient Valkey
    # co limity zapytań, tylko z env (atrapy limitów w testach nie znają skryptów miejsc).
    # WEB_CONCURRENCY ustawia też liczbę procesów uvicorn (compose.yaml).
    env_slots = reader is None and ratelimit is None and valkey_from_env_used
    stream_ws.install(
        app.state,
        valkey=cast(stream_ws.SlotClient, app.state.ratelimit) if env_slots else None,
        workers=workers,
    )
    app.include_router(v1)
    errors.install(app)
    # Cache wewnątrz CORS i nagłówków bezpieczeństwa: odpowiedź z cache dostaje je tak samo.
    app.add_middleware(cache.ResponseCache, client=valkey, invalidator=invalidator)
    # Limit ciała wewnątrz nagłówków bezpieczeństwa i CORS: odpowiedź 413 dostaje je tak samo.
    app.add_middleware(limits.BodyLimit)
    # Limit odczytu przed cache (odpowiedź z cache też liczona) i wewnątrz nagłówków
    # bezpieczeństwa i CORS (429 dostaje je tak samo); pełny E6, rozmowa 02.
    app.add_middleware(readlimit.ReadLimit)
    # parametr (testy) przechodzi tę samą walidację co zmienna (recenzja R3)
    origin = security.app_origin(app_origin) if app_origin else security.app_origin_from_env()
    security.install(app, origin)

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            spec = get_openapi(
                title=app.title,
                version=app.version,
                openapi_version=app.openapi_version,
                description=app.description,
                routes=app.routes,
                tags=app.openapi_tags,
                servers=app.servers,
                contact=app.contact,
                license_info=app.license_info,
            )
            app.openapi_schema = errors.problem_openapi(readlimit.document(spec))
        return app.openapi_schema

    app.openapi = openapi
    setup_tracing(app)
    return app
