"""`AnthropicProvider` bez sieci (G10p `llm-resilience`): klient SDK podstawiony atrapą.

- żądanie: model, `max_tokens`, instrukcja w `system`, dane w `messages`, `output_config`
  z `effort` i formatem JSON Schema, myślenie wyłączone, limit czasu roli, narzędzia;
- odpowiedź: bloki tekstu i `tool_use`, tokeny, model; odmowa i ucięta odpowiedź to błędy;
- błędy SDK (prawdziwe klasy wyjątków `anthropic`) → `ProviderError` z rodzajem, na który
  reaguje bramka (szablon albo komunikat), bez treści odpowiedzi i bez klucza w komunikacie.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import anthropic
import httpx
import pytest

from goatcash.llm.api import AnthropicProvider, ProviderError, Request

# Typy httpx z SDK i z testu są zgodne w czasie wykonania; dla pyright jako Any.
REQ: Any = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
KEY = "klucz-testowy-nie-prawdziwy"


class FakeMessages:
    def __init__(self, result: Any) -> None:
        self.result = result
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def provider(result: Any) -> tuple[AnthropicProvider, FakeMessages]:
    p = AnthropicProvider(KEY)
    fake = FakeMessages(result)
    p._client = SimpleNamespace(messages=fake)  # pyright: ignore[reportAttributeAccessIssue, reportPrivateUsage]
    return p, fake


def message(stop: str = "end_turn", content: list[Any] | None = None) -> Any:
    return SimpleNamespace(
        content=content
        or [SimpleNamespace(type="text", text='{"a": 1}'), SimpleNamespace(type="thinking")],
        stop_reason=stop,
        usage=SimpleNamespace(input_tokens=2400, output_tokens=420),
        model="claude-haiku-5-5",
    )


def request(**kw: Any) -> Request:
    base: dict[str, Any] = {
        "role": "narrator",
        "model": "claude-haiku-5-5",
        "system": "instrukcja",
        "messages": ({"role": "user", "content": "<dane>\n{}\n</dane>"},),
        "max_tokens": 1200,
        "timeout_s": 30,
        "effort": "low",
        "schema": {"type": "object"},
    }
    return Request(**{**base, **kw})


def test_request_shape_and_completion() -> None:
    p, fake = provider(message())
    c = p.complete(request())
    call = fake.calls[0]
    assert call["model"] == "claude-haiku-5-5"
    assert call["max_tokens"] == 1200
    assert call["system"] == "instrukcja"
    assert call["messages"] == [{"role": "user", "content": "<dane>\n{}\n</dane>"}]
    assert call["output_config"] == {
        "effort": "low",
        "format": {"type": "json_schema", "schema": {"type": "object"}},
    }
    assert call["thinking"] == {"type": "disabled"}
    assert call["timeout"] == 30
    assert "tools" not in call
    assert c.text() == '{"a": 1}'
    assert (c.input_tokens, c.output_tokens, c.model) == (2400, 420, "claude-haiku-5-5")


def test_tools_and_tool_use_blocks() -> None:
    use = SimpleNamespace(type="tool_use", id="t1", name="ocena", input={"asset": "BTC"})
    p, fake = provider(message(stop="tool_use", content=[use]))
    c = p.complete(request(schema=None, tools=({"name": "ocena"},)))
    assert fake.calls[0]["tools"] == [{"name": "ocena"}]
    assert "format" not in fake.calls[0]["output_config"]
    assert c.tool_uses() == [
        {"type": "tool_use", "id": "t1", "name": "ocena", "input": {"asset": "BTC"}}
    ]


@pytest.mark.parametrize("choice", ["auto", "none", "any"])
def test_tool_choice_is_passed_as_type(choice: str) -> None:
    """`any` (pierwsze żądanie czatu, ADR-0009 (36)) idzie do API jako `{"type": "any"}`;
    przyjmuje je Haiku 5.5, a Opus, Sonnet 5.5 i Fable 5.1+ odrzucają (komentarz w
    `config/models.yaml` przy roli czatu)."""
    p, fake = provider(message(stop="tool_use", content=[]))
    p.complete(request(schema=None, tools=({"name": "ocena"},), tool_choice=choice))
    assert fake.calls[0]["tool_choice"] == {"type": choice}


@pytest.mark.parametrize(("stop", "kind"), [("refusal", "refusal"), ("max_tokens", "truncated")])
def test_refusal_and_truncation_are_errors(stop: str, kind: str) -> None:
    p, _ = provider(message(stop=stop))
    with pytest.raises(ProviderError) as e:
        p.complete(request())
    assert e.value.kind == kind


def _status(code: int) -> Any:
    return httpx.Response(code, request=REQ, json={"error": {"message": "tajne dane odpowiedzi"}})


@pytest.mark.parametrize(
    ("error", "kind"),
    [
        (anthropic.APITimeoutError(request=REQ), "timeout"),
        (anthropic.APIConnectionError(request=REQ), "connection"),
        (anthropic.RateLimitError("429", response=_status(429), body=None), "rate_limit"),
        (anthropic.InternalServerError("500", response=_status(500), body=None), "server"),
        (anthropic.APIStatusError("529", response=_status(529), body=None), "server"),
        (anthropic.BadRequestError("400", response=_status(400), body=None), "rejected"),
        (anthropic.AuthenticationError("401", response=_status(401), body=None), "rejected"),
    ],
)
def test_sdk_errors_map_to_kinds_without_secrets(error: Exception, kind: str) -> None:
    p, _ = provider(error)
    with pytest.raises(ProviderError) as e:
        p.complete(request())
    assert e.value.kind == kind
    assert KEY not in str(e.value)
    assert "tajne" not in str(e.value)
