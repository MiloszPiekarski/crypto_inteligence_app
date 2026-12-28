"""Alerty użytkowników w API (E13, rozmowa 08): reguły, kanały, kod Telegrama, ustawienia,
skrzynka i wypisanie z e-maili, na magazynie w pamięci (`InMemoryAlertUserStore`).

`idor_violations` to sprawdzenie „0 IDOR” dla alertów: dla **każdej** operacji
z parametrem `{rule_id}` albo `{channel_id}` (lista z OpenAPI, więc nowy endpoint nie
ucieknie testowi) użytkownik A próbuje odczytać, zmienić i usunąć zasób B oraz nieistniejący;
każda próba musi dać 404 i nie zmienić danych B. Mutanty `require_owner` (w miejscu wywołania
w `http_api.alerts`) muszą zostać wykryte tym samym sprawdzeniem. Testy z bazą:
`test_api_alerts_db.py` (te same funkcje na `PostgresAlertUserStore`).
"""

from __future__ import annotations

import base64
import re
from collections.abc import Callable, Iterator
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import auth_data as ad
import pytest
from api_data import clock
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException
from fastapi.routing import APIRoute

from goatcash.alerts._impl.channels import VAPID_KEY_ENV
from goatcash.alerts.api import (
    LINK_CODE_ALPHABET,
    LINK_CODE_LENGTH,
    MAX_ACTIVE_LINK_CODES,
    MAX_CHANNELS_PER_USER,
    MAX_RULES_PER_USER,
    UNSUBSCRIBED,
    AlertUserStore,
    InMemoryAlertUserStore,
    link_code_hash,
    unsubscribe_token,
    vapid_public_key,
)
from goatcash.http_api import alerts, auth
from goatcash.http_api.alerts_schemas import BIGINT_MAX
from goatcash.users.api import Identity

KEYS = ad.Keys("k1")
A = ad.bearer(ad.token(KEYS, ad.ALICE))
B = ad.bearer(ad.token(KEYS, ad.BOB))
SECRET = "s" * 40
PUSH = "https://fcm.googleapis.com/fcm/send/abc123"
PRICE = {"type": "price", "op": "above", "value": 100000}


def make_client() -> ad.Api:
    c = ad.Api(ad.app(ad.JwksSource([KEYS])))
    c.app.state.alerts_unsubscribe_secret = SECRET
    return c


@pytest.fixture
def client() -> ad.Api:
    return make_client()


def mem(client: ad.Api) -> InMemoryAlertUserStore:
    found = client.app.state.alert_users
    assert isinstance(found, InMemoryAlertUserStore)
    return found


def store_of(client: ad.Api) -> AlertUserStore:
    return client.app.state.alert_users


def bot_of(client: ad.Api) -> InMemoryAlertUserStore:
    """Atrapa bota (`consume_link_code` tylko w pamięci); w produkcji kod zużywa worker kontem
    goatcash_alerts (`store.link_telegram`, testy w tests/alerts/test_alerts_role_db.py)."""
    store = store_of(client)
    assert isinstance(store, InMemoryAlertUserStore)
    return store


def rule(
    client: ad.Api,
    who: dict[str, str],
    condition: dict[str, Any] | None = None,
    asset: str | None = "BTC",
) -> dict[str, Any]:
    body = {"asset": asset, "condition": condition or PRICE, "cooldown_s": 600}
    r = client.post("/v1/alerts/rules", json=body, headers=who)
    assert r.status_code == 201, r.text
    return r.json()


def web_push(endpoint: str) -> dict[str, str]:
    return {"kind": "web_push", "endpoint": endpoint}


def push_channel(client: ad.Api, who: dict[str, str], endpoint: str = PUSH) -> dict[str, Any]:
    r = client.post("/v1/alerts/channels", json=web_push(endpoint), headers=who)
    assert r.status_code == 201, r.text
    return r.json()


def email_channel(client: ad.Api, who: dict[str, str]) -> dict[str, Any]:
    r = client.post("/v1/alerts/channels", json={"kind": "email", "language": "en"}, headers=who)
    assert r.status_code == 201, r.text
    return r.json()


# --- reguły ---------------------------------------------------------------------------------


