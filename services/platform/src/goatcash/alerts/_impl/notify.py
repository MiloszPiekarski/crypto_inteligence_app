"""Powiadomienia o sygnałach na Telegram i poranny brief (ADR-0011, E19c, pkt 3; krok S5).

- Treść z silnika sygnałów (deterministyczna, bez modelu językowego; „kup / sprzedaj” tylko
  z sygnału, ADR-0011 pkt 5): nowy sygnał (plan), wejście, cel, stop, koniec czasu,
  unieważnienie; brief dnia: sygnały aktywne i otwarte oraz wynik dziennika.
- Kolejka `notifications` (migracja 0011): `enqueue` zapisuje treść pod kluczem zdarzenia
  (ON CONFLICT DO NOTHING: podwójne zdarzenie = jeden wiersz), `deliver` przejmuje wiersz
  przed wysłaniem (najwyżej raz) i zapisuje wynik.
- Wysyłka: Bot API Telegrama (`sendMessage`), token i chat id ze zmiennych
  `GOATCASH_TELEGRAM_BOT_TOKEN` i `GOATCASH_TELEGRAM_CHAT_ID` (SOPS, sekcja `telegram`); bez
  nich kolejka się zapełnia, ale nic nie wychodzi. Token nie trafia do logów ani błędów.
"""

from __future__ import annotations

import json
import math
import os
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

import psycopg

from goatcash.signals.api import StoredSignal

DISCLAIMER = "To nie jest porada inwestycyjna."
TOKEN_ENV = "GOATCASH_TELEGRAM_BOT_TOKEN"  # noqa: S105 (nazwa zmiennej, nie wartość)
CHAT_ENV = "GOATCASH_TELEGRAM_CHAT_ID"
BRIEF_HOUR_UTC = 6
TIMEOUT_S = 10
MAX_BODY = 4000


def _cena(x: float | None) -> str:
    if x is None or not math.isfinite(x):
        return "—"
    digits = 2 if x >= 1 else 6
    return f"{x:,.{digits}f}".replace(",", " ").replace(".", ",")


def _czas(ms: int | None) -> str:
    if ms is None:
        return "—"
    return datetime.fromtimestamp(ms / 1000, UTC).strftime("%d.%m %H:%M UTC")


def _proc(x: float) -> str:
    return f"{100 * x:+.1f}%".replace(".", ",")


def _stan(s: StoredSignal) -> str:
    return "czeka na wejście" if s.status == "active" else "otwarty"


def _czynnosc(s: StoredSignal) -> str:
    return "KUP" if s.side == "long" else "SPRZEDAJ"


def signal_message(s: StoredSignal) -> str:
    """Treść powiadomienia o stanie sygnału (nowy, wejście, zamknięcie, unieważnienie)."""
    para = f"{s.asset}/{s.quote}"
    if s.status == "active":
        pewnosc = round(100 * s.confidence)
        strefa = f"{_cena(s.entry_low)}–{_cena(s.entry_high)}"
        body = (
            f"{_czynnosc(s)} {para} (sygnał {s.signal_type}, pewność {pewnosc}%)\n"
            f"Wejście: {strefa} do {_czas(s.entry_valid_until_ms)}\n"
            f"Stop: {_cena(s.stop)}\nCel: {_cena(s.target1)} (dalszy {_cena(s.target2)})\n"
            f"Zamknij najpóźniej: {_czas(s.close_by_ms)}"
        )
    elif s.status == "open":
        body = (
            f"{para}: wejście po {_cena(s.entry_price)} ({_czas(s.entry_ms)}). "
            f"Stop {_cena(s.stop)}, cel {_cena(s.target1)}."
        )
    elif s.status == "invalidated":
        body = (
            f"{para}: sygnał {_czynnosc(s).lower()} unieważniony, cena nie weszła w strefę wejścia."
        )
    else:
        powod = {"closed_tp": "na celu", "closed_sl": "na stopie", "closed_time": "po czasie"}[
            s.status
        ]
        wynik = "" if s.net is None else f", wynik po kosztach {_proc(math.exp(s.net) - 1)}"
        body = f"{para}: pozycja zamknięta {powod} po {_cena(s.exit_price)}{wynik}."
    return f"{body}\n{DISCLAIMER}"


def brief_message(
    day: str, current: Sequence[StoredSignal], settled: Sequence[StoredSignal]
) -> str:
    """Poranny brief: sygnały teraz i wynik dziennika (tylko liczby z Ledgera sygnałów)."""
    lines = [f"GoatCash, brief {day}"]
    if current:
        lines.append(f"Sygnały teraz: {len(current)}")
        lines += [
            f"- {_czynnosc(s)} {s.asset} ({_stan(s)}), stop {_cena(s.stop)}, cel {_cena(s.target1)}"
            for s in current[:10]
        ]
    else:
        lines.append("Brak sygnału: żaden typ nie ma teraz przewagi z pewnością co najmniej 60%.")
    nets = [s.net for s in settled if s.net is not None]
    if nets:
        hits = sum(1 for s in settled if s.status == "closed_tp")
        lines.append(
            f"Dziennik: {len(nets)} rozliczonych, trafione {round(100 * hits / len(nets))}%, "
            f"suma po kosztach {_proc(math.exp(sum(nets)) - 1)}"
        )
    lines.append(DISCLAIMER)
    return "\n".join(lines)


