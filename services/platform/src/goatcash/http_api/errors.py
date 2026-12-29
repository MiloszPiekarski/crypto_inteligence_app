"""Błędy w formacie RFC 9457 (Problem Details, `application/problem+json`) dla każdej odpowiedzi
4xx i 5xx: wyjątki HTTP (także 404 i 405 z routingu), błędy walidacji zapytania (422),
niedostępność bazy (503) i nieobsłużone wyjątki (500, bez szczegółów na zewnątrz).
"""

from __future__ import annotations

import logging
import re
from http import HTTPStatus
from typing import Any, cast

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from goatcash.http_api.schemas import Problem

PROBLEM = "application/problem+json"
log = logging.getLogger("goatcash.api")

TITLES = {
    400: "Niepoprawne zapytanie",
    401: "Wymagane zalogowanie",
    403: "Brak dostępu",
    404: "Nie znaleziono",
    405: "Metoda niedozwolona",
    409: "Konflikt",
    413: "Zbyt duże zapytanie",
    422: "Niepoprawne parametry zapytania",
    429: "Za dużo zapytań",
    500: "Błąd serwera",
    501: "Jeszcze nie zaimplementowane",
    503: "Usługa chwilowo niedostępna",
}


def problem(
    status: int, detail: str | None = None, headers: dict[str, str] | None = None
) -> JSONResponse:
    title = TITLES.get(status, "Błąd")
    body = Problem(type="about:blank", title=title, status=status, detail=detail)
    return JSONResponse(
        body.model_dump(exclude_none=True), status, headers=headers, media_type=PROBLEM
    )


def responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """Deklaracja odpowiedzi błędów w OpenAPI (typ treści poprawia `problem_openapi`)."""
    return {s: {"model": Problem, "description": TITLES[s]} for s in statuses}


def allowed_methods(request: Request) -> str | None:
    """Wszystkie metody ścieżki (`Allow` przy 405) z dokumentu OpenAPI aplikacji: Starlette
    podaje tylko metody pierwszej pasującej trasy, a jedna ścieżka ma kilka tras (`GET`
    i `DELETE /v1/me`; Schemathesis ST205)."""
    app = cast(FastAPI, request.app)
    path = request.url.path
    methods: set[str] = set()
    for template, ops in cast(dict[str, dict[str, Any]], app.openapi().get("paths", {})).items():
        pattern = "^" + re.sub(r"\\\{[^/]+?\\\}", "[^/]+", re.escape(template)) + "$"
        if re.match(pattern, path):
            methods |= {m.upper() for m in ops if m in HTTP_METHODS}
    if not methods:
        return None
    return ", ".join(sorted(methods))


HTTP_METHODS = frozenset({"get", "put", "post", "delete", "patch", "options", "head", "trace"})


async def _http(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, StarletteHTTPException):  # pragma: no cover - rejestracja niżej
        raise exc
    if exc.status_code == 405:  # noqa: PLR2004
        allow = allowed_methods(request)
        if allow is not None:
            return problem(405, None, {**dict(exc.headers or {}), "Allow": allow})
    detail: str | None = exc.detail
    if detail == HTTPStatus(exc.status_code).phrase:  # domyślny tekst Starlette („Not Found”)
        detail = None
    elif detail == "There was an error parsing the body":  # FastAPI: ciało nie jest UTF-8/JSON
        detail = "Ciało zapytania nie jest poprawnym JSON w UTF-8."
    return problem(exc.status_code, detail, dict(exc.headers or {}))


