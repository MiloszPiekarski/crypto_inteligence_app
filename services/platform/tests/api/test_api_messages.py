"""Komunikaty 400 i 422 po polsku na każdej operacji API (#196, rozmowa 02).

Każda operacja z OpenAPI (lista z aplikacji, nowe endpointy wchodzą same) dostaje typowe złe
zapytania: ciało `text/plain`, lista zamiast obiektu, nieznane pole, zły identyfikator
w ścieżce i złe parametry zapytania. Żaden komunikat (`detail`) nie może zawierać angielskich
tekstów Pydantic ani FastAPI.
"""

from __future__ import annotations

import re
from typing import Any

import auth_data as ad

KEYS = ad.Keys("k1")
ENGLISH = re.compile(
    r"Input should|Field required|valid |should be|not a valid|Extra inputs|Value error|"
    r"Unable to|Expecting|expected|There was an error|Not authenticated|Method Not Allowed"
)
BAD: list[dict[str, Any]] = [
    {},
    {"content": b"abc", "headers": {"content-type": "text/plain"}},
    {"content": b"{zle", "headers": {"content-type": "application/json"}},
    {"json": [1]},
    {"json": {"x": 1}},
    {"json": {"name": 5, "strategy": "x", "role": 7, "blocked": "tak", "granted": "x"}},
    {"params": {"limit": "x", "interval": "zz", "cursor": "!!", "after": "x", "before": "-1"}},
]


def english_details() -> list[str]:
    accounts = ad.store()
    ad.make_admin(accounts)
    c = ad.Api(ad.app(ad.JwksSource([KEYS]), accounts=accounts))
    token = ad.bearer(ad.token(KEYS, ad.ADMIN, amr="totp"))
    spec: dict[str, Any] = c.app.openapi()
    found: list[str] = []
    for path, ops in spec["paths"].items():
        url = re.sub(r"\{[^}]+\}", "zle-id", path)
        for method in ops:
            for case in BAD:
                kwargs = dict(case)
                headers = {**kwargs.pop("headers", {}), **token}
                r = c.request(method.upper(), url, headers=headers, **kwargs)
                if r.status_code in (400, 422):
                    detail = str(r.json().get("detail") or "")
                    if ENGLISH.search(detail):
                        found.append(f"{method.upper()} {path}: {detail[:120]}")
    return found


def test_no_english_validation_messages() -> None:
    assert english_details() == []
