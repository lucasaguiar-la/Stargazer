"""The LLM clients over httpx, against a fake network (httpx.MockTransport).

What matters most here is that a key never ends up anywhere but the header of the
request: not in the URL, the body, an error, a repr, or the context of an exception.
"""
import json

import httpx
import pytest
from pydantic import SecretStr

from ai.llm import AnthropicClient, GeminiClient, LLMError, LLMErrorKind, build_llm_client
from ai.llm.providers import ANTHROPIC_URL, GEMINI_URL
from config.settings import settings

KEY = "sk-ant-CANARY-0123456789abcdef"
SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}
CALL = dict(system="You label things.", user="Label this.", schema=SCHEMA, max_tokens=500)


class Network:
    """A fake network: answers with `reply` (or raises it) and remembers the requests."""

    def __init__(self, reply):
        self.reply = reply
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply

    @property
    def transport(self):
        return httpx.MockTransport(self)


def anthropic(reply, **kwargs):
    net = Network(reply)
    return AnthropicClient(SecretStr(KEY), "claude-haiku-5-5", transport=net.transport, **kwargs), net


def gemini(reply):
    net = Network(reply)
    return GeminiClient(SecretStr(KEY), "gemini-2.5-flash", transport=net.transport), net


def claude_reply(text='{"answer": "ok"}', stop_reason="end_turn", extra_blocks=()):
    content = [*extra_blocks, {"type": "text", "text": text}]
    return httpx.Response(200, json={"stop_reason": stop_reason, "content": content})


def gemini_reply(text='{"answer": "ok"}', finish="STOP", extra_parts=(), **extra):
    candidate = {"content": {"parts": [*extra_parts, {"text": text}]}}
    if finish:
        candidate["finishReason"] = finish
    return httpx.Response(200, json={"candidates": [candidate], **extra})


def assert_no_key(*things):
    for thing in things:
        assert KEY not in str(thing) and "CANARY" not in str(thing)


# --- Anthropic ------------------------------------------------------------------------


def test_anthropic_returns_the_json_object_of_the_last_text_block():
    client, net = anthropic(
        claude_reply(extra_blocks=[{"type": "thinking", "thinking": "hmm"}, {"type": "text", "text": "x"}])
    )
    assert client.complete_json(**CALL) == {"answer": "ok"}

    (request,) = net.requests
    body = json.loads(request.content)
    assert str(request.url) == ANTHROPIC_URL
    assert request.headers["x-api-key"] == KEY
    assert request.headers["anthropic-version"]
    assert body["model"] == "claude-haiku-5-5" and body["max_tokens"] == 500
    assert body["system"] == "You label things."
    assert body["messages"] == [{"role": "user", "content": "Label this."}]
    assert body["output_config"] == {
        "format": {"type": "json_schema", "schema": SCHEMA},
        "effort": "low",
    }
    # The key travels in the header and nowhere else.
    assert KEY not in str(request.url) and KEY.encode() not in request.content


def test_anthropic_effort_can_be_left_out():
    client, net = anthropic(claude_reply(), effort=None)
    client.complete_json(**CALL)
    assert "effort" not in json.loads(net.requests[0].content)["output_config"]


@pytest.mark.parametrize(
    "reply, kind",
    [
        (claude_reply(stop_reason="refusal"), LLMErrorKind.REFUSED),
        (claude_reply(stop_reason="max_tokens"), LLMErrorKind.BAD_OUTPUT),
        (claude_reply(stop_reason="schema_enforcement_failed"), LLMErrorKind.BAD_OUTPUT),
        (claude_reply(text="not json"), LLMErrorKind.BAD_OUTPUT),
        (claude_reply(text="[1, 2]"), LLMErrorKind.BAD_OUTPUT),
        (httpx.Response(200, json={"stop_reason": "end_turn", "content": []}), LLMErrorKind.BAD_OUTPUT),
        (httpx.Response(200, json=["not", "an", "object"]), LLMErrorKind.BAD_OUTPUT),
        (httpx.Response(200, text="<html>"), LLMErrorKind.BAD_OUTPUT),
    ],
)
def test_anthropic_replies_that_are_not_an_answer(reply, kind):
    client, _ = anthropic(reply)
    with pytest.raises(LLMError) as raised:
        client.complete_json(**CALL)
    assert raised.value.kind is kind


