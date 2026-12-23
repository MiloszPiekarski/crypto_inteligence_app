"""Dostarczenia alertów dokładnie raz i kanały (E13, karta E13 „Testy”: dokładnie raz, awaria
kanału; bramka G13, wymaganie F-27).

- podwójne zdarzenie = jeden wiersz na (zdarzenie, kanał);
- awaria workera po przejęciu (przed wysyłką i po wysyłce, przed zapisem wyniku): wiersz wraca
  po końcu dzierżawy, nic nie ginie; e-mail z tym samym kluczem idempotencji nie dubluje;
- błędy przejściowe: ponowienia z wykładniczym odstępem, potem `failed`; 5 kolejnych
  nieudanych = kanał wyłączony z powodem; inne kanały działają (izolacja);
- test właściwości: losowe przeplecenie awarii i błędów, każdy wiersz dostarczony, 0 duplikatów
  na kanale z kluczem idempotencji;
- kanały na atrapie HTTP: kształt żądań (Telegram, Resend z `Idempotency-Key`, Web Push
  z JWT VAPID sprawdzonym kluczem publicznym), sekrety poza błędami, adresy push tylko do
  znanych usług (SSRF), bez przekierowań.
"""

from __future__ import annotations

import base64
import io
import json
import urllib.error
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from hypothesis import given, settings
from hypothesis import strategies as st

from goatcash.alerts.api import (
    CHANNEL_MAX_FAILURES,
    DELIVERY_MAX_ATTEMPTS,
    Channel,
    GoneError,
    InMemoryAlertStore,
    Message,
    PermanentError,
    Rule,
    Snapshot,
    TransientError,
    backoff_ms,
    deliver_alerts,
    email_sender,
    parse_condition,
    push_endpoint_ok,
    run_rules,
    senders_from_env,
    telegram_channel_sender,
    vapid_public_key,
    web_push_sender,
)

ROOT = Path(__file__).resolve().parents[4]
T0 = 1_766_000_000_000
LEASE = 120_000
TOKEN = "123456:" + "B" * 35
RESEND_KEY = "re_" + "k" * 30


def _store(kinds: tuple[str, ...] = ("telegram", "email")) -> InMemoryAlertStore:
    store = InMemoryAlertStore()
    for i, kind in enumerate(kinds, start=1):
        store.add_channel(Channel(i, "u-1", kind, f"adres-{i}"))  # type: ignore[arg-type]
    store.add_channel(Channel(99, "u-2", "telegram", "obcy"))  # inny użytkownik
    return store


def _fire(store: InMemoryAlertStore, n_events: int = 1) -> list[str]:
    r = Rule(1, "r-1", "u-1", "BTC", parse_condition({"type": "regime"}), cooldown_s=60)
    snaps = [Snapshot("BTC", T0, regime="range")] + [
        Snapshot("BTC", T0 + (i + 1) * 120_000, regime=("crisis" if i % 2 == 0 else "range"))
        for i in range(n_events)
    ]
    _, fired = run_rules(store, [r], {}, snaps)
    return [t.dedup_key for t in fired]


@dataclass
class Provider:
    """Atrapa dostawców: zapisuje przyjęte wiadomości; e-mail pamięta klucze idempotencji."""

    received: list[tuple[str, str]] = field(default_factory=list[tuple[str, str]])
    keys: set[str] = field(default_factory=set[str])
    fail: dict[str, Exception] = field(default_factory=dict[str, Exception])

    def sender(self, kind: str) -> Any:
        def send(channel: Channel, message: Message, key: str) -> None:
            if kind in self.fail:
                raise self.fail[kind]
            if kind == "email" and key in self.keys:
                return  # Resend: ten sam klucz = odpowiedź pierwszej wysyłki, bez drugiej
            self.keys.add(key)
            self.received.append((channel.address, message.body))

        return send

    def senders(self) -> dict[str, Any]:
        return {k: self.sender(k) for k in ("telegram", "email", "web_push")}


def test_double_event_gives_one_delivery_per_channel() -> None:
    store = _store()
    keys = _fire(store)
    assert len(keys) == 1
    _fire(store)  # podwójne zdarzenie (ten sam przebieg drugi raz)
    assert len(store.events) == 1
    assert sorted(r.channel_id for r in store.rows.values()) == [1, 2]  # bez kanału u-2
    p = Provider()
    out = deliver_alerts(store, p.senders(), T0 + 10**6)
    assert (out.sent, out.retried, out.failed) == (2, 0, 0)
    assert deliver_alerts(store, p.senders(), T0 + 2 * 10**6).sent == 0
    assert Counter(a for a, _ in p.received) == {"adres-1": 1, "adres-2": 1}


