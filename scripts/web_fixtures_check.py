"""Atrapa API panelu (E12b, G12p) odpowiada zgodnie z OpenAPI.

Testy Playwright panelu działają na atrapie (`apps/web/e2e/atrapa.mjs`), więc są warte tyle,
ile jej zgodność z kontraktem. Skrypt uruchamia atrapę, w każdym scenariuszu wywołuje każdą
operację używaną przez panel i sprawdza odpowiedź schematem z
`packages/contracts/openapi/openapi.json` (kod odpowiedzi musi być opisany w operacji).

    uv run python scripts/web_fixtures_check.py
"""

from __future__ import annotations

import ast
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from jsonschema import Draft202012Validator, FormatChecker
from jwt.algorithms import OKPAlgorithm

from goatcash.http_api.errors import MESSAGES, TITLES

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "packages" / "contracts" / "openapi" / "openapi.json"
MOCK = ROOT / "apps" / "web" / "e2e" / "atrapa.mjs"
API_SRC = ROOT / "services" / "platform" / "src" / "goatcash" / "http_api"
# API nie zwraca oceny starszej niż 2 h (assessment.MAX_AGE): ani w /assessment, ani w przeglądzie
MAX_AGE = timedelta(hours=2)
MIN_TEMPLATE_TEXT = 12  # najmniej znaków stałego tekstu w f-napisie API użytym jako wzorzec
BTC = "2aa59170-4043-1bce-2e3f-7dec46717990"
ETH = "5748fec5-6da9-cc4a-d82b-e5065796569c"
UNKNOWN = "00000000-0000-0000-0000-000000000000"
ONCHAIN_MINT = "FCXvQNids5C3NPSChsP8xaLVV78uXoHtsciGmdZ28SiW"
OK = 200
FIRST_ERROR = 400
SCENARIOS = (
    "dane",
    "braki",
    "pusto",
    "blad",
    "ocena-stara",
    "backtest-blad",
    "backtest-bez-transakcji",
    "backtest-brak-danych",
    "backtest-zajety",
    # E12c: limit wyczerpany i model językowy niedostępny (konto, czat, generator)
    "ai-limit",
    "ai-niedostepne",
    # usunięcie konta przy nieświeżej sesji (403 jak w API), konto zostaje
    "konto-niesweze",
    # pełny E6 (rozmowa 02): zalogowany administrator (operacje panelu administratora z kodem
    # 200, 404 i 409) i magazyn kont niedostępny (503 na profilu, zgodach i administratorze)
    "konto-admin",
    "konto-awaria",
    # konto zablokowane: 403 na zapisach, czacie, generatorze i panelu administratora (403
    # w kontrakcie każdej operacji z tokenem); podgląd, kopia danych i usunięcie działają
    "konto-zablokowane",
    # zgoda na prywatność udzielona na poprzednią wersję tekstu (recenzja panelu, R4)
    "zgoda-stara",
    # E18 (rozmowa 11): skaner Solana bez klucza RPC (503) i skan niepełny
    "skaner-brak-klucza",
    "skaner-niepelny",
    # E21b (BA8): mózg jeszcze nie zaczął, przestał działać, nieczytelne wpisy, brak bazy (503)
    "biurko-puste",
    "biurko-nie-dziala",
    "biurko-nieczytelne",
    "biurko-awaria",
)
# Kody getMe, deleteMe, getMe: token przyjęty, konto usunięte, potem odrzucony; przy
# nieświeżej sesji usunięcie odrzucone, a konto zostaje.
ACCOUNT_CODES = {"konto-niesweze": [200, 403, 200], "konto-awaria": [503, 503, 503]}
# konta z atrapy panelu administratora: zwykłe, awansowane równolegle na administratora
# (zapis: 409) i usunięte równolegle (zapis: 404)
ADMIN_TARGET = "a0000000-0000-4000-8000-000000000001"
ADMIN_PROMOTED = "a0000000-0000-4000-8000-000000000091"
ADMIN_GONE = "a0000000-0000-4000-8000-000000000092"
CONSENT_VERSION = "2026-12-17"
AGENTS = (
    "trend",
    "risk",
    "regime",
    "historical",
    "ml_forecaster",
    "baseline_50",
    "baseline_freq",
)
BACKTESTS: tuple[dict[str, Any], ...] = (
    {"type": "buy_and_hold"},
    {"type": "ema_cross", "fast": 20, "slow": 50},
    {"type": "assessment_threshold", "enter_above": 0.55, "exit_below": 0.5},
)

