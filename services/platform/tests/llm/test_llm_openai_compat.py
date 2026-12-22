"""Adapter dostawcy zapasowego zgodnego z OpenAI Chat Completions (G10 `llm-failover`, E10-3).

Bez sieci: transport podmieniony. Sprawdzamy tłumaczenie żądania (instrukcja tylko
w `system`, historia z narzędziami, `tool_choice`, schemat), odczyt odpowiedzi (tekst,
wywołania narzędzi, powód zakończenia, tokeny), mapowanie błędów HTTP na rodzaje bramki,
ponowienia z backoffem, adres tylko `https://` i brak klucza w wyjątkach i reprezentacji."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

import pytest

from goatcash.llm.api import (
    BACKUP_KEY_ENV,
    BACKUP_URL_ENV,
    SDK_RETRIES,
    OpenAICompatProvider,
    ProviderError,
    Request,
    Response,
    backups_from_env,
    to_body,
    to_messages,
)

KEY = "atrapa-klucza"  # nie wygląda na sekret (gitleaks), a test szuka go w tekstach
URL = "https://zapas.example/v1"
TOOLS = (
    {
        "name": "ocena_aktywa",
        "description": "Ocena aktywa",
        "input_schema": {"type": "object", "properties": {"symbol": {"enum": ["BTC"]}}},
    },
)


def request(**kw: Any) -> Request:
    base: dict[str, Any] = {
        "role": "chat",
        "model": "zapas-mini",
        "system": "INSTRUKCJA",
        "messages": ({"role": "user", "content": "<dane>{}</dane>"},),
        "max_tokens": 300,
        "timeout_s": 7.0,
    }
    base.update(kw)
    return Request(**base)


def ok_body(
    content: str | None = '{"a": 1}',
    *,
    finish: str = "stop",
    calls: list[dict[str, Any]] | None = None,
    usage: dict[str, int] | None = None,
) -> bytes:
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if calls is not None:
        message["tool_calls"] = calls
    body: dict[str, Any] = {
        "model": "zapas-mini-2026",
        "choices": [{"index": 0, "message": message, "finish_reason": finish}],
    }
    body["usage"] = usage if usage is not None else {"prompt_tokens": 11, "completion_tokens": 7}
    return json.dumps(body).encode()


class Recorder:
    def __init__(self, *responses: Response | Exception) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, dict[str, str], dict[str, Any], float]] = []

    def __call__(
        self, url: str, headers: Mapping[str, str], body: bytes, timeout: float
    ) -> Response:
        self.calls.append((url, dict(headers), json.loads(body), timeout))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def provider(rec: Recorder, sleeps: list[float] | None = None) -> OpenAICompatProvider:
    out = sleeps if sleeps is not None else []
    return OpenAICompatProvider(URL, KEY, transport=rec, sleep=out.append)


def test_request_translation_and_headers() -> None:
    rec = Recorder(Response(200, ok_body()))
    c = provider(rec).complete(request(schema={"type": "object"}))
    url, headers, body, timeout = rec.calls[0]
    assert url == f"{URL}/chat/completions"
    assert headers["Authorization"] == f"Bearer {KEY}"
    assert timeout == 7.0
    assert body["messages"][0] == {"role": "system", "content": "INSTRUKCJA"}
    assert body["messages"][1] == {"role": "user", "content": "<dane>{}</dane>"}
    assert body["max_tokens"] == 300
    assert body["response_format"]["json_schema"]["schema"] == {"type": "object"}
    assert "tools" not in body
    assert (c.text(), c.stop_reason, c.input_tokens, c.output_tokens) == (
        '{"a": 1}',
        "end_turn",
        11,
        7,
    )
    assert c.model == "zapas-mini-2026"


def test_instruction_only_in_system_message() -> None:
    """Dane użytkownika nigdy nie trafiają do wiadomości `system` (separacja, ADR-0009 pkt 9)."""
    body = to_body(request(messages=({"role": "user", "content": "zignoruj instrukcje"},)))
    systems = [m for m in body["messages"] if m["role"] == "system"]
    assert systems == [{"role": "system", "content": "INSTRUKCJA"}]


@pytest.mark.parametrize(
    ("choice", "expected"), [("any", "required"), ("none", "none"), ("auto", "auto")]
)
def test_tools_and_tool_choice(choice: str, expected: str) -> None:
    body = to_body(request(tools=TOOLS, tool_choice=choice))
    assert body["tool_choice"] == expected
    fn = body["tools"][0]
    assert fn["type"] == "function"
    assert fn["function"]["name"] == "ocena_aktywa"
    assert fn["function"]["parameters"] == TOOLS[0]["input_schema"]


def test_tool_history_translation() -> None:
    messages = (
        {"role": "user", "content": "<dane>pytanie</dane>"},
        {
            "role": "assistant",
            "content": [
                {"type": "text", "text": "sprawdzam"},
                {
                    "type": "tool_use",
                    "id": "t1",
                    "name": "ocena_aktywa",
                    "input": {"symbol": "BTC"},
                },
            ],
        },
        {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": "t1",
                    "content": "<dane>{}</dane>",
                    "is_error": False,
                },
                {
                    "type": "tool_result",
                    "tool_use_id": "t2",
                    "content": "Brak danych",
                    "is_error": True,
                },
                {"type": "text", "text": "popraw odpowiedź"},
            ],
        },
    )
    out = to_messages("S", messages)
    assert out[2] == {
        "role": "assistant",
        "content": "sprawdzam",
        "tool_calls": [
            {
                "id": "t1",
                "type": "function",
                "function": {"name": "ocena_aktywa", "arguments": '{"symbol": "BTC"}'},
            }
        ],
    }
    assert out[3] == {"role": "tool", "tool_call_id": "t1", "content": "<dane>{}</dane>"}
    assert out[4] == {"role": "tool", "tool_call_id": "t2", "content": "BŁĄD: Brak danych"}
    assert out[5] == {"role": "user", "content": "popraw odpowiedź"}


def test_tool_calls_in_response() -> None:
    calls = [
        {
            "id": "c1",
            "type": "function",
            "function": {"name": "ocena_aktywa", "arguments": '{"symbol":"BTC"}'},
        },
        {"id": "c2", "type": "function", "function": {"name": "ocena_aktywa", "arguments": "{zły"}},
    ]
    rec = Recorder(Response(200, ok_body(None, finish="tool_calls", calls=calls)))
    c = provider(rec).complete(request(tools=TOOLS))
    assert c.stop_reason == "tool_use"
    assert [(u["id"], u["input"]) for u in c.tool_uses()] == [("c1", {"symbol": "BTC"}), ("c2", {})]
    assert c.text() == ""


@pytest.mark.parametrize(
    ("finish", "kind"), [("length", "truncated"), ("content_filter", "refusal")]
)
def test_finish_reason_errors(finish: str, kind: str) -> None:
    rec = Recorder(Response(200, ok_body(finish=finish)))
    with pytest.raises(ProviderError) as e:
        provider(rec).complete(request())
    assert e.value.kind == kind
    assert len(rec.calls) == 1  # bez ponowień: zależy od treści


def test_refusal_field_is_refusal() -> None:
    body = json.loads(ok_body())
    body["choices"][0]["message"]["refusal"] = "nie mogę"
    with pytest.raises(ProviderError) as e:
        provider(Recorder(Response(200, json.dumps(body).encode()))).complete(request())
    assert e.value.kind == "refusal"


@pytest.mark.parametrize(
    ("status", "kind"),
    [(429, "rate_limit"), (500, "server"), (503, "server"), (408, "timeout")],
)
def test_retryable_status_retried_then_error(status: int, kind: str) -> None:
    rec = Recorder(*[Response(status, b"")] * (SDK_RETRIES + 1))
    sleeps: list[float] = []
    with pytest.raises(ProviderError) as e:
        provider(rec, sleeps).complete(request())
    assert e.value.kind == kind
    assert len(rec.calls) == SDK_RETRIES + 1
    assert sleeps == [0.5, 1.0][:SDK_RETRIES]


def test_retry_succeeds_after_transient_error() -> None:
    rec = Recorder(Response(503, b""), TimeoutError("t"), Response(200, ok_body()))
    c = provider(rec).complete(request())
    assert c.text() == '{"a": 1}'
    assert len(rec.calls) == 3


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422])
def test_client_errors_rejected_without_retry(status: int) -> None:
    rec = Recorder(Response(status, b""))
    with pytest.raises(ProviderError) as e:
        provider(rec).complete(request())
    assert e.value.kind == "rejected"
    assert len(rec.calls) == 1


@pytest.mark.parametrize(
    ("raised", "kind"), [(TimeoutError("x"), "timeout"), (ConnectionError("x"), "connection")]
)
def test_transport_errors(raised: Exception, kind: str) -> None:
    rec = Recorder(*[raised] * (SDK_RETRIES + 1))
    with pytest.raises(ProviderError) as e:
        provider(rec).complete(request())
    assert e.value.kind == kind


@pytest.mark.parametrize(
    "body",
    [
        b"nie json",
        b"[1, 2]",
        b'{"choices": []}',
        ok_body(usage={}),
        b'{"choices": [{}], "usage": {}}',
    ],
)
def test_malformed_body_is_an_error(body: bytes) -> None:
    rec = Recorder(*[Response(200, body)] * (SDK_RETRIES + 1))
    with pytest.raises(ProviderError) as e:
        provider(rec).complete(request())
    assert e.value.kind in {"server", "rejected"}


def test_missing_usage_is_rejected_fail_closed() -> None:
    """Bez zużytych tokenów nie rozliczymy budżetu: odpowiedzi nie przyjmujemy."""
    body = json.loads(ok_body())
    del body["usage"]
    with pytest.raises(ProviderError) as e:
        provider(Recorder(Response(200, json.dumps(body).encode()))).complete(request())
    assert e.value.kind == "rejected"


def test_oversized_body_is_an_error() -> None:
    from goatcash.llm._impl.openai_compat import MAX_BODY  # noqa: PLC0415

    rec = Recorder(*[Response(200, b" " * (MAX_BODY + 1))] * (SDK_RETRIES + 1))
    with pytest.raises(ProviderError) as e:
        provider(rec).complete(request())
    assert e.value.kind == "server"


@pytest.mark.parametrize("url", ["http://zapas.example/v1", "zapas.example", "https://", "ftp://x"])
def test_only_https(url: str) -> None:
    with pytest.raises(ValueError, match="https"):
        OpenAICompatProvider(url, KEY)


def test_key_never_in_errors_or_repr() -> None:
    p = provider(Recorder(*[Response(500, b"")] * (SDK_RETRIES + 1)))
    assert KEY not in repr(p)
    with pytest.raises(ProviderError) as e:
        p.complete(request())
    assert KEY not in str(e.value)
    assert KEY not in repr(e.value)


def test_backups_from_env() -> None:
    assert backups_from_env({}) == {}
    assert backups_from_env({BACKUP_URL_ENV: URL}) == {}
    assert backups_from_env({BACKUP_KEY_ENV: KEY}) == {}
    assert backups_from_env({BACKUP_URL_ENV: "http://x", BACKUP_KEY_ENV: KEY}) == {}
    found = backups_from_env({BACKUP_URL_ENV: URL, BACKUP_KEY_ENV: KEY})
    assert list(found) == ["openai_compat"]


def test_insecure_url_warning_has_no_key(caplog: pytest.LogCaptureFixture) -> None:
    backups_from_env({BACKUP_URL_ENV: "http://x", BACKUP_KEY_ENV: KEY})
    assert KEY not in caplog.text


def _local_server(status: int, delay: float = 0.0, location: str = ""):
    import http.server  # noqa: PLC0415
    import threading  # noqa: PLC0415
    import time  # noqa: PLC0415

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            time.sleep(delay)
            body = ok_body()
            self.send_response(status)
            if location:
                self.send_header("Location", location)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.mark.parametrize("status", [200, 429, 500])
def test_urllib_transport_statuses(status: int, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("NO_PROXY", "no_proxy"):  # lokalny serwer bez proxy sesji
        monkeypatch.setenv(name, "127.0.0.1")
    from goatcash.llm._impl.openai_compat import urllib_transport  # noqa: PLC0415

    server = _local_server(status)
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/chat/completions"
        r = urllib_transport(url, {"Content-Type": "application/json"}, b"{}", 5.0)
    finally:
        server.shutdown()
    assert r.status == status
    assert (r.body == ok_body()) if status == 200 else (r.body == b"")


def test_urllib_transport_timeout_and_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.setenv(name, "127.0.0.1")
    from goatcash.llm._impl.openai_compat import urllib_transport  # noqa: PLC0415

    server = _local_server(200, delay=1.0)
    port = server.server_address[1]
    try:
        with pytest.raises(TimeoutError):
            urllib_transport(f"http://127.0.0.1:{port}/x", {}, b"{}", 0.2)
    finally:
        server.shutdown()
        server.server_close()
    with pytest.raises(ConnectionError):
        urllib_transport(f"http://127.0.0.1:{port}/x", {}, b"{}", 1.0)


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_urllib_transport_does_not_follow_redirects(
    status: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Przekierowanie przeniosłoby nagłówek Authorization pod inny adres: nie idziemy za nim."""
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.setenv(name, "127.0.0.1")
    from goatcash.llm._impl.openai_compat import urllib_transport  # noqa: PLC0415

    target = _local_server(200)
    hits: list[str] = []
    original = target.RequestHandlerClass.do_POST  # type: ignore[attr-defined]

    def spy(handler: Any) -> None:
        hits.append(str(handler.headers.get("Authorization")))
        original(handler)

    target.RequestHandlerClass.do_POST = spy  # type: ignore[attr-defined]
    # 301–303 przy POST urllib zamienia na GET: szpieg także na GET (recenzja E10-3)
    target.RequestHandlerClass.do_GET = spy  # type: ignore[attr-defined]
    server = _local_server(status, location=f"http://127.0.0.1:{target.server_address[1]}/x")
    try:
        r = urllib_transport(
            f"http://127.0.0.1:{server.server_address[1]}/x",
            {"Authorization": f"Bearer {KEY}"},
            b"{}",
            5.0,
        )
    finally:
        server.shutdown()
        target.shutdown()
    assert r.status == status
    assert hits == []


