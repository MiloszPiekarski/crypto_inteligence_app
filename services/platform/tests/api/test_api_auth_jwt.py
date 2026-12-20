"""Weryfikacja JWT w API (G6p2, ADR-0004 pkt 2; `make auth-jwt-test`).

Każdy token jest wysyłany do prawdziwego endpointu (`GET /v1/me`) aplikacji z weryfikatorem
i atrapą JWKS; oczekiwana odpowiedź to 401 z `WWW-Authenticate: Bearer` w formacie RFC 9457
(bez powodu odrzucenia), a dla poprawnego tokena EdDSA 200. Ataki z ADR-0004: `alg=none`,
HS256 podpisany kluczem publicznym (w kilku postaciach klucza), zły `aud`, zły `iss`, wygasły,
`nbf` w przyszłości, nieznany `kid`, brak tokena; dodatkowo: podpis innym kluczem z tym samym
`kid`, brak wymaganych pól, inny algorytm asymetryczny, `aud` jako lista, zmieniony bajt
tokena (Hypothesis), JWKS z kluczem prywatnym, cache JWKS (bez zalewu `web`).
"""

from __future__ import annotations

import contextlib
import json
import re
import threading
import time
from typing import Any

import auth_data as ad
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from hypothesis import given, settings
from hypothesis import strategies as st
from jwt.utils import base64url_decode

from goatcash.users.api import (
    Identity,
    InvalidTokenError,
    Jwks,
    JwksUnavailableError,
    Verifier,
    parse_keys,
)

KEYS = ad.Keys("k1")
OTHER = ad.Keys("k1")  # inny klucz z tym samym kid (podrobiony podpis)


@pytest.fixture(scope="module")
def client() -> ad.Api:
    return ad.Api(ad.app(ad.JwksSource([KEYS])))


def assert_401(response: Any) -> None:
    assert response.status_code == 401, response.text
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["www-authenticate"].startswith('Bearer realm="goatcash-api"')
    body = response.json()
    assert body["status"] == 401
    assert "kid" not in body.get("detail", "")  # bez powodu odrzucenia dla klienta


def test_valid_eddsa_token_is_accepted(client: ad.Api) -> None:
    r = client.get("/v1/me", headers=ad.bearer(ad.token(KEYS)))
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "user"
    assert r.headers["cache-control"] == "no-store"


def test_missing_token_is_401_without_error_code(client: ad.Api) -> None:
    r = client.get("/v1/me")
    assert_401(r)
    assert "invalid_token" not in r.headers["www-authenticate"]


def _none_token() -> str:
    return ad.raw_token({"alg": "none", "typ": "JWT", "kid": "k1"}, ad.claims(), b"")


def _none_variants() -> list[str]:
    tokens = [_none_token()]
    for alg in ("None", "NONE", "nOnE"):
        tokens.append(ad.raw_token({"alg": alg, "kid": "k1"}, ad.claims(), b""))
    tokens.append(_none_token().rsplit(".", 1)[0] + ".")  # bez podpisu, z kropką
    tokens.append(_none_token().rsplit(".", 1)[0])  # bez trzeciej części
    return tokens


@pytest.mark.parametrize("token", _none_variants())
def test_alg_none_rejected(client: ad.Api, token: str) -> None:
    assert_401(client.get("/v1/me", headers=ad.bearer(token)))


@pytest.mark.parametrize(
    "secret",
    [
        KEYS.public_raw(),
        KEYS.public_pem(),
        json.dumps(KEYS.jwk()).encode(),
        KEYS.jwk()["x"].encode(),
    ],
    ids=["raw", "pem", "jwk", "x"],
)
@pytest.mark.parametrize("alg", ["HS256", "HS384", "HS512"])
def test_hmac_signed_with_public_key_rejected(client: ad.Api, secret: bytes, alg: str) -> None:
    token = ad.hs256_with(secret)
    if alg != "HS256":
        head, payload, sig = token.split(".")
        header = json.loads(base64url_decode(head))
        header["alg"] = alg
        token = ".".join([ad.b64(json.dumps(header).encode()), payload, sig])
    assert_401(client.get("/v1/me", headers=ad.bearer(token)))