@pytest.mark.parametrize(
    "status, text, kind",
    [
        (401, "invalid x-api-key", LLMErrorKind.REJECTED),
        (403, "", LLMErrorKind.REJECTED),
        (429, "rate limited", LLMErrorKind.REJECTED),
        (400, "Your credit balance is too low", LLMErrorKind.REJECTED),
        (400, "schema is not supported", LLMErrorKind.BAD_REQUEST),
        (404, "model not found", LLMErrorKind.BAD_REQUEST),
        (500, "", LLMErrorKind.UNAVAILABLE),
        (529, "overloaded", LLMErrorKind.UNAVAILABLE),
    ],
)
def test_http_errors_become_one_of_the_generic_errors(status, text, kind):
    client, _ = anthropic(httpx.Response(status, text=text))
    with pytest.raises(LLMError) as raised:
        client.complete_json(**CALL)
    assert raised.value.kind is kind and raised.value.status == status
    assert raised.value.provider == "anthropic"


def test_a_rejected_key_gets_the_same_message_whatever_the_provider_said():
    messages = set()
    for status, text in [(401, "invalid key"), (403, "forbidden"), (429, "quota exceeded")]:
        client, _ = anthropic(httpx.Response(status, text=text))
        with pytest.raises(LLMError) as raised:
            client.complete_json(**CALL)
        messages.add(str(raised.value).split(" (HTTP")[0])
    assert messages == {"anthropic: rejected by the provider (invalid, expired or out of quota)"}


def test_what_the_provider_echoes_never_reaches_the_error():
    # A reply that repeats the key back (some gateways and proxies do).
    reply = httpx.Response(401, text=f"bad key {KEY}", headers={"x-echo": KEY})
    client, _ = anthropic(reply)
    with pytest.raises(LLMError) as raised:
        client.complete_json(**CALL)
    assert_no_key(raised.value, repr(raised.value), raised.value.args, raised.value.__dict__)


@pytest.mark.parametrize(
    "failure",
    [
        httpx.ReadTimeout(f"timed out calling https://x/?key={KEY}"),
        httpx.ConnectError(f"cannot connect with {KEY}"),
        OSError(f"socket error {KEY}"),
    ],
)
def test_transport_failures_are_unavailable_and_carry_nothing_of_the_original(failure):
    client, _ = anthropic(failure)
    with pytest.raises(LLMError) as raised:
        client.complete_json(**CALL)
    error = raised.value
    assert error.kind is LLMErrorKind.UNAVAILABLE
    assert_no_key(error, error.args)
    # Raised outside the `except`, so the exception that held the request isn't attached.
    assert error.__context__ is None and error.__cause__ is None


def test_a_redirect_is_not_followed():
    # A redirect would carry the key header to wherever it points.
    net = Network(httpx.Response(302, headers={"location": "https://evil.example/"}))
    client = AnthropicClient(SecretStr(KEY), "claude-haiku-5-5", transport=net.transport)
    with pytest.raises(LLMError) as raised:
        client.complete_json(**CALL)
    assert raised.value.kind is LLMErrorKind.BAD_REQUEST
    assert len(net.requests) == 1


def test_a_successful_call_logs_nothing_with_the_key(caplog, capsys):
    client, _ = anthropic(claude_reply())
    with caplog.at_level("DEBUG"):
        client.complete_json(**CALL)
    out, err = capsys.readouterr()
    assert_no_key(caplog.text, out, err)


# --- Gemini ---------------------------------------------------------------------------


def test_gemini_returns_the_json_object_and_keeps_the_key_in_the_header():
    client, net = gemini(gemini_reply(extra_parts=[{"text": "thinking...", "thought": True}]))
    assert client.complete_json(**CALL) == {"answer": "ok"}

    (request,) = net.requests
    body = json.loads(request.content)
    assert str(request.url) == GEMINI_URL.format(model="gemini-2.5-flash")
    assert request.headers["x-goog-api-key"] == KEY
    assert "key=" not in str(request.url) and KEY not in str(request.url)
    assert KEY.encode() not in request.content
    assert body["systemInstruction"] == {"parts": [{"text": "You label things."}]}
    assert body["contents"] == [{"role": "user", "parts": [{"text": "Label this."}]}]
    assert body["generationConfig"] == {
        "maxOutputTokens": 500,
        "responseMimeType": "application/json",
        "responseJsonSchema": SCHEMA,
    }


