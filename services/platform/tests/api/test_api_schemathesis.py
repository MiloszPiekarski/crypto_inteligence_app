"""Schemathesis na API v1 tylko do odczytu (E6, bramka G6p, `api-schema`, wymaganie F-09).

Zapytania generowane ze specyfikacji OpenAPI aplikacji (także niepoprawne: zły UUID,
interwał spoza listy, limit poza zakresem, uszkodzony kursor) na danych w pamięci
z `api_data` (przykład `asset_id` w specyfikacji to BTC, więc faza przykładów trafia też
w istniejące aktywo). Wszystkie sprawdzenia Schemathesis: m.in. brak błędów 5xx,
odpowiedź zgodna ze schematem, typ treści i nagłówki zgodne ze specyfikacją, niepoprawne
dane odrzucone (4xx), poprawne przyjęte.

Wynik bramki: 0 odpowiedzi niezgodnych ze schematem i 0 błędów 500. Od PR 2 E7 w teście są
też endpointy E7 (dowody, agenci, metryki agenta) na dowodach i rozliczeniach z `api_data`,
a od E9 (PR #178) ocena aktywa (`getAssessment`) na ocenach z `api_data` (zegar aplikacji
godzinę po ostatniej ocenie, więc ocena jest aktualna), a od E11 backtest (`runBacktest`;
hak w `api_data` daje połowę ciał z istniejącym aktywem i zakresem w danych). Każdy
endpoint E6, E7, E9, E11 i E12b jest w teście (`test_covers_all_operations`).
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any
from uuid import uuid4

import auth_data as ad
from api_data import (
    LATER_STAGES,
    analysis,
    assessments,
    backtest_data,
    clock,
    conformance_schema,
    narratives,
    reader,
    signals,
    validate,
)
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from hypothesis import HealthCheck, settings
from test_api_backtest_jobs import FakeJobValkey
from test_api_brain import write_sample
from test_api_chat import MemoryLimits
from test_api_onchain import fake_service

from goatcash.http_api.app import create_app
from goatcash.http_api.chat import new_chat
from goatcash.http_api.generator import new_generator
from goatcash.llm.api import Gateway, MemoryGuard, load_config

KEYS = ad.Keys("k1")
ACCOUNTS = ad.store()
APP = create_app(
    reader(),
    analysis_reader=analysis(),
    assessment_reader=assessments(),
    backtest_data=backtest_data(),
    narrative_reader=narratives(),
    signal_reader=signals(),
    clock=clock,
    verifier=ad.verifier(ad.JwksSource([KEYS])),
    accounts=ACCOUNTS,
    # Czat i generator (G10p) bez dostawcy modelu: ścieżka „funkcja AI chwilowo niedostępna”
    # (ADR-0009 pkt 13) i walidacja wejścia; odpowiedzi modelu: test_api_chat, test_api_generator.
    ratelimit=MemoryLimits(),
    chat_agent=new_chat(Gateway(None, load_config(), MemoryGuard(), clock=clock)),
    generator_agent=new_generator(Gateway(None, load_config(), MemoryGuard(), clock=clock)),
    # Mózg AI (M39): pliki stanu zbierania jak z procesów stream i stream-history
    brain_status_dir=write_sample(Path(tempfile.mkdtemp(prefix="goatcash-brain-"))),
    alert_users=ad.alert_store(ACCOUNTS),
    backtest_queue=FakeJobValkey(),
)
APP.state.alerts_unsubscribe_secret = "s" * 40  # wypisanie skonfigurowane (inaczej 503)
# klucz VAPID skonfigurowany (inaczej `getAlertPushKey` odpowiada 503)
APP.state.vapid_private_key = (
    ec.generate_private_key(ec.SECP256R1())
    .private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    .decode()
)
E6_OPERATIONS = {"getHealth", "listAssets", "getAsset", "listCandles", "getMarketOverview"}
E7_OPERATIONS = {"listEvidence", "listAgents", "getAgentMetrics"}
E9_OPERATIONS = {"getAssessment"}
# kolejka backtestów (E11-7, rozmowa 06): zlecenie i wynik tylko z tokenem
E11_OPERATIONS = {
    "runBacktest",
    "exportBacktestCsv",
    "listStrategyTemplates",
    "submitBacktestJob",
    "getBacktestJob",
}
E12_OPERATIONS = {"listIndicators"}
# Poprawki interfejsu 10.12.2026 (E12d): perspektywa ceny na 24 h liczona w API (decyzja D5).
E12D_OPERATIONS = {"getOutlook"}
# Rozszerzenie 07.12.2026 (E8+, G8p2): wyjaśnienie prognozy SHAP.
E8_EXTENSION = {"getExplanation"}
# Rozszerzenie 07.12.2026 (G6p2): konto. Każdy przypadek dostaje token nowego użytkownika
# (`with_token`), więc usunięcie konta w jednym przypadku nie zmienia innych; przypadki bez
# tokena i ze złym tokenem są w test_api_account.py i test_api_auth_jwt.py.
E6_ACCOUNT = {
    "getMe",
    "deleteMe",
    "getWatchlist",
    "putWatchlist",
    "listStrategies",
    "createStrategy",
    "createPaperAccount",
    "getPaperAccount",
    "getStrategy",
    "putStrategy",
    "deleteStrategy",
}
# Pełny E6 (rozmowa 02): profil, zgody i panel administratora (token administratora).
E6_FULL = {
    "patchMe",
    "getConsents",
    "putConsent",
    "adminListUsers",
    "adminSetRole",
    "adminSetBlocked",
    "adminAudit",
    "adminDq",  # E6-17 (PR #439): tests/api/test_api_admin.py
    "adminBrainDesk",  # E21b (BA8): tests/api/test_api_brain_desk.py
    "adminBrainRequest",
    "adminBrainDecisions",
    "adminBrainDecision",
    "adminBrainWeek",
}
ADMIN_USER = ad.make_admin(ACCOUNTS)
# Rozszerzenie 07.12.2026 (G10p): narracja i kontrargument do oceny.
E10_EXTENSION = {"getNarrative", "askMarket", "draftStrategy"}
# E19a (ADR-0011): sygnały transakcyjne i dziennik.
E19A_OPERATIONS = {"listSignals", "listSignalHistory", "getAssetSignal", "getAssetFuture"}
# S16 (decyzja S34): tryb cienia hipotez kierunkowych; S27b (decyzja S47): prognoza wahań;
# S26b: dziennik kontraktów z datą wygaśnięcia
E19_SHADOW = {"getShadowMode", "getAssetVolatility", "getQuarterlyLedger"}
# Mózg AI, krok M1 (decyzja M39): stan zbierania danych na żywo
E20_BRAIN = {"getBrainDataStatus"}
# E13 (rozmowa 08): alerty użytkowników (reguły, kanały, kod Telegrama, ustawienia, skrzynka)
# i wypisanie z e-maili bez logowania (losowy token: 400 albo 403, wyjątki w `api_data.validate`)
E13_ALERTS = {
    "listAlertRules",
    "createAlertRule",
    "patchAlertRule",
    "deleteAlertRule",
    "listAlertChannels",
    "createAlertChannel",
    "enableAlertChannel",
    "deleteAlertChannel",
    "createTelegramLinkCode",
    "getAlertPushKey",
    "getAlertSettings",
    "putAlertSettings",
    "getAlertInbox",
    "markAlertsRead",
    "checkUnsubscribe",
    "unsubscribe",
}
# E18 (rozmowa 11): skaner tokenów Solana, tylko dla zalogowanych (atrapa skanera)
E18_ONCHAIN = {"getOnchainToken"}
# Ścieżki tylko dla zalogowanych (token świeżego użytkownika w każdym przypadku).
AUTH_PATHS = ("/v1/me", "/v1/chat", "/v1/strategy-drafts", "/v1/alerts", "/v1/onchain")
JOB_PATHS = ("/v1/backtests/jobs", "/v1/backtests/{job_id}")  # E11-7, tylko z tokenem
ALL = (
    E6_OPERATIONS
    | E7_OPERATIONS
    | E9_OPERATIONS
    | E11_OPERATIONS
    | E12_OPERATIONS
    | E12D_OPERATIONS
    | E8_EXTENSION
    | E6_ACCOUNT
    | E6_FULL
    | E10_EXTENSION
    | E19A_OPERATIONS
    | E19_SHADOW
    | E20_BRAIN
    | E13_ALERTS
    | E18_ONCHAIN
)
APP.state.onchain = fake_service()
schema = conformance_schema(APP)


@schema.parametrize()
@settings(
    max_examples=1000,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much],
)
def test_api_conforms_to_openapi(case: Any) -> None:
    validate(with_token(case))


UNSUBSCRIBE = "/v1/alerts/unsubscribe"


def with_token(case: Any) -> Any:
    """Konto, czat i generator: ważny token świeżego użytkownika z magazynu w pamięci;
    panel administratora: token administratora."""
    if str(case.path).startswith("/v1/admin"):
        case.headers = {**(case.headers or {}), **ad.bearer(ad.token(KEYS, ADMIN_USER))}
    elif (
        str(case.path).startswith(AUTH_PATHS) and not str(case.path).startswith(UNSUBSCRIBE)
    ) or str(case.path) in JOB_PATHS:
        user = f"u-st-{uuid4().hex[:12]}"
        ACCOUNTS.users.add(user)
        case.headers = {**(case.headers or {}), **ad.bearer(ad.token(KEYS, user))}
    return case


def test_covers_all_operations() -> None:
    spec: dict[str, Any] = APP.openapi()
    declared = {op["operationId"] for ops in spec["paths"].values() for op in ops.values()}
    assert not LATER_STAGES  # od E9 nic nie jest wyłączone
    assert declared == ALL
    tested = {op.ok().definition.raw["operationId"] for op in schema.get_all_operations()}
    assert tested == ALL