def test_worker_crash_after_claim_loses_nothing() -> None:
    store = _store()
    _fire(store)
    now = T0 + 10**6
    assert len(store.claim(10, now, ("telegram", "email"))) == 2  # proces pada przed wysyłką
    p = Provider()
    assert deliver_alerts(store, p.senders(), now + 1000).sent == 0  # dzierżawa trwa
    assert deliver_alerts(store, p.senders(), now + LEASE).sent == 2  # po dzierżawie
    assert len(p.received) == 2


def test_crash_after_send_before_ack_email_not_duplicated() -> None:
    store = _store(("email",))
    _fire(store)
    p = Provider()
    now = T0 + 10**6
    (c,) = store.claim(10, now, ("email",))
    p.sender("email")(c.channel, c.message, f"delivery:{c.delivery_id}")  # wysłane, brak zapisu
    assert deliver_alerts(store, p.senders(), now + LEASE).sent == 1
    assert len(p.received) == 1  # ten sam klucz idempotencji: Resend nie wysyła drugi raz


def test_transient_errors_back_off_then_fail() -> None:
    store = _store(("telegram",))
    _fire(store)
    p = Provider(fail={"telegram": TransientError("Telegram: HTTP 502")})
    now = T0 + 10**6
    delays: list[int] = []
    row = None
    for _ in range(DELIVERY_MAX_ATTEMPTS):
        out = deliver_alerts(store, p.senders(), now)
        (row,) = (r for r in store.rows.values() if r.channel_id == 1)
        if row.status == "failed":
            break
        assert out.retried == 1
        delays.append(row.next_ms - now)
        now = row.next_ms
    assert delays == [backoff_ms(i) for i in range(1, DELIVERY_MAX_ATTEMPTS)]
    assert delays[:3] == [30_000, 60_000, 120_000]
    assert row is not None
    assert row.status == "failed"
    assert row.attempts == DELIVERY_MAX_ATTEMPTS
    assert backoff_ms(20) == 3_600_000


def test_channel_disabled_after_five_failures_other_channels_work() -> None:
    """Karta E13, „Awaria kanału”: Resend zwraca błędy → ponowienia, potem oznaczenie kanału;
    Telegram w tym czasie dostarcza."""
    store = _store(("telegram", "email"))
    keys = _fire(store, n_events=CHANNEL_MAX_FAILURES + 1)
    assert len(keys) == CHANNEL_MAX_FAILURES + 1
    p = Provider(fail={"email": PermanentError("Resend: HTTP 422")})
    out = deliver_alerts(store, p.senders(), T0 + 10**7)
    assert out.disabled == (2,)
    assert 2 in store.disabled
    assert "5 nieudanych wysyłek z rzędu" in store.reasons[2]
    assert out.failed == CHANNEL_MAX_FAILURES  # szósty wiersz e-mail już niewysyłany
    (sixth,) = (
        r for r in store.rows.values() if r.channel_id == 2 and r.error == "kanał wyłączony"
    )
    assert sixth.status == "failed"  # zamknięty przy wyłączeniu kanału (bez zalewu po włączeniu)
    assert sum(1 for a, _ in p.received if a == "adres-1") == len(keys)  # Telegram: wszystkie
    # nowe zdarzenie nie tworzy wiersza dla wyłączonego kanału
    before = len(store.rows)
    _fire(store, n_events=CHANNEL_MAX_FAILURES + 3)
    assert all(store.rows[i].channel_id != 2 for i in range(before + 1, len(store.rows) + 1))


def test_success_resets_failure_counter_and_gone_disables_at_once() -> None:
    store = _store(("telegram", "web_push"))
    _fire(store, n_events=3)
    calls = {"n": 0}

    def flaky(channel: Channel, message: Message, key: str) -> None:
        calls["n"] += 1
        if calls["n"] % 2:
            raise PermanentError("Telegram: HTTP 400")

    def gone(channel: Channel, message: Message, key: str) -> None:
        raise GoneError("Web Push: HTTP 410")

    out = deliver_alerts(store, {"telegram": flaky, "web_push": gone}, T0 + 10**7)
    assert store.failures[1] in (0, 1)  # naprzemiennie: licznik zerowany po sukcesie
    assert 1 not in store.disabled
    assert out.disabled == (2,)  # subskrypcja push wygasła: od razu
    assert "kanał już nie istnieje" in store.reasons[2]


