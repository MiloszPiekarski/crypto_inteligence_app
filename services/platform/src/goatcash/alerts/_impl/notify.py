"""Powiadomienia o sygnałach na Telegram i poranny brief (ADR-0011, E19c, pkt 3; krok S5).

- Treść z silnika sygnałów (deterministyczna, bez modelu językowego; „kup / sprzedaj” tylko
  z sygnału, ADR-0011 pkt 5): nowy sygnał (plan), wejście, cel, stop, koniec czasu,
  unieważnienie; brief dnia: sygnały aktywne i otwarte oraz wynik dziennika.
- Kolejka `notifications` (migracja 0011): `enqueue` zapisuje treść pod kluczem zdarzenia
  z terminem ważności (ON CONFLICT DO NOTHING: podwójne zdarzenie = jeden wiersz), `deliver`
  przejmuje wiersz przed wysłaniem, przy błędzie przejściowym zwalnia go do ponowienia
  (najwyżej 5 prób), nieaktualnych nie wysyła. Gwarancja: najwyżej raz na zdarzenie poza
  rzadkim przypadkiem zerwanego połączenia po przyjęciu wiadomości przez Telegram (ponowienie
  może dać duplikat).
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

from goatcash.signals.api import CARRY_ENTER_WINDOW_MS, LedgerEntry, StoredCarry, StoredSignal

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
        if s.type_status != "potwierdzony":  # ADR-0011 pkt 4 (audyt D7)
            body += "\nTyp testowy: przewaga z historii, jeszcze bez potwierdzenia na żywo."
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
        # zamknięcie bez wcześniejszego powiadomienia o wejściu (np. po przerwie workera
        # wejście i wyjście w jednym kroku): wejście w treści zamknięcia (audyt D7)
        wejscie = (
            ""
            if s.entry_price is None
            else f" (wejście po {_cena(s.entry_price)}, {_czas(s.entry_ms)})"
        )
        body = f"{para}: pozycja zamknięta {powod} po {_cena(s.exit_price)}{wejscie}{wynik}."
    return f"{body}\n{DISCLAIMER}"


def brief_message(
    day: str,
    current: Sequence[StoredSignal],
    settled: Sequence[StoredSignal],
    *,
    enabled_types: int = 0,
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
        lines.append(
            "Brak sygnału: model nie widzi teraz żadnej waluty z pewnością co najmniej 60%."
            if enabled_types
            else "Brak sygnału: żaden typ sygnału nie ma potwierdzonej przewagi."
        )
    nets = [s.net for s in settled if s.net is not None]
    if nets:
        hits = sum(1 for s in settled if s.status == "closed_tp")
        mean = sum(nets) / len(nets)
        lines.append(
            f"Dziennik: {len(nets)} rozliczonych, trafione {round(100 * hits / len(nets))}%, "
            f"średnio na transakcję po kosztach {_proc(math.exp(mean) - 1)}"
        )
    lines.append(DISCLAIMER)
    return "\n".join(lines)


@dataclass(frozen=True, slots=True)
class Pending:
    notification_id: int
    body: str
    attempts: int = 0


class TransientSendError(RuntimeError):
    """Błąd przed potwierdzeniem dostarczenia (sieć, 429, 5xx): powiadomienie wraca do kolejki."""


MAX_ATTEMPTS = 5
CLOSED_TTL_MS = 24 * 3_600_000  # wynik zamkniętego sygnału ważny dobę
DAY_MS = 24 * 3_600_000


class NotificationStore(Protocol):
    def enqueue(self, event_key: str, body: str, expires_ms: int | None = None) -> bool: ...
    def claim(self, limit: int, now_ms: int) -> list[Pending]: ...
    def finish(self, notification_id: int, error: str | None) -> None: ...
    def release(self, notification_id: int, error: str) -> None: ...


class InMemoryNotificationStore:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}

    def enqueue(self, event_key: str, body: str, expires_ms: int | None = None) -> bool:
        if event_key in self.rows:
            return False
        self.rows[event_key] = {
            "id": len(self.rows) + 1,
            "body": body,
            "claimed": False,
            "sent": False,
            "error": None,
            "attempts": 0,
            "expires": expires_ms,
        }
        return True

    def claim(self, limit: int, now_ms: int) -> list[Pending]:
        out: list[Pending] = []
        for r in self.rows.values():
            fresh = r["expires"] is None or r["expires"] > now_ms
            if not r["claimed"] and fresh and len(out) < limit:
                r["claimed"] = True
                out.append(Pending(r["id"], r["body"], r["attempts"]))
        return out

    def _row(self, notification_id: int) -> dict[str, Any]:
        return next(r for r in self.rows.values() if r["id"] == notification_id)

    def finish(self, notification_id: int, error: str | None) -> None:
        r = self._row(notification_id)
        r["sent"] = error is None
        r["error"] = error

    def release(self, notification_id: int, error: str) -> None:
        r = self._row(notification_id)
        r["claimed"] = False
        r["attempts"] += 1
        r["error"] = error


class PostgresNotificationStore:
    """Konto `goatcash_worker`: INSERT (klucz, kanał, treść, ważność), UPDATE przejęcia, prób
    i wyniku."""

    def __init__(self, connect: Callable[[], psycopg.Connection[Any]]) -> None:
        self._connect = connect
        self._conn: psycopg.Connection[Any] | None = None

    def _c(self) -> psycopg.Connection[Any]:
        if self._conn is None or self._conn.closed:
            self._conn = self._connect()
            self._conn.autocommit = True
        return self._conn

    def enqueue(self, event_key: str, body: str, expires_ms: int | None = None) -> bool:
        expires = None if expires_ms is None else datetime.fromtimestamp(expires_ms / 1000, UTC)
        row = (
            self._c()
            .execute(
                "INSERT INTO notifications (event_key, channel, body, expires_at) "
                "VALUES (%s, 'telegram', %s, %s) "
                "ON CONFLICT (event_key) DO NOTHING RETURNING notification_id",
                (event_key, body[:MAX_BODY], expires),
            )
            .fetchone()
        )
        return row is not None

    def claim(self, limit: int, now_ms: int) -> list[Pending]:
        now = datetime.fromtimestamp(now_ms / 1000, UTC)
        rows = (
            self._c()
            .execute(
                "UPDATE notifications SET claimed_at = now() WHERE notification_id IN ("
                "SELECT notification_id FROM notifications WHERE claimed_at IS NULL "
                "AND (expires_at IS NULL OR expires_at > %s) "
                "ORDER BY created_at LIMIT %s FOR UPDATE SKIP LOCKED) "
                "RETURNING notification_id, body, attempts",
                (now, limit),
            )
            .fetchall()
        )
        return [Pending(int(r[0]), str(r[1]), int(r[2])) for r in rows]

    def finish(self, notification_id: int, error: str | None) -> None:
        self._c().execute(
            "UPDATE notifications SET sent_at = CASE WHEN %(err)s::text IS NULL THEN now() END, "
            "error = %(err)s WHERE notification_id = %(id)s",
            {"err": None if error is None else error[:500], "id": notification_id},
        )

    def release(self, notification_id: int, error: str) -> None:
        self._c().execute(
            "UPDATE notifications SET claimed_at = NULL, attempts = attempts + 1, error = %s "
            "WHERE notification_id = %s",
            (error[:500], notification_id),
        )

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()


Sender = Callable[[str], None]
RETRY_HTTP = {429, 500, 502, 503, 504}


def telegram_sender(token: str, chat_id: str, *, opener: Any = None) -> Sender:
    """Wysyłka `sendMessage`; błąd bez tokenu w treści (adres zapytania zawiera token).
    Brak połączenia, 429 i 5xx = `TransientSendError` (ponowienie); inne błędy bez ponowienia."""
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
            kind = TransientSendError if exc.code in RETRY_HTTP else RuntimeError
            raise kind(f"Telegram: HTTP {exc.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise TransientSendError(f"Telegram: brak połączenia ({type(exc).__name__})") from None
        if not body.get("ok"):
            raise RuntimeError(f"Telegram: odpowiedź bez ok (kod {body.get('error_code')})")

    return send


def sender_from_env(environ: dict[str, str] | None = None) -> Sender | None:
    env = environ if environ is not None else dict(os.environ)
    token, chat = env.get(TOKEN_ENV, ""), env.get(CHAT_ENV, "")
    if not token or not chat:
        return None
    return telegram_sender(token, chat)


def deliver(
    store: NotificationStore, send: Sender | None, now_ms: int, *, limit: int = 20
) -> tuple[int, int]:
    """Wysyła oczekujące i jeszcze ważne; zwraca (wysłane, błędy). Błąd przejściowy zwalnia
    wiersz do ponowienia (najwyżej `MAX_ATTEMPTS` prób); inny błąd kończy wiersz. Bez nadawcy
    nic (wiersze czekają w kolejce do terminu ważności)."""
    if send is None:
        return 0, 0
    ok = err = 0
    for p in store.claim(limit, now_ms):
        try:
            send(p.body)
        except TransientSendError as exc:
            message = f"{type(exc).__name__}: {exc}"
            if p.attempts + 1 < MAX_ATTEMPTS:
                store.release(p.notification_id, message)
            else:
                store.finish(p.notification_id, message)
            err += 1
        except Exception as exc:  # błąd jednego nie zatrzymuje kolejnych
            store.finish(p.notification_id, f"{type(exc).__name__}: {exc}")
            err += 1
        else:
            store.finish(p.notification_id, None)
            ok += 1
    return ok, err


def expires_ms(s: StoredSignal) -> int:
    """Termin ważności powiadomienia: plan do końca ważności strefy, otwarta pozycja do
    `close_by`, wynik zamkniętej (i unieważnienie) dobę po wyjściu."""
    if s.status == "active":
        return s.entry_valid_until_ms
    if s.status == "open":
        return s.close_by_ms
    return (s.exit_ms or s.close_by_ms) + CLOSED_TTL_MS


def enqueue_signals(store: NotificationStore, signals: Sequence[StoredSignal]) -> int:
    """Powiadomienie na każdy (sygnał, status); powtórzenie zdarzenia nic nie dodaje, więc
    worker może co godzinę przejść cały bieżący stan bazy (awaria między zapisem sygnału
    a kolejką nie gubi zdarzenia; audyt 13.12.2026, ustalenie 7c)."""
    return sum(
        store.enqueue(f"signal:{s.public_id}:{s.status}", signal_message(s), expires_ms(s))
        for s in signals
    )


def carry_message(c: StoredCarry) -> str:
    """Treść powiadomienia carry (S9, decyzja S25): plan dwóch nóg albo wynik zamknięcia."""
    para = f"{c.asset}/{c.quote}"
    gielda = c.exchange.upper() if c.exchange == "okx" else c.exchange.capitalize()
    if c.status == "open":
        pewnosc = round(100 * c.confidence)
        body = (
            f"CARRY {para} na {gielda} (pewność {pewnosc}%): KUP {c.asset} na spot i SPRZEDAJ "
            f"kontrakt wieczysty {c.asset}USDT na tę samą ilość {c.asset}, zleceniami z limitem, "
            f"do {_czas(c.as_of_ms + CARRY_ENTER_WINDOW_MS)}; później nie otwieraj.\n"
            f"Jeśli w tym czasie wypełni się tylko jedna noga, anuluj drugą i zamknij pierwszą.\n"
            f"Zarabia funding, gdy jest dodatni (płacą go kupujący kontrakt; przy ujemnym płacisz "
            f"ty); ruch ceny się znosi.\n"
            f"Zamknij obie nogi po {_czas(c.close_by_ms)}, po rozliczeniu fundingu (najlepiej "
            f"w ciągu godziny)."
        )
        if c.type_status != "potwierdzony":
            body += "\nTyp testowy: przewaga z historii, jeszcze bez potwierdzenia na żywo."
    elif c.status == "closed":
        wynik = "" if c.net is None else f", wynik po kosztach {_proc(c.net)}"
        body = f"CARRY {para}: zamknięte po 7 dniach{wynik} (na nominał jednej nogi)."
    else:
        body = f"CARRY {para}: nierozliczony (brak danych fundingu albo premii)."
    return f"{body}\n{DISCLAIMER}"


def enqueue_carry(store: NotificationStore, carries: Sequence[StoredCarry]) -> int:
    """Powiadomienie na każdy (sygnał carry, status), idempotentnie jak `enqueue_signals`."""
    return sum(
        store.enqueue(
            f"carry:{c.public_id}:{c.status}",
            carry_message(c),
            # recenzja S9, W1: plan otwarcia ważny tylko w oknie wejścia (później nie otwierać)
            c.as_of_ms + CARRY_ENTER_WINDOW_MS
            if c.status == "open"
            else (c.closed_ms or c.close_by_ms) + CLOSED_TTL_MS,
        )
        for c in carries
    )


QUARTERLY_ENTER_MS = 2 * 3_600_000  # plan z cen najwyżej 2 h po zamknięciu świecy (S26b)


def _data(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, UTC).strftime("%d.%m.%Y %H:%M UTC")


def quarterly_message(e: LedgerEntry) -> str:
    """Treść powiadomienia dziennika kwartalnego (S26b): plan albo wynik po wygaśnięciu."""
    gielda = e.exchange.capitalize()
    if e.status == "open":
        noga = (
            f"SPRZEDAJ kontrakt {e.contract} o tej samej wartości w USD (kontrakt odwrotny, "
            f"rozliczany w {e.base})"
            if e.contract_type == "inverse"
            else f"SPRZEDAJ kontrakt {e.contract} na tę samą ilość {e.base}"
        )
        body = (
            f"KONTRAKT Z DATĄ WYGAŚNIĘCIA {e.base} na {gielda}: KUP {e.base} na spot i {noga}, "
            f"zleceniami z limitem, najpóźniej do {_czas(e.as_of_ms + QUARTERLY_ENTER_MS)}.\n"
            f"Zysk zamknięty przy wejściu (premia po kosztach): {_proc(e.locked)} na nominał "
            f"jednej nogi, {_proc(e.annual)} w skali roku. Trzymaj obie nogi do wygaśnięcia "
            f"{_data(e.expiry_ms)}; spot sprzedaj w oknie rozliczenia.\n"
            f"Ryzyko: giełda (kontrahent), zablokowany kapitał do wygaśnięcia, podatki."
        )
    elif e.status == "settled":
        wynik = "" if e.realized is None else f": wynik {_proc(e.realized)} po kosztach"
        body = (
            f"KONTRAKT {e.contract} ({gielda}) rozliczony po wygaśnięciu{wynik} (zamknięty przy "
            f"wejściu: {_proc(e.locked)}, na nominał jednej nogi)."
        )
    else:
        body = f"KONTRAKT {e.contract} ({gielda}): nierozliczony (brak cen po wygaśnięciu)."
    return f"{body}\n{DISCLAIMER}"


def enqueue_quarterly(store: NotificationStore, entries: Sequence[LedgerEntry], now_ms: int) -> int:
    """Powiadomienie na każdy (wpis dziennika kwartalnego, status), idempotentnie: plan tylko
    w 2 h od cen (później nie otwierać), wynik ważny dobę od rozliczenia."""
    out = 0
    for e in entries:
        if e.entry_id is None:
            continue
        if e.status == "open":
            expires = e.as_of_ms + QUARTERLY_ENTER_MS
        else:
            expires = (e.settled_ms or now_ms) + CLOSED_TTL_MS
        out += int(
            store.enqueue(f"quarterly:{e.entry_id}:{e.status}", quarterly_message(e), expires)
        )
    return out


def enqueue_brief(
    store: NotificationStore,
    now_ms: int,
    current: Sequence[StoredSignal],
    settled: Sequence[StoredSignal],
    *,
    enabled_types: int = 0,
) -> bool:
    """Brief raz dziennie od `BRIEF_HOUR_UTC` (klucz z datą UTC, ważny do końca dnia)."""
    now = datetime.fromtimestamp(now_ms / 1000, UTC)
    if now.hour < BRIEF_HOUR_UTC:
        return False
    day = now.strftime("%Y-%m-%d")
    end = now_ms // DAY_MS * DAY_MS + DAY_MS
    body = brief_message(day, current, settled, enabled_types=enabled_types)
    return store.enqueue(f"brief:{day}", body, end)