# Komunikaty walidacji po polsku (drugi audyt E12b, U16): panel pokazuje `detail` użytkownikowi,
# a Pydantic pisze po angielsku. Klucz: `type` błędu Pydantic; `{…}` z `ctx` błędu.
MESSAGES = {
    "missing": "pole wymagane",
    "greater_than_equal": "wartość co najmniej {ge}",
    "greater_than": "wartość większa niż {gt}",
    "less_than_equal": "wartość najwyżej {le}",
    "less_than": "wartość mniejsza niż {lt}",
    "literal_error": "dozwolone wartości: {expected}",
    "enum": "dozwolone wartości: {expected}",
    "union_tag_invalid": "nieznany rodzaj; dozwolone: {expected_tags}",
    "union_tag_not_found": "brak pola {discriminator}",
    "uuid_parsing": "niepoprawny identyfikator (UUID)",
    "uuid_type": "niepoprawny identyfikator (UUID)",
    "int_parsing": "wartość musi być liczbą całkowitą",
    "int_type": "wartość musi być liczbą całkowitą",
    "int_from_float": "wartość musi być liczbą całkowitą",
    "float_parsing": "wartość musi być liczbą",
    "float_type": "wartość musi być liczbą",
    "decimal_parsing": "wartość musi być liczbą",
    "decimal_type": "wartość musi być liczbą",
    "finite_number": "wartość musi być liczbą skończoną",
    "bool_parsing": "wartość musi być true albo false",
    "bool_type": "wartość musi być true albo false",
    "string_type": "wartość musi być tekstem",
    "string_too_short": "tekst co najmniej {min_length} znaków",
    "string_too_long": "tekst najwyżej {max_length} znaków",
    "string_pattern_mismatch": "niepoprawny format",
    "datetime_parsing": "niepoprawna data i godzina (ISO 8601)",
    "datetime_from_date_parsing": "niepoprawna data i godzina (ISO 8601)",
    "datetime_type": "niepoprawna data i godzina (ISO 8601)",
    "timezone_aware": "czas musi mieć strefę czasową (np. Z)",
    "extra_forbidden": "nieznane pole",
    "model_attributes_type": "oczekiwany obiekt JSON",
    "model_type": "oczekiwany obiekt JSON",
    "dict_type": "oczekiwany obiekt JSON",
    "list_type": "oczekiwana lista",
    "json_invalid": "ciało zapytania nie jest poprawnym JSON",
}
FALLBACK = "niepoprawna wartość"
VALUE_ERROR = "Value error, "  # przedrostek Pydantic przed własnym komunikatem (już po polsku)


def _ctx_text(value: Any) -> str:
    return str(value).replace(" or ", " albo ")


def message(err: Any) -> str:
    """Komunikat błędu walidacji po polsku; nieznany rodzaj błędu: ogólny tekst, nie angielski."""
    kind = str(err.get("type", ""))
    if kind == "value_error":
        text = str(err.get("msg", ""))
        return text.removeprefix(VALUE_ERROR) or FALLBACK
    template = MESSAGES.get(kind)
    if template is None:
        return FALLBACK
    raw = cast(dict[str, object], err.get("ctx") or {})
    ctx = {str(k): _ctx_text(v) for k, v in raw.items()}
    try:
        return template.format(**ctx)
    except (KeyError, IndexError):  # Pydantic bez oczekiwanego `ctx`
        return FALLBACK


async def _validation(_: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):  # pragma: no cover - rejestracja niżej
        raise exc
    parts: list[str] = []
    for err in exc.errors()[:5]:
        loc = ".".join(str(x) for x in err.get("loc", ()) if x not in ("query", "path"))
        parts.append(f"{loc}: {message(err)}")
    return problem(422, "; ".join(parts) or None)


def database_cause(exc: Exception) -> str:
    """Przyczyna 503 do logu (beta10 rozmowy 09, 28.12.2026: 67 odpowiedzi 5xx bez śladu, a sam
    typ wyjątku nie odróżniał zajętej puli od `statement_timeout`). Błąd serwera: tylko kod
    SQLSTATE (np. 57014 = przekroczony `statement_timeout`), bez tekstu z bazy; błąd po stronie
    klienta (bez SQLSTATE: limit puli, połączenia, czasu w `marketdata`): pierwsza linia
    komunikatu, najwyżej 120 znaków."""
    state = getattr(exc, "sqlstate", None)
    if state:
        return f"SQLSTATE {state}"
    lines = str(exc).strip().splitlines()
    return lines[0][:120] if lines else "bez komunikatu"


async def _database(request: Request, exc: Exception) -> JSONResponse:
    log.warning(
        "baza niedostępna: %s (%s) %s", type(exc).__name__, database_cause(exc), request.url.path
    )
    return problem(503, "Dane rynkowe są chwilowo niedostępne.", {"Retry-After": "30"})


def install(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, _http)
    app.add_exception_handler(RequestValidationError, _validation)
    app.add_exception_handler(psycopg.OperationalError, _database)


def problem_openapi(spec: dict[str, Any]) -> dict[str, Any]:
    """Odpowiedzi 4xx i 5xx w specyfikacji mają typ `application/problem+json`."""
    for ops in spec.get("paths", {}).values():
        for op in ops.values():
            for status, response in op.get("responses", {}).items():
                content = response.get("content")
                if status[:1] in "45" and content and "application/json" in content:
                    response["content"] = {PROBLEM: content.pop("application/json")}
    return spec