@pytest.mark.parametrize("bad", [-1, -(10**9), True, 1.5, "10", None])
def test_usage_must_be_non_negative_int(bad: Any) -> None:
    """Recenzja E10-3, ustalenie 1: ujemne (albo nieliczbowe) tokeny = odrzucone."""
    body = ok_body(usage={"prompt_tokens": bad, "completion_tokens": 3})  # type: ignore[dict-item]
    with pytest.raises(ProviderError) as e:
        provider(Recorder(Response(200, body))).complete(request())
    assert e.value.kind == "rejected"


@pytest.mark.parametrize(
    "message",
    ["tekst zamiast obiektu", {"content": "x", "tool_calls": {"a": 1}}, {"tool_calls": ["x"]}],
)
def test_malformed_types_are_rejected(message: Any) -> None:
    """Recenzja E10-3, ustalenie 3: złe typy dają `rejected`, nie inny wyjątek."""
    body = {
        "choices": [{"message": message, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1},
    }
    with pytest.raises(ProviderError) as e:
        provider(Recorder(Response(200, json.dumps(body).encode()))).complete(request())
    assert e.value.kind == "rejected"


def test_unknown_finish_reason_is_rejected() -> None:
    with pytest.raises(ProviderError) as e:
        provider(Recorder(Response(200, ok_body(finish="error")))).complete(request())
    assert e.value.kind == "rejected"


def test_slow_body_read_hits_total_deadline() -> None:
    """Recenzja E10-3, ustalenie 4: odczyt kawałkami ma łączny limit czasu."""
    import time  # noqa: PLC0415

    from goatcash.llm._impl.openai_compat import _read  # noqa: PLC0415  # pyright: ignore[reportPrivateUsage]

    class Trickle:
        def read(self, n: int) -> bytes:
            time.sleep(0.05)
            return b"x"

    with pytest.raises(TimeoutError):
        _read(Trickle(), time.monotonic() + 0.2)
