"""Atrapa API panelu (E12b, G12p) odpowiada zgodnie z OpenAPI.

Testy Playwright panelu działają na atrapie (`apps/web/e2e/atrapa.mjs`), więc są warte tyle,
ile jej zgodność z kontraktem. Skrypt uruchamia atrapę, w każdym scenariuszu wywołuje każdą
operację używaną przez panel i sprawdza odpowiedź schematem z
`packages/contracts/openapi/openapi.json` (kod odpowiedzi musi być opisany w operacji).

    uv run python scripts/web_fixtures_check.py
"""

from __future__ import annotations

import ast
import json
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from jsonschema import Draft202012Validator, FormatChecker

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
)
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


def calls() -> list[Call]:
    """(operationId, metoda, ścieżka z zapytaniem, treść) dla wszystkiego, czego używa panel."""
    out: list[Call] = [
        ("getMarketOverview", "GET", "/v1/market/overview", None),
        ("listAssets", "GET", "/v1/assets", None),
        ("listAgents", "GET", "/v1/agents", None),
        ("getAsset", "GET", f"/v1/assets/{UNKNOWN}", None),
        ("getAssessment", "GET", f"/v1/assets/{UNKNOWN}/assessment", None),
    ]
    for asset in (BTC, ETH):
        out += [
            ("getAsset", "GET", f"/v1/assets/{asset}", None),
            ("getAssessment", "GET", f"/v1/assets/{asset}/assessment", None),
            ("listEvidence", "GET", f"/v1/assets/{asset}/evidence", None),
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


def _request(base: str, method: str, path: str, body: Any) -> tuple[int, str, Any]:
    data = None if body is None else json.dumps(body).encode()
    headers = {"content-type": "application/json"} if body is not None else {}
    req = urllib.request.Request(base + path, data=data, method=method, headers=headers)  # noqa: S310
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310
            return resp.status, resp.headers.get("content-type", ""), json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("content-type", ""), json.loads(e.read())


def run(base: str, spec: dict[str, Any]) -> tuple[list[str], int, set[int]]:
    errors: list[str] = []
    checked = 0
    statuses: set[int] = set()
    source = _api_source()
    for scenario in SCENARIOS:
        status, _, _ = _request(base, "POST", "/__scenariusz", {"nazwa": scenario})
        if status != OK:
            errors.append(f"scenariusz {scenario}: atrapa odpowiedziała {status}")
            continue
        for operation_id, method, path, body in calls():
            status, ctype, payload = _request(base, method, path, body)
            statuses.add(status)
            expected = "application/json" if status < FIRST_ERROR else "application/problem+json"
            if not ctype.startswith(expected):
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
    return errors, checked, statuses


def main() -> int:
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(  # noqa: S603
        ["node", str(MOCK)],  # noqa: S607
        env={"PATH": __import__("os").environ["PATH"], "ATRAPA_PORT": str(port)},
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
        errors, checked, statuses = run(base, spec)
    finally:
        proc.terminate()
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