Call = tuple[str, str, str, Any]
NO_CONTENT = 204
ISSUER = "http://panel.atrapa"


def calls() -> list[Call]:
    """(operationId, metoda, ścieżka z zapytaniem, treść) dla wszystkiego, czego używa panel."""
    out: list[Call] = [
        ("getMarketOverview", "GET", "/v1/market/overview", None),
        ("listAssets", "GET", "/v1/assets", None),
        ("listAgents", "GET", "/v1/agents", None),
        ("getAsset", "GET", f"/v1/assets/{UNKNOWN}", None),
        ("getAssessment", "GET", f"/v1/assets/{UNKNOWN}/assessment", None),
        ("getOutlook", "GET", f"/v1/assets/{UNKNOWN}/outlook", None),
        # E19 (ADR-0011): sygnały, dziennik, sygnał waluty i ścieżki przyszłości
        ("listSignals", "GET", "/v1/signals", None),
        ("listSignalHistory", "GET", "/v1/signals/history", None),
        ("getAssetSignal", "GET", f"/v1/assets/{UNKNOWN}/signal", None),
        ("getAssetFuture", "GET", f"/v1/assets/{UNKNOWN}/future", None),
        ("getAssetVolatility", "GET", f"/v1/assets/{UNKNOWN}/volatility", None),
        # S16: tryb cienia (hipotezy obserwowane na żywo, karta „Sygnały”)
        ("getShadowMode", "GET", "/v1/signals/shadow", None),
        ("getQuarterlyLedger", "GET", "/v1/signals/quarterly-ledger", None),
        # Mózg AI, krok M1 (decyzja M39): dane zbierane na żywo (karta „Mózg AI”)
        ("getBrainDataStatus", "GET", "/v1/brain/data-status", None),
        # E13 (rozmowa 08): wypisanie z e-maili bez logowania (token z linku; panel `/alerty`)
        ("checkUnsubscribe", "GET", f"{UNSUBSCRIBE}?token=atrapa-wypisz", None),
        ("unsubscribe", "POST", f"{UNSUBSCRIBE}?token=atrapa-wypisz", None),
        ("checkUnsubscribe", "GET", f"{UNSUBSCRIBE}?token=atrapa-wypisz", None),
        ("checkUnsubscribe", "GET", f"{UNSUBSCRIBE}?token=atrapa-podrobiony", None),
        ("unsubscribe", "POST", f"{UNSUBSCRIBE}?token=zly", None),
    ]
    for asset in (BTC, ETH):
        out += [
            ("getAsset", "GET", f"/v1/assets/{asset}", None),
            ("getAssessment", "GET", f"/v1/assets/{asset}/assessment", None),
            ("getOutlook", "GET", f"/v1/assets/{asset}/outlook", None),
            ("listEvidence", "GET", f"/v1/assets/{asset}/evidence", None),
            ("getExplanation", "GET", f"/v1/assets/{asset}/explanation", None),
            ("getNarrative", "GET", f"/v1/assets/{asset}/narrative", None),
            ("getAssetSignal", "GET", f"/v1/assets/{asset}/signal", None),
            ("getAssetFuture", "GET", f"/v1/assets/{asset}/future?horizon=24h", None),
            ("getAssetFuture", "GET", f"/v1/assets/{asset}/future?horizon=7d", None),
            ("getAssetVolatility", "GET", f"/v1/assets/{asset}/volatility", None),
        ]
        for tf in ("1h", "4h", "1d"):
            out += [
                ("listCandles", "GET", f"/v1/assets/{asset}/candles?timeframe={tf}", None),
                ("listIndicators", "GET", f"/v1/assets/{asset}/indicators?timeframe={tf}", None),
            ]
    out += [("getAgentMetrics", "GET", f"/v1/agents/{name}/metrics", None) for name in AGENTS]
    for strategy in BACKTESTS:
        body = {
            "asset_id": BTC,
            "start": "2024-12-05T00:00:00Z",
            "end": "2026-12-05T00:00:00Z",
            "strategy": strategy,
        }
        out.append(("runBacktest", "POST", "/v1/backtests", body))
    return out


