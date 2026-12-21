"""Bot Telegrama alertów: powiązanie konta kodem i komendy (roadmapa E13, zakres 4; E13-4).

Worker odbiera aktualizacje Bot API (`getUpdates` z przesunięciem zapisanym w `alert_cursor`,
bez webhooka) i obsługuje wiadomości prywatne:

- `/start <kod>`: jednorazowy kod z panelu (ważny 10 min, w bazie tylko skrót SHA-256) wiąże
  czat z kontem: kanał `telegram` zweryfikowany (albo ponownie włączony); kod zużyty;
- `/alerts`: liczba aktywnych reguł konta i stan kanału; `/watch`: watchlista konta;
- `/stop`: wyłącza kanał tego czatu (`disabled_reason = 'wypisany'`);
- inne: krótka pomoc. Komendy `/token` i `/dev` (strona tokenu, deweloper) należą do skanera
  Solana (E18-3) i dochodzą w rozmowie 11.

Ochrona: tylko czaty prywatne (`chat.type = private`); najwyżej `MAX_TRIES` prób kodu na czat
w godzinie (zgadywanie kodu z 31^8 możliwości); odpowiedź nie mówi, czy kod istniał. Token bota
nie trafia do błędów (adres z tokenem tylko w żądaniu, błędy jak w `channels.py`).
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, cast

from goatcash.alerts._impl.channels import TIMEOUT_S, default_opener
from goatcash.alerts._impl.delivery import PermanentError, TransientError

log = logging.getLogger("goatcash.alerts.telegram")
MAX_TRIES = 5
TRY_WINDOW_MS = 3_600_000
MAX_TRACKED_CHATS = 10_000
CODE_RE = re.compile(r"^[A-Z0-9]{8}$")
HELP = (
    "GoatCash: alerty rynku. Połącz konto w panelu (Alerty → Telegram) i wyślij tu "
    "/start <kod>. Komendy: /alerts, /watch, /stop."
)
Opener = Callable[..., Any]


def code_hash(code: str) -> str:
    return hashlib.sha256(code.strip().upper().encode()).hexdigest()


LinkResult = Literal["linked", "full", "invalid"]


class LinkStore(Protocol):
    def telegram_offset(self) -> int: ...
    def save_telegram_offset(self, offset: int) -> None: ...
    def link_telegram(self, code_hash: str, chat_id: str, now_ms: int) -> LinkResult:
        """Zużywa ważny kod i wiąże czat z kontem: `linked`, `full` (limit kanałów konta)
        albo `invalid` (kod nieważny, zużyty albo wygasły)."""
        ...

    def chat_user(self, chat_id: str) -> str | None: ...
    def rule_count(self, user_id: str) -> int: ...
    def watchlist(self, user_id: str) -> list[str]: ...
    def unlink_telegram(self, chat_id: str) -> bool: ...


@dataclass
class TelegramBot:
    token: str
    store: LinkStore
    opener: Opener = default_opener
    tries: dict[str, list[int]] = field(default_factory=dict[str, list[int]])

    def _call(self, method: str, payload: Mapping[str, Any]) -> Any:
        url = f"https://api.telegram.org/bot{self.token}/{method}"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with self.opener(req, timeout=TIMEOUT_S) as resp:
                body = json.loads(resp.read(1_048_576).decode() or "{}")
        except urllib.error.HTTPError as exc:
            kind = TransientError if exc.code in (429, 500, 502, 503, 504) else PermanentError
            raise kind(f"Telegram {method}: HTTP {exc.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise TransientError(
                f"Telegram {method}: brak połączenia ({type(exc).__name__})"
            ) from None
        except Exception:
            raise PermanentError(f"Telegram {method}: błąd żądania") from None
        if not isinstance(body, dict) or not cast(dict[str, Any], body).get("ok"):
            raise PermanentError(f"Telegram {method}: odpowiedź bez ok")
        return cast(dict[str, Any], body).get("result")

    def _reply(self, chat_id: str, text: str) -> None:
        self._call("sendMessage", {"chat_id": chat_id, "text": text})

    def _limited(self, chat_id: str, now_ms: int) -> bool:
        if len(self.tries) > MAX_TRACKED_CHATS:  # stare wpisy znikają (recenzja PR 2, U2)
            self.tries = {
                c: ts for c, ts in self.tries.items() if ts and now_ms - ts[-1] < TRY_WINDOW_MS
            }
        recent = [t for t in self.tries.get(chat_id, []) if now_ms - t < TRY_WINDOW_MS]
        self.tries[chat_id] = recent
        if len(recent) >= MAX_TRIES:
            return True
        recent.append(now_ms)
        return False

    def handle(self, chat_id: str, text: str, now_ms: int) -> str:  # noqa: PLR0911 (komendy)
        """Odpowiedź na wiadomość (czysta poza magazynem; testy bez sieci)."""
        parts = text.strip().split()
        cmd = parts[0].split("@")[0].lower() if parts else ""
        if cmd == "/start" and len(parts) == 2:  # noqa: PLR2004 (komenda i kod)
            if self._limited(chat_id, now_ms):
                return "Za dużo prób kodu. Spróbuj za godzinę."
            code = parts[1].upper()
            result = (
                self.store.link_telegram(code_hash(code), chat_id, now_ms)
                if CODE_RE.match(code)
                else "invalid"
            )
            if result == "full":
                return "Konto ma już najwięcej kanałów powiadomień. Usuń któryś w panelu."
            if result != "linked":
                return "Kod nieważny albo wygasł. Wygeneruj nowy w panelu (Alerty → Telegram)."
            # recenzja PR 2, W5: kto kliknął cudzy link, wie, że to nie jego powiązanie
            return (
                "Połączono z kontem GoatCash, na którym wygenerowano ten kod. Alerty tego konta "
                "będą przychodzić na ten czat. Jeśli to nie Twoje konto, wyślij /stop."
            )
        user = self.store.chat_user(chat_id)
        if cmd in ("/alerts", "/watch", "/stop") and user is None:
            return "Ten czat nie jest połączony z kontem. " + HELP
        if cmd == "/alerts" and user is not None:
            return f"Aktywne reguły alertów: {self.store.rule_count(user)}."
        if cmd == "/watch" and user is not None:
            wl = self.store.watchlist(user)
            return "Watchlista: " + (", ".join(wl[:50]) if wl else "pusta")
        if cmd == "/stop":
            self.store.unlink_telegram(chat_id)
            return "Wyłączono alerty na tym czacie. Włączysz je ponownie w panelu."
        return HELP

    def poll(self, now_ms: int | None = None, *, limit: int = 50) -> int:
        """Jedno pobranie aktualizacji (bez czekania: timeout 0); zwraca liczbę obsłużonych."""
        offset = self.store.telegram_offset()
        updates = self._call(
            "getUpdates",
            {"offset": offset, "limit": limit, "timeout": 0, "allowed_updates": ["message"]},
        )
        handled = 0
        for u in cast(Sequence[Any], updates or []):
            if not isinstance(u, dict):
                continue
            upd = cast(dict[str, Any], u)
            update_id = int(upd.get("update_id", 0))
            msg = cast(dict[str, Any], upd.get("message") or {})
            chat = cast(dict[str, Any], msg.get("chat") or {})
            text = msg.get("text")
            if chat.get("type") == "private" and isinstance(text, str) and "id" in chat:
                chat_id = str(chat["id"])
                now = now_ms if now_ms is not None else int(time.time() * 1000)
                try:
                    self._reply(chat_id, self.handle(chat_id, text[:200], now))
                    handled += 1
                except (TransientError, PermanentError) as exc:
                    log.warning("telegram: odpowiedź nie wyszła (%s)", exc)
                except Exception:
                    # błąd bazy przy jednej aktualizacji nie blokuje kolejki (recenzja PR 2, U2)
                    log.exception("telegram: aktualizacja %s pominięta", update_id)
            # przesunięcie po każdej aktualizacji: błąd jednej nie zatrzymuje kolejki
            self.store.save_telegram_offset(update_id + 1)
        return handled
