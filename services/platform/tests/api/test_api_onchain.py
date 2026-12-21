"""`GET /v1/onchain/tokens/{mint}` (E18): logowanie, 503 bez klucza, 422 zły adres, dzienny limit
z 429 i Retry-After, cache bez zużycia limitu, dowód OnChainRisk zgodny ze schematem."""

from __future__ import annotations

from typing import Any

import auth_data as ad

from goatcash.onchain._impl.accounts import TOKEN_PROGRAM
from goatcash.onchain._impl.operators import Edge
from goatcash.onchain._impl.scan import Holder, OperatorView, ScanResult
from goatcash.onchain._impl.score import Inputs, score
from goatcash.onchain.api import (
    BudgetExceededError,
    InvalidMintError,
    RpcUnavailableError,
    ScanService,
    TransportError,
)

KEYS = ad.Keys()
MINT = "So11111111111111111111111111111111111111112"
H = ad.bearer(ad.token(KEYS))


def result(complete: bool = True, mint: str = MINT) -> ScanResult:
    r = ScanResult(
        mint=mint,
        scanned_at_ms=1_766_000_000_000,
        supply=10**15,
        decimals=6,
        token_program=TOKEN_PROGRAM,
        mint_authority=None,
        freeze_authority=None,
        curve_address="x",
        curve=None,
        pool=None,
        reserve_tokens=6 * 10**14,
        reserve_sol=5 * 10**10,
    )
    r.holders = [Holder("A" * 43, 6 * 10**13, 0.06, "wallet", True, None, "buy", 0)]
    r.operators = [
        OperatorView(
            0,
            ("A" * 43, "B" * 43),
            6 * 10**13,
            0.06,
            (Edge("A" * 43, "B" * 43, "same_tx", "sig"),),
            0.17,
        )
    ]
    r.score = score(Inputs(0.06, 0.5, 0.0, 0.1, 0.16 if complete else None))
    return r


def app_with(service: ScanService | None) -> ad.Api:
    application = ad.app(ad.JwksSource([KEYS]))
    if service is not None:
        application.state.onchain = service
    return ad.Api(application)


def svc(calls: list[str], daily: int = 2, complete: bool = True) -> ScanService:
    async def scanner(mint: str) -> ScanResult:
        calls.append(mint)
        return result(complete)

    return ScanService(scanner=scanner, daily_per_account=daily, clock=lambda: 1_766_000_000.0)


def test_requires_login() -> None:
    assert app_with(svc([])).get(f"/v1/onchain/tokens/{MINT}").status_code == 401


def test_without_key_is_503(monkeypatch: Any) -> None:
    monkeypatch.delenv("GOATCASH_SOLANA_RPC_URL", raising=False)
    r = app_with(None).get(f"/v1/onchain/tokens/{MINT}", headers=H)
    assert r.status_code == 503


def test_bad_mint_is_422() -> None:
    assert app_with(svc([])).get("/v1/onchain/tokens/0OIl", headers=H).status_code == 422


def test_scan_cache_and_daily_limit() -> None:
    calls: list[str] = []
    api = app_with(svc(calls, daily=1))
    r = api.get(f"/v1/onchain/tokens/{MINT}", headers=H)
    assert r.status_code == 200, r.text
    body = r.json()
    ev = body["evidence"]
    assert ev["agent"]["name"] == "onchain_risk"
    assert ev["mint"] == MINT
    assert ev["calibrated"] is False
    assert 0 <= ev["risk_score"] <= 100
    assert body["cached"] is False
    assert body["remaining_today"] == 0
    assert body["operators"][0]["edge_kinds"] == ["same_tx"]
    assert "porada inwestycyjna" in body["disclaimer"]
    again = api.get(f"/v1/onchain/tokens/{MINT}", headers=H)
    assert again.status_code == 200
    assert again.json()["cached"] is True
    other = api.get("/v1/onchain/tokens/" + "C" * 43, headers=H)
    assert other.status_code == 429
    assert int(other.headers["Retry-After"]) > 0
    assert calls == [MINT]


def test_incomplete_scan_is_never_low_in_api() -> None:
    r = app_with(svc([], complete=False)).get(f"/v1/onchain/tokens/{MINT}", headers=H)
    ev = r.json()["evidence"]
    assert ev["band"] == "niepełny"
    assert ev["complete"] is False
    assert ev["incomplete_reasons"]


def fake_service() -> ScanService:
    """Serwis z atrapą skanera dla Schemathesis: wynik dla każdego poprawnego adresu."""

    async def scanner(mint: str) -> ScanResult:
        return result(mint=mint)

    return ScanService(scanner=scanner, daily_per_account=10_000)


def test_provider_errors_are_503_and_keep_limit() -> None:
    """Recenzja PR 2, W1: awaria dostawcy, budżet kredytów i uszkodzona odpowiedź to 503
    z Retry-After bez szczegółów, a limit konta zostaje; zły mint to 422."""

    errors: list[BaseException] = [
        BudgetExceededError("limit kredytów: 1 + 1 > 1"),
        RpcUnavailableError("getAccountInfo"),
        TransportError("JSONDecodeError"),
    ]

    async def scanner(mint: str) -> ScanResult:
        raise errors.pop(0)

    service = ScanService(scanner=scanner, daily_per_account=1)
    api = app_with(service)
    for _ in range(3):
        r = api.get(f"/v1/onchain/tokens/{MINT}", headers=H)
        assert r.status_code == 503
        assert r.headers["Retry-After"] == "60"
        assert "kredyt" not in r.text
    assert service.remaining(ad.ALICE) == 1

    async def bad(mint: str) -> ScanResult:
        raise InvalidMintError("brak konta")

    r = app_with(ScanService(scanner=bad)).get(f"/v1/onchain/tokens/{MINT}", headers=H)
    assert r.status_code == 422


def test_response_is_not_cached_by_browsers() -> None:
    r = app_with(svc([])).get(f"/v1/onchain/tokens/{MINT}", headers=H)
    assert r.headers["Cache-Control"] == "no-store"