def account_calls() -> list[Call]:
    """Konto i funkcje AI (E12c) z tokenem; usunięcie konta na końcu (po nim token jest
    odrzucany do zmiany scenariusza, jak w API po usunięciu wiersza użytkownika)."""
    return [
        ("getMe", "GET", "/v1/me", None),
        # pełny E6 (rozmowa 02): profil, zgody (także nieaktualna wersja tekstu: 409)
        ("patchMe", "PATCH", "/v1/me", {"language": "en", "risk_profile": "ostrozny"}),
        ("getConsents", "GET", "/v1/me/consents", None),
        (
            "putConsent",
            "PUT",
            "/v1/me/consents/prywatnosc",
            {"granted": True, "version": CONSENT_VERSION},
        ),
        (
            "putConsent",
            "PUT",
            "/v1/me/consents/powiadomienia",
            {"granted": False, "version": "2000-01-01"},
        ),
        # panel administratora: inna rola dostaje 403 (scenariusz „konto-admin”: 200/404/409)
        ("adminListUsers", "GET", "/v1/admin/users?limit=20", None),
        ("adminListUsers", "GET", f"/v1/admin/users?limit=20&after={ADMIN_TARGET}", None),
        ("adminSetRole", "PUT", f"/v1/admin/users/{ADMIN_TARGET}/role", {"role": "pro_tester"}),
        ("adminSetRole", "PUT", f"/v1/admin/users/{ADMIN_PROMOTED}/role", {"role": "user"}),
        ("adminSetBlocked", "PUT", f"/v1/admin/users/{ADMIN_TARGET}/block", {"blocked": True}),
        ("adminSetBlocked", "PUT", f"/v1/admin/users/{ADMIN_GONE}/block", {"blocked": True}),
        ("adminAudit", "GET", "/v1/admin/audit?limit=20", None),
        ("adminDq", "GET", "/v1/admin/dq", None),
        # E21b (BA8): biurko Mózgu AI, prośba, druga taka sama (409) i nieznana (422)
        ("adminBrainRequest", "POST", "/v1/admin/brain/requests", {"kind": "stop"}),
        ("adminBrainRequest", "POST", "/v1/admin/brain/requests", {"kind": "stop"}),
        ("adminBrainRequest", "POST", "/v1/admin/brain/requests", {"kind": "restart"}),
        ("adminBrainDesk", "GET", "/v1/admin/brain/desk", None),
        *journal_calls(),
        ("adminAudit", "GET", "/v1/admin/audit?limit=2&before=1000", None),
        ("getWatchlist", "GET", "/v1/me/watchlist", None),
        # E18 (rozmowa 11): skan tokenu Solana (tylko z tokenem)
        ("getOnchainToken", "GET", f"/v1/onchain/tokens/{ONCHAIN_MINT}", None),
        ("listStrategies", "GET", "/v1/me/strategies", None),
        *paper_calls(),
        ("listStrategies", "GET", "/v1/me/strategies", None),
        *alert_calls(),
        ("askMarket", "POST", "/v1/chat", {"question": "Jak wygląda ocena BTC?"}),
        ("askMarket", "POST", "/v1/chat", {"question": "Czy kupić BTC?"}),
        ("draftStrategy", "POST", "/v1/strategy-drafts", {"sentence": "EMA 20 i 50 na ETH"}),
        ("draftStrategy", "POST", "/v1/strategy-drafts", {"sentence": "EMA 20 i 5000 na BTC"}),
        ("draftStrategy", "POST", "/v1/strategy-drafts", {"sentence": "Czy kupić BTC?"}),
        ("deleteMe", "DELETE", "/v1/me", None),
        ("getMe", "GET", "/v1/me", None),
    ]


def journal_calls() -> list[Call]:
    """Dziennik Mózgu AI: każdy rodzaj, druga strona, za długi okres, jedna decyzja i jej brak."""
    day = f"/v1/admin/brain/decisions?from_ms={BRAIN_DAY}&to_ms={BRAIN_DAY + 86_400_000}"
    lists = [f"{day}&show={show}" for show in ("chances", "accepted", "events", "all")]
    lists += [f"{day}&show=all&before=8", f"{day}&symbol=ETH-USDT", f"{day}0"]
    return [
        *(("adminBrainDecisions", "GET", path, None) for path in lists),
        ("adminBrainDecision", "GET", "/v1/admin/brain/decisions/2", None),
        ("adminBrainDecision", "GET", "/v1/admin/brain/decisions/999999", None),
        *(
            ("adminBrainWeek", "GET", f"/v1/admin/brain/week?back={n}", None)
            for n in (0, 1, 9, 521)
        ),
    ]