@pytest.mark.parametrize(
    "extra",
    [
        {"aud": "goatcash-web"},
        {"aud": ["goatcash-api", "inna-usluga"]},
        {"aud": None},
        {"iss": "https://evil.example"},
        {"iss": "https://app.goatcash.app/"},
        {"iss": None},
        {"exp": ad.NOW - 31},
        {"exp": None},
        {"exp": "9999999999"},
        {"exp": True},
        {"nbf": ad.NOW + 31},
        {"nbf": "0"},
        {"iat": ad.NOW + 31},
        {"iat": None},
        {"sub": None},
        {"sub": ""},
        {"sub": 12345},
        {"sub": "x" * 65},
        {"exp": ad.NOW + 15 * 60 + 31},  # dłużej niż 15 min od iat (recenzja B, ustalenie 10)
        {"iat": ad.NOW - 3600, "exp": ad.NOW + 600},
    ],
    ids=lambda e: ",".join(f"{k}={str(v)[:12]}" for k, v in e.items()),
)
def test_bad_claims_rejected(client: ad.Api, extra: dict[str, Any]) -> None:
    assert_401(client.get("/v1/me", headers=ad.bearer(ad.token(KEYS, **extra))))


def test_expiry_and_nbf_within_leeway_accepted(client: ad.Api) -> None:
    extras: list[dict[str, Any]] = [
        {"exp": ad.NOW - 29},
        {"nbf": ad.NOW + 29},
        {"iat": ad.NOW + 29},
        {"exp": ad.NOW + 15 * 60 + 30},
    ]
    for extra in extras:
        r = client.get("/v1/me", headers=ad.bearer(ad.token(KEYS, **extra)))
        assert r.status_code == 200, (extra, r.text)


def test_unknown_kid_rejected(client: ad.Api) -> None:
    assert_401(client.get("/v1/me", headers=ad.bearer(ad.token(ad.Keys("nieznany")))))


def test_missing_kid_rejected(client: ad.Api) -> None:
    token = jwt.encode(ad.claims(), KEYS.private, algorithm="EdDSA")
    assert_401(client.get("/v1/me", headers=ad.bearer(token)))


def test_same_kid_other_key_rejected(client: ad.Api) -> None:
    assert_401(client.get("/v1/me", headers=ad.bearer(ad.token(OTHER))))


def test_other_asymmetric_algorithms_rejected(client: ad.Api) -> None:
    rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ec_key = ec.generate_private_key(ec.SECP256R1())
    for alg, key in (("RS256", rsa_key), ("PS256", rsa_key), ("ES256", ec_key)):
        token = jwt.encode(ad.claims(), key, algorithm=alg, headers={"kid": "k1"})
        assert_401(client.get("/v1/me", headers=ad.bearer(token)))


@pytest.mark.parametrize(
    "header",
    ["Basic dXNlcjpwYXNz", "Bearer", "Bearer ", "Token abc", "bearer x.y.z", "Bearer a.b"],
)
def test_malformed_authorization_header_rejected(client: ad.Api, header: str) -> None:
    assert_401(client.get("/v1/me", headers={"Authorization": header}))


def test_oversized_token_rejected(client: ad.Api) -> None:
    token = ad.token(KEYS, pad="x" * 5000)
    assert_401(client.get("/v1/me", headers=ad.bearer(token)))


@settings(max_examples=150, deadline=None)
@given(position=st.integers(min_value=0), char=st.integers(min_value=0x21, max_value=0x7E))
def test_any_tampered_byte_is_rejected(position: int, char: int) -> None:
    """Zmiana dowolnego znaku poprawnego tokena (na drukowalny znak ASCII, jak w nagłówku
    HTTP): 401, nigdy 500; 200 tylko gdy po dekodowaniu base64url token jest ten sam."""
    good = ad.token(KEYS)
    raw = bytearray(good.encode())
    i = position % len(raw)
    if raw[i] == char:
        return
    raw[i] = char
    tampered = raw.decode()
    client = ad.Api(ad.app(ad.JwksSource([KEYS])))
    r = client.get("/v1/me", headers=ad.bearer(tampered))
    # Podpis obejmuje tekst nagłówka i ładunku, więc każda zmiana w nich daje 401. Tylko
    # w podpisie base64url ma bity „luzu” w ostatnim znaku: zmiana może nie zmienić bajtów
    # podpisu (recenzja B, ustalenie 1: wcześniej wyrocznia dekodowała też nagłówek i ładunek).
    # Takiej niekanonicznej postaci tych samych bajtów PyJWT (od 2.15) nie przyjmuje (ścisłe
    # base64url), więc dla niej 200 albo 401 to obie odpowiedzi bezpieczne; wymóg „inne bajty
    # = 401” zostaje bez wyjątków (audyt 19.12.2026, A5: wcześniej test losowo padał na 401).
    same = i > good.rindex(".") and _decoded(tampered) == _decoded(good)
    allowed = {200, 401} if same else {401}
    assert r.status_code in allowed, (i, chr(char), r.status_code)


