"""Konto w API: obserwowane, strategie, usunięcie konta, IDOR i mutacje `require_owner` (G6p2).

`idor_violations` to sprawdzenie bramki „0 IDOR”: dla **każdej** operacji z parametrem
`strategy_id` (lista z OpenAPI, więc nowy endpoint nie ucieknie testowi) użytkownik A próbuje
odczytać, zmienić i usunąć strategię B oraz nieistniejącą; każda próba musi dać 404 i nie
zmienić danych B. Testy mutacyjne podmieniają `require_owner` na błędne warianty (brak
sprawdzenia, porównanie z identyfikatorem zasobu, odwrócony warunek) i wymagają, żeby to samo
sprawdzenie je wykryło. `make auth-owner-test`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any
from uuid import UUID, uuid4

import auth_data as ad
import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.http_api import account, auth
from goatcash.users.api import MAX_STRATEGIES, MAX_WATCHLIST, Identity, StoredStrategy

KEYS = ad.Keys("k1")
A = ad.bearer(ad.token(KEYS, ad.ALICE))
B = ad.bearer(ad.token(KEYS, ad.BOB))


def make_client() -> ad.Api:
    return ad.Api(ad.app(ad.JwksSource([KEYS])))


@pytest.fixture
def client() -> ad.Api:
    return make_client()


def create(client: ad.Api, who: dict[str, str], name: str = "EMA 20/50") -> dict[str, Any]:
    r = client.post("/v1/me/strategies", json=ad.strategy_body(name), headers=who)
    assert r.status_code == 201, r.text
    return r.json()


# --- obserwowane --------------------------------------------------------------------------


def test_watchlist_roundtrip_keeps_order_and_drops_duplicates(client: ad.Api) -> None:
    assert client.get("/v1/me/watchlist", headers=A).json() == {"assets": []}
    eth, btc = str(ad.ASSETS[1]), str(ad.ASSETS[0])
    r = client.put("/v1/me/watchlist", json={"assets": [eth, btc, eth]}, headers=A)
    assert r.status_code == 200, r.text
    assert r.json() == {"assets": [eth, btc]}
    assert client.get("/v1/me/watchlist", headers=A).json() == {"assets": [eth, btc]}
    assert client.get("/v1/me/watchlist", headers=B).json() == {"assets": []}


def test_watchlist_rejects_unknown_asset_and_too_many(client: ad.Api) -> None:
    r = client.put("/v1/me/watchlist", json={"assets": [str(uuid4())]}, headers=A)
    assert r.status_code == 422
    assert "nieznane aktywo" in r.json()["detail"]
    too_many = [str(uuid4()) for _ in range(MAX_WATCHLIST + 1)]
    assert client.put("/v1/me/watchlist", json={"assets": too_many}, headers=A).status_code == 422


# --- strategie ----------------------------------------------------------------------------


def test_strategy_crud(client: ad.Api) -> None:
    s = create(client, A)
    assert s["name"] == "EMA 20/50"
    assert (s["strategy"]["type"], s["strategy"]["fast"], s["strategy"]["slow"]) == (
        "ema_cross",
        20,
        50,
    )
    path = f"/v1/me/strategies/{s['id']}"
    assert client.get(path, headers=A).json() == s
    body = {"name": "Kup i trzymaj", "strategy": {"type": "buy_and_hold"}}
    changed = client.put(path, json=body, headers=A).json()
    assert changed["name"] == "Kup i trzymaj"
    assert changed["strategy"] == {"type": "buy_and_hold"}
    assert changed["id"] == s["id"]
    assert ad.ids(client.get("/v1/me/strategies", headers=A).json()["items"]) == [UUID(s["id"])]
    assert client.delete(path, headers=A).status_code == 204
    assert client.get(path, headers=A).status_code == 404
    assert client.get("/v1/me/strategies", headers=A).json() == {"items": []}


def test_create_returns_location(client: ad.Api) -> None:
    r = client.post("/v1/me/strategies", json=ad.strategy_body(), headers=A)
    assert r.headers["location"] == f"/v1/me/strategies/{r.json()['id']}"


def test_strategy_limit_is_409(client: ad.Api) -> None:
    for i in range(MAX_STRATEGIES):
        create(client, A, f"s{i}")
    r = client.post("/v1/me/strategies", json=ad.strategy_body("jedna za dużo"), headers=A)
    assert r.status_code == 409
    create(client, B)  # limit jest per konto


@pytest.mark.parametrize(
    "body",
    [
        {"name": "", "strategy": {"type": "buy_and_hold"}},
        {"name": "x" * 81, "strategy": {"type": "buy_and_hold"}},
        {"name": "a\nb", "strategy": {"type": "buy_and_hold"}},
        {"name": "ok", "strategy": {"type": "martingale"}},
        {"name": "ok", "strategy": {"type": "ema_cross", "fast": 50, "slow": 20}},
        {"name": "ok", "strategy": {"type": "buy_and_hold"}, "owner": "u-bob-0002"},
        {"name": "ok", "strategy": {"type": "buy_and_hold"}, "user_id": "u-bob-0002"},
    ],
)
def test_invalid_strategy_rejected(client: ad.Api, body: dict[str, Any]) -> None:
    assert client.post("/v1/me/strategies", json=body, headers=A).status_code == 422


def test_every_account_endpoint_requires_token(client: ad.Api) -> None:
    sid = uuid4()
    for method, path in account_operations(client):
        r = client.request(method, path.replace("{strategy_id}", str(sid)))
        assert r.status_code == 401, (method, path)


def test_deleted_user_with_valid_token_gets_401(client: ad.Api) -> None:
    create(client, A)
    assert client.delete("/v1/me", headers=A).status_code == 204
    assert client.get("/v1/me", headers=A).status_code == 401
    assert client.post("/v1/me/strategies", json=ad.strategy_body(), headers=A).status_code == 401
    assert client.get("/v1/me/strategies", headers=A).json() == {"items": []}


def test_delete_account_requires_fresh_session(client: ad.Api) -> None:
    old = ad.bearer(ad.token(KEYS, ad.ALICE, sat=ad.NOW - 24 * 3600 - 1))
    missing = ad.bearer(ad.token(KEYS, ad.ALICE, sat=None))
    assert client.delete("/v1/me", headers=old).status_code == 403
    assert client.delete("/v1/me", headers=missing).status_code == 403
    assert client.get("/v1/me", headers=A).status_code == 200


def test_delete_account_removes_only_that_account(client: ad.Api) -> None:
    a = create(client, A)
    b = create(client, B)
    client.put("/v1/me/watchlist", json={"assets": [str(ad.ASSETS[0])]}, headers=B)
    assert client.delete("/v1/me", headers=A).status_code == 204
    assert client.get(f"/v1/me/strategies/{b['id']}", headers=B).status_code == 200
    assert client.get("/v1/me/watchlist", headers=B).json()["assets"] == [str(ad.ASSETS[0])]
    assert client.get(f"/v1/me/strategies/{a['id']}", headers=B).status_code == 404


# --- IDOR ---------------------------------------------------------------------------------


def account_operations(client: ad.Api) -> list[tuple[str, str]]:
    spec = client.get("/openapi.json").json()
    return [
        (method.upper(), path)
        for path, ops in spec["paths"].items()
        if path.startswith("/v1/me")
        for method in ops
        if method in {"get", "put", "post", "delete"}
    ]


def idor_violations(client: ad.Api) -> list[str]:
    """Każda operacja z `{strategy_id}`: A na zasobie B i na nieistniejącym = 404, dane B
    bez zmian. Zwraca opisy naruszeń (pusta lista = 0 IDOR)."""
    out: list[str] = []
    victim = create(client, B, "strategia B")
    owned = [(m, p) for m, p in account_operations(client) if "{strategy_id}" in p]
    if len(owned) < 3:
        out.append(f"za mało operacji na strategii w OpenAPI: {owned}")
    for method, path in owned:
        for target in (victim["id"], str(uuid4())):
            url = path.replace("{strategy_id}", target)
            body = {"name": "przejęta", "strategy": {"type": "buy_and_hold"}}
            r = client.request(method, url, headers=A, json=body if method == "PUT" else None)
            if r.status_code != 404:
                out.append(f"{method} {path} na cudzej/nieistniejącej: {r.status_code}")
    after = client.get(f"/v1/me/strategies/{victim['id']}", headers=B)
    if after.status_code != 200 or after.json() != victim:
        out.append(f"dane B zmienione: {after.status_code} {after.text[:200]}")
    listing = client.get("/v1/me/strategies", headers=A).json()["items"]
    if any(i["id"] == victim["id"] for i in listing):
        out.append("lista A zawiera strategię B")
    return out


def test_zero_idor(client: ad.Api) -> None:
    assert idor_violations(client) == []


Owner = Callable[[StoredStrategy | None, Identity], StoredStrategy]


def _no_check(resource: StoredStrategy | None, user: Identity) -> StoredStrategy:
    if resource is None:
        raise HTTPException(404)
    return resource


def _compares_resource_id(resource: StoredStrategy | None, user: Identity) -> StoredStrategy:
    if resource is None or str(resource.public_id) == user.user_id:
        raise HTTPException(404)
    return resource


def _inverted(resource: StoredStrategy | None, user: Identity) -> StoredStrategy:
    if resource is None or resource.owner == user.user_id:
        raise HTTPException(404)
    return resource


def _only_none(resource: StoredStrategy | None, user: Identity) -> StoredStrategy:
    if resource is not None and resource.owner == "":
        raise HTTPException(404)
    if resource is None:
        raise HTTPException(404)
    return resource


@pytest.fixture
def restore_owner() -> Iterator[None]:
    original = auth.require_owner
    yield
    setattr(account, "require_owner", original)  # noqa: B010 (podmiana w module, nie atrybut)


@pytest.mark.parametrize(
    "mutant", [_no_check, _compares_resource_id, _inverted, _only_none], ids=lambda f: f.__name__
)
@pytest.mark.usefixtures("restore_owner")
def test_require_owner_mutants_are_detected(mutant: Owner) -> None:
    setattr(account, "require_owner", mutant)  # noqa: B010 (mutant w miejscu wywołania)
    assert idor_violations(make_client()) != []


@settings(max_examples=40, deadline=None)
@given(
    names=st.lists(st.text(min_size=1, max_size=20).filter(str.isprintable), min_size=1, max_size=5)
)
def test_lists_never_mix_accounts(names: list[str]) -> None:
    client = make_client()
    mine = {create(client, A, n)["id"] for n in names}
    theirs = {create(client, B, n)["id"] for n in names}
    got_a = {i["id"] for i in client.get("/v1/me/strategies", headers=A).json()["items"]}
    got_b = {i["id"] for i in client.get("/v1/me/strategies", headers=B).json()["items"]}
    assert got_a == mine
    assert got_b == theirs


def test_ratelimit_from_env_when_valkey_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regresja (staging 08.12.2026): Valkey cache z env nie może wyłączać limitera z env.

    `create_app` nadpisywał `valkey` klientem z env przed `_accounts_state`, więc warunek
    `valkey is None` zawsze był fałszywy: brak limitera i 503 dla czatu i generatora.
    """
    from goatcash.http_api.app import create_app  # noqa: PLC0415 (env przed importem nieistotny)

    for name in ("GOATCASH_DATABASE_URL", "GOATCASH_USERS_DATABASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GOATCASH_VALKEY_URL", "redis://127.0.0.1:1/0")  # bez połączenia
    assert create_app().state.ratelimit is not None
    monkeypatch.delenv("GOATCASH_VALKEY_URL")
    assert create_app().state.ratelimit is None


