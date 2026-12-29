"""Role, panel administratora, profil, zgody i dziennik audytu (pełny E6, rozmowa 02).

- **żaden zasób administratora dla zwykłego użytkownika**: każda operacja z tagiem `admin`
  z OpenAPI (nowy endpoint nie ucieknie testowi) bez tokena daje 401, z tokenem `user`
  i `pro_tester` 403, z tokenem zablokowanego administratora 403; mutacje `require_role`
  (brak sprawdzenia, sprawdzenie roli z tokena zamiast z bazy, odwrócony warunek) są wykryte;
- administrator nadaje `user` i `pro_tester`, nie nadaje `admin` (422) i nie zmienia konta
  administratora (409); blokada działa od razu (403 na każdym endpoincie z logowaniem, także
  z tokenem wydanym przed blokadą), odblokowanie przywraca dostęp;
- profil: zmiana tylko podanych pól, walidacja strefy, języka i nazwy; zgody z wersją tekstu
  (stara wersja 409, historia zostaje, stan = ostatnia odpowiedź);
- audyt: każda zmiana profilu, zgody, roli, blokady i usunięcie konta zapisuje wpis bez
  e-maili i bez treści pól.
`make auth-roles-test`.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

import auth_data as ad
import pytest
from fastapi import HTTPException, Request

# Te same klucze co test_api_account (testy na Postgresie używają jego weryfikatora).
from test_api_account import KEYS, A, B

from goatcash.http_api import admin, auth
from goatcash.users.api import CONSENTS, Identity

# administrator z sesji silnego logowania (`amr`: kod TOTP; ADR-0004 pkt 6)
ROOT = ad.bearer(ad.token(KEYS, ad.ADMIN, amr="totp"))


class Env:
    def __init__(self) -> None:
        self.accounts = ad.store()
        ad.make_admin(self.accounts)
        self.client = ad.Api(ad.app(ad.JwksSource([KEYS]), accounts=self.accounts))

    def public_id(self, user_id: str) -> UUID:
        self.accounts.profile(user_id)
        found = self.accounts.list_users(None, 1000)
        return next(u.public_id for u in found if u.user_id == user_id)


@pytest.fixture
def env() -> Env:
    return Env()


def admin_operations(client: ad.Api) -> list[tuple[str, str]]:
    """(metoda, ścieżka) każdej operacji z tagiem `admin` w OpenAPI aplikacji."""
    spec: dict[str, Any] = client.app.openapi()
    found: list[tuple[str, str]] = []
    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            if "admin" in op.get("tags", []):
                found.append((method.upper(), path))
    return found


def call(client: ad.Api, method: str, path: str, who: dict[str, str], target: UUID) -> int:
    url = re.sub(r"\{user_id\}", str(target), path).replace("{seq}", "7")
    body: dict[str, Any] | None = None
    if url.endswith("/role"):
        body = {"role": "pro_tester"}
    elif url.endswith("/block"):
        body = {"blocked": True}
    elif url.endswith("/brain/requests"):
        body = {"kind": "stop"}
    elif url.endswith("/brain/decisions"):
        url += "?from_ms=0&to_ms=1"
    return client.request(method, url, headers=who, json=body).status_code


# administrator bez silnego logowania (ADR-0004 pkt 6, audyt 19.12.2026, A1; recenzja R4):
# samo hasło, brak `amr`, wartość spoza listy, wielkość liter, tablica, stara sesja, brak `sat`
WEAK_ADMIN: list[tuple[str, dict[str, Any]]] = [
    ("haslo", {"amr": "haslo"}),
    ("link", {"amr": "link"}),
    ("inne", {"amr": "inne"}),
    ("brak", {}),
    ("TOTP", {"amr": "TOTP"}),
    ("lista", {"amr": ["totp"]}),
    # silne logowanie, ale sesja sprzed ponad 12 h albo bez `sat` (R4)
    ("totp, sesja 12 h 1 min", {"amr": "totp", "sat": ad.NOW - 12 * 3600 - 60}),
    ("totp, bez sat", {"amr": "totp", "sat": None}),
]


def admin_leaks(env: Env) -> list[str]:
    """Sprawdzenie bramki: zwykły użytkownik (i bez tokena) nie dostaje żadnego zasobu
    administratora, a stan kont się nie zmienia."""
    target = env.public_id(ad.BOB)
    pro = f"u-pro-{uuid4().hex[:8]}"
    env.accounts.users.add(pro)
    env.accounts.set_role(env.public_id(pro), "pro_tester", "test")
    before = env.accounts.list_users(None, 1000)
    problems: list[str] = []
    ops = admin_operations(env.client)
    if len(ops) < 4:
        problems.append(f"za mało operacji administratora w OpenAPI: {ops}")
    for method, path in ops:
        for name, who, want in (
            ("bez tokena", {}, 401),
            ("user", A, 403),
            ("user z silnym logowaniem", ad.bearer(ad.token(KEYS, ad.ALICE, amr="passkey")), 403),
            ("pro_tester", ad.bearer(ad.token(KEYS, pro)), 403),
            *(
                (f"admin {name}", ad.bearer(ad.token(KEYS, ad.ADMIN, **extra)), 403)
                for name, extra in WEAK_ADMIN
            ),
        ):
            got = call(env.client, method, path, who, target)
            if got != want:
                problems.append(f"{method} {path} ({name}): {got}, oczekiwano {want}")
    if env.accounts.list_users(None, 1000) != before:
        problems.append("stan kont zmieniony przez nieuprawnione zapytania")
    return problems


def test_ordinary_user_gets_no_admin_resource(env: Env) -> None:
    assert admin_leaks(env) == []


def test_admin_can_use_every_admin_operation(env: Env) -> None:
    target = env.public_id(ad.BOB)
    for amr in ("totp", "passkey", "google"):
        who = ad.bearer(ad.token(KEYS, ad.ADMIN, amr=amr))
        for method, path in admin_operations(env.client):
            want = 202 if path.endswith("/brain/requests") else 200  # prośbę wykonuje mózg
            want = 404 if path.endswith("/decisions/{seq}") else want  # pusty dziennik
            assert call(env.client, method, path, who, target) == want, (amr, method, path)


def test_weak_admin_session_gets_strong_login_message(env: Env) -> None:
    """Administrator z sesji samego hasła: 403 z prośbą o silne logowanie (nie ogólne 403)."""
    weak = ad.bearer(ad.token(KEYS, ad.ADMIN, amr="haslo"))
    r = env.client.get("/v1/admin/users", headers=weak)
    assert r.status_code == 403
    assert r.json()["detail"] == auth.STRONG_LOGIN_REQUIRED
    # reszta API działa dla tego konta jak dla każdego zalogowanego
    assert env.client.get("/v1/me", headers=weak).status_code == 200
    # granica wieku sesji: równo 12 h jeszcze działa
    edge = ad.bearer(
        ad.token(KEYS, ad.ADMIN, amr="google", sat=ad.NOW - auth.STRONG_LOGIN_MAX_AGE_S)
    )
    assert env.client.get("/v1/admin/users", headers=edge).status_code == 200


Mutant = Callable[..., Callable[..., Identity]]


def _no_check(*_roles: str) -> Callable[..., Identity]:
    def dep(user: auth.CurrentUser) -> Identity:
        return user

    return dep


def _inverted(*roles: str) -> Callable[..., Identity]:
    def dep(request: Request, user: auth.CurrentUser) -> Identity:
        role = request.app.state.accounts.profile(user.user_id).role
        if role in roles:
            raise HTTPException(403)
        return user

    return dep


def _any_known(*_roles: str) -> Callable[..., Identity]:
    def dep(request: Request, user: auth.CurrentUser) -> Identity:
        request.app.state.accounts.profile(user.user_id)
        return user

    return dep


def _role_without_strong_login(*roles: str) -> Callable[..., Identity]:
    """Rola z bazy jak w oryginale, ale bez wymogu silnego logowania (stan sprzed A1)."""

    def dep(request: Request, user: auth.CurrentUser) -> Identity:
        if request.app.state.accounts.profile(user.user_id).role not in roles:
            raise HTTPException(403)
        return user

    return dep


ROLE_DEPENDENCY = admin.ADMIN_ROLE


@pytest.mark.parametrize("mutant", [_no_check, _inverted, _any_known, _role_without_strong_login])
def test_require_role_mutants_detected(mutant: Mutant) -> None:
    """Mutacje `require_role` na routerze administratora: sprawdzenie bramki je wykrywa."""
    env = Env()
    env.client.app.dependency_overrides[ROLE_DEPENDENCY] = mutant("admin")
    assert admin_leaks(env) != []


def test_admin_router_dependency_is_require_role() -> None:
    """Każda trasa routera administratora ma zależność roli `admin` (nie tylko logowanie)."""
    routes = [r for r in admin.router.routes if hasattr(r, "dependant")]
    assert len(routes) >= 4
    for route in routes:
        calls = {d.call for d in route.dependant.dependencies}  # type: ignore[attr-defined]
        assert ROLE_DEPENDENCY in calls, route.path  # type: ignore[attr-defined]
    assert getattr(ROLE_DEPENDENCY, "__name__", "") == "with_role"


# --- role i blokada -------------------------------------------------------------------------


def test_roles_assignable_but_not_admin(env: Env) -> None:
    bob = env.public_id(ad.BOB)
    r = env.client.put(f"/v1/admin/users/{bob}/role", json={"role": "pro_tester"}, headers=ROOT)
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "pro_tester"
    assert env.client.get("/v1/me", headers=B).json()["role"] == "pro_tester"
    r = env.client.put(f"/v1/admin/users/{bob}/role", json={"role": "admin"}, headers=ROOT)
    assert r.status_code == 422
    me = env.public_id(ad.ADMIN)
    for url, body in ((f"{me}/role", {"role": "user"}), (f"{me}/block", {"blocked": True})):
        assert env.client.put(f"/v1/admin/users/{url}", json=body, headers=ROOT).status_code == 409
    missing = uuid4()
    r = env.client.put(f"/v1/admin/users/{missing}/role", json={"role": "user"}, headers=ROOT)
    assert r.status_code == 404


def test_block_cuts_api_immediately_and_unblock_restores(env: Env) -> None:
    bob = env.public_id(ad.BOB)
    assert env.client.get("/v1/me/watchlist", headers=B).status_code == 200
    r = env.client.put(f"/v1/admin/users/{bob}/block", json={"blocked": True}, headers=ROOT)
    assert r.status_code == 200
    assert r.json()["blocked"] is True
    for method, url in (
        ("PUT", "/v1/me/watchlist"),
        ("PATCH", "/v1/me"),
        ("POST", "/v1/me/strategies"),
    ):
        got = env.client.request(method, url, headers=B, json=ad.strategy_body())
        assert got.status_code == 403, (method, url, got.text)
        assert got.json()["detail"] == auth.BLOCKED
    # backtest dla gościa działa, ale z tokenem zablokowanego konta nie
    body = {"asset_id": str(ad.ASSETS[0]), "strategy": {"type": "buy_and_hold"}}
    assert env.client.post("/v1/backtests", json=body, headers=B).status_code == 403
    assert env.client.get("/v1/me", headers=A).status_code == 200
    # RODO (recenzja 02 B, R2): podgląd konta i danych (kopia w panelu), wycofanie zgody
    # i usunięcie konta zostają
    assert env.client.get("/v1/me", headers=B).json()["blocked"] is True
    assert env.client.get("/v1/me/watchlist", headers=B).status_code == 200
    assert env.client.get("/v1/me/strategies", headers=B).status_code == 200
    url = "/v1/me/consents/prywatnosc"
    version = CONSENTS["prywatnosc"]
    assert (
        env.client.put(url, json={"granted": True, "version": version}, headers=B).status_code
        == 403
    )
    assert (
        env.client.put(url, json={"granted": False, "version": version}, headers=B).status_code
        == 200
    )
    env.client.put(f"/v1/admin/users/{bob}/block", json={"blocked": False}, headers=ROOT)
    me = env.client.get("/v1/me", headers=B).json()
    assert me["blocked"] is False
    assert env.client.get("/v1/me/watchlist", headers=B).status_code == 200


def test_blocked_account_can_delete_itself(env: Env) -> None:
    bob = env.public_id(ad.BOB)
    env.client.put(f"/v1/admin/users/{bob}/block", json={"blocked": True}, headers=ROOT)
    assert env.client.delete("/v1/me", headers=B).status_code == 204
    assert ad.BOB not in env.accounts.users


def test_admin_lists_users_with_cursor(env: Env) -> None:
    for i in range(5):
        env.accounts.users.add(f"u-extra-{i}")
    seen: list[str] = []
    cursor: str | None = None
    while True:
        params: dict[str, Any] = {"limit": 2}
        if cursor:
            params["after"] = cursor
        page = env.client.get("/v1/admin/users", params=params, headers=ROOT).json()
        seen += [u["id"] for u in page["items"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == len(set(seen)) == len(env.accounts.users)
    assert seen == sorted(seen)


# --- profil, zgody, audyt -------------------------------------------------------------------


def test_profile_patch_changes_only_given_fields(env: Env) -> None:
    c = env.client
    r = c.patch("/v1/me", json={"language": "en", "risk_profile": "dynamiczny"}, headers=A)
    assert r.status_code == 200, r.text
    assert r.json()["language"] == "en"
    assert r.json()["timezone"] == "Europe/Warsaw"
    r = c.patch("/v1/me", json={"timezone": "America/New_York", "display_name": "Ala"}, headers=A)
    me = c.get("/v1/me", headers=A).json()
    assert (me["language"], me["timezone"], me["display_name"], me["risk_profile"]) == (
        "en",
        "America/New_York",
        "Ala",
        "dynamiczny",
    )
    assert c.patch("/v1/me", json={"risk_profile": None}, headers=A).json()["risk_profile"] is None
    assert c.get("/v1/me", headers=B).json()["language"] == "pl"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"timezone": "Mars/Olympus"},
        {"language": "de"},
        {"language": None},
        {"display_name": ""},
        {"display_name": "a" * 61},
        {"display_name": " Ala"},
        {"display_name": "Ala\n"},
        {"role": "admin"},
        {"blocked": False},
    ],
)
def test_profile_patch_validation(env: Env, body: dict[str, Any]) -> None:
    r = env.client.patch("/v1/me", json=body, headers=A)
    assert r.status_code == 422, r.text
    assert env.client.get("/v1/me", headers=A).json()["role"] == "user"


def test_consents_with_version_and_history(env: Env) -> None:
    c = env.client
    state = c.get("/v1/me/consents", headers=A).json()["items"]
    assert {s["kind"] for s in state} == set(CONSENTS)
    assert all(not s["granted"] and s["at"] is None for s in state)
    version = CONSENTS["prywatnosc"]
    url = "/v1/me/consents/prywatnosc"
    r = c.put(url, json={"granted": True, "version": "1999-01-01"}, headers=A)
    assert r.status_code == 409
    r = c.put(url, json={"granted": True, "version": version}, headers=A)
    assert r.status_code == 200, r.text
    got = {s["kind"]: s for s in r.json()["items"]}["prywatnosc"]
    assert got["granted"]
    assert got["current"]
    assert got["version"] == version
    assert got["at"]
    r = c.put(url, json={"granted": False, "version": version}, headers=A)
    got = {s["kind"]: s for s in r.json()["items"]}["prywatnosc"]
    assert not got["granted"]
    assert not got["current"]
    assert (
        c.put(
            "/v1/me/consents/inna", json={"granted": True, "version": version}, headers=A
        ).status_code
        == 422
    )
    assert not any(s["granted"] for s in c.get("/v1/me/consents", headers=B).json()["items"])


def test_audit_entries_without_personal_data(env: Env) -> None:
    c = env.client
    c.patch("/v1/me", json={"display_name": "Tajna Nazwa"}, headers=A)
    c.put(
        "/v1/me/consents/powiadomienia",
        json={"granted": True, "version": CONSENTS["powiadomienia"]},
        headers=A,
    )
    bob = env.public_id(ad.BOB)
    c.put(f"/v1/admin/users/{bob}/role", json={"role": "pro_tester"}, headers=ROOT)
    c.put(f"/v1/admin/users/{bob}/block", json={"blocked": True}, headers=ROOT)
    c.put(f"/v1/admin/users/{bob}/block", json={"blocked": False}, headers=ROOT)
    c.delete("/v1/me", headers=B)
    # bez wpisu z nadania roli testowemu administratorowi (w produkcji: właściciel w bazie)
    entries = [
        e
        for e in c.get("/v1/admin/audit", headers=ROOT).json()["items"]
        if e["actor"] != "właściciel"
    ]
    actions = [e["action"] for e in reversed(entries)]
    assert actions == [
        "profil_zmieniony",
        "zgoda_udzielona",
        "rola_zmieniona",
        "konto_zablokowane",
        "konto_odblokowane",
        "konto_usuniete",
    ]
    # dziennik nie przechowuje e-maili ani treści: e-mail tylko w polach odczytu
    # `actor_email` / `target_email` (bieżący adres z tabeli kont), nigdy w szczegółach
    stored = [{k: v for k, v in e.items() if not k.endswith("_email")} for e in entries]
    text = str(stored)
    assert "Tajna" not in str(entries)
    assert "@" not in text
    assert entries[-1]["details"] == {"pola": ["display_name"]}
    # e-mail przy istniejącym koncie; konto usunięte (Bob) bez e-maila także we wcześniejszych
    # wpisach o nim (RODO: po usunięciu zostaje sam identyfikator)
    by_action = {e["action"]: e for e in entries}
    assert by_action["profil_zmieniony"]["actor_email"] == f"{ad.ALICE}@example.test"
    assert by_action["rola_zmieniona"]["actor_email"] == f"{ad.ADMIN}@example.test"
    assert by_action["rola_zmieniona"]["target_email"] is None
    assert all(e["actor_email"] is None for e in entries if e["actor"] == ad.BOB)
    # zapisane wiersze (magazyn, nie odpowiedź) bez e-maili w żadnej kolumnie (recenzja N1)
    stored = env.accounts._audit  # pyright: ignore[reportPrivateUsage]
    raw = [(e.actor, e.target, dict(e.details), e.actor_email, e.target_email) for e in stored]
    assert raw
    assert "@" not in str(raw)
    # publiczne identyfikatory jak na liście kont (recenzja panelu, R1); konto usunięte nie ma
    # już profilu, więc jego wpisy mają surowy identyfikator
    alice, admin_id = str(env.public_id(ad.ALICE)), str(env.public_id(ad.ADMIN))
    assert {e["actor"] for e in entries} == {alice, admin_id, ad.BOB}
    assert ad.ALICE not in text
    assert ad.ADMIN not in text
    page = c.get("/v1/admin/audit", params={"limit": 2}, headers=ROOT).json()
    assert len(page["items"]) == 2
    assert page["next_cursor"] == page["items"][-1]["id"]


@pytest.mark.parametrize("operation", ["role", "block"])
def test_target_promoted_concurrently_is_409_not_404(
    env: Env, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    """Konto awansowane na administratora między sprawdzeniem a zapisem: 409 (jak przy
    sprawdzeniu przed zapisem), nie „konto usunięte” (recenzja panelu, R2)."""
    bob = env.public_id(ad.BOB)
    store = env.accounts
    promote = store.set_role
    original = store.set_role if operation == "role" else store.set_blocked

    def promoted_first(public_id: UUID, value: Any, actor: str) -> Any:
        promote(public_id, "admin", "właściciel")  # równoległy wpis w bazie
        return original(public_id, value, actor)

    monkeypatch.setattr(store, "set_role" if operation == "role" else "set_blocked", promoted_first)
    body = {"role": "pro_tester"} if operation == "role" else {"blocked": True}
    r = env.client.put(f"/v1/admin/users/{bob}/{operation}", json=body, headers=ROOT)
    assert r.status_code == 409, r.text
    monkeypatch.undo()
    missing = env.client.put(f"/v1/admin/users/{uuid4()}/{operation}", json=body, headers=ROOT)
    assert missing.status_code == 404


def test_audit_failure_does_not_undo_operation(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_args: Any) -> None:
        raise RuntimeError("baza audytu niedostępna")

    monkeypatch.setattr(env.accounts, "audit", broken)
    r = env.client.patch("/v1/me", json={"language": "en"}, headers=A)
    assert r.status_code == 200
    assert env.client.get("/v1/me", headers=A).json()["language"] == "en"


def test_admin_without_account_store_is_503() -> None:
    app = ad.app(ad.JwksSource([KEYS]))
    app.state.accounts = None
    assert ad.Api(app).get("/v1/admin/users", headers=ROOT).status_code == 503


# --- macierz autoryzacji (tabela „Testy” karty E6) -------------------------------------------

AUTH_PREFIXES = ("/v1/me", "/v1/admin", "/v1/chat", "/v1/strategy-drafts", "/v1/alerts")
# wypisanie z e-maili (E13): bez logowania, token z linku (test_api_alerts.py)
NO_LOGIN = ("/v1/alerts/unsubscribe",)
OTHER_KEYS = ad.Keys("k1")  # ten sam `kid`, inny klucz: podrobiony podpis


def bad_tokens() -> dict[str, dict[str, str]]:
    good = ad.token(KEYS, ad.ADMIN, amr="totp")
    head, payload, sig = good.split(".")
    flipped = sig[:-2] + ("AA" if sig[-2:] != "AA" else "BB")
    return {
        "bez tokena": {},
        "wygasły": ad.bearer(ad.token(KEYS, ad.ADMIN, exp=ad.NOW - 3600, iat=ad.NOW - 7200)),
        "podrobiony podpis": ad.bearer(f"{head}.{payload}.{flipped}"),
        "obcy klucz": ad.bearer(ad.token(OTHER_KEYS, ad.ADMIN)),
        "zły odbiorca": ad.bearer(ad.token(KEYS, ad.ADMIN, aud="inna-usluga")),
    }


def auth_matrix_violations(env: Env) -> list[str]:
    """Każda operacja z logowaniem (lista z OpenAPI) z każdym złym tokenem: 401."""
    spec: dict[str, Any] = env.client.app.openapi()
    target = env.public_id(ad.BOB)
    found: list[str] = []
    ops = [
        (m.upper(), p)
        for p, o in spec["paths"].items()
        if p.startswith(AUTH_PREFIXES) and not p.startswith(NO_LOGIN)
        for m in o
    ]
    for method, path in ops:
        url = re.sub(r"\{(user_id|strategy_id|rule_id|channel_id)\}", str(target), path).replace(
            "{kind}", "prywatnosc"
        )
        for name, headers in bad_tokens().items():
            got = env.client.request(method, url, headers=headers, json={}).status_code
            if got != 401:
                found.append(f"{method} {path} ({name}): {got}")
    if len(ops) < 15:
        found.append(f"za mało operacji z logowaniem: {len(ops)}")
    return found


def test_every_login_operation_rejects_bad_tokens(env: Env) -> None:
    assert auth_matrix_violations(env) == []
    # i administrator z poprawnym tokenem nie dostaje 401 na żadnej z nich
    assert env.client.get("/v1/admin/users", headers=ROOT).status_code == 200


# Operacje dostępne dla konta zablokowanego (RODO: podgląd, kopia danych, wycofanie zgody,
# usunięcie konta; recenzja 02 B, R2 i recenzja panelu, R5). Każda inna operacja z tokenem: 403.
BLOCKED_ALLOWED = {
    ("GET", "/v1/me"),
    ("GET", "/v1/me/consents"),
    ("PUT", "/v1/me/consents/{kind}"),  # tylko wycofanie (udzielenie: 403, test wyżej)
    ("GET", "/v1/me/watchlist"),
    ("GET", "/v1/me/strategies"),
    ("DELETE", "/v1/me"),
}


def test_blocked_account_allow_list_is_explicit(env: Env) -> None:
    """Każda operacja przyjmująca token (401 w kontrakcie) z tokenem zablokowanego konta:
    403 z komunikatem blokady albo jawnie dozwolona (lista wyżej)."""
    bob = env.public_id(ad.BOB)
    saved = env.client.post("/v1/me/strategies", json=ad.strategy_body(), headers=B).json()
    env.client.put(f"/v1/admin/users/{bob}/block", json={"blocked": True}, headers=ROOT)
    spec = env.client.app.openapi()
    allowed: set[tuple[str, str]] = set()
    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            if "401" not in op["responses"]:
                continue
            url = (
                path.replace("{kind}", "prywatnosc")
                .replace("{strategy_id}", saved["id"])
                .replace("{user_id}", str(bob))
            )
            body: dict[str, Any] = ad.strategy_body()
            if path.endswith("/consents/{kind}"):
                body = {"granted": False, "version": CONSENTS["prywatnosc"]}
            if (method.upper(), path) == ("DELETE", "/v1/me"):
                continue  # usunięcie konta: test_blocked_account_can_delete_itself
            got = env.client.request(method.upper(), url, headers=B, json=body)
            if got.status_code == 403:
                detail = got.json()["detail"]
                # panel administratora: najpierw rola (403 bez roli), potem blokada
                assert detail in (auth.BLOCKED, auth.FORBIDDEN_ROLE), (method, path, detail)
            else:
                assert got.status_code < 400, (method, path, got.status_code, got.text)
                allowed.add((method.upper(), path))
    assert allowed | {("DELETE", "/v1/me")} == BLOCKED_ALLOWED


def test_every_operation_with_login_documents_403() -> None:
    """Zablokowane konto dostaje 403 na każdej operacji, która przyjmuje token (401 w
    kontrakcie; także czat, generator i backtest z tokenem), więc kontrakt musi je opisywać
    (atrapa panelu, Schemathesis)."""
    spec = ad.app(ad.JwksSource([KEYS])).openapi()
    with_token = [
        (method, path, op)
        for path, ops in spec["paths"].items()
        for method, op in ops.items()
        if "401" in op["responses"]
    ]
    assert len(with_token) >= 19  # kontrola nie jest pusta (19 operacji 17.12.2026)
    missing = [f"{m.upper()} {p}" for m, p, op in with_token if "403" not in op["responses"]]
    assert missing == []


def test_me_id_matches_admin_list_and_audit_actor(env: Env) -> None:
    """`/v1/me` podaje publiczny identyfikator konta, ten sam co lista administratora i `actor`
    w dzienniku: panel po nim oznacza własne wpisy („to konto”). Wcześniej porównywał
    identyfikator Better Auth z publicznym i nie oznaczał niczego (zrzut właściciela 20.12)."""
    c = env.client
    me = c.get("/v1/me", headers=ROOT).json()
    assert me["id"] == str(env.public_id(ad.ADMIN))
    assert c.get("/v1/me", headers=A).json()["id"] == str(env.public_id(ad.ALICE))
    bob = env.public_id(ad.BOB)
    c.put(f"/v1/admin/users/{bob}/role", json={"role": "pro_tester"}, headers=ROOT)
    newest = c.get("/v1/admin/audit", headers=ROOT).json()["items"][0]
    assert newest["actor"] == me["id"]
    assert newest["target"] == str(bob)


# --- podgląd DQ (karta E6 pkt 9; audyt końcowy rozmowy 02, F12) ------------------------------


def test_admin_dq_worst_first_with_counts(env: Env) -> None:
    r = env.client.get("/v1/admin/dq", headers=ROOT)
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    body = r.json()
    assert [i["status"] for i in body["items"]] == ["down", "stale", "degraded", "ok"]
    assert body["counts"] == {"down": 1, "stale": 1, "degraded": 1, "ok": 1}
    first = body["items"][0]
    assert first == {
        "exchange": "bybit",
        "symbol": "ETHUSDT",
        "kind": "spot",
        "pair": "ETH/USDT",
        "dataset": "candles_1h",
        "status": "down",
        "completeness": None,
        "last_ts": "2026-12-21T12:00:00Z",
        "updated_at": "2026-12-21T12:00:00Z",
    }


def test_admin_dq_unavailable_is_503_not_500() -> None:
    class Broken:
        def dq_rows(self) -> list[Any]:
            raise OSError("baza niedostępna")

    accounts = ad.store()
    ad.make_admin(accounts)
    app = admin_app(accounts, Broken())
    assert ad.Api(app).get("/v1/admin/dq", headers=ROOT).status_code == 503
    no_reader = admin_app(accounts, None)
    no_reader.state.dq_reader = None
    assert ad.Api(no_reader).get("/v1/admin/dq", headers=ROOT).status_code == 503


def admin_app(accounts: Any, dq: Any) -> Any:
    from api_data import clock, reader  # noqa: PLC0415

    from goatcash.http_api.app import create_app  # noqa: PLC0415

    return create_app(
        reader(),
        clock=clock,
        verifier=ad.verifier(ad.JwksSource([KEYS])),
        accounts=accounts,
        dq_reader=dq,
    )