def test_rule_crud(client: ad.Api) -> None:
    r = rule(client, A)
    assert (r["asset"], r["condition"], r["cooldown_s"], r["active"]) == ("BTC", PRICE, 600, True)
    assert r["description"] == "BTC: cena powyżej 100000"
    path = f"/v1/alerts/rules/{r['id']}"
    assert client.get("/v1/alerts/rules", headers=A).json()["items"] == [r]
    assert client.get("/v1/alerts/rules", headers=B).json()["items"] == []
    changed = client.patch(path, json={"active": False, "cooldown_s": 3600}, headers=A)
    assert changed.status_code == 200, changed.text
    assert (changed.json()["active"], changed.json()["cooldown_s"]) == (False, 3600)
    assert changed.json()["condition"] == PRICE
    assert client.delete(path, headers=A).status_code == 204
    assert client.patch(path, json={"active": True}, headers=A).status_code == 404
    assert client.get("/v1/alerts/rules", headers=A).json()["items"] == []


def test_create_rule_returns_location_and_no_store(client: ad.Api) -> None:
    body = {"asset": "ETH", "condition": {"type": "flip"}, "cooldown_s": 60}
    r = client.post("/v1/alerts/rules", json=body, headers=A)
    assert r.status_code == 201
    assert r.headers["location"] == f"/v1/alerts/rules/{r.json()['id']}"
    assert r.headers["cache-control"] == "no-store"
    assert client.get("/v1/alerts/rules", headers=A).headers["cache-control"] == "no-store"


def test_news_rule_may_cover_watchlist_but_others_need_asset(client: ad.Api) -> None:
    news = rule(client, A, {"type": "news", "min_importance": 4}, asset=None)
    assert news["asset"] is None
    body = {"asset": None, "condition": PRICE, "cooldown_s": 600}
    r = client.post("/v1/alerts/rules", json=body, headers=A)
    assert r.status_code == 422
    assert r.json()["detail"].startswith("asset: wymagany symbol aktywa")
    # zmiana warunku reguły bez aktywa na wymagający aktywa: też 422
    path = f"/v1/alerts/rules/{news['id']}"
    assert client.patch(path, json={"condition": PRICE}, headers=A).status_code == 422


INVALID_RULES: list[tuple[dict[str, Any], str]] = [
    ({"asset": "BTC", "condition": {"type": "martingale"}}, "condition: pole type"),
    ({"asset": "BTC", "condition": {"type": "price", "op": "above"}}, "pole value"),
    ({"asset": "BTC", "condition": {**PRICE, "valeu": 1}}, "nieznane pola: valeu"),
    ({"asset": "BTC", "condition": {"type": "index", "op": "below", "value": 101}}, "zakresem"),
    ({"asset": "XYZ", "condition": PRICE}, "asset: nieznane aktywo XYZ"),
    ({"asset": "btc", "condition": PRICE}, "asset: niepoprawny format"),
    ({"asset": "BTC", "condition": PRICE, "cooldown_s": 59}, "wartość co najmniej 60"),
    ({"asset": "BTC", "condition": PRICE, "cooldown_s": 604801}, "najwyżej 604800"),
    ({"asset": "BTC", "condition": PRICE, "user_id": ad.BOB}, "nieznane pole"),
    ({"asset": "BTC", "condition": []}, "oczekiwany obiekt JSON"),
]


@pytest.mark.parametrize(("body", "fragment"), INVALID_RULES)
def test_invalid_rule_is_422_in_polish(client: ad.Api, body: dict[str, Any], fragment: str) -> None:
    r = client.post("/v1/alerts/rules", json=body, headers=A)
    assert r.status_code == 422, r.text
    assert fragment in r.json()["detail"]
    assert client.get("/v1/alerts/rules", headers=A).json()["items"] == []


@pytest.mark.parametrize(
    "body", [{}, {"active": None}, {"condition": {"type": "x"}}, {"cooldown_s": 10}]
)
def test_invalid_patch_is_422(client: ad.Api, body: dict[str, Any]) -> None:
    r = rule(client, A)
    got = client.patch(f"/v1/alerts/rules/{r['id']}", json=body, headers=A)
    assert got.status_code == 422, got.text
    assert client.get("/v1/alerts/rules", headers=A).json()["items"] == [r]


def test_rule_limit_is_409_per_account(client: ad.Api) -> None:
    for _ in range(MAX_RULES_PER_USER):
        rule(client, A)
    body = {"asset": "BTC", "condition": PRICE, "cooldown_s": 600}
    r = client.post("/v1/alerts/rules", json=body, headers=A)
    assert r.status_code == 409
    assert str(MAX_RULES_PER_USER) in r.json()["detail"]
    rule(client, B)


