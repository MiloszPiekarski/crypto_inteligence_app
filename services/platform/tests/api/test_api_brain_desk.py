"""Ekran Mózgu AI i prośby administratora (E21b, BA8). Dostęp zwykłych kont i słabego logowania
sprawdza `test_api_admin.py` na każdej operacji z tagiem `admin`; odczyt z prawdziwej bazy:
`tests/brain/test_screen_db.py`."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import auth_data as ad
import psycopg
import pytest
from test_api_account import KEYS

from goatcash.brain.api import AlreadyWaitingError, RequestKind, TooOftenError
from goatcash.http_api import brain_desk

ROOT = ad.bearer(ad.token(KEYS, ad.ADMIN, amr="totp"))
DESK, ASK = "/v1/admin/brain/desk", "/v1/admin/brain/requests"


class Desk(ad.FakeDesk):
    def __init__(self, error: Exception | None = None, **change: Any) -> None:
        super().__init__()
        self.error, self.change = error, change

    def read(self) -> dict[str, Any]:
        if self.error:
            raise self.error
        return super().read() | self.change

    def ask(self, kind: RequestKind, who: UUID) -> None:
        if self.error:
            raise self.error
        super().ask(kind, who)


def client(desk: Desk) -> tuple[ad.Api, UUID]:
    accounts = ad.store()
    ad.make_admin(accounts)
    public = accounts.profile(ad.ADMIN).public_id
    assert public is not None
    return ad.Api(ad.app(ad.JwksSource([KEYS]), accounts=accounts, desk=desk)), public


def test_desk_is_read_fresh_every_time() -> None:
    api, _ = client(Desk())
    got = api.get(DESK, headers=ROOT)
    assert got.status_code == 200
    assert got.headers["cache-control"] == "no-store"
    assert got.json()["status"] == "empty"


@pytest.mark.parametrize("kind", ["stop", "stop_flatten", "reduce_risk"])
def test_request_carries_the_public_id_only(kind: str) -> None:
    desk = Desk()
    api, public = client(desk)
    got = api.post(ASK, headers=ROOT, json={"kind": kind})
    assert (got.status_code, got.json()) == (202, {"saved": True})
    assert desk.asked == [(kind, public)]


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "restart"},
        {"kind": "resume"},
        {"kind": "stop", "portfolio": "real"},
        {"kind": "stop", "requested_by": "ktoś"},
        {},
    ],
)
def test_nothing_else_can_be_asked(body: dict[str, str]) -> None:
    desk = Desk()
    api, _ = client(desk)
    assert api.post(ASK, headers=ROOT, json=body).status_code == 422
    assert not desk.asked


@pytest.mark.parametrize(
    ("error", "code", "words"),
    [
        (AlreadyWaitingError(), 409, "już czeka"),
        (TooOftenError(), 409, "3 razy na dobę"),
        (psycopg.OperationalError("host=tajny"), 503, "niedostępny"),
    ],
)
def test_refusals_are_plain(error: Exception, code: int, words: str) -> None:
    api, _ = client(Desk(error))
    got = api.post(ASK, headers=ROOT, json={"kind": "stop"})
    assert got.status_code == code
    assert words in got.text
    assert "tajny" not in got.text


def test_broken_read_is_unavailable_not_half_a_screen(caplog: pytest.LogCaptureFixture) -> None:
    for desk in (Desk(psycopg.OperationalError("host=tajny")), Desk(status="dziwny")):
        api, _ = client(desk)
        got = api.get(DESK, headers=ROOT)
        assert got.status_code == 503
        assert "tajny" not in got.text + caplog.text


def test_without_an_address_the_screen_is_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOATCASH_DESK_DATABASE_URL", raising=False)
    assert brain_desk.desk_from_env() is None
    monkeypatch.setenv("GOATCASH_DESK_DATABASE_URL", "postgresql://goatcash_desk@postgres/x")
    assert brain_desk.desk_from_env() is not None
