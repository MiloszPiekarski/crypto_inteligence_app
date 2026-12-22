"""Pamięć rozmów czatu „Zapytaj rynek” (E10-11) bez zapisu na serwerze.

Czat obiecuje, że pytanie nie jest zapisywane (`ChatQuestion`), więc poprzednie tury nie
trafiają do bazy ani do Valkey. Po każdej odpowiedzi serwer zwraca **podpisany token
kontekstu** (`context`) z ostatnimi turami, a klient odsyła go z następnym pytaniem. Token:

- podpis HMAC-SHA256 kluczem serwera z etykietą domeny (`DOMAIN`): klient nie może dopisać
  ani zmienić tury, więc nie podsunie modelowi „poprzedniej odpowiedzi platformy”
  z wymyśloną liczbą albo poleceniem (wstrzyknięcie przez historię);
- związany z kontem (`o`): token jednego użytkownika jest bezwartościowy dla innego;
- ważny `TTL_S` (30 min), najwyżej `MAX_TURNS` tur, każda przycięta (`MAX_QUESTION`,
  `MAX_ANSWER`), cały token najwyżej `MAX_TOKEN_CHARS` znaków (razem z pytaniem mieści się
  w limicie ciała zapytania API; nadmiarowe najstarsze tury odpadają);
- niezaszyfrowany: zawiera tylko pytania i odpowiedzi tego samego użytkownika (które już ma
  w przeglądarce) i jego identyfikator.

Każdy błąd (format, podpis, konto, wygaśnięcie, rozmiar, typy) daje pustą historię, nie
błąd żądania: czat odpowiada wtedy jak na pierwsze pytanie.

Liczby z poprzednich odpowiedzi nie są faktami (walidator bierze fakty tylko z wyników
narzędzi bieżącego pytania), więc `for_model` zamienia je na `[liczba]`: model nie może ich
przepisać i musi wywołać narzędzie jeszcze raz (decyzja w kodzie zamiast w prompcie,
„Tryb ścieżki pracy” pkt 11).

Klucz: zmienna `MEMORY_KEY_ENV` (co najmniej 32 bajty, base64url) albo losowy przy starcie
procesu. API na stagingu działa w jednym procesie, więc losowy klucz wystarcza; restart
procesu kończy pamięć rozmów (czat odpowiada jak na pierwsze pytanie).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import re
import secrets
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import cast

DOMAIN = b"goatcash-chat-memory-v1."
VERSION = 1
TTL_S = 30 * 60
MAX_TURNS = 3
MAX_QUESTION = 250
MAX_ANSWER = 350
# limit ciała zapytania API to 4096 B (`http_api.limits`): pytanie (do 500 znaków, także
# 4-bajtowych w UTF-8, ≤ 2000 B) i token muszą się w nim zmieścić; za długi token traci
# najstarsze tury, a jedna tura z polskimi znakami (`MAX_QUESTION` + `MAX_ANSWER`) mieści się
# zawsze (recenzja E10-11, ustalenie 7)
MAX_TOKEN_CHARS = 1900
MEMORY_TOKEN_MAX = MAX_TOKEN_CHARS  # długość pola `context` w API
MIN_KEY_BYTES = 32
MAX_OWNER_CHARS = 64
NUMBER_MASK = "[liczba]"
# liczba z separatorami tysięcy i ułamkiem („72 345,5”, „1.2”, „−3”) jako jedna całość
_NUMBER = re.compile(r"[-−+]?\d(?:[\d\u00a0\u202f ]*\d)?(?:[.,]\d+)*")
# liczebniki słownie, ułamki i znaki liczbowe spoza cyfr („pięć”, „połowę”, „½”, „²”, „Ⅻ”):
# walidator ich nie łapie w każdej formie, a w historii byłyby nieaktualnym faktem
# (recenzja E10-11, ustalenie 8)
_WORD_NUMBER = re.compile(
    r"\b(?:jed(?:en|na|nej|nego|nym|ną|nemu)|dw(?:a|ie|óch|om|oma|u)|trz(?:y|ech|em|ema)|"
    r"czter\w*|pię(?:ć|ciu|cioma)|sześ(?:ć|ciu)|siedem|siedmiu|osiem|ośmiu|dziewię(?:ć|ciu)|"
    r"dziesię(?:ć|ciu)|\w+naście|\w+naściu|\w+dzieści\w*|\w+dziest\w*|"
    r"(?:dwie|trzy|czter|pięć|sześć|siedem|osiem|dziewięć)\w*(?:set|sta|ście)|stu|sto|setk\w*|"
    r"tysi\w*|milion\w*|miliard\w*|bilion\w*|połow\w*|półtor\w*|ćwier\w*|ćwiart\w*|"
    r"tercj\w*|\w+krotn\w*)\b"
    r"|[\u00bc-\u00be\u2150-\u218b\u00b2\u00b3\u00b9\u2070-\u209f]",
    re.IGNORECASE,
)
_TOKEN = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{43}")


@dataclass(frozen=True)
class Turn:
    question: str
    answer: str


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    """base64url bez dopełnienia; znak spoza alfabetu = `binascii.Error` (bez pomijania)."""
    return base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)


def key_from_text(text: str | None) -> bytes:
    """Klucz z wartości zmiennej (base64url, ≥ `MIN_KEY_BYTES` bajtów) albo losowy, gdy
    zmiennej brak (`None`). Pusta wartość, za krótki albo zły klucz to błąd konfiguracji
    (`ValueError`), nie cichy powrót do losowego."""
    if text is None:
        return secrets.token_bytes(MIN_KEY_BYTES)
    if not text.strip():  # pusty wpis w SOPS albo compose to błąd, nie klucz losowy
        raise ValueError("klucz pamięci czatu: pusta zmienna")
    try:
        raw = _unb64(text.strip())
    except (binascii.Error, ValueError) as e:
        raise ValueError("klucz pamięci czatu: zły base64url") from e
    if len(raw) < MIN_KEY_BYTES:
        raise ValueError(f"klucz pamięci czatu: mniej niż {MIN_KEY_BYTES} bajtów")
    return raw


def clip(turn: Turn) -> Turn:
    return Turn(turn.question[:MAX_QUESTION], turn.answer[:MAX_ANSWER])


def mask_numbers(text: str) -> str:
    return _WORD_NUMBER.sub(NUMBER_MASK, _NUMBER.sub(NUMBER_MASK, text))


def for_model(turns: Sequence[Turn]) -> list[dict[str, str]]:
    """Tury jako dane dla modelu (pole `poprzednie`), od najstarszej; liczby z odpowiedzi
    zamaskowane, pytania bez zmian (liczba z pytania i tak nie jest faktem)."""
    return [{"pytanie": t.question, "odpowiedz": mask_numbers(t.answer)} for t in turns]


class MemorySeal:
    """Podpisuje i otwiera token kontekstu. `clock`: sekundy epoki (testy)."""

    def __init__(self, key: bytes, clock: Callable[[], float] = time.time) -> None:
        if len(key) < MIN_KEY_BYTES:
            raise ValueError(f"klucz pamięci czatu: mniej niż {MIN_KEY_BYTES} bajtów")
        self._key = key
        self._clock = clock

    def _mac(self, body: str) -> str:
        return _b64(hmac.new(self._key, DOMAIN + body.encode("ascii"), hashlib.sha256).digest())

    def seal(self, owner: str, turns: Sequence[Turn]) -> str | None:
        """Token z ostatnimi `MAX_TURNS` turami albo None (brak konta, brak tur). Gdy token
        byłby za długi, odpada najstarsza tura."""
        if not owner or len(owner) > MAX_OWNER_CHARS:
            return None
        kept = [clip(t) for t in turns][-MAX_TURNS:]
        exp = int(self._clock()) + TTL_S
        while kept:
            payload = {
                "v": VERSION,
                "o": owner,
                "exp": exp,
                "t": [[t.question, t.answer] for t in kept],
            }
            body = _b64(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode())
            token = f"{body}.{self._mac(body)}"
            if len(token) <= MAX_TOKEN_CHARS:
                return token
            kept = kept[1:]
        return None

    def open(self, owner: str | None, token: str | None) -> tuple[Turn, ...]:
        """Tury z ważnego tokenu tego konta; w każdym innym przypadku pusta krotka."""
        if not owner or not token or len(token) > MAX_TOKEN_CHARS or not _TOKEN.fullmatch(token):
            return ()
        body, mac = token.split(".")
        if not hmac.compare_digest(mac, self._mac(body)):
            return ()
        try:
            payload: object = json.loads(_unb64(body).decode("utf-8"))
        except (binascii.Error, ValueError, UnicodeDecodeError):
            return ()
        return _turns(payload, owner, self._clock())


def _turns(payload: object, owner: str, now: float) -> tuple[Turn, ...]:  # noqa: PLR0911 (każdy powód odrzucenia osobno)
    if not isinstance(payload, dict):
        return ()
    data = cast("dict[str, object]", payload)
    exp = data.get("exp")
    raw = data.get("t")
    if not (
        data.get("v") == VERSION
        and data.get("o") == owner
        and type(exp) is int
        and now < exp <= now + TTL_S
        and isinstance(raw, list)
    ):
        return ()
    items = cast("list[object]", raw)
    if len(items) > MAX_TURNS:
        return ()
    out: list[Turn] = []
    for item in items:
        if not isinstance(item, list):
            return ()
        pair = cast("list[object]", item)
        if len(pair) != 2:  # noqa: PLR2004 (pytanie, odpowiedź)
            return ()
        q, a = pair
        if not isinstance(q, str) or not isinstance(a, str):
            return ()
        out.append(clip(Turn(q, a)))
    return tuple(out)