BRAIN_DAY = 1_796_428_800_000  # 05.12.2026, dzień nagranych wpisów
PAPER = "7b2d3c4e-5f60-4a71-8b82-c3d4e5f60718"  # `ID_WIRTUALNEGO` w atrapie


def paper_calls() -> list[Call]:
    """Konto papierowe (Mózg AI BA7): włączenie, odmowa po stracie w backteście i stan."""

    def account(strategy: dict[str, Any]) -> dict[str, Any]:
        period = {"start": "2026-01-01T00:00:00Z", "end": "2026-02-01T00:00:00Z"}
        return {"name": "Mój pomysł", "request": {"asset_id": BTC, **period, "strategy": strategy}}

    ema = {"type": "ema_cross", "fast": 20, "slow": 50}
    return [
        ("createPaperAccount", "POST", "/v1/me/paper-accounts", account(ema)),
        ("createPaperAccount", "POST", "/v1/me/paper-accounts", account({"type": "buy_and_hold"})),
        ("getPaperAccount", "GET", f"/v1/me/strategies/{PAPER}/paper", None),
        ("getPaperAccount", "GET", f"/v1/me/strategies/{UNKNOWN}/paper", None),
    ]


UNSUBSCRIBE = "/v1/alerts/unsubscribe"
ALERT_RULE = "c0000000-0000-4000-8000-000000000001"
ALERT_RULE_2 = "c0000000-0000-4000-8000-000000000002"
ALERT_CHANNEL = "d0000000-0000-4000-8000-000000000002"
ALERT_PUSH = "d0000000-0000-4000-8000-000000000003"


def alert_calls() -> list[Call]:
    """Widok Alerty (E13, rozmowa 08) z tokenem: reguły, kanały, kod Telegrama, klucz Web Push,
    ustawienia i skrzynka; cudzy albo nieistniejący zasób: 404 (atrapa jak API)."""
    rules = "/v1/alerts/rules"
    channels = "/v1/alerts/channels"
    price = {"type": "price", "op": "above", "value": 100000}
    return [
        ("listAlertRules", "GET", rules, None),
        ("createAlertRule", "POST", rules, {"asset": "BTC", "condition": price, "cooldown_s": 900}),
        ("createAlertRule", "POST", rules, {"asset": None, "condition": price}),
        ("createAlertRule", "POST", rules, {"asset": "XYZ", "condition": price}),
        ("patchAlertRule", "PATCH", f"{rules}/{ALERT_RULE}", {"active": False}),
        ("patchAlertRule", "PATCH", f"{rules}/{UNKNOWN}", {"active": False}),
        ("deleteAlertRule", "DELETE", f"{rules}/{ALERT_RULE_2}", None),
        ("deleteAlertRule", "DELETE", f"{rules}/{UNKNOWN}", None),
        ("listAlertChannels", "GET", channels, None),
        ("createAlertChannel", "POST", channels, {"kind": "email", "language": "pl"}),
        (
            "createAlertChannel",
            "POST",
            channels,
            {"kind": "web_push", "endpoint": "https://fcm.googleapis.com/fcm/send/x"},
        ),
        (
            "createAlertChannel",
            "POST",
            channels,
            {"kind": "web_push", "endpoint": "https://push.example.com/x"},
        ),
        ("enableAlertChannel", "POST", f"{channels}/{ALERT_CHANNEL}/enable", None),
        ("enableAlertChannel", "POST", f"{channels}/{UNKNOWN}/enable", None),
        ("deleteAlertChannel", "DELETE", f"{channels}/{ALERT_PUSH}", None),
        ("deleteAlertChannel", "DELETE", f"{channels}/{UNKNOWN}", None),
        ("createTelegramLinkCode", "POST", "/v1/alerts/telegram/link-code", None),
        ("getAlertPushKey", "GET", "/v1/alerts/push-key", None),
        ("getAlertSettings", "GET", "/v1/alerts/settings", None),
        (
            "putAlertSettings",
            "PUT",
            "/v1/alerts/settings",
            {
                "timezone": "Europe/Warsaw",
                "quiet_from": None,
                "quiet_to": None,
                "hourly_limit": 5,
                "digest": True,
                "digest_hour": 8,
            },
        ),
        ("getAlertInbox", "GET", "/v1/alerts/inbox?limit=20", None),
        ("getAlertInbox", "GET", "/v1/alerts/inbox?limit=20&before=104", None),
        ("markAlertsRead", "POST", "/v1/alerts/inbox/read", {"all": True}),
    ]


