"""Dostawca zapasowy przez API zgodne z OpenAI Chat Completions (E10-3; decyzja asystenta,
zgoda ogólna właściciela 16.12.2026, `docs/produkt/stan/05.md`, D1).

Własny adapter zamiast LiteLLM: jedna ścieżka HTTP (`POST {base_url}/chat/completions`),
bez nowej zależności w obrazie (biblioteka standardowa `urllib`) i bez kodu wielu dostawców,
którego nie używamy. Format Chat Completions przyjmuje większość dostawców (OpenAI, Google
Gemini, Mistral, Groq, OpenRouter, vLLM), więc wybór dostawcy zapasowego to adres
i klucz, a nie nowy kod. Wybór i konto należą do właściciela (twardy stop: koszt i klucz).

Tłumaczenie z formatu Messages API, w którym pracuje bramka:

- `system` → pierwsza wiadomość `system`; dane użytkownika zostają w wiadomościach `user`
  (separacja instrukcji i danych jak u dostawcy głównego, ADR-0009 pkt 9);
- blok `tool_use` modelu → `tool_calls`; blok `tool_result` → wiadomość `tool`
  (błąd narzędzia: przedrostek `BŁĄD:`);
- `tool_choice` `any` → `required`; schemat wyjścia → `response_format` `json_schema`
  bez trybu ścisłego (pełna walidacja i tak w bramce, Pydantic `extra="forbid"`);
- `finish_reason` `length` → `max_tokens` (ucięta odpowiedź), `content_filter` → `refusal`,
  `tool_calls` → `tool_use`, nieznany → odrzucone; brak `usage` albo tokeny inne niż
  nieujemne liczby całkowite = odrzucone żądanie (bez wiarygodnych tokenów nie rozliczymy
  budżetu, więc odpowiedzi nie przyjmujemy: fail-closed). Bez przekierowań HTTP (nagłówek
  z kluczem nie idzie pod inny adres) i z limitem łącznego czasu odczytu odpowiedzi.

Ponowienia: `SDK_RETRIES` z backoffem dla 429, 5xx, timeoutu i błędu połączenia, jak SDK
Anthropic (bramka rezerwuje budżet na każde żądanie). Klucz idzie tylko w nagłówku
`Authorization`; wyjątki i logi mają rodzaj błędu i kod HTTP, nigdy treść odpowiedzi ani
klucza. Adres musi być `https://` (klucz nie wyjdzie otwartym tekstem).
"""

from __future__ import annotations

import json
import logging
import socket
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, cast

from goatcash.llm._impl.provider import (
    SDK_RETRIES,
    Completion,
    ErrorKind,
    ProviderError,
    Request,
    check_stop,
)

log = logging.getLogger("goatcash.llm.openai_compat")

NAME = "openai_compat"
MAX_BODY = 4 * 1024 * 1024  # odpowiedź większa niż 4 MiB to błąd (ochrona pamięci workera)
BACKOFF_S = (0.5, 1.0, 2.0)
FINISH = {
    "stop": "end_turn",
    "length": "max_tokens",
    "tool_calls": "tool_use",
    "function_call": "tool_use",
    "content_filter": "refusal",
}
TOOL_ERROR = "BŁĄD: "


@dataclass(frozen=True, slots=True)
class Response:
    status: int
    body: bytes


# Transport: (adres, nagłówki, treść, timeout) → odpowiedź; wyjątki: TimeoutError,
# ConnectionError (podmieniany w testach, żeby nie wychodzić do sieci).
Transport = Callable[[str, Mapping[str, str], bytes, float], Response]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Bez przekierowań: `urllib` przeniósłby nagłówek `Authorization` pod nowy adres (także
    na inny host). Odpowiedź 3xx zostaje błędem HTTP (`rejected`)."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


CHUNK = 64 * 1024


def _read(r: Any, deadline: float) -> bytes:
    """Treść odpowiedzi kawałkami z limitem łącznego czasu (timeout gniazda dotyczy jednej
    operacji, więc serwer wysyłający bajt co kilka sekund trzymałby wątek bez końca;
    recenzja E10-3, ustalenie 4) i rozmiaru (`MAX_BODY + 1` wystarcza do wykrycia za dużej)."""
    parts: list[bytes] = []
    size = 0
    while size <= MAX_BODY:
        if time.monotonic() > deadline:
            raise TimeoutError("odczyt odpowiedzi ponad limit czasu")
        chunk = r.read(min(CHUNK, MAX_BODY + 1 - size))
        if not chunk:
            break
        parts.append(chunk)
        size += len(chunk)
    return b"".join(parts)


