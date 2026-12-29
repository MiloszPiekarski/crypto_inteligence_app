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

from goatcash.brain.api import (
    AlreadyWaitingError,
    RequestKind,
    SearchBusyError,
    Show,
    TooOftenError,
    UnreadableEntryError,
    unreadable,
)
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


DAY = 86_400_000


class Journal(Desk):
    def decisions(
        self, from_ms: int, to_ms: int, show: Show, symbol: str | None, before: int | None
    ) -> dict[str, Any]:
        if self.error:
            raise self.error
        return super().decisions(from_ms, to_ms, show, symbol, before)


def test_journal_passes_the_question_on_and_covers_one_day() -> None:
    desk = Journal()
    api, _ = client(desk)
    url = "/v1/admin/brain/decisions"
    got = api.get(
        f"{url}?from_ms=5&to_ms={DAY + 5}&show=all&symbol=ETH-USDT&before=9", headers=ROOT
    )
    assert (got.status_code, got.json()) == (200, {"entries": [], "next": None})
    assert got.headers["cache-control"] == "no-store"
    assert desk.searched == [(5, DAY + 5, "all", "ETH-USDT", 9)]
    for bad, code in (
        (f"from_ms=0&to_ms={DAY + 3_600_001}", 400),
        ("from_ms=5&to_ms=5", 400),
        ("from_ms=5", 422),
        ("from_ms=0&to_ms=5&symbol=ETH%25", 422),
        ("from_ms=0&to_ms=5&show=signals", 422),
        ("from_ms=0&to_ms=5&before=0", 422),
    ):
        assert api.get(f"{url}?{bad}", headers=ROOT).status_code == code, bad
    assert len(desk.searched) == 1


def test_journal_refusals_are_plain(caplog: pytest.LogCaptureFixture) -> None:
    api, _ = client(Journal(psycopg.OperationalError("host=tajny")))
    got = api.get("/v1/admin/brain/decisions?from_ms=0&to_ms=5", headers=ROOT)
    assert got.status_code == 503
    assert "tajny" not in got.text + caplog.text
    api, _ = client(Journal(SearchBusyError()))
    busy = api.get("/v1/admin/brain/decisions?from_ms=0&to_ms=5", headers=ROOT)
    assert (busy.status_code, "jeszcze trwa" in busy.text) == (503, True)
    api, _ = client(Desk())
    assert api.get("/v1/admin/brain/decisions/7", headers=ROOT).status_code == 404
    assert api.get("/v1/admin/brain/decisions/0", headers=ROOT).status_code == 422


def test_one_odd_entry_is_one_row_and_not_an_outage() -> None:
    good = unreadable(8, 1_000) | {"kind": "stop"}
    odd = unreadable(7, 1_000) | {"kind": "nowy rodzaj"}

    class Odd(Desk):
        def decisions(self, *_: Any) -> dict[str, Any]:  # pyright: ignore[reportIncompatibleMethodOverride]
            return {"entries": [good, odd], "next": None}

        def decision(self, seq: int) -> dict[str, Any] | None:
            if seq == 7:
                return {"seq": 7, "replay": "nowe słowo"}
            raise UnreadableEntryError("wpis tajny")

    api, _ = client(Odd())
    got = api.get("/v1/admin/brain/decisions?from_ms=0&to_ms=5", headers=ROOT)
    rows = [(e["seq"], e["kind"]) for e in got.json()["entries"]]
    assert rows == [(8, "stop"), (7, "unreadable")]
    for seq in (7, 9):
        one = api.get(f"/v1/admin/brain/decisions/{seq}", headers=ROOT)
        assert one.status_code == 422
        assert "nie da się odczytać" in one.text
        assert "tajny" not in one.text


def test_week_passes_the_number_on_and_refuses_plainly(caplog: pytest.LogCaptureFixture) -> None:
    desk = Desk()
    api, _ = client(desk)
    url = "/v1/admin/brain/week"
    got = api.get(f"{url}?back=3", headers=ROOT)
    assert (got.status_code, got.json()["weeks_ago"]) == (200, 3)
    assert got.headers["cache-control"] == "no-store"
    assert api.get(url, headers=ROOT).status_code == 200
    assert desk.weeks == [3, 0]
    for bad in ("-1", "521", "x"):
        assert api.get(f"{url}?back={bad}", headers=ROOT).status_code == 422, bad

    class Down(Desk):
        def week(self, back: int) -> dict[str, Any]:
            if back:
                raise SearchBusyError
            raise psycopg.OperationalError("host=tajny")

    api, _ = client(Down())
    down, busy = api.get(url, headers=ROOT), api.get(f"{url}?back=1", headers=ROOT)
    assert (down.status_code, busy.status_code) == (503, 503)
    assert "jeszcze trwa" in busy.text
    assert "tajny" not in down.text + caplog.text