def test_condition_change_clears_rule_state(client: ad.Api) -> None:
    """Recenzja PR 1, U4: stan starego warunku (histereza, ostatni reżim) nie przechodzi na
    nowy; zmiana tylko aktywności albo wyciszenia stanu nie rusza."""
    r = rule(client, A)
    store = store_of(client)
    stored = store.rule(UUID(r["id"]))
    assert stored is not None
    seed_state(client, stored.rule_id)
    path = f"/v1/alerts/rules/{r['id']}"
    assert client.patch(path, json={"active": False}, headers=A).status_code == 200
    assert client.patch(path, json={"condition": PRICE}, headers=A).status_code == 200
    assert store.has_state(stored.rule_id)  # ten sam warunek: stan zostaje
    new = {"type": "price", "op": "below", "value": 90000}
    assert client.patch(path, json={"condition": new}, headers=A).json()["condition"] == new
    assert not store.has_state(stored.rule_id)


def seed_state(client: ad.Api, rule_id: int) -> None:
    """Stan reguły jak po przebiegu workera (w pamięci; test z bazą podmienia)."""
    mem(client).states[rule_id] = {"armed": False}


# --- kanały ---------------------------------------------------------------------------------


def test_channels_email_and_web_push(client: ad.Api) -> None:
    e = email_channel(client, A)
    assert (e["kind"], e["address"], e["verified"], e["language"]) == (
        "email",
        "u•••@example.test",
        False,
        "en",
    )
    p = push_channel(client, A)
    assert (p["kind"], p["address"], p["verified"], p["disabled"]) == (
        "web_push",
        "fcm.googleapis.com",
        True,
        False,
    )
    # ponowne dodanie tego samego adresu nie tworzy drugiego kanału
    assert push_channel(client, A)["id"] == p["id"]
    listed = client.get("/v1/alerts/channels", headers=A).json()["items"]
    assert [c["id"] for c in listed] == [e["id"], p["id"]]
    assert ad.ALICE not in str(listed)
    assert "abc123" not in str(listed)
    assert client.get("/v1/alerts/channels", headers=B).json()["items"] == []
    assert client.delete(f"/v1/alerts/channels/{p['id']}", headers=A).status_code == 204
    assert [c["id"] for c in client.get("/v1/alerts/channels", headers=A).json()["items"]] == [
        e["id"]
    ]


def test_email_channel_verified_only_with_verified_account_email(client: ad.Api) -> None:
    mem(client).email_verified.add(ad.BOB)
    assert email_channel(client, B)["verified"] is True
    assert email_channel(client, A)["verified"] is False


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/x",
        "https://169.254.169.254/latest/meta-data",
        "https://evil.example/fcm.googleapis.com",
        "https://fcm.googleapis.com:8443/x",
        "https://user@fcm.googleapis.com/x",
        "https://localhost/x",
    ],
)
def test_web_push_outside_known_services_is_422(client: ad.Api, endpoint: str) -> None:
    r = client.post("/v1/alerts/channels", json=web_push(endpoint), headers=A)
    assert r.status_code == 422
    assert r.json()["detail"].startswith("endpoint: adres spoza znanych usług push")
    assert client.get("/v1/alerts/channels", headers=A).json()["items"] == []


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "email", "endpoint": PUSH},
        {"kind": "web_push"},
        {"kind": "telegram", "endpoint": "123"},
        {"kind": "web_push", "endpoint": PUSH, "address": "x@example.test"},
    ],
)
def test_invalid_channel_body_is_422(client: ad.Api, body: dict[str, Any]) -> None:
    assert client.post("/v1/alerts/channels", json=body, headers=A).status_code == 422
    assert client.get("/v1/alerts/channels", headers=A).json()["items"] == []


def test_channel_limit_is_409(client: ad.Api) -> None:
    for i in range(MAX_CHANNELS_PER_USER):
        push_channel(client, A, f"{PUSH}{i}")
    r = client.post("/v1/alerts/channels", json=web_push(PUSH + "x"), headers=A)
    assert r.status_code == 409
    push_channel(client, B)


def test_enable_resets_disabled_channel(client: ad.Api) -> None:
    p = push_channel(client, A)
    stored = store_of(client).channel(UUID(p["id"]))
    assert stored is not None
    disable(client, UUID(p["id"]))
    got = client.get("/v1/alerts/channels", headers=A).json()["items"][0]
    assert (got["disabled"], got["disabled_reason"]) == (True, "5 nieudanych wysyłek z rzędu")
    r = client.post(f"/v1/alerts/channels/{p['id']}/enable", headers=A)
    assert r.status_code == 200
    assert (r.json()["disabled"], r.json()["disabled_reason"]) == (False, None)
    assert failures(client, UUID(p["id"])) == 0