class TokenIssuer:
    """Klucz Ed25519 tylko na czas kontroli i JWKS pod lokalnym adresem: atrapa sprawdza
    token jak API (podpis, aud, iss, exp, sat), więc kontrola woła ją tokenem jak panel."""

    def __init__(self) -> None:
        self.key = Ed25519PrivateKey.generate()
        jwk = json.loads(OKPAlgorithm.to_jwk(self.key.public_key()))
        self.jwks = json.dumps({"keys": [{**jwk, "kid": "kontrola", "alg": "EdDSA"}]}).encode()
        doc = self.jwks

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.send_response(OK)
                self.send_header("content-type", "application/json")
                self.end_headers()
                self.wfile.write(doc)

            def log_message(self, format: str, *args: Any) -> None:
                return

        self.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/jwks"

    def token(self) -> str:
        now = int(time.time())
        claims = {
            "sub": "kontrola",
            "iss": ISSUER,
            "aud": "goatcash-api",
            "iat": now,
            "exp": now + 600,
            "sat": now,
            # sposób logowania sesji jak z panelu po logowaniu z kodem TOTP (rola administratora
            # tylko przy silnym logowaniu, ADR-0004 pkt 6)
            "amr": "totp",
        }
        return jwt.encode(claims, self.key, algorithm="EdDSA", headers={"kid": "kontrola"})

    def close(self) -> None:
        self.server.shutdown()


def operations(spec: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        op["operationId"]: op
        for methods in spec["paths"].values()
        for op in methods.values()
        if isinstance(op, dict) and "operationId" in op
    }


def response_errors(spec: dict[str, Any], operation_id: str, status: int, body: Any) -> list[str]:
    """Niezgodności odpowiedzi z opisem operacji (pusta lista = zgodna)."""
    op = operations(spec).get(operation_id)
    if op is None:
        return [f"{operation_id}: brak operacji w OpenAPI"]
    described = op["responses"].get(str(status))
    if described is None:
        return [f"{operation_id}: kod {status} nie jest opisany w OpenAPI"]
    if status == NO_CONTENT:
        return [] if body is None else [f"{operation_id}: 204 z treścią"]
    content = described.get("content", {})
    media = "application/json" if status < FIRST_ERROR else "application/problem+json"
    if media not in content:
        return [f"{operation_id}: kod {status} bez treści {media} w OpenAPI"]
    schema = {**content[media]["schema"], "components": spec["components"]}
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    return [
        f"{operation_id} [{status}] {'/'.join(str(p) for p in e.absolute_path)}: {e.message[:160]}"
        for e in validator.iter_errors(body)  # pyright: ignore[reportUnknownMemberType]
    ]


_QUANTILES = ("q05", "q25", "q50", "q75", "q95")


def _walk(body: Any) -> list[dict[str, Any]]:
    """Wszystkie obiekty JSON w odpowiedzi (w głąb list i słowników)."""
    out: list[dict[str, Any]] = []
    stack: list[Any] = [body]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            obj = cast(dict[str, Any], item)
            out.append(obj)
            stack.extend(obj.values())
        elif isinstance(item, list):
            stack.extend(cast(list[Any], item))
    return out


def _numbers(obj: dict[str, Any], keys: tuple[str, ...]) -> list[float] | None:
    values = [obj.get(k) for k in keys]
    return (
        [float(v) for v in values if isinstance(v, int | float)]
        if all(isinstance(v, int | float) for v in values)
        else None
    )