@dataclass(frozen=True, slots=True)
class Pending:
    notification_id: int
    body: str


class NotificationStore(Protocol):
    def enqueue(self, event_key: str, body: str) -> bool: ...
    def claim(self, limit: int) -> list[Pending]: ...
    def finish(self, notification_id: int, error: str | None) -> None: ...


class InMemoryNotificationStore:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}

    def enqueue(self, event_key: str, body: str) -> bool:
        if event_key in self.rows:
            return False
        self.rows[event_key] = {
            "id": len(self.rows) + 1,
            "body": body,
            "claimed": False,
            "sent": False,
            "error": None,
        }
        return True

    def claim(self, limit: int) -> list[Pending]:
        out: list[Pending] = []
        for r in self.rows.values():
            if not r["claimed"] and len(out) < limit:
                r["claimed"] = True
                out.append(Pending(r["id"], r["body"]))
        return out

    def finish(self, notification_id: int, error: str | None) -> None:
        for r in self.rows.values():
            if r["id"] == notification_id:
                r["sent"] = error is None
                r["error"] = error


class PostgresNotificationStore:
    """Konto `goatcash_worker`: INSERT (klucz, kanał, treść), UPDATE przejęcia i wyniku."""

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._connect = connect
        self._conn: psycopg.Connection[Any] | None = None

    def _c(self) -> psycopg.Connection[Any]:
        if self._conn is None or self._conn.closed:
            self._conn = self._connect()
            self._conn.autocommit = True
        return self._conn

    def enqueue(self, event_key: str, body: str) -> bool:
        row = (
            self._c()
            .execute(
                "INSERT INTO notifications (event_key, channel, body) VALUES (%s, 'telegram', %s) "
                "ON CONFLICT (event_key) DO NOTHING RETURNING notification_id",
                (event_key, body[:MAX_BODY]),
            )
            .fetchone()
        )
        return row is not None

    def claim(self, limit: int) -> list[Pending]:
        rows = (
            self._c()
            .execute(
                "UPDATE notifications SET claimed_at = now() WHERE notification_id IN ("
                "SELECT notification_id FROM notifications WHERE claimed_at IS NULL "
                "ORDER BY created_at LIMIT %s FOR UPDATE SKIP LOCKED) "
                "RETURNING notification_id, body",
                (limit,),
            )
            .fetchall()
        )
        return [Pending(int(r[0]), str(r[1])) for r in rows]

    def finish(self, notification_id: int, error: str | None) -> None:
        self._c().execute(
            "UPDATE notifications SET sent_at = CASE WHEN %(err)s::text IS NULL THEN now() END, "
            "error = %(err)s WHERE notification_id = %(id)s",
            {"err": None if error is None else error[:500], "id": notification_id},
        )

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()


Sender = Callable[[str], None]


def telegram_sender(token: str, chat_id: str, *, opener: Any = None) -> Sender:
    """Wysyłka `sendMessage`; błąd bez tokenu w treści (adres zapytania zawiera token)."""
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    open_ = opener if opener is not None else urllib.request.urlopen

    def send(text: str) -> None:
        data = json.dumps({"chat_id": chat_id, "text": text, "disable_web_page_preview": True})
        req = urllib.request.Request(
            url, data=data.encode(), headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            with open_(req, timeout=TIMEOUT_S) as resp:
                body = json.loads(resp.read().decode() or "{}")
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"Telegram: HTTP {exc.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Telegram: brak połączenia ({type(exc).__name__})") from None
        if not body.get("ok"):
            raise RuntimeError(f"Telegram: odpowiedź bez ok (kod {body.get('error_code')})")

    return send


def sender_from_env(environ: dict[str, str] | None = None) -> Sender | None:
    env = environ if environ is not None else dict(os.environ)
    token, chat = env.get(TOKEN_ENV, ""), env.get(CHAT_ENV, "")
    if not token or not chat:
        return None
    return telegram_sender(token, chat)


def deliver(store: NotificationStore, send: Sender | None, *, limit: int = 20) -> tuple[int, int]:
    """Wysyła oczekujące (najwyżej raz każde); zwraca (wysłane, błędy). Bez nadawcy nic."""
    if send is None:
        return 0, 0
    ok = err = 0
    for p in store.claim(limit):
        try:
            send(p.body)
        except Exception as exc:  # błąd jednego nie zatrzymuje kolejnych
            store.finish(p.notification_id, f"{type(exc).__name__}: {exc}")
            err += 1
        else:
            store.finish(p.notification_id, None)
            ok += 1
    return ok, err


def enqueue_signals(store: NotificationStore, signals: Sequence[StoredSignal]) -> int:
    """Powiadomienie na każdy (sygnał, status); powtórzenie zdarzenia nic nie dodaje."""
    return sum(
        store.enqueue(f"signal:{s.public_id}:{s.status}", signal_message(s)) for s in signals
    )


def enqueue_brief(
    store: NotificationStore,
    now_ms: int,
    current: Sequence[StoredSignal],
    settled: Sequence[StoredSignal],
) -> bool:
    """Brief raz dziennie od `BRIEF_HOUR_UTC` (klucz z datą UTC)."""
    now = datetime.fromtimestamp(now_ms / 1000, UTC)
    if now.hour < BRIEF_HOUR_UTC:
        return False
    day = now.strftime("%Y-%m-%d")
    return store.enqueue(f"brief:{day}", brief_message(day, current, settled))