def disable(client: ad.Api, public_id: UUID) -> None:
    """Kanał wyłączony przez workera (5 błędów); test z bazą podmienia."""
    from dataclasses import replace  # noqa: PLC0415 (tylko atrapa)

    store = mem(client)
    c = store.channel(public_id)
    assert c is not None
    store._channels[public_id] = replace(  # pyright: ignore[reportPrivateUsage]
        c, disabled_at=clock(), disabled_reason="5 nieudanych wysyłek z rzędu"
    )
    store.failures[c.channel_id] = 5


def failures(client: ad.Api, public_id: UUID) -> int:
    store = mem(client)
    c = store.channel(public_id)
    assert c is not None
    return store.failures.get(c.channel_id, 0)


# --- kod powiązania Telegrama --------------------------------------------------------------


def link_code(client: ad.Api, who: dict[str, str]) -> dict[str, Any]:
    r = client.post("/v1/alerts/telegram/link-code", headers=who)
    assert r.status_code == 201, r.text
    return r.json()


def stored_codes(client: ad.Api) -> dict[str, Any]:
    return dict(mem(client).link_codes)


def test_link_code_is_stored_only_as_hash(client: ad.Api, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(alerts.BOT_ENV, "@GoatCashBot")
    got = link_code(client, A)
    code = got["code"]
    assert len(code) == LINK_CODE_LENGTH
    assert set(code) <= set(LINK_CODE_ALPHABET)
    assert got["link"] == f"https://t.me/GoatCashBot?start={code}"
    assert got["expires_at"] == (clock() + timedelta(minutes=10)).isoformat().replace("+00:00", "Z")
    codes = stored_codes(client)
    assert code not in str(codes)
    assert list(codes) == [link_code_hash(code)]
    assert re.fullmatch(r"[0-9a-f]{64}", next(iter(codes)))


def test_link_code_without_bot_has_no_link(client: ad.Api, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(alerts.BOT_ENV, raising=False)
    assert link_code(client, A)["link"] is None
    monkeypatch.setenv(alerts.BOT_ENV, "zły bot/../")
    assert link_code(client, A)["link"] is None


def test_link_code_is_single_use_and_links_telegram(client: ad.Api) -> None:
    store = bot_of(client)
    code = link_code(client, A)["code"]
    now = clock()
    assert store.consume_link_code(code.lower(), "123456789", now) == ad.ALICE
    assert store.consume_link_code(code, "987654321", now) is None  # jednorazowy
    items = client.get("/v1/alerts/channels", headers=A).json()["items"]
    assert [(c["kind"], c["address"], c["verified"]) for c in items] == [
        ("telegram", "•••6789", True)
    ]
    assert client.get("/v1/alerts/channels", headers=B).json()["items"] == []


def test_expired_or_unknown_link_code_is_invalid(client: ad.Api) -> None:
    store = bot_of(client)
    code = link_code(client, A)["code"]
    later = clock() + timedelta(minutes=10)
    assert store.consume_link_code(code, "123", later) is None  # wygasł dokładnie po 10 min
    assert store.consume_link_code("ABCDEFGH", "123", clock()) is None
    fresh = link_code(client, A)["code"]
    assert store.consume_link_code(fresh, "nie-czat", clock()) is None  # zły chat id
    assert store.consume_link_code(fresh, "-100123", clock()) == ad.ALICE
    assert client.get("/v1/alerts/channels", headers=A).json()["items"][0]["kind"] == "telegram"


def test_link_codes_limited_to_five_active(client: ad.Api) -> None:
    store = bot_of(client)
    codes = [link_code(client, A)["code"] for _ in range(MAX_ACTIVE_LINK_CODES)]
    r = client.post("/v1/alerts/telegram/link-code", headers=A)
    assert r.status_code == 409
    link_code(client, B)  # limit per konto
    assert store.consume_link_code(codes[0], "42", clock()) == ad.ALICE
    link_code(client, A)  # zużyty kod zwalnia miejsce


def test_relinking_disabled_telegram_enables_it(client: ad.Api) -> None:
    store = bot_of(client)
    assert store.consume_link_code(link_code(client, A)["code"], "555", clock()) == ad.ALICE
    channel = client.get("/v1/alerts/channels", headers=A).json()["items"][0]
    disable(client, UUID(channel["id"]))
    assert store.consume_link_code(link_code(client, A)["code"], "555", clock()) == ad.ALICE
    items = client.get("/v1/alerts/channels", headers=A).json()["items"]
    assert [(c["id"], c["disabled"]) for c in items] == [(channel["id"], False)]


# --- klucz Web Push --------------------------------------------------------------------------


def _pem(curve: ec.EllipticCurve) -> str:
    key = ec.generate_private_key(curve)
    return key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()


def test_push_key_is_public_part_of_vapid_key(
    client: ad.Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    pem = _pem(ec.SECP256R1())
    monkeypatch.setenv(alerts.VAPID_ENV, pem)
    r = client.get("/v1/alerts/push-key", headers=A)
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    assert r.json() == {"key": vapid_public_key(pem)}
    raw = base64.urlsafe_b64decode(r.json()["key"] + "==")
    assert len(raw) == 65
    assert raw[0] == 4  # punkt bez kompresji (applicationServerKey)
    assert "PRIVATE" not in r.text


@pytest.mark.parametrize("value", ["", "   ", "nie-pem", "P384"])
def test_push_key_without_valid_key_is_503(
    client: ad.Api, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv(alerts.VAPID_ENV, _pem(ec.SECP384R1()) if value == "P384" else value)
    r = client.get("/v1/alerts/push-key", headers=A)
    assert r.status_code == 503
    assert r.json()["detail"] == alerts.PUSH_OFF


def test_push_key_from_app_state_before_env(
    client: ad.Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    pem = _pem(ec.SECP256R1())
    monkeypatch.setenv(alerts.VAPID_ENV, _pem(ec.SECP256R1()))
    client.app.state.vapid_private_key = pem
    assert client.get("/v1/alerts/push-key", headers=A).json() == {"key": vapid_public_key(pem)}


def test_push_key_name_matches_worker_env() -> None:
    assert alerts.VAPID_ENV == VAPID_KEY_ENV


# --- ustawienia -----------------------------------------------------------------------------


def test_settings_defaults_and_roundtrip(client: ad.Api) -> None:
    default = client.get("/v1/alerts/settings", headers=A).json()
    assert default == {
        "timezone": "Europe/Warsaw",
        "quiet_from": None,
        "quiet_to": None,
        "hourly_limit": 10,
        "digest": False,
        "digest_hour": 7,
    }
    body = {
        "timezone": "America/New_York",
        "quiet_from": 22,
        "quiet_to": 7,
        "hourly_limit": 3,
        "digest": True,
        "digest_hour": 8,
    }
    assert client.put("/v1/alerts/settings", json=body, headers=A).json() == body
    assert client.get("/v1/alerts/settings", headers=A).json() == body
    assert client.get("/v1/alerts/settings", headers=B).json() == default


@pytest.mark.parametrize(
    ("body", "fragment"),
    [
        ({"timezone": "Mars/Olympus"}, "nieznana strefa czasowa"),
        ({"timezone": "../../etc/passwd"}, "nieznana strefa czasowa"),
        ({"quiet_from": 22}, "ciche godziny"),
        ({"quiet_to": 7}, "ciche godziny"),
        ({"quiet_from": 24, "quiet_to": 7}, "najwyżej 23"),
        ({"hourly_limit": 0}, "co najmniej 1"),
        ({"hourly_limit": 61}, "najwyżej 60"),
        ({"digest_hour": -1}, "co najmniej 0"),
        ({"digest": "tak"}, "true albo false"),
        # typy jak w schemacie (Schemathesis, ST201; zgłoszenie rozmowy 05): bez rzutowania
        ({"digest_hour": False}, "liczbą całkowitą"),
        ({"hourly_limit": True}, "liczbą całkowitą"),
        ({"quiet_from": False, "quiet_to": 7}, "liczbą całkowitą"),
        ({"digest": 0}, "true albo false"),
    ],
)
def test_invalid_settings_are_422(client: ad.Api, body: dict[str, Any], fragment: str) -> None:
    r = client.put("/v1/alerts/settings", json=body, headers=A)
    assert r.status_code == 422, r.text
    assert fragment in r.json()["detail"]


# --- skrzynka -------------------------------------------------------------------------------


def seed_events(client: ad.Api, user_id: str, n: int) -> list[int]:
    """Zdarzenia jak z workera (w pamięci; test z bazą podmienia)."""
    store = mem(client)
    ids: list[int] = []
    for i in range(n):
        eid = 1000 + len(store.events)
        msgs = {
            "pl": {"title": f"Alert {i}", "body": "treść", "link": None},
            "en": {"title": f"Alert {i} en", "body": "body", "link": "https://app.goatcash.app"},
        }
        store.events[eid] = (user_id, "rule", clock() + timedelta(minutes=i), None, msgs)
        ids.append(eid)
    return ids


def test_inbox_pages_and_language(client: ad.Api) -> None:
    ids = seed_events(client, ad.ALICE, 5)
    seed_events(client, ad.BOB, 2)
    first = client.get("/v1/alerts/inbox?limit=3", headers=A).json()
    assert [i["id"] for i in first["items"]] == ids[::-1][:3]
    assert first["items"][0]["title"] == "Alert 4"
    assert first["next_before"] == ids[2]
    rest = client.get(f"/v1/alerts/inbox?limit=3&before={first['next_before']}", headers=A).json()
    assert [i["id"] for i in rest["items"]] == ids[1::-1]
    assert rest["next_before"] is None
    mem(client).languages[ad.ALICE] = "en"
    item = client.get("/v1/alerts/inbox?limit=1", headers=A).json()["items"][0]
    assert (item["title"], item["link"]) == ("Alert 4 en", "https://app.goatcash.app")
    assert len(client.get("/v1/alerts/inbox", headers=B).json()["items"]) == 2


def test_inbox_read_marks_only_own_events(client: ad.Api) -> None:
    mine = seed_events(client, ad.ALICE, 3)
    theirs = seed_events(client, ad.BOB, 2)
    r = client.post("/v1/alerts/inbox/read", json={"ids": [mine[0], *theirs]}, headers=A)
    assert r.json() == {"updated": 1}
    unread = [i["id"] for i in inbox_items(client, A) if i["read_at"] is None]
    assert unread == [mine[2], mine[1]]
    assert all(i["read_at"] is None for i in inbox_items(client, B))
    assert client.post("/v1/alerts/inbox/read", json={"all": True}, headers=A).json() == {
        "updated": 2
    }
    assert all(i["read_at"] is not None for i in inbox_items(client, A))
    assert all(i["read_at"] is None for i in inbox_items(client, B))


def inbox_items(client: ad.Api, who: dict[str, str]) -> list[dict[str, Any]]:
    return client.get("/v1/alerts/inbox", headers=who).json()["items"]


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"ids": [1], "all": True},
        {"all": False},
        {"ids": "1"},
        {"ids": None},
        {"all": 1},
        {"ids": [True]},
    ],
)
def test_inbox_read_needs_ids_or_all(client: ad.Api, body: dict[str, Any]) -> None:
    assert client.post("/v1/alerts/inbox/read", json=body, headers=A).status_code == 422


# --- wypisanie ------------------------------------------------------------------------------


def unsubscribe_url(token: str) -> str:
    return f"/v1/alerts/unsubscribe?token={token}"


def test_unsubscribe_disables_only_that_email_channel(client: ad.Api) -> None:
    mine = email_channel(client, A)
    other = email_channel(client, B)
    push = push_channel(client, A)
    token = unsubscribe_token(SECRET, UUID(mine["id"]))
    check = client.get(unsubscribe_url(token))
    assert check.status_code == 200
    assert check.json() == {"unsubscribed": False}  # GET niczego nie zmienia
    assert not client.get("/v1/alerts/channels", headers=A).json()["items"][0]["disabled"]
    r = client.post(unsubscribe_url(token))  # bez logowania (one-click, RFC 8058)
    assert r.status_code == 200
    assert r.json() == {"unsubscribed": True}
    assert client.get(unsubscribe_url(token)).json() == {"unsubscribed": True}
    by_id = {c["id"]: c for c in client.get("/v1/alerts/channels", headers=A).json()["items"]}
    assert (by_id[mine["id"]]["disabled"], by_id[mine["id"]]["disabled_reason"]) == (
        True,
        UNSUBSCRIBED,
    )
    assert not by_id[push["id"]]["disabled"]
    assert not client.get("/v1/alerts/channels", headers=B).json()["items"][0]["disabled"]
    assert other["id"] != mine["id"]
    assert client.post(unsubscribe_url(token)).status_code == 200  # powtórzenie bez błędu


def test_unsubscribe_rejects_bad_and_forged_tokens(client: ad.Api) -> None:
    e = email_channel(client, A)
    good = unsubscribe_token(SECRET, UUID(e["id"]))
    forged = unsubscribe_token("x" * 40, UUID(e["id"]))
    flipped = good[:-1] + ("A" if good[-1] != "A" else "B")
    for token in (forged, flipped):
        assert client.post(unsubscribe_url(token)).status_code == 403
        assert client.get(unsubscribe_url(token)).status_code == 403
    for token in ("zly", good + "x", "a" * 32 + "." + "b" * 43 + "=", good.replace(".", "-")):
        assert client.post(unsubscribe_url(token)).status_code == 400
    # podpis innego kanału nie pasuje do identyfikatora
    other = email_channel(client, B)
    swapped = f"{UUID(other['id']).hex}.{good.split('.')[1]}"
    assert client.post(unsubscribe_url(swapped)).status_code == 403
    assert not any(
        c["disabled"] for c in client.get("/v1/alerts/channels", headers=A).json()["items"]
    )


def test_unsubscribe_only_email_and_existing(client: ad.Api) -> None:
    p = push_channel(client, A)
    assert client.post(unsubscribe_url(unsubscribe_token(SECRET, UUID(p["id"])))).status_code == 404
    assert client.post(unsubscribe_url(unsubscribe_token(SECRET, uuid4()))).status_code == 404


def test_unsubscribe_without_secret_is_503(client: ad.Api, monkeypatch: pytest.MonkeyPatch) -> None:
    e = email_channel(client, A)
    token = unsubscribe_token(SECRET, UUID(e["id"]))
    del client.app.state.alerts_unsubscribe_secret
    monkeypatch.delenv("GOATCASH_ALERTS_UNSUBSCRIBE_SECRET", raising=False)
    assert client.post(unsubscribe_url(token)).status_code == 503
    monkeypatch.setenv("GOATCASH_ALERTS_UNSUBSCRIBE_SECRET", "krótki")
    assert client.post(unsubscribe_url(token)).status_code == 503
    monkeypatch.setenv("GOATCASH_ALERTS_UNSUBSCRIBE_SECRET", SECRET)
    assert client.post(unsubscribe_url(token)).status_code == 200


# --- logowanie, IDOR ------------------------------------------------------------------------


def alert_operations(client: ad.Api) -> list[tuple[str, str]]:
    spec = client.get("/openapi.json").json()
    return [
        (method.upper(), path)
        for path, ops in spec["paths"].items()
        if path.startswith("/v1/alerts") and not path.startswith("/v1/alerts/unsubscribe")
        for method in ops
    ]


def test_every_alert_endpoint_requires_token(client: ad.Api) -> None:
    ops = alert_operations(client)
    assert len(ops) >= 13
    for method, path in ops:
        url = re.sub(r"\{[a-z_]+\}", str(uuid4()), path)
        r = client.request(method, url, json={})
        assert r.status_code == 401, (method, path, r.status_code)


def test_deleted_user_with_valid_token_gets_401(client: ad.Api) -> None:
    client.app.state.accounts.users.discard(ad.ALICE)
    body = {"asset": "BTC", "condition": PRICE}
    assert client.post("/v1/alerts/rules", json=body, headers=A).status_code == 401
    assert client.post("/v1/alerts/telegram/link-code", headers=A).status_code == 401
    assert client.post("/v1/alerts/channels", json={"kind": "email"}, headers=A).status_code == 401
    assert client.put("/v1/alerts/settings", json={}, headers=A).status_code == 401


def idor_violations(client: ad.Api) -> list[str]:
    """Każda operacja z `{rule_id}` albo `{channel_id}`: A na zasobie B i na nieistniejącym =
    404, dane B bez zmian. Zwraca opisy naruszeń (pusta lista = 0 IDOR)."""
    out: list[str] = []
    victim_rule = rule(client, B)
    victim_channel = push_channel(client, B)
    disable(client, UUID(victim_channel["id"]))
    before_rules = client.get("/v1/alerts/rules", headers=B).json()
    before_channels = client.get("/v1/alerts/channels", headers=B).json()
    owned = [(m, p) for m, p in alert_operations(client) if "{" in p]
    if len(owned) < 4:
        out.append(f"za mało operacji na regule i kanale w OpenAPI: {owned}")
    for method, path in owned:
        victim = victim_rule["id"] if "{rule_id}" in path else victim_channel["id"]
        for target in (victim, str(uuid4())):
            url = re.sub(r"\{[a-z_]+\}", target, path)
            body = {"active": False, "condition": {"type": "flip"}}
            r = client.request(method, url, headers=A, json=body if method == "PATCH" else None)
            if r.status_code != 404:
                out.append(f"{method} {path} na cudzym/nieistniejącym: {r.status_code}")
    if client.get("/v1/alerts/rules", headers=B).json() != before_rules:
        out.append("reguły B zmienione")
    if client.get("/v1/alerts/channels", headers=B).json() != before_channels:
        out.append("kanały B zmienione")
    if client.get("/v1/alerts/rules", headers=A).json()["items"]:
        out.append("lista A zawiera regułę B")
    if client.get("/v1/alerts/channels", headers=A).json()["items"]:
        out.append("lista A zawiera kanał B")
    return out


def test_zero_idor(client: ad.Api) -> None:
    assert idor_violations(client) == []


Owner = Callable[[Any, Identity], Any]


def _no_check(resource: Any, user: Identity) -> Any:
    if resource is None:
        raise HTTPException(404)
    return resource


def _inverted(resource: Any, user: Identity) -> Any:
    if resource is None or resource.owner == user.user_id:
        raise HTTPException(404)
    return resource


def _compares_resource_id(resource: Any, user: Identity) -> Any:
    if resource is None or str(resource.public_id) == user.user_id:
        raise HTTPException(404)
    return resource


@pytest.fixture
def restore_owner() -> Iterator[None]:
    original = auth.require_owner
    yield
    setattr(alerts, "require_owner", original)  # noqa: B010 (podmiana w module)


@pytest.mark.parametrize(
    "mutant", [_no_check, _inverted, _compares_resource_id], ids=lambda f: f.__name__
)
@pytest.mark.usefixtures("restore_owner")
def test_require_owner_mutants_are_detected(mutant: Owner) -> None:
    setattr(alerts, "require_owner", mutant)  # noqa: B010 (mutant w miejscu wywołania)
    assert idor_violations(make_client()) != []


def test_every_alert_write_has_the_write_limit() -> None:
    """Każdy zapis z logowaniem ma limit akcji `account` (jak zapisy konta); wypisanie bez
    logowania ma limit per IP."""
    writes = [
        (r, m)
        for r in alerts.router.routes
        if isinstance(r, APIRoute)
        for m in r.methods or set()
        if m in {"POST", "PUT", "PATCH", "DELETE"}
    ]
    assert len(writes) >= 10
    for r, m in writes:
        expected = alerts.unsubscribe_limit if r.path == "/alerts/unsubscribe" else None
        calls = [d.dependency for d in r.dependencies]
        if expected is not None:
            assert expected in calls, (r.path, m)
        else:
            assert alerts.WRITE_LIMIT[0] in r.dependencies, (r.path, m)


def test_huge_ids_are_422_not_500(client: ad.Api) -> None:
    """Recenzja PR 2, U1: liczby ponad bigint to 422 (wcześniej błąd bazy 500)."""
    r = client.get(f"/v1/alerts/inbox?before={2**64}", headers=A)
    assert r.status_code == 422
    r = client.post("/v1/alerts/inbox/read", json={"ids": [2**64]}, headers=A)
    assert r.status_code == 422


@pytest.mark.parametrize("big", [2**53, 2**63 - 1, 2**63])
def test_id_bound_is_exact_as_float(client: ad.Api, big: int) -> None:
    """Granica identyfikatorów ma dokładną reprezentację w float (Schemathesis ST202 dla
    2**63 przy granicy 2**63 - 1): 2**53 - 1 przechodzi, każda większa liczba to 422."""
    assert float(BIGINT_MAX) == BIGINT_MAX
    ok = client.post("/v1/alerts/inbox/read", json={"ids": [BIGINT_MAX]}, headers=A)
    assert ok.status_code == 200
    r = client.post("/v1/alerts/inbox/read", json={"ids": [big]}, headers=A)
    assert r.status_code == 422
    assert client.get(f"/v1/alerts/inbox?before={big}", headers=A).status_code == 422


def test_email_channel_follows_account_address(client: ad.Api) -> None:
    """Recenzja PR 2, U6: po zmianie e-maila konta „Odśwież adres” zastępuje stary kanał."""
    store = bot_of(client)
    first = email_channel(client, A)
    store.emails[ad.ALICE] = "nowy@example.test"
    second = email_channel(client, A)
    items = client.get("/v1/alerts/channels", headers=A).json()["items"]
    emails = [c for c in items if c["kind"] == "email"]
    assert len(emails) == 1
    assert emails[0]["id"] == second["id"] != first["id"]


def test_rule_types_follow_schema(client: ad.Api) -> None:
    """Liczba całkowita z JSON-a może mieć postać `60.0` (JSON Schema `integer`), ale nie
    `false`; `active` tylko jako true albo false (Schemathesis, ST201 i ST202)."""
    body = {"asset": "BTC", "condition": PRICE, "cooldown_s": 600.0}
    created = client.post("/v1/alerts/rules", json=body, headers=A)
    assert created.status_code == 201, created.text
    assert created.json()["cooldown_s"] == 600
    for bad in ({"cooldown_s": True}, {"active": 1}):
        r = client.post("/v1/alerts/rules", json={**body, **bad}, headers=A)
        assert r.status_code == 422, r.text
    path = f"/v1/alerts/rules/{created.json()['id']}"
    for bad in ({"cooldown_s": False}, {"active": 0}):
        assert client.patch(path, json=bad, headers=A).status_code == 422
