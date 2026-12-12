"""Interfejs dostawcy modeli językowych i dostawca Anthropic (ADR-0009 pkt 2, 3, 12, 13).

Reszta modułu zna tylko `Provider.complete(Request) -> Completion`; błędy dostawcy są
zamieniane na `ProviderError` z rodzajem (`kind`), na który bramka (`gateway`) reaguje
szablonem albo komunikatem. Dostawca Anthropic używa oficjalnego SDK (`anthropic`):

- model z aliasu roli (`config/models.yaml`), `max_tokens` i timeout z roli, 2 ponowienia
  z backoffem w SDK (`max_retries=2`, ADR-0009 pkt 12);
- wysiłek `low` i wyłączone myślenie (Haiku 5.5 przyjmuje `thinking: disabled` przy
  wysiłku do `high`; krótkie zadania z gotowych danych);
- wyjście ze schematem (`output_config.format`, JSON Schema z modelu Pydantic przez
  `anthropic.transform_schema`), a i tak walidowane u nas (Pydantic `extra="forbid"`);
- `stop_reason` `refusal` (odmowa modelu) i `max_tokens` (ucięta odpowiedź) to błędy.

Atrapa (`QueueProvider`) zwraca kolejne nagrane odpowiedzi albo błędy; w CI nie ma
prawdziwego dostawcy ani klucza (ADR-0009 pkt 14).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, cast

ErrorKind = Literal[
    "timeout", "rate_limit", "server", "connection", "refusal", "truncated", "rejected"
]


SDK_RETRIES = 2  # ponowienia z backoffem w SDK (ADR-0009 pkt 12); bramka rezerwuje budżet na każde


class ProviderError(Exception):
    """Błąd dostawcy (po ponowieniach SDK); `kind` decyduje o reakcji bramki."""

    def __init__(self, kind: ErrorKind, detail: str = "") -> None:
        super().__init__(f"{kind}: {detail}" if detail else kind)
        self.kind: ErrorKind = kind


@dataclass(frozen=True, slots=True)
class Request:
    """Wywołanie modelu. `messages` w formacie Messages API (role `user`/`assistant`);
    treść użytkownika i dane są wyłącznie w `messages`, instrukcja wyłącznie w `system`."""

    role: str
    model: str
    system: str
    messages: tuple[Mapping[str, Any], ...]
    max_tokens: int
    timeout_s: float
    effort: str = "low"
    schema: Mapping[str, Any] | None = None
    tools: tuple[Mapping[str, Any], ...] = ()
    # `none`: model musi odpowiedzieć tekstem (limit kroków narzędzi czatu); narzędzia zostają
    # w żądaniu, bo historia zawiera ich wywołania. `any`: model musi wywołać narzędzie
    # (pierwsze żądanie czatu, ADR-0009 „Zmiany” (36); Haiku 5.5 je przyjmuje przy
    # wyłączonym myśleniu).
    tool_choice: Literal["auto", "none", "any"] = "auto"


@dataclass(frozen=True, slots=True)
class Completion:
    """Odpowiedź modelu: bloki treści (`text` albo `tool_use`) i zużyte tokeny."""

    blocks: tuple[Mapping[str, Any], ...]
    stop_reason: str
    input_tokens: int
    output_tokens: int
    model: str

    def text(self) -> str:
        return "".join(str(b.get("text", "")) for b in self.blocks if b.get("type") == "text")

    def tool_uses(self) -> list[Mapping[str, Any]]:
        return [b for b in self.blocks if b.get("type") == "tool_use"]


class Provider(Protocol):
    name: str

    def complete(self, request: Request) -> Completion: ...


def text_completion(
    text: str,
    *,
    input_tokens: int = 800,
    output_tokens: int = 200,
    model: str = "claude-haiku-5-5",
    stop_reason: str = "end_turn",
) -> Completion:
    """Odpowiedź tekstowa (atrapa, nagrane odpowiedzi)."""
    return Completion(
        blocks=({"type": "text", "text": text},),
        stop_reason=stop_reason,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        model=model,
    )


Scripted = Completion | ProviderError


@dataclass
class QueueProvider:
    """Atrapa dostawcy: kolejne odpowiedzi z listy (albo z funkcji żądania); zapisuje żądania,
    żeby testy sprawdziły, co trafia do modelu (np. brak danych osobowych, instrukcja tylko
    w `system`)."""

    script: list[Scripted] | Callable[[Request], Scripted]
    name: str = "atrapa"
    requests: list[Request] = field(default_factory=list[Request])

    def complete(self, request: Request) -> Completion:
        self.requests.append(request)
        if callable(self.script):
            item = self.script(request)
        else:
            if not self.script:
                raise ProviderError("server", "atrapa: brak nagranej odpowiedzi")
            item = self.script.pop(0)
        if isinstance(item, ProviderError):
            raise item
        return item


def _blocks(content: Iterable[Any]) -> tuple[Mapping[str, Any], ...]:
    out: list[Mapping[str, Any]] = []
    for b in content:
        kind = getattr(b, "type", None)
        if kind == "text":
            out.append({"type": "text", "text": str(b.text)})
        elif kind == "tool_use":
            out.append(
                {"type": "tool_use", "id": str(b.id), "name": str(b.name), "input": dict(b.input)}
            )
    return tuple(out)


class AnthropicProvider:
    """Dostawca Anthropic przez SDK `anthropic` (import leniwy: bez klucza moduł nie jest
    potrzebny)."""

    name = "anthropic"

    def __init__(self, api_key: str, *, max_retries: int = SDK_RETRIES) -> None:
        import anthropic  # noqa: PLC0415

        self._sdk = anthropic
        self._client = anthropic.Anthropic(api_key=api_key, max_retries=max_retries)

    def complete(self, request: Request) -> Completion:
        sdk = self._sdk
        output_config: dict[str, Any] = {"effort": request.effort}
        if request.schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": dict(request.schema)}
        kwargs: dict[str, Any] = {
            "model": request.model,
            "max_tokens": request.max_tokens,
            "system": request.system,
            "messages": [dict(m) for m in request.messages],
            "output_config": output_config,
            "thinking": {"type": "disabled"},
            "timeout": request.timeout_s,
        }
        if request.tools:
            kwargs["tools"] = [dict(t) for t in request.tools]
            kwargs["tool_choice"] = {"type": request.tool_choice}
        try:
            r = cast(Any, self._client.messages.create(**kwargs))  # przeciążenia SDK a **kwargs
        except sdk.APITimeoutError as e:
            raise ProviderError("timeout", type(e).__name__) from e
        except sdk.RateLimitError as e:
            raise ProviderError("rate_limit", type(e).__name__) from e
        except sdk.APIConnectionError as e:
            raise ProviderError("connection", type(e).__name__) from e
        except sdk.APIStatusError as e:
            kind: ErrorKind = "server" if e.status_code >= 500 else "rejected"  # noqa: PLR2004
            raise ProviderError(kind, f"HTTP {e.status_code}") from e
        completion = Completion(
            blocks=_blocks(r.content),
            stop_reason=str(r.stop_reason),
            input_tokens=int(r.usage.input_tokens),
            output_tokens=int(r.usage.output_tokens),
            model=str(r.model),
        )
        check_stop(completion)
        return completion


def check_stop(c: Completion) -> None:
    """Odmowa modelu i ucięta odpowiedź to błędy dostawcy (szablon albo komunikat)."""
    if c.stop_reason == "refusal":
        raise ProviderError("refusal", "stop_reason=refusal")
    if c.stop_reason == "max_tokens":
        raise ProviderError("truncated", "stop_reason=max_tokens")
