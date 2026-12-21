"""Dostarczanie alertów dokładnie raz na kanał (roadmapa E13, zakres 3; inwentaryzacja E13-3).

Przepływ: odpalony alert (`Triggered`) → zdarzenie `alert_events` (UNIQUE `dedup_key`) → jeden
wiersz `deliveries` na każdy aktywny kanał użytkownika (UNIQUE zdarzenie, kanał), w tej samej
transakcji co zdarzenie i stan reguły. Powiadomienie w aplikacji to samo zdarzenie (skrzynka
czyta `alert_events`), więc nie ma osobnego wiersza dostarczenia.

Wysyłka (`deliver`): worker przejmuje wiersze z dzierżawą (`lease_until`), wysyła i zapisuje
wynik. Gwarancja (decyzja D1 w `docs/produkt/stan/08.md`):

- **nic nie ginie:** awaria workera po przejęciu, a przed zapisem wyniku zostawia wiersz
  `pending` z wygasającą dzierżawą; po jej końcu wiersz wraca do kolejki;
- **bez duplikatów:** wiersz powstaje raz na (zdarzenie, kanał); dwa workery nie przejmą
  tego samego wiersza (dzierżawa, `FOR UPDATE SKIP LOCKED`); po awarii między przyjęciem
  wiadomości przez dostawcę a zapisem wyniku ponowienie niesie ten sam klucz idempotencji
  (`delivery:<id>`), który e-mail (Resend `Idempotency-Key`, 24 h) odrzuca. Telegram i Web Push
  nie mają klucza idempotencji: duplikat jest możliwy, gdy dostawca przyjął wiadomość, a worker
  nie zapisał wyniku (awaria w czasie zapisu) albo nie dostał odpowiedzi (zerwane połączenie,
  limit czasu odczytu → błąd przejściowy → ponowienie); okno do `TIMEOUT_S` na wysyłkę,
  opisane jawnie w raporcie G13 (recenzja PR 1, U2);
- **spóźniony worker:** wynik zapisuje się tylko pod dzierżawą przejęcia, paczka (4 wiersze)
  mieści się w dzierżawie, a wiersz bez zapasu dzierżawy nie jest wysyłany (recenzja, W2).

Ponowienia: błąd przejściowy (sieć, 429, 5xx) wraca z wykładniczym odstępem (30 s, 60 s, …,
najwyżej 1 h) do `MAX_ATTEMPTS` prób; potem albo przy błędzie trwałym wiersz kończy się
`failed`. Kanał z `CHANNEL_MAX_FAILURES` kolejnymi nieudanymi dostarczeniami jest wyłączany
(`disabled_at`) z informacją w skrzynce w aplikacji; udane dostarczenie zeruje licznik.
Błąd jednego kanału nie zatrzymuje innych (izolacja kanałów, karta E13, test „Awaria kanału”).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal, Protocol

from goatcash.alerts._impl.evaluator import RuleState, Triggered

if TYPE_CHECKING:
    from goatcash.alerts._impl.guard import Plan

ChannelKind = Literal["telegram", "email", "web_push"]
CHANNEL_KINDS: tuple[ChannelKind, ...] = ("telegram", "email", "web_push")
MAX_ATTEMPTS = 6
CHANNEL_MAX_FAILURES = 5
LEASE_MS = 120_000
SEND_BUDGET_MS = 25_000  # najdłuższa wysyłka: połączenie i odczyt po 10 s, z zapasem
CLAIM_LIMIT = 4  # paczka mieści się w dzierżawie: 4 × 25 s < 120 s (recenzja PR 1, W2)
HOUR_MS = 3_600_000
MAX_AGE_MS = 24 * HOUR_MS  # starszy alert nie wychodzi (np. po ponownym włączeniu kanału)
BACKOFF_BASE_MS = 30_000
BACKOFF_MAX_MS = 3_600_000


def backoff_ms(attempts: int) -> int:
    """Odstęp przed kolejną próbą po `attempts` nieudanych (30 s, 60 s, 120 s, … ≤ 1 h)."""
    return int(min(BACKOFF_MAX_MS, BACKOFF_BASE_MS * 2 ** max(0, attempts - 1)))


@dataclass(frozen=True, slots=True)
class Channel:
    channel_id: int
    user_id: str
    kind: ChannelKind
    address: str  # chat id Telegrama, adres e-mail, adres subskrypcji push
    language: str = "pl"
    public_id: str = ""  # identyfikator publiczny (link wypisania z e-maili)


@dataclass(frozen=True, slots=True)
class Message:
    """Treść alertu w języku użytkownika (`messages.py`)."""

    title: str
    body: str
    link: str | None = None


@dataclass(frozen=True, slots=True)
class Claimed:
    delivery_id: int
    channel: Channel
    message: Message
    attempts: int  # z bieżącą próbą
    lease_until_ms: int  # dzierżawa tego przejęcia: wynik zapisuje się tylko pod nią (W2)


class TransientError(RuntimeError):
    """Błąd przed potwierdzeniem przyjęcia (sieć, 429, 5xx, 409 Resend): ponowienie."""


class PermanentError(RuntimeError):
    """Błąd trwały (zły adres, 400, 403): bez ponowienia."""


class GoneError(PermanentError):
    """Kanał nie istnieje (subskrypcja push 404/410, czat Telegrama zablokował bota): kanał
    wyłączony od razu."""


class Sender(Protocol):
    def __call__(self, channel: Channel, message: Message, idempotency_key: str, /) -> None: ...


@dataclass(frozen=True, slots=True)
class Outcome:
    sent: int = 0
    retried: int = 0
    failed: int = 0
    disabled: tuple[int, ...] = ()


class AlertStore(Protocol):
    def record(
        self,
        fired: Sequence[Triggered],
        states: Mapping[int, RuleState],
        messages: Mapping[str, Mapping[str, Message]],
        plan: Plan | None = None,
    ) -> int:
        """Zapis zdarzeń, wierszy dostarczeń i stanów reguł w jednej transakcji; zwraca liczbę
        nowych zdarzeń (duplikat klucza nic nie dodaje). `messages`: klucz zdarzenia → język →
        treść. `plan` (ochrona przed zalewem, `guard.py`): zdarzenia tylko w aplikacji (bez
        wierszy dostarczeń), termin wysyłki po ciszy, powiadomienia zbiorcze i systemowe."""
        ...

    def claim(
        self, limit: int, now_ms: int, kinds: Sequence[ChannelKind], lease_ms: int = LEASE_MS
    ) -> list[Claimed]:
        """Przejęcie oczekujących wierszy kanałów `kinds` (tylko kanały z nadawcą: wiersz
        kanału bez klucza w środowisku czeka i nie zużywa prób)."""
        ...

    # Wynik zapisuje się tylko wtedy, gdy wiersz jest nadal `pending` pod dzierżawą tego
    # przejęcia (`lease_until_ms`): spóźniony worker po wygaśnięciu dzierżawy nie nadpisze
    # wyniku workera, który przejął wiersz po nim (recenzja PR 1, W2).
    def sent(self, c: Claimed, now_ms: int) -> None: ...
    def retry(self, c: Claimed, error: str, next_ms: int) -> None: ...
    def failed(self, c: Claimed, error: str, *, gone: bool = False) -> int | None:
        """Kończy wiersz błędem; zwraca id kanału, jeśli właśnie został wyłączony (wtedy
        pozostałe oczekujące wiersze kanału też kończą się błędem: bez zalewu starych alertów
        po ponownym włączeniu kanału)."""
        ...


def deliver(  # noqa: PLR0913 (magazyn, nadawcy, czas, limity paczki i przebiegu, zegar)
    store: AlertStore,
    senders: Mapping[str, Sender],
    now_ms: int,
    *,
    limit: int = CLAIM_LIMIT,
    max_rows: int = 1000,
    clock: Callable[[], int] | None = None,
) -> Outcome:
    """Jeden przebieg wysyłki. Kanał bez nadawcy (brak klucza w środowisku) nie jest przejmowany
    przez `claim`, tylko czeka."""
    now = clock or (lambda: now_ms)
    sent = retried = failed = 0
    disabled: list[int] = []
    kinds: list[ChannelKind] = [k for k in CHANNEL_KINDS if k in senders]
    claimed: list[Claimed] = []
    seen = 0
    while seen < max_rows:
        if not claimed:
            # kolejna mała paczka z nową dzierżawą (paczka mieści się w dzierżawie, W2)
            claimed = store.claim(limit, now(), kinds)
            if not claimed:
                break
        c = claimed.pop(0)
        seen += 1
        send = senders.get(c.channel.kind)
        if c.channel.channel_id in disabled:
            # kanał wyłączony w tym przebiegu: `failed` zamknął już jego wiersze w bazie
            continue
        if now() + SEND_BUDGET_MS > c.lease_until_ms:
            # za mało dzierżawy na wysyłkę: wiersz wróci po jej końcu (bez wysyłki z ryzykiem
            # duplikatu z drugim workerem)
            continue
        if send is None:
            store.retry(c, "kanał bez konfiguracji", now() + BACKOFF_MAX_MS)
            retried += 1
            continue
        try:
            send(c.channel, c.message, f"delivery:{c.delivery_id}")
        except TransientError as exc:
            if c.attempts < MAX_ATTEMPTS:
                store.retry(c, _err(exc), now() + backoff_ms(c.attempts))
                retried += 1
                continue
            off = store.failed(c, _err(exc))
            failed += 1
        except GoneError as exc:
            off = store.failed(c, _err(exc), gone=True)
            failed += 1
        except Exception as exc:  # błąd jednego wiersza nie zatrzymuje kolejnych
            off = store.failed(c, _err(exc))
            failed += 1
        else:
            store.sent(c, now())
            sent += 1
            continue
        if off is not None:
            disabled.append(off)
    return Outcome(sent, retried, failed, tuple(disabled))


def _err(exc: BaseException) -> str:
    """Opis błędu do `last_error` i powodu wyłączenia kanału. Treść tylko z błędów kanałów
    (`channels.py` buduje je bez sekretów: kanał i kod HTTP); inny wyjątek może nieść adres
    z tokenem albo nagłówek z kluczem (np. `InvalidURL` przy tokenie z końcem linii), więc
    zapisujemy tylko jego typ (recenzja PR 1, W1)."""
    if isinstance(exc, TransientError | PermanentError):
        return f"{type(exc).__name__}: {exc}"[:500]
    return type(exc).__name__


# --- magazyn w pamięci (testy jednostkowe, test właściwości „dokładnie raz”) ---


@dataclass
class _Row:
    delivery_id: int
    event_key: str
    channel_id: int
    status: str = "pending"
    attempts: int = 0
    lease_until: int | None = None
    next_ms: int = 0
    error: str | None = None
    sent_ms: int | None = None


@dataclass
class InMemoryAlertStore:
    channels: dict[int, Channel] = field(default_factory=dict[int, Channel])
    events: dict[str, Triggered] = field(default_factory=dict[str, Triggered])
    messages: dict[str, dict[str, Message]] = field(default_factory=dict[str, dict[str, Message]])
    rule_states: dict[int, RuleState] = field(default_factory=dict[int, RuleState])
    rows: dict[int, _Row] = field(default_factory=dict[int, _Row])
    failures: dict[int, int] = field(default_factory=dict[int, int])
    disabled: set[int] = field(default_factory=set[int])
    reasons: dict[int, str] = field(default_factory=dict[int, str])  # powód wyłączenia kanału
    created_ms: dict[str, int] = field(default_factory=dict[str, int])
    owners: dict[str, str] = field(default_factory=dict[str, str])
    kinds: dict[str, str] = field(default_factory=dict[str, str])
    row_created: dict[int, int] = field(default_factory=dict[int, int])

    def add_channel(self, ch: Channel) -> None:
        self.channels[ch.channel_id] = ch

    def record(
        self,
        fired: Sequence[Triggered],
        states: Mapping[int, RuleState],
        messages: Mapping[str, Mapping[str, Message]],
        plan: Plan | None = None,
    ) -> int:
        new = 0
        quiet: Mapping[str, int] = plan.not_before if plan is not None else {}
        silent = plan.in_app_only if plan is not None else frozenset[str]()
        for t in fired:
            if t.dedup_key in self.events:
                continue
            new += 1
            self.events[t.dedup_key] = t
            self.owners[t.dedup_key] = t.user_id
            self.created_ms[t.dedup_key] = t.at_ms
            self.messages[t.dedup_key] = dict(messages.get(t.dedup_key, {}))
            if t.dedup_key not in silent:
                self._fan_out(t.dedup_key, t.user_id, quiet.get(t.dedup_key, t.at_ms))
        for n in plan.notices if plan is not None else ():
            if n.dedup_key in self.owners:
                continue
            new += 1
            self.owners[n.dedup_key] = n.user_id
            self.kinds[n.dedup_key] = n.kind
            self.created_ms[n.dedup_key] = n.at_ms
            self.messages[n.dedup_key] = dict(n.messages)
            self._fan_out(n.dedup_key, n.user_id, n.not_before_ms or n.at_ms)
        self.rule_states.update(states)
        return new

    def _fan_out(self, key: str, user_id: str, not_before: int) -> None:
        for ch in self.channels.values():
            if ch.user_id == user_id and ch.channel_id not in self.disabled:
                rid = len(self.rows) + 1
                self.rows[rid] = _Row(rid, key, ch.channel_id, next_ms=not_before)
                self.row_created[rid] = self.created_ms[key]

    def sent_last_hour(self, user_ids: Sequence[str], now_ms: int) -> dict[str, int]:
        """Liczba zdarzeń z wysyłką (choć jednym wierszem dostarczenia) w ostatniej godzinie."""
        keys: set[tuple[str, str]] = set()
        for r in self.rows.values():
            owner = self.owners[r.event_key]
            if owner in user_ids and now_ms - self.row_created[r.delivery_id] < HOUR_MS:
                keys.add((owner, r.event_key))
        out: dict[str, int] = {}
        for owner, _ in keys:
            out[owner] = out.get(owner, 0) + 1
        return out

    def claim(
        self, limit: int, now_ms: int, kinds: Sequence[ChannelKind], lease_ms: int = LEASE_MS
    ) -> list[Claimed]:
        out: list[Claimed] = []
        for r in sorted(self.rows.values(), key=lambda x: (x.next_ms, x.delivery_id)):
            if len(out) >= limit:
                break
            free = r.lease_until is None or r.lease_until <= now_ms
            if r.status == "pending" and free and r.next_ms <= now_ms:
                ch = self.channels[r.channel_id]
                if ch.channel_id in self.disabled or ch.kind not in kinds:
                    continue
                if now_ms - self.created_ms[r.event_key] > MAX_AGE_MS:
                    continue  # nieaktualny alert nie wychodzi (U3)
                r.lease_until = now_ms + lease_ms
                r.attempts += 1
                msg = _pick(self.messages[r.event_key], ch.language)
                out.append(Claimed(r.delivery_id, ch, msg, r.attempts, r.lease_until))
        return out

    def _mine(self, c: Claimed) -> _Row | None:
        r = self.rows[c.delivery_id]
        return r if r.status == "pending" and r.lease_until == c.lease_until_ms else None

    def sent(self, c: Claimed, now_ms: int) -> None:
        r = self._mine(c)
        if r is None:
            return
        r.status, r.sent_ms, r.lease_until, r.error = "sent", now_ms, None, None
        self.failures[r.channel_id] = 0

    def retry(self, c: Claimed, error: str, next_ms: int) -> None:
        r = self._mine(c)
        if r is not None:
            r.lease_until, r.next_ms, r.error = None, next_ms, error

    def failed(self, c: Claimed, error: str, *, gone: bool = False) -> int | None:
        r = self._mine(c)
        if r is None:
            return None
        r.status, r.lease_until, r.error = "failed", None, error
        n = self.failures.get(r.channel_id, 0) + 1
        self.failures[r.channel_id] = n
        if (gone or n >= CHANNEL_MAX_FAILURES) and r.channel_id not in self.disabled:
            self.disabled.add(r.channel_id)
            self.reasons[r.channel_id] = disabled_reason(error, gone=gone)
            for other in self.rows.values():
                if other.channel_id == r.channel_id and other.status == "pending":
                    other.status, other.lease_until, other.error = "failed", None, "kanał wyłączony"
            return r.channel_id
        return None


def disabled_reason(error: str, *, gone: bool) -> str:
    """Powód wyłączenia kanału pokazywany w ustawieniach (informacja dla użytkownika)."""
    head = (
        "kanał już nie istnieje" if gone else f"{CHANNEL_MAX_FAILURES} nieudanych wysyłek z rzędu"
    )
    return f"{head} ({error})"[:200]


def _pick(by_lang: Mapping[str, Message], language: str) -> Message:
    if language in by_lang:
        return by_lang[language]
    if "pl" in by_lang:
        return by_lang["pl"]
    return next(iter(by_lang.values()))


def pick_message(by_lang: Mapping[str, Any], language: str) -> Any:
    """Treść w języku kanału, w braku po polsku (wspólne z magazynem na Postgresie)."""
    return _pick(by_lang, language)