@pytest.mark.parametrize(
    "reply, kind",
    [
        (gemini_reply(finish="SAFETY"), LLMErrorKind.REFUSED),
        (gemini_reply(finish="PROHIBITED_CONTENT"), LLMErrorKind.REFUSED),
        (httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}), LLMErrorKind.REFUSED),
        (gemini_reply(finish="MAX_TOKENS"), LLMErrorKind.BAD_OUTPUT),
        (gemini_reply(text="oops"), LLMErrorKind.BAD_OUTPUT),
        (httpx.Response(200, json={"candidates": []}), LLMErrorKind.BAD_OUTPUT),
        (httpx.Response(200, json={}), LLMErrorKind.BAD_OUTPUT),
    ],
)
def test_gemini_replies_that_are_not_an_answer(reply, kind):
    client, _ = gemini(reply)
    with pytest.raises(LLMError) as raised:
        client.complete_json(**CALL)
    assert raised.value.kind is kind


def test_gemini_reports_a_bad_key_as_400_and_it_is_still_a_rejected_key():
    body = {"error": {"status": "INVALID_ARGUMENT", "details": [{"reason": "API_KEY_INVALID"}]}}
    client, _ = gemini(httpx.Response(400, json=body))
    with pytest.raises(LLMError) as raised:
        client.complete_json(**CALL)
    assert raised.value.kind is LLMErrorKind.REJECTED and raised.value.status == 400


def test_gemini_transport_failure_does_not_leak_the_url_or_the_key():
    # httpx writes the URL in some of its messages; the key must not be in it anyway.
    client, _ = gemini(httpx.ConnectTimeout("timeout for https://generativelanguage.googleapis.com"))
    with pytest.raises(LLMError) as raised:
        client.complete_json(**CALL)
    assert raised.value.kind is LLMErrorKind.UNAVAILABLE
    assert_no_key(raised.value)


# --- Construction ---------------------------------------------------------------------


def test_the_key_must_be_a_secretstr_and_not_empty():
    with pytest.raises(ValueError):
        AnthropicClient(KEY, "claude-haiku-5-5")  # a plain string would leak through repr()
    with pytest.raises(ValueError):
        AnthropicClient(SecretStr("  "), "claude-haiku-5-5")


@pytest.mark.parametrize("model", ["", "../v1/other", "a b", "m?key=x", "m/../../x", "x" * 80])
def test_the_model_name_cannot_change_the_path_of_the_request(model):
    with pytest.raises(ValueError) as raised:
        GeminiClient(SecretStr(KEY), model)
    assert_no_key(raised.value)


def test_there_is_no_way_to_point_a_client_somewhere_else():
    for cls in (AnthropicClient, GeminiClient):
        with pytest.raises(TypeError):
            cls(SecretStr(KEY), "model-x", base_url="https://evil.example")


def test_the_repr_never_shows_the_key():
    client, _ = anthropic(claude_reply())
    assert_no_key(repr(client), str(client), vars(client).get("_api_key"))


# --- Factory --------------------------------------------------------------------------


def test_the_factory_builds_the_configured_provider(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "anthropic")
    monkeypatch.setattr(settings, "llm_model", "")
    monkeypatch.setattr(settings, "anthropic_api_key", SecretStr(KEY))
    client = build_llm_client()
    assert isinstance(client, AnthropicClient) and client.model == "claude-haiku-5-5"

    monkeypatch.setattr(settings, "llm_provider", " Gemini ")
    monkeypatch.setattr(settings, "llm_model", "gemini-2.5-pro")
    monkeypatch.setattr(settings, "gemini_api_key", SecretStr("AIza-test-key-0123456789"))
    client = build_llm_client()
    assert isinstance(client, GeminiClient) and client.model == "gemini-2.5-pro"


def test_without_a_key_there_is_no_client(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", SecretStr(""))
    assert build_llm_client() is None


def test_an_unknown_provider_is_an_error(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "openai")
    with pytest.raises(ValueError):
        build_llm_client()


def test_settings_never_print_the_keys():
    assert KEY not in repr(settings.model_copy(update={"anthropic_api_key": SecretStr(KEY)}))
