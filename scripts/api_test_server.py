"""Serwer API na danych testowych dla k6 i OWASP ZAP (pełny E6, bramka G6; rozmowa 02).

Ta sama aplikacja co w procesie api (`create_app`), z danymi rynkowymi, kontami i kluczami
JWKS z testów (`services/platform/tests/api/api_data.py`, `auth_data.py`), bez bazy. Limity
w prawdziwym Valkey z `GOATCASH_VALKEY_URL` (k6), inaczej w pamięci. Tokeny (użytkownik
i administrator) zapisuje do pliku JSON dla k6 i ZAP; tylko adres pętli zwrotnej.

    uv run python scripts/api_test_server.py --port 8765 --tokens reports/api-test/tokens.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, cast

import redis
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services/platform/tests/api"))

import auth_data as ad  # noqa: E402
from api_data import analysis, assessments, backtest_data, clock, reader, signals  # noqa: E402
from test_api_chat import MemoryLimits  # noqa: E402

from goatcash.http_api.app import create_app  # noqa: E402
from goatcash.users.api import RateLimitStore  # noqa: E402


def build(tokens: Path) -> Any:
    keys = ad.Keys("k1")
    accounts = ad.store()
    ad.make_admin(accounts)
    url = os.environ.get("GOATCASH_VALKEY_URL")
    limits: RateLimitStore = (
        cast(RateLimitStore, redis.Redis.from_url(url))  # pyright: ignore[reportUnknownMemberType]
        if url
        else cast(RateLimitStore, MemoryLimits())
    )
    app = create_app(
        reader(),
        analysis_reader=analysis(),
        assessment_reader=assessments(),
        backtest_data=backtest_data(),
        signal_reader=signals(),
        clock=clock,
        verifier=ad.verifier(ad.JwksSource([keys])),
        accounts=accounts,
        ratelimit=limits,
    )
    tokens.parent.mkdir(parents=True, exist_ok=True)
    tokens.write_text(
        json.dumps(
            {
                "user": ad.token(keys, ad.ALICE),
                "other": ad.token(keys, ad.BOB),
                "admin": ad.token(keys, ad.ADMIN),
            }
        ),
        encoding="utf-8",
    )
    return app


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--tokens", type=Path, required=True)
    args = parser.parse_args()
    app = build(cast(Path, args.tokens))
    uvicorn.run(app, host="127.0.0.1", port=cast(int, args.port), log_level="warning")


if __name__ == "__main__":
    main()