def test_unconfigured_channel_waits_without_using_attempts() -> None:
    store = _store(("telegram", "email"))
    _fire(store)
    p = Provider()
    out = deliver_alerts(store, {"telegram": p.sender("telegram")}, T0 + 10**6)
    assert out.sent == 1
    (email_row,) = (r for r in store.rows.values() if r.channel_id == 2)
    assert (email_row.status, email_row.attempts) == ("pending", 0)


@settings(max_examples=200, deadline=None)
@given(
    plan=st.lists(
        st.sampled_from(["ok", "crash_before", "crash_after", "transient", "idle"]),
        min_size=1,
        max_size=40,
    ),
    n_events=st.integers(min_value=1, max_value=4),
)
def test_property_exactly_once_under_crashes(plan: list[str], n_events: int) -> None:
    """Losowe przeplecenie: awaria przed wysyłką, awaria po wysyłce przed zapisem, błąd
    przejściowy. Po zakończeniu awarii każdy wiersz jest wysłany; e-mail ma 0 duplikatów,
    Telegram co najwyżej tyle, ile było awarii „po wysyłce” na jego wierszach (decyzja D1)."""
    store = _store(("telegram", "email"))
    _fire(store, n_events)
    p = Provider()
    now = T0 + 10**6
    tg_crash_after = 0
    for action in plan:
        now += LEASE
        if action == "idle":
            continue
        claimed = store.claim(3, now, ("telegram", "email"))
        for c in claimed:
            key = f"delivery:{c.delivery_id}"
            if action == "crash_before":
                continue  # dzierżawa wygaśnie
            if action == "crash_after":
                p.sender(c.channel.kind)(c.channel, c.message, key)
                tg_crash_after += c.channel.kind == "telegram"
                continue
            if action == "transient":
                store.retry(c, "TransientError", now + backoff_ms(c.attempts))
                continue
            p.sender(c.channel.kind)(c.channel, c.message, key)
            store.sent(c, now)
    # koniec awarii: kolejne przebiegi do skutku
    for _ in range(200):
        now += BACKOFF_MAX
        deliver_alerts(store, p.senders(), now)
        if all(r.status != "pending" for r in store.rows.values()):
            break
    statuses = Counter(r.status for r in store.rows.values())
    assert statuses.get("pending", 0) == 0
    assert statuses.get("failed", 0) == 0  # przejściowe w planie nie wyczerpują prób na zawsze
    counts = Counter(p.received)
    per_email = [n for (addr, _), n in counts.items() if addr == "adres-2"]
    per_tg = [n for (addr, _), n in counts.items() if addr == "adres-1"]
    assert len(per_email) == len(per_tg) == n_events  # nic nie zgubione
    assert all(n == 1 for n in per_email)  # e-mail: dokładnie raz
    assert sum(n - 1 for n in per_tg) <= tg_crash_after


BACKOFF_MAX = 3_600_000


# --- kanały na atrapie HTTP ---


class Resp(io.BytesIO):
    def __enter__(self) -> Resp:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


class Recorder:
    def __init__(self, body: bytes = b'{"ok": true}', error: int | None = None) -> None:
        self.requests: list[Any] = []
        self.body, self.error = body, error

    def __call__(self, req: Any, timeout: float) -> Resp:
        assert timeout == 10
        self.requests.append(req)
        if self.error is not None:
            raise urllib.error.HTTPError(req.full_url, self.error, "x", {}, None)  # type: ignore[arg-type]
        return Resp(self.body)


MSG = Message("GoatCash: BTC", "BTC: nowy reżim\nTo nie jest porada inwestycyjna.")


def test_telegram_request_and_errors_without_token() -> None:
    rec = Recorder()
    telegram_channel_sender(TOKEN, opener=rec)(Channel(1, "u", "telegram", "4242"), MSG, "k")
    (req,) = rec.requests
    assert req.full_url == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    body = json.loads(req.data)
    assert body["chat_id"] == "4242"
    assert body["text"].startswith("GoatCash: BTC\nBTC: nowy reżim")
    for code, kind in (
        (429, TransientError),
        (502, TransientError),
        (403, GoneError),
        (400, PermanentError),
    ):
        with pytest.raises(kind) as exc:
            telegram_channel_sender(TOKEN, opener=Recorder(error=code))(
                Channel(1, "u", "telegram", "4242"), MSG, "k"
            )
        assert TOKEN not in str(exc.value)
        assert "123456" not in str(exc.value)
    with pytest.raises(PermanentError):
        telegram_channel_sender(TOKEN, opener=Recorder(body=b'{"ok": false}'))(
            Channel(1, "u", "telegram", "4242"), MSG, "k"
        )