def _decoded(token: str) -> tuple[bytes, ...] | None:
    """Bajty części tokena; None, gdy część ma znak spoza alfabetu base64url (RFC 7515:
    weryfikator odrzuca np. `+` i `/`, a pobłażliwy dekoder czyta je jak `-` i `_`)."""
    parts = token.split(".")
    if any(re.fullmatch(r"[A-Za-z0-9_-]*", p) is None for p in parts):
        return None
    try:
        return tuple(bytes(base64url_decode(p)) for p in parts)
    except Exception:
        return None


# --- JWKS: cache, rotacja, awaria ----------------------------------------------------------


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def test_jwks_is_cached_and_refreshed_every_10_minutes() -> None:
    source = ad.JwksSource([KEYS])
    clock = Clock()
    v = Verifier(Jwks(source, clock), ad.ISSUER, now=lambda: ad.NOW)
    for _ in range(50):
        v.verify(ad.token(KEYS))
    assert source.calls == 1
    clock.t += 599
    v.verify(ad.token(KEYS))
    assert source.calls == 1
    clock.t += 1
    v.verify(ad.token(KEYS))
    assert source.calls == 2


def test_unknown_kid_refreshes_at_most_every_30_s_and_picks_up_rotation() -> None:
    source = ad.JwksSource([KEYS])
    clock = Clock()
    v = Verifier(Jwks(source, clock), ad.ISSUER, now=lambda: ad.NOW)
    v.verify(ad.token(KEYS))
    rotated = ad.Keys("k2")
    for _ in range(100):  # zalew nieznanym kid w ciągu 30 s: bez nowych pobrań
        with pytest.raises(InvalidTokenError):
            v.verify(ad.token(rotated))
    assert source.calls == 1
    source.keys.append(rotated)  # rotacja w `web`
    clock.t += 30
    assert v.verify(ad.token(rotated)) == Identity(ad.ALICE, ad.NOW, ad.NOW - 60)
    assert source.calls == 2


def test_jwks_down_without_cache_is_503_not_401() -> None:
    source = ad.JwksSource([KEYS], down=True)
    client = ad.Api(ad.app(source))
    r = client.get("/v1/me", headers=ad.bearer(ad.token(KEYS)))
    assert r.status_code == 503
    assert r.headers["retry-after"] == "30"


def test_jwks_down_with_cached_keys_keeps_working() -> None:
    source = ad.JwksSource([KEYS])
    clock = Clock()
    v = Verifier(Jwks(source, clock), ad.ISSUER, now=lambda: ad.NOW)
    v.verify(ad.token(KEYS))
    source.down = True
    clock.t += 3600
    assert v.verify(ad.token(KEYS)).user_id == ad.ALICE
    with pytest.raises(InvalidTokenError):
        v.verify(ad.token(ad.Keys("k9")))


def test_jwks_down_does_not_flood_web() -> None:
    source = ad.JwksSource([KEYS], down=True)
    clock = Clock()
    v = Verifier(Jwks(source, clock), ad.ISSUER, now=lambda: ad.NOW)
    for _ in range(20):
        with pytest.raises(JwksUnavailableError):
            v.verify(ad.token(KEYS))
    assert source.calls == 1