def urllib_transport(url: str, headers: Mapping[str, str], body: bytes, timeout: float) -> Response:
    """Transport biblioteki standardowej (proxy z `HTTPS_PROXY`, certyfikaty systemowe), bez
    przekierowań."""
    req = urllib.request.Request(url, data=body, headers=dict(headers), method="POST")  # noqa: S310 (tylko https, sprawdzane w konstruktorze)
    try:
        deadline = time.monotonic() + timeout
        with _OPENER.open(req, timeout=timeout) as r:
            return Response(int(r.status), _read(r, deadline))
    except urllib.error.HTTPError as e:
        e.close()
        return Response(int(e.code), b"")
    except TimeoutError as e:
        raise TimeoutError(type(e).__name__) from e
    except urllib.error.URLError as e:
        if isinstance(e.reason, (TimeoutError, socket.timeout)):
            raise TimeoutError("URLError timeout") from e
        raise ConnectionError(type(e.reason).__name__) from e
    except OSError as e:
        raise ConnectionError(type(e).__name__) from e


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, Sequence):
        return "".join(
            str(cast(Mapping[str, Any], b).get("text", ""))
            for b in cast(Sequence[Any], content)
            if isinstance(b, Mapping) and cast(Mapping[str, Any], b).get("type") == "text"
        )
    return str(content)