def invariant_errors(operation_id: str, body: Any) -> list[str]:
    """Niezmienniki znaczeniowe, których schemat nie wyraża (audyt E12b, nr 16): kwantyle
    rosnąco, prawdopodobieństwa w [0, 1], wstęgi Bollingera w porządku."""
    errors: list[str] = []
    for obj in _walk(body):
        q = obj.get("quantiles")
        if isinstance(q, dict):
            values = _numbers(cast(dict[str, Any], q), _QUANTILES)
            if values is not None and values != sorted(values):
                errors.append(f"{operation_id}: kwantyle nie rosną: {values}")
        p_up = obj.get("p_up")
        if isinstance(p_up, int | float) and not 0 <= p_up <= 1:
            errors.append(f"{operation_id}: p_up poza [0, 1]: {p_up}")
        bands = _numbers(obj, ("bb_lower", "bb_middle", "bb_upper"))
        if bands is not None and bands != sorted(bands):
            errors.append(f"{operation_id}: wstęgi Bollingera nie w porządku: {bands}")
    return errors


def _api_source() -> list[re.Pattern[str]]:
    """Napisy z kodu tras API jako wzorce: f-napis `f"end: … ({limit})."` daje `end: … (.+)\\.`
    (sąsiednie literały Python łączy w jeden napis już przy parsowaniu)."""
    out: list[re.Pattern[str]] = []
    for f in sorted(API_SRC.glob("*.py")):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                out.append(re.compile(re.escape(node.value)))
            elif isinstance(node, ast.JoinedStr):
                fixed = [
                    v.value
                    for v in node.values
                    if isinstance(v, ast.Constant) and isinstance(v.value, str)
                ]
                # f"{loc}: {msg}" pasowałby do wszystkiego: tylko f-napisy z treścią
                if len("".join(fixed)) < MIN_TEMPLATE_TEXT:
                    continue
                parts = [
                    re.escape(v.value)
                    if isinstance(v, ast.Constant) and isinstance(v.value, str)
                    else ".+"
                    for v in node.values
                ]
                out.append(re.compile("".join(parts)))
    return out


def _validation_part(part: str) -> bool:
    """`pole: komunikat` z tłumaczenia błędów walidacji API (`errors.MESSAGES`)."""
    if ": " not in part:
        return False
    text = part.split(": ", 1)[1]
    for template in MESSAGES.values():
        pattern = re.escape(template)
        pattern = re.sub(r"\\\{[a-z_]+\\\}", ".+", pattern)
        if re.fullmatch(pattern, text):
            return True
    return False


def detail_known(detail: str, source: list[re.Pattern[str]]) -> bool:
    """Treść błędu atrapy pochodzi z API: napis albo f-napis z kodu tras, albo (części po
    „; ”) tłumaczenie błędów walidacji."""
    if any(p.fullmatch(detail) for p in source):
        return True
    return all(_validation_part(part) for part in detail.split("; "))


def problem_errors(status: int, body: Any, source: list[re.Pattern[str]]) -> list[str]:
    """Drugi audyt E12b, U2: błędy atrapy mają tytuł i treść jak w prawdziwym API."""
    if status < FIRST_ERROR or not isinstance(body, dict):
        return []
    obj = cast(dict[str, Any], body)
    errors: list[str] = []
    title = TITLES.get(status)
    if obj.get("title") != title:
        errors.append(f"[{status}] tytuł {obj.get('title')!r}, w API {title!r}")
    detail = obj.get("detail")
    if detail is not None and not (isinstance(detail, str) and detail_known(detail, source)):
        errors.append(f"[{status}] treści {detail!r} nie ma w API")
    return errors


def freshness_errors(operation_id: str, body: Any, now: datetime) -> list[str]:
    """Ocena z kodem 200 nie jest starsza niż 2 h, bo API starszej nie zwraca (U2)."""
    found: list[Any] = []
    if operation_id == "getAssessment" and isinstance(body, dict):
        found.append(cast(dict[str, Any], body).get("as_of"))
    if operation_id == "getMarketOverview" and isinstance(body, dict):
        for item in cast(list[Any], cast(dict[str, Any], body).get("items", [])):
            assessment = cast(dict[str, Any], item).get("assessment")
            if isinstance(assessment, dict):
                found.append(cast(dict[str, Any], assessment).get("as_of"))
    errors: list[str] = []
    for as_of in found:
        if not isinstance(as_of, str):
            continue
        age = now - datetime.fromisoformat(as_of)
        if age > MAX_AGE:
            errors.append(f"{operation_id}: ocena starsza niż 2 h ({as_of}); API jej nie zwraca")
    return errors


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _request(
    base: str, method: str, path: str, body: Any, token: str | None = None
) -> tuple[int, str, Any]:
    data = None if body is None else json.dumps(body).encode()
    headers = {"content-type": "application/json"} if body is not None else {}
    if token is not None:
        headers["authorization"] = f"Bearer {token}"
    req = urllib.request.Request(base + path, data=data, method=method, headers=headers)  # noqa: S310
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310
            raw = resp.read()
            return (
                resp.status,
                resp.headers.get("content-type", ""),
                json.loads(raw) if raw else None,
            )
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("content-type", ""), json.loads(e.read())


