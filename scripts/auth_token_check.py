"""Zgodność tokenów panelu z API (G6p2 `auth-e2e`, ADR-0004 pkt 3).

Test Playwright logowania (`apps/web/e2e/logowanie.spec.ts`) loguje się przez Better Auth
z atrapą OIDC i woła atrapę API z tokenem z wtyczki `jwt` panelu; atrapa zapisuje ostatni
przyjęty token i JWKS panelu (`apps/web/e2e/.out/zgodnosc-jwt.json`, klucz testowy z pamięci
procesu panelu). Ten skrypt sprawdza ten token **prawdziwym weryfikatorem API**
(`goatcash.users.api.Verifier`: EdDSA, `kid` z JWKS, `aud`, `iss`, czasy, `sat`), czyli że API
na staging przyjmie tokeny z panelu, a podmieniony podpis i obcy wystawca są odrzucane.

    uv run python scripts/auth_token_check.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from goatcash.users.api import InvalidTokenError, Jwks, Verifier

ROOT = Path(__file__).resolve().parents[1]
SAVED = ROOT / "apps" / "web" / "e2e" / ".out" / "zgodnosc-jwt.json"


def verifier(doc: dict[str, Any], issuer: str) -> Verifier:
    return Verifier(Jwks(lambda: doc), issuer)


def main() -> int:
    if not SAVED.exists():
        print(f"FAIL brak {SAVED.relative_to(ROOT)} (najpierw test Playwright logowania)")
        return 1
    saved = json.loads(SAVED.read_text(encoding="utf-8"))
    token: str = saved["token"]
    jwks: dict[str, Any] = saved["jwks"]
    issuer: str = saved["issuer"]
    errors: list[str] = []
    identity = verifier(jwks, issuer).verify(token)
    if identity.user_id != saved["sub"]:
        errors.append(f"sub {identity.user_id!r} != {saved['sub']!r}")
    if identity.session_at is None:
        errors.append("brak `sat` (świeżość sesji przy usunięciu konta)")
    head, body, sig = token.split(".")
    flipped = sig[:-2] + ("AA" if not sig.endswith("AA") else "BB")
    for name, bad, iss in (
        ("podmieniony podpis", f"{head}.{body}.{flipped}", issuer),
        ("obcy wystawca", token, "https://obcy.example"),
    ):
        try:
            verifier(jwks, iss).verify(bad)
            errors.append(f"przyjęty: {name}")
        except InvalidTokenError:
            pass
    for e in errors:
        print(f"FAIL {e}")
    if not errors:
        print(
            "PASS token Better Auth z panelu przyjęty przez weryfikator API (EdDSA, aud, iss, sat)"
        )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
