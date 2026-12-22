"""Bot Telegrama alertów (E13-4): powiązanie konta jednorazowym kodem i komendy (bez sieci).

- `/start <kod>`: tylko ważny, nieużyty kod wiąże czat; odpowiedź nie mówi, czy kod istniał;
  najwyżej 5 prób na czat w godzinie (zgadywanie kodu);
- tylko czaty prywatne; przesunięcie aktualizacji po każdej (błąd jednej nie zatrzymuje kolejki);
- token bota poza błędami.
"""

from __future__ import annotations

import io
import json
import urllib.error
from dataclasses import dataclass, field
from typing import Any

import pytest

from goatcash.alerts._impl.telegram import LinkResult  # pyright: ignore[reportPrivateUsage]
from goatcash.alerts.api import PermanentError, TelegramBot, TransientError, code_hash

TOKEN = "123456:" + "C" * 35
NOW = 1_766_000_000_000
CODE = "K7Q2XZ9M"


@dataclass
class FakeLinks:
    codes: dict[str, str] = field(default_factory=lambda: {code_hash(CODE): "u1"})
    used: set[str] = field(default_factory=set[str])
    chats: dict[str, str] = field(default_factory=dict[str, str])
    offset: int = 0

    def telegram_offset(self) -> int:
        return self.offset

    def save_telegram_offset(self, offset: int) -> None:
        self.offset = offset

    full: bool = False

    def link_telegram(self, code_hash: str, chat_id: str, now_ms: int) -> LinkResult:
        if code_hash in self.used or code_hash not in self.codes:
            return "invalid"
        self.used.add(code_hash)
        if self.full:
            return "full"
        self.chats[chat_id] = self.codes[code_hash]
        return "linked"

    def chat_user(self, chat_id: str) -> str | None:
        return self.chats.get(chat_id)

    def rule_count(self, user_id: str) -> int:
        return 3

    def watchlist(self, user_id: str) -> list[str]:
        return ["BTC", "ETH"]

    def unlink_telegram(self, chat_id: str) -> bool:
        return self.chats.pop(chat_id, None) is not None


def test_link_with_code_once_and_commands() -> None:
    links = FakeLinks()
    bot = TelegramBot(TOKEN, links)
    assert "nie jest połączony" in bot.handle("42", "/alerts", NOW)
    assert bot.handle("42", f"/start {CODE.lower()}", NOW).startswith("Połączono")
    assert links.chats == {"42": "u1"}
    assert "nieważny" in bot.handle("43", f"/start {CODE}", NOW)  # kod jednorazowy
    assert bot.handle("42", "/alerts", NOW) == "Aktywne reguły alertów: 3."
    assert bot.handle("42", "/watch@GoatCashBot", NOW) == "Watchlista: BTC, ETH"
    assert "Wyłączono" in bot.handle("42", "/stop", NOW)
    assert links.chats == {}
    assert "Komendy" in bot.handle("42", "co tam", NOW)


def test_link_reply_warns_and_full_account() -> None:
    links = FakeLinks()
    reply = TelegramBot(TOKEN, links).handle("42", f"/start {CODE}", NOW)
    assert "/stop" in reply  # kto kliknął cudzy link, wie, jak odpiąć (recenzja PR 2, W5)
    full = FakeLinks(full=True)
    assert "najwięcej kanałów" in TelegramBot(TOKEN, full).handle("42", f"/start {CODE}", NOW)
    assert full.chats == {}


def test_code_guessing_is_limited_per_chat() -> None:
    links = FakeLinks()
    bot = TelegramBot(TOKEN, links)
    for i in range(5):
        assert "nieważny" in bot.handle("7", f"/start ZZZZZZZ{i}", NOW + i)
    assert "Za dużo prób" in bot.handle("7", f"/start {CODE}", NOW + 10)
    assert links.chats == {}  # nawet dobry kod po limicie nie przechodzi
    assert bot.handle("7", f"/start {CODE}", NOW + 3_600_001).startswith("Połączono")
    assert "nieważny" in bot.handle("8", "/start ../../etc", NOW)  # zły format: bez zapytania


class Resp(io.BytesIO):
    def __enter__(self) -> Resp:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def test_poll_private_only_and_offset_advances() -> None:
    links = FakeLinks()
    sent: list[dict[str, Any]] = []
    updates = [
        {
            "update_id": 10,
            "message": {"chat": {"id": 42, "type": "private"}, "text": f"/start {CODE}"},
        },
        {
            "update_id": 11,
            "message": {"chat": {"id": -5, "type": "group"}, "text": f"/start {CODE}"},
        },
        {"update_id": 12, "message": {"chat": {"id": 43, "type": "private"}}},
    ]

    def opener(req: Any, timeout: float) -> Resp:
        body = json.loads(req.data)
        if req.full_url.endswith("/getUpdates"):
            assert body["offset"] == 0
            return Resp(json.dumps({"ok": True, "result": updates}).encode())
        sent.append(body)
        return Resp(b'{"ok": true, "result": {}}')

    bot = TelegramBot(TOKEN, links, opener=opener)
    assert bot.poll(NOW) == 1
    assert links.offset == 13
    assert [m["chat_id"] for m in sent] == ["42"]
    assert links.chats == {"42": "u1"}


def test_errors_without_token() -> None:
    def down(req: Any, timeout: float) -> Any:
        raise urllib.error.HTTPError(req.full_url, 409, "Conflict", {}, None)  # type: ignore[arg-type]

    with pytest.raises(PermanentError) as exc:
        TelegramBot(TOKEN, FakeLinks(), opener=down).poll(NOW)
    assert "123456" not in str(exc.value)

    def busy(req: Any, timeout: float) -> Any:
        raise urllib.error.HTTPError(req.full_url, 502, "x", {}, None)  # type: ignore[arg-type]

    with pytest.raises(TransientError):
        TelegramBot(TOKEN, FakeLinks(), opener=busy).poll(NOW)


def test_store_error_on_one_update_does_not_block_queue() -> None:
    class Broken(FakeLinks):
        def chat_user(self, chat_id: str) -> str | None:
            raise RuntimeError("baza")

    links = Broken()
    updates = [
        {"update_id": 5, "message": {"chat": {"id": 1, "type": "private"}, "text": "/alerts"}},
        {"update_id": 6, "message": {"chat": {"id": 2, "type": "private"}, "text": "/watch"}},
    ]

    def opener(req: Any, timeout: float) -> Resp:
        if req.full_url.endswith("/getUpdates"):
            return Resp(json.dumps({"ok": True, "result": updates}).encode())
        return Resp(b'{"ok": true, "result": {}}')

    assert TelegramBot(TOKEN, links, opener=opener).poll(NOW) == 0
    assert links.offset == 7  # recenzja PR 2, U2: kolejka idzie dalej