def run(base: str, spec: dict[str, Any], issuer: TokenIssuer) -> tuple[list[str], int, set[int]]:
    errors: list[str] = []
    checked = 0
    statuses: set[int] = set()
    source = _api_source()
    for scenario in SCENARIOS:
        status, _, _ = _request(base, "POST", "/__scenariusz", {"nazwa": scenario})
        if status != OK:
            errors.append(f"scenariusz {scenario}: atrapa odpowiedziała {status}")
            continue
        token = issuer.token()
        todo = [(c, None) for c in calls()] + [(c, token) for c in account_calls()]
        me: list[int] = []
        for (operation_id, method, path, body), bearer in todo:
            status, ctype, payload = _request(base, method, path, body, bearer)
            statuses.add(status)
            if operation_id in {"getMe", "deleteMe"}:
                me.append(status)
            expected = "application/json" if status < FIRST_ERROR else "application/problem+json"
            if status != NO_CONTENT and not ctype.startswith(expected):
                errors.append(f"[{scenario}] {path}: typ treści {ctype}, oczekiwany {expected}")
            errors.extend(
                f"[{scenario}] {e}" for e in response_errors(spec, operation_id, status, payload)
            )
            errors.extend(f"[{scenario}] {e}" for e in invariant_errors(operation_id, payload))
            errors.extend(
                f"[{scenario}] {path} {e}" for e in problem_errors(status, payload, source)
            )
            errors.extend(
                f"[{scenario}] {e}"
                for e in freshness_errors(operation_id, payload, datetime.now(UTC))
            )
            checked += 1
        # token jak z panelu przyjęty (200, 204), po usunięciu konta odrzucony (401)
        want = ACCOUNT_CODES.get(scenario, [OK, NO_CONTENT, 401])
        if me != want:
            errors.append(f"[{scenario}] konto: kody {me}, oczekiwane {want}")
    return errors, checked, statuses


def main() -> int:
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    issuer = TokenIssuer()
    saved = tempfile.mkdtemp(prefix="atrapa-jwt-")
    proc = subprocess.Popen(  # noqa: S603
        ["node", str(MOCK)],  # noqa: S607
        env={
            "PATH": os.environ["PATH"],
            "ATRAPA_PORT": str(port),
            "ATRAPA_JWKS": issuer.url,
            "ATRAPA_ISSUER": ISSUER,
            "ATRAPA_ZAPIS_JWT": str(Path(saved) / "token.json"),
        },
        stdout=subprocess.DEVNULL,
    )
    try:
        for _ in range(100):
            try:
                _request(base, "GET", "/v1/health", None)
                break
            except OSError:
                time.sleep(0.1)
        else:
            print("FAIL atrapa API nie wystartowała")
            return 1
        errors, checked, statuses = run(base, spec, issuer)
    finally:
        proc.terminate()
        issuer.close()
        shutil.rmtree(saved, ignore_errors=True)
        proc.wait(timeout=10)
    # Bez odpowiedzi 200, 404 i 503 w przebiegu kontrola niczego nie dowodzi.
    errors.extend(
        f"żadna odpowiedź atrapy nie miała kodu {code}"
        for code in (200, 404, 503)
        if code not in statuses
    )
    for e in errors[:40]:
        print(f"FAIL {e}")
    if errors:
        print(f"FAIL atrapa API niezgodna z OpenAPI: {len(errors)} błędów")
        return 1
    print(
        f"PASS atrapa API zgodna z OpenAPI: {checked} odpowiedzi w {len(SCENARIOS)} scenariuszach"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
