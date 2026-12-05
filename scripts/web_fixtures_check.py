"""Atrapa API panelu (E12b, G12p) odpowiada zgodnie z OpenAPI.

Testy Playwright panelu działają na atrapie (`apps/web/e2e/atrapa.mjs`), więc są warte tyle,
ile jej zgodność z kontraktem. Skrypt uruchamia atrapę, w każdym scenariuszu wywołuje każdą
operację używaną przez panel i sprawdza odpowiedź schematem z
`packages/contracts/openapi/openapi.json` (kod odpowiedzi musi być opisany w operacji).

    uv run python scripts/web_fixtures_check.py
"""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, cast

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "packages" / "contracts" / "openapi" / "openapi.json"
MOCK = ROOT / "apps" / "web" / "e2e" / "atrapa.mjs"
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