def test_telegram_unreachable_is_transient() -> None:
    def down(req: Any, timeout: float) -> Any:
        raise urllib.error.URLError("dns")

    with pytest.raises(TransientError):
        telegram_channel_sender(TOKEN, opener=down)(Channel(1, "u", "telegram", "1"), MSG, "k")


def test_email_request_has_idempotency_key_and_unsubscribe() -> None:
    rec = Recorder(body=b'{"id": "x"}')
    send = email_sender(
        RESEND_KEY,
        "GoatCash <alerty@goatcash.app>",
        opener=rec,
        unsubscribe_url=lambda ch: (
            f"https://api.goatcash.app/v1/alerts/unsubscribe?token=t{ch.channel_id}"
        ),
    )
    send(Channel(7, "u", "email", "ja@example.com"), MSG, "delivery:15")
    (req,) = rec.requests
    assert req.full_url == "https://api.resend.com/emails"
    headers = {k.lower(): v for k, v in req.header_items()}
    assert headers["idempotency-key"] == "delivery:15"
    assert headers["authorization"] == f"Bearer {RESEND_KEY}"
    body = json.loads(req.data)
    assert body["to"] == ["ja@example.com"]
    assert body["subject"] == MSG.title
    assert "To nie jest porada inwestycyjna." in body["text"]
    # widoczny link do strony panelu (U5) obok nagłówka one-click do API
    assert body["text"].endswith("e-mail: https://app.goatcash.app/alerty?wypisz=t7")
    no_token = email_sender(
        RESEND_KEY, "a@b", opener=rec, unsubscribe_url=lambda ch: "https://x/bez-tokenu"
    )
    no_token(Channel(7, "u", "email", "ja@example.com"), MSG, "k")  # bez wyjątku, bez linku
    assert json.loads(rec.requests[-1].data)["text"] == MSG.body
    assert body["headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    for code, kind in (
        (409, TransientError),
        (429, TransientError),
        (503, TransientError),
        (422, PermanentError),
    ):
        with pytest.raises(kind) as exc:
            email_sender(RESEND_KEY, "a@b", opener=Recorder(error=code))(
                Channel(7, "u", "email", "ja@example.com"), MSG, "k"
            )
        assert RESEND_KEY not in str(exc.value)


def _vapid_pem() -> str:
    key = ec.generate_private_key(ec.SECP256R1())
    return key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()