def test_jwks_ignores_private_keys_other_curves_and_garbage() -> None:
    private_jwk = {**KEYS.jwk(), "d": ad.b64(b"\x01" * 32), "kid": "priv"}
    doc = {
        "keys": [
            private_jwk,
            {"kty": "OKP", "crv": "X25519", "x": KEYS.jwk()["x"], "kid": "x25519"},
            {"kty": "RSA", "kid": "rsa", "n": "AQAB", "e": "AQAB"},
            {"kty": "OKP", "crv": "Ed25519", "x": "!!!", "kid": "zly"},
            {"kty": "OKP", "crv": "Ed25519", "x": KEYS.jwk()["x"]},
            "tekst",
            KEYS.jwk(),
        ]
    }
    assert set(parse_keys(doc)) == {"k1"}
    assert parse_keys({"keys": "nie lista"}) == {}
    assert parse_keys({}) == {}


@pytest.mark.parametrize(
    "sat",
    [
        (ad.NOW - 30 * 86400) * 1000,  # milisekundy z `getTime()` w JS (sesja sprzed 30 dni)
        ad.NOW + 31,  # z przyszłości
        1_700_000_000,  # przed 2026-01-01
        "1765000000",
        True,
    ],
    ids=["ms", "przyszlosc", "stare", "tekst", "bool"],
)
def test_bad_session_time_is_dropped(sat: object) -> None:
    """Zły `sat` nie unieważnia tokena, ale nie daje świeżości sesji (recenzja B, ustalenie 2)."""
    v = Verifier(Jwks(ad.JwksSource([KEYS])), ad.ISSUER, now=lambda: ad.NOW)
    assert v.verify(ad.token(KEYS, sat=sat)).session_at is None
    late = v.verify(ad.token(KEYS, iat=ad.NOW - 600, exp=ad.NOW + 200, sat=ad.NOW - 500))
    assert late.session_at is None
    assert v.verify(ad.token(KEYS, sat=ad.NOW - 60)).session_at == ad.NOW - 60


def test_empty_jwks_keeps_previous_keys() -> None:
    source = ad.JwksSource([KEYS])
    clock = Clock()
    v = Verifier(Jwks(source, clock), ad.ISSUER, now=lambda: ad.NOW)
    v.verify(ad.token(KEYS))
    source.keys.clear()  # `web` po restarcie bez kluczy (recenzja B, ustalenie 11)
    clock.t += 600
    assert v.verify(ad.token(KEYS)).user_id == ad.ALICE
    assert source.calls == 2


def test_empty_jwks_without_cache_is_503() -> None:
    client = ad.Api(ad.app(ad.JwksSource([])))
    assert client.get("/v1/me", headers=ad.bearer(ad.token(KEYS))).status_code == 503


def test_slow_jwks_does_not_block_known_keys() -> None:
    """Pobranie JWKS poza blokadą kluczy: token ze znanym `kid` przechodzi, gdy inny wątek
    czeka na wolny `web` (recenzja B, ustalenie 9)."""
    release = threading.Event()
    started = threading.Event()
    calls = {"n": 0}

    def fetch() -> dict[str, Any]:
        calls["n"] += 1
        if calls["n"] == 2:
            started.set()
            release.wait(5)
        return {"keys": [KEYS.jwk()]}

    clock = Clock()
    v = Verifier(Jwks(fetch, clock), ad.ISSUER, now=lambda: ad.NOW)
    v.verify(ad.token(KEYS))
    clock.t += 30
    slow = threading.Thread(target=lambda: _ignore(v, ad.token(ad.Keys("k7"))))
    slow.start()
    assert started.wait(5)
    t0 = time.monotonic()
    assert v.verify(ad.token(KEYS)).user_id == ad.ALICE
    assert time.monotonic() - t0 < 1
    release.set()
    slow.join(5)


def _ignore(v: Verifier, token: str) -> None:
    with contextlib.suppress(InvalidTokenError):
        v.verify(token)


def test_login_not_configured_is_503() -> None:
    client = ad.Api(ad.app(None))
    for path in ("/v1/me", "/v1/me/watchlist", "/v1/me/strategies"):
        r = client.get(path, headers=ad.bearer(ad.token(KEYS)))
        assert r.status_code == 503, path
        assert r.json()["detail"] == "Logowanie nie jest skonfigurowane."