def test_every_account_write_has_the_write_limit() -> None:
    """Audyt końcowy rozszerzenia 12.12.2026 (macierz kont, poz. 22): `DELETE /v1/me` nie miał
    limitu zapisu konta, choć pozostałe zapisy go mają; każda trasa konta inna niż odczyt
    (POST, PUT, PATCH, DELETE) ma zależność `WRITE_LIMIT`."""
    writes = [
        (r, m)
        for r in account.router.routes
        if isinstance(r, APIRoute)
        for m in r.methods or set()
        if m in {"POST", "PUT", "PATCH", "DELETE"}
    ]
    assert {(r.path, m) for r, m in writes} >= {
        ("/me", "DELETE"),
        ("/me/watchlist", "PUT"),
        ("/me/strategies", "POST"),
        ("/me/strategies/{strategy_id}", "PUT"),
        ("/me/strategies/{strategy_id}", "DELETE"),
    }
    # zablokowane konto: usunięcie konta i wycofanie zgody z tym samym limitem akcji `account`
    # (recenzja 02 B, R2), pozostałe zapisy ze zwykłym
    limits = (account.WRITE_LIMIT[0], account.ANY_WRITE_LIMIT[0])
    for r, m in writes:
        assert any(d in r.dependencies for d in limits), (r.path, m)
    allow_blocked = {(r.path, m) for r, m in writes if account.ANY_WRITE_LIMIT[0] in r.dependencies}
    assert allow_blocked == {("/me", "DELETE"), ("/me/consents/{kind}", "PUT")}