def test_vapid_key_in_one_line_base64_der_equals_pem() -> None:
    """Staging: goatcash-render-env odrzuca wartości wielolinijkowe, więc klucz VAPID w SOPS jest
    jedną linią base64 DER (PKCS#8 albo SEC1); daje ten sam klucz publiczny i podpis co PEM."""
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    for fmt in (serialization.PrivateFormat.PKCS8, serialization.PrivateFormat.TraditionalOpenSSL):
        der = key.private_bytes(serialization.Encoding.DER, fmt, serialization.NoEncryption())
        line = base64.b64encode(der).decode()
        assert "\n" not in line
        assert vapid_public_key(line) == vapid_public_key(pem)
        assert vapid_public_key(f"  {line}\n") == vapid_public_key(pem)
    env = {
        "GOATCASH_VAPID_PRIVATE_KEY": base64.b64encode(
            key.private_bytes(
                serialization.Encoding.DER,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        ).decode()
    }
    assert "web_push" in senders_from_env(env)
    # nagłówek składany z części: to celowo zepsuty PEM, nie klucz (hook detect-private-key)
    label = "PRIVATE " + "KEY"
    bad_pem = f"-----BEGIN {label}-----\nQUJD\n-----END {label}-----\n"
    for bad in ("nie-klucz", "QUJD", base64.b64encode(b"x" * 40).decode(), bad_pem):
        with pytest.raises(ValueError, match="klucz VAPID"):
            vapid_public_key(bad)
        # zły klucz w środowisku nie zatrzymuje workera: kanał push po prostu nie ma nadawcy
        assert "web_push" not in senders_from_env({"GOATCASH_VAPID_PRIVATE_KEY": bad})


def test_web_push_vapid_jwt_verifies_with_public_key_and_has_no_payload() -> None:
    pem = _vapid_pem()
    rec = Recorder(body=b"")
    send = web_push_sender(pem, "https://goatcash.app", opener=rec, now_s=lambda: 1_766_000_000)
    endpoint = "https://fcm.googleapis.com/fcm/send/abc123"
    send(Channel(3, "u", "web_push", endpoint), MSG, "delivery:1")
    (req,) = rec.requests
    assert req.full_url == endpoint
    assert req.data == b""  # bez treści (D2): treść alertu nie idzie do usługi push
    headers = {k.lower(): v for k, v in req.header_items()}
    assert headers["ttl"] == "3600"
    scheme, rest = headers["authorization"].split(" ", 1)
    assert scheme == "vapid"
    parts = dict(p.strip().split("=", 1) for p in rest.split(","))
    assert parts["k"] == vapid_public_key(pem)
    raw = base64.urlsafe_b64decode(parts["k"] + "=" * (-len(parts["k"]) % 4))
    assert len(raw) == 65
    assert raw[0] == 4
    pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
    claims = jwt.decode(
        parts["t"], pub, algorithms=["ES256"], audience="https://fcm.googleapis.com",
        options={"verify_exp": False},
    )  # fmt: skip
    assert claims["sub"] == "https://goatcash.app"
    assert claims["exp"] == 1_766_000_000 + 12 * 3600
    with pytest.raises(GoneError):
        web_push_sender(pem, "s", opener=Recorder(error=410))(
            Channel(3, "u", "web_push", endpoint), MSG, "k"
        )


@pytest.mark.parametrize(
    ("endpoint", "ok"),
    [
        ("https://fcm.googleapis.com/fcm/send/x", True),
        ("https://updates.push.services.mozilla.com/wpush/v2/x", True),
        ("https://web.push.apple.com/QGx", True),
        ("https://db5p.notify.windows.com/w/?token=x", True),
        ("http://fcm.googleapis.com/fcm/send/x", False),
        ("https://fcm.googleapis.com:8443/x", False),
        ("https://user:pw@fcm.googleapis.com/x", False),
        ("https://fcm.googleapis.com.evil.example/x", False),
        ("https://notify.windows.com/x", False),
        ("https://169.254.169.254/latest/meta-data", False),
        ("https://localhost/x", False),
        ("file:///etc/passwd", False),
        ("https://fcm.googleapis.com/x#frag", False),
        ("https://fcm.googleapis.com/a b", False),
        ("https://[::1]/x", False),
        ("https://fcm.googleapis.com/" + "x" * 1100, False),
    ],
)
def test_push_endpoint_allowlist(endpoint: str, ok: bool) -> None:
    assert push_endpoint_ok(endpoint) is ok


def test_push_to_unknown_host_never_sends() -> None:
    rec = Recorder()
    send = web_push_sender(_vapid_pem(), "s", opener=rec)
    with pytest.raises(GoneError):
        send(Channel(3, "u", "web_push", "https://10.0.0.5/x"), MSG, "k")
    assert rec.requests == []


def test_default_opener_refuses_redirects() -> None:
    from goatcash.alerts._impl.channels import _NoRedirect  # noqa: PLC0415  # pyright: ignore[reportPrivateUsage]

    assert _NoRedirect().redirect_request() is None


def test_senders_from_env_only_with_keys() -> None:
    assert senders_from_env({}) == {}
    pem = _vapid_pem()
    env = {
        "GOATCASH_TELEGRAM_BOT_TOKEN": TOKEN,
        "RESEND_API_KEY": RESEND_KEY,
        "GOATCASH_MAIL_FROM": "a@b",
        "GOATCASH_VAPID_PRIVATE_KEY": pem,
    }
    assert set(senders_from_env(env)) == {"telegram", "email", "web_push"}
    assert "email" not in senders_from_env({**env, "RESEND_API_KEY": "zly"})
    with pytest.raises(ValueError, match="P-256"):
        vapid_public_key(
            ec.generate_private_key(ec.SECP384R1())
            .private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
            .decode()
        )


def test_stale_claim_cannot_change_row_in_memory() -> None:
    """Recenzja PR 1, W2 (bez bazy): spóźniony wynik po wygaśnięciu dzierżawy nic nie zmienia."""
    store = _store(("telegram",))
    _fire(store)
    now = T0 + 10**6
    (a,) = store.claim(10, now, ("telegram",))
    (b,) = store.claim(10, now + LEASE, ("telegram",))
    store.retry(a, "TransientError", now + 1)
    store.sent(a, now + 2)
    assert store.failed(a, "PermanentError: x") is None
    row = store.rows[b.delivery_id]
    assert (row.status, row.lease_until) == ("pending", b.lease_until_ms)
    store.sent(b, now + LEASE + 1)
    assert row.status == "sent"


def test_deliver_skips_row_without_enough_lease_left() -> None:
    store = _store(("telegram",))
    _fire(store)
    ticks = iter([T0 + 10**6, T0 + 10**6 + 100_000] + [T0 + 10**6 + 100_000] * 10)
    p = Provider()
    out = deliver_alerts(store, p.senders(), T0 + 10**6, clock=lambda: next(ticks))
    assert out.sent == 0  # 100 s z dzierżawy 120 s minęło: za mało na wysyłkę
    assert p.received == []


def test_deliver_processes_many_rows_in_small_batches() -> None:
    store = _store(("telegram", "email"))
    _fire(store, n_events=9)
    p = Provider()
    out = deliver_alerts(store, p.senders(), T0 + 10**7)
    assert out.sent == 18  # paczki po 4 wiersze z nową dzierżawą, wszystkie w jednym przebiegu


def test_secret_with_control_char_never_reaches_error_or_reason() -> None:
    """Recenzja PR 1, W1: token z końcem linii daje `InvalidURL` z adresem; ani `last_error`,
    ani powód wyłączenia kanału nie zawierają sekretu."""
    secret = "123456:SECRETTOKEN"  # noqa: S105 (atrapa)
    send = telegram_channel_sender(secret + "\n")  # domyślny otwieracz, bez sieci (błąd adresu)
    store = _store(("telegram",))
    _fire(store, n_events=CHANNEL_MAX_FAILURES)
    deliver_alerts(store, {"telegram": send}, T0 + 10**7)
    texts = [r.error or "" for r in store.rows.values()] + list(store.reasons.values())
    assert any(texts)
    assert all("SECRET" not in t and "123456" not in t for t in texts)
    assert senders_from_env({"GOATCASH_TELEGRAM_BOT_TOKEN": " x\n"}) != {}  # brzegi obcięte
    assert senders_from_env({"GOATCASH_TELEGRAM_BOT_TOKEN": "a\nb"}) == {}  # znak w środku


def test_other_exception_saved_as_type_only() -> None:
    store = _store(("telegram",))
    _fire(store)

    def boom(channel: Channel, message: Message, key: str) -> None:
        raise ValueError("Invalid header value b'Bearer re_SECRET'")

    deliver_alerts(store, {"telegram": boom}, T0 + 10**6)
    (row,) = (r for r in store.rows.values() if r.channel_id == 1)
    assert row.error == "ValueError"


def test_old_alert_not_claimed_in_memory() -> None:
    store = _store(("telegram",))
    _fire(store)
    assert store.claim(10, T0 + 2 * 24 * 3_600_000, ("telegram",)) == []


def test_unsubscribe_link_verifies_in_api() -> None:
    import uuid  # noqa: PLC0415

    from goatcash.alerts._impl.channels import unsubscribe_links  # noqa: PLC0415  # pyright: ignore[reportPrivateUsage]
    from goatcash.alerts.api import verify_unsubscribe_token  # noqa: PLC0415

    secret = "s" * 40
    assert unsubscribe_links({}) is None
    assert unsubscribe_links({"GOATCASH_ALERTS_UNSUBSCRIBE_SECRET": "krotki"}) is None
    link = unsubscribe_links({"GOATCASH_ALERTS_UNSUBSCRIBE_SECRET": secret})
    assert link is not None
    pid = uuid.uuid4()
    url = link(Channel(1, "u", "email", "a@b", public_id=str(pid)))
    assert url is not None
    assert url.startswith("https://api.goatcash.app/v1/alerts/unsubscribe?token=")
    caddy = (ROOT / "infra/compose/staging/caddy/Caddyfile").read_text("utf-8")
    block = caddy.split("api.goatcash.app:443 {", 1)[1].split("\n}", 1)[0]
    assert "reverse_proxy api:8000" in block  # host linku prowadzi do procesu api
    assert verify_unsubscribe_token(secret, url.split("token=")[1]) == pid
    assert link(Channel(1, "u", "email", "a@b")) is None  # bez identyfikatora: bez nagłówka