def to_messages(system: str, messages: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Historia rozmowy w formacie Chat Completions (opis w nagłówku modułu)."""
    out: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for m in messages:
        role, content = str(m["role"]), m["content"]
        if isinstance(content, str):
            out.append({"role": role, "content": content})
            continue
        blocks = [cast(Mapping[str, Any], b) for b in cast(Sequence[Any], content)]
        if role == "assistant":
            calls = [
                {
                    "id": str(b.get("id", "")),
                    "type": "function",
                    "function": {
                        "name": str(b.get("name", "")),
                        "arguments": json.dumps(b.get("input", {}), ensure_ascii=False),
                    },
                }
                for b in blocks
                if b.get("type") == "tool_use"
            ]
            msg: dict[str, Any] = {"role": "assistant", "content": _text(blocks) or None}
            if calls:
                msg["tool_calls"] = calls
            out.append(msg)
            continue
        for b in blocks:
            if b.get("type") == "tool_result":
                text = _text(b.get("content", ""))
                out.append(
                    {
                        "role": "tool",
                        "tool_call_id": str(b.get("tool_use_id", "")),
                        "content": (TOOL_ERROR + text) if b.get("is_error") else text,
                    }
                )
        text = _text(blocks)
        if text:
            out.append({"role": "user", "content": text})
    return out


def to_body(request: Request) -> dict[str, Any]:
    body: dict[str, Any] = {
        "model": request.model,
        "messages": to_messages(request.system, request.messages),
        "max_tokens": request.max_tokens,
    }
    if request.schema is not None:
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "wynik", "schema": dict(request.schema), "strict": False},
        }
    if request.tools:
        body["tools"] = [
            {
                "type": "function",
                "function": {
                    "name": str(t.get("name", "")),
                    "description": str(t.get("description", "")),
                    "parameters": dict(cast(Mapping[str, Any], t.get("input_schema", {}))),
                },
            }
            for t in request.tools
        ]
        body["tool_choice"] = {"any": "required"}.get(request.tool_choice, request.tool_choice)
    return body


def _arguments(raw: Any) -> dict[str, Any]:
    """Argumenty wywołania narzędzia; zły JSON = puste argumenty (narzędzie zwróci błąd
    modelowi, a nie wyjątek użytkownikowi)."""
    try:
        value = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return {}
    return dict(cast(Mapping[str, Any], value)) if isinstance(value, Mapping) else {}


def _tokens(value: Any) -> int:
    """Liczba tokenów z `usage`: całkowita i nieujemna. Ujemna obniżyłaby licznik budżetu
    poniżej wydanego i zdjęła dzienny limit (recenzja E10-3, ustalenie 1); `bool` to nie
    liczba (w Pythonie `True == 1`)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ProviderError("rejected", "usage: liczba tokenów nie jest nieujemną liczbą całkowitą")
    return value


def from_body(body: Mapping[str, Any], model: str) -> Completion:
    """Odpowiedź Chat Completions → `Completion`. Każde odstępstwo od formatu (typy, brak pól,
    nieznany powód zakończenia) to `rejected`, nie wyjątek innego rodzaju (ustalenia 3 i 5)."""
    raw_choices: Any = body.get("choices")
    raw_usage: Any = body.get("usage")
    first: Any = (
        cast(list[Any], raw_choices)[0] if isinstance(raw_choices, list) and raw_choices else None
    )
    raw_message: Any = (
        cast(Mapping[str, Any], first).get("message") if isinstance(first, Mapping) else None
    )
    if not (
        isinstance(first, Mapping)
        and isinstance(raw_usage, Mapping)
        and isinstance(raw_message, Mapping)
    ):
        raise ProviderError("rejected", "odpowiedź w nieznanym formacie")
    choice = cast(Mapping[str, Any], first)
    usage = cast(Mapping[str, Any], raw_usage)
    message = cast(Mapping[str, Any], raw_message)
    raw_calls: Any = message.get("tool_calls") or []
    if not isinstance(raw_calls, list) or not all(
        isinstance(c, Mapping) for c in cast(list[Any], raw_calls)
    ):
        raise ProviderError("rejected", "tool_calls w nieznanym formacie")
    calls = cast(list[Mapping[str, Any]], raw_calls)
    tokens_in = _tokens(usage.get("prompt_tokens"))
    tokens_out = _tokens(usage.get("completion_tokens"))
    blocks: list[Mapping[str, Any]] = []
    text = message.get("content")
    if isinstance(text, str) and text:
        blocks.append({"type": "text", "text": text})
    for call in calls:
        raw_fn: Any = call.get("function")
        fn: Mapping[str, Any] = (
            cast(Mapping[str, Any], raw_fn) if isinstance(raw_fn, Mapping) else {}
        )
        blocks.append(
            {
                "type": "tool_use",
                "id": str(call.get("id", "")),
                "name": str(fn.get("name", "")),
                "input": _arguments(fn.get("arguments")),
            }
        )
    finish = str(choice.get("finish_reason") or "stop")
    if message.get("refusal"):
        finish = "content_filter"
    if finish not in FINISH:  # np. „error” u pośredników: odpowiedź może być częściowa
        raise ProviderError("rejected", "nieznany finish_reason")
    return Completion(
        blocks=tuple(blocks),
        stop_reason=FINISH[finish],
        input_tokens=tokens_in,
        output_tokens=tokens_out,
        model=str(body.get("model") or model),
    )


def _status_kind(status: int) -> ErrorKind:
    if status == 429:  # noqa: PLR2004
        return "rate_limit"
    if status == 408:  # noqa: PLR2004
        return "timeout"
    return "server" if status >= 500 else "rejected"  # noqa: PLR2004


RETRY_KINDS = frozenset({"timeout", "rate_limit", "server", "connection"})


class OpenAICompatProvider:
    """Dostawca przez `POST {base_url}/chat/completions` (nagłówek modułu)."""

    name = NAME

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        max_retries: int = SDK_RETRIES,
        transport: Transport = urllib_transport,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        url = base_url.strip().rstrip("/")
        if not url.startswith("https://") or len(url) <= len("https://"):
            raise ValueError("adres dostawcy zapasowego musi zaczynać się od https://")
        if not api_key.strip():
            raise ValueError("brak klucza dostawcy zapasowego")
        self._url = f"{url}/chat/completions"
        self._key = api_key.strip()
        self._retries = max_retries
        self._transport = transport
        self._sleep = sleep

    def __repr__(self) -> str:  # bez klucza w reprezentacji (logi, wyjątki)
        return f"OpenAICompatProvider({self._url!r})"

    def complete(self, request: Request) -> Completion:
        body = json.dumps(to_body(request), ensure_ascii=False).encode()
        headers = {
            "Authorization": f"Bearer {self._key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        error = ProviderError("server", "brak próby")
        for attempt in range(self._retries + 1):
            if attempt:
                self._sleep(BACKOFF_S[min(attempt - 1, len(BACKOFF_S) - 1)])
            try:
                completion = self._once(headers, body, request)
            except ProviderError as e:
                error = e
                if e.kind in RETRY_KINDS:
                    continue
                raise
            check_stop(completion)
            return completion
        raise error

    def _once(self, headers: Mapping[str, str], body: bytes, request: Request) -> Completion:
        try:
            r = self._transport(self._url, headers, body, request.timeout_s)
        except TimeoutError as e:
            raise ProviderError("timeout", type(e).__name__) from e
        except (ConnectionError, OSError) as e:
            raise ProviderError("connection", type(e).__name__) from e
        if r.status != 200:  # noqa: PLR2004
            raise ProviderError(_status_kind(r.status), f"HTTP {r.status}")
        if len(r.body) > MAX_BODY:
            raise ProviderError("server", "odpowiedź za duża")
        try:
            parsed = json.loads(r.body)
        except ValueError as e:
            raise ProviderError("server", "odpowiedź nie jest JSON") from e
        if not isinstance(parsed, Mapping):
            raise ProviderError("server", "odpowiedź nie jest obiektem JSON")
        return from_body(cast(Mapping[str, Any], parsed), request.model)
