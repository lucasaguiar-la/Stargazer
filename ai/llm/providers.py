"""LLM providers over plain HTTP (httpx), each at one fixed official endpoint.

Why not the vendors' SDKs: they read their base URL (and a proxy) from the
environment, keep the key in a long-lived client, and hide what a request carries.
Here the endpoint is a constant, no argument can change it, and the key is read from
its `SecretStr` only to build the headers of one request.

What keeps a key out of everything else:

- It travels in a header, never in the URL or the body (httpx puts the URL in the
  text of its exceptions; Gemini's `?key=` form would leak through them).
- No reply text and no exception text is ever copied into an `LLMError`.
- The failure is raised after the `except` block, so the original exception (which
  holds the request) isn't kept as the `__context__` of ours.
- Redirects are not followed and the environment's proxy settings are ignored.
"""
import json
import re
from typing import Optional

import httpx
from pydantic import SecretStr

from ai.llm.base import LLMError, LLMErrorKind

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

# The model goes into a URL path: only the characters of real model names get through.
_MODEL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")

# Replies to a 400 that really mean "this key can't be used", not "your request is wrong".
_REJECTED_400 = (
    "api_key_invalid", "api key not valid", "api key expired", "credit balance",
    "billing", "quota", "authentication", "permission",
)

# Gemini finish reasons that are the safety filters declining, not a technical stop.
_GEMINI_REFUSALS = frozenset(
    {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION", "IMAGE_SAFETY"}
)


def _classify_status(status: int, reply: str) -> LLMErrorKind:
    if status in (401, 402, 403, 429):
        return LLMErrorKind.REJECTED
    if status == 400 and any(marker in reply for marker in _REJECTED_400):
        return LLMErrorKind.REJECTED
    if status in (408, 409, 425) or status >= 500:
        return LLMErrorKind.UNAVAILABLE
    return LLMErrorKind.BAD_REQUEST


def _parse_object(provider: str, text: Optional[str]) -> dict:
    """`text` as a JSON object, or `BAD_OUTPUT`."""
    parsed = None
    if text:
        try:
            parsed = json.loads(text)
        except (ValueError, RecursionError):
            parsed = None
    if not isinstance(parsed, dict):
        raise LLMError(provider, LLMErrorKind.BAD_OUTPUT)
    return parsed


class _HttpClient:
    provider = ""

    def __init__(
        self,
        api_key: SecretStr,
        model: str,
        *,
        timeout: float = 60.0,
        transport: Optional[httpx.BaseTransport] = None,
    ):
        if not isinstance(api_key, SecretStr) or not api_key.get_secret_value().strip():
            raise ValueError("an API key (as a SecretStr) is required")
        if not _MODEL_NAME.fullmatch(model or ""):
            raise ValueError("invalid model name")
        self._api_key = api_key
        self.model = model
        self._timeout = timeout
        self._transport = transport  # tests only: a fake network

    def __repr__(self) -> str:
        return f"{type(self).__name__}(model={self.model!r})"

    # -- the part that differs per provider -------------------------------------------

    def _request(self, system: str, user: str, schema: dict, max_tokens: int):
        """(url, headers, body) of one call."""
        raise NotImplementedError

    def _extract_text(self, data: dict) -> Optional[str]:
        """The answer's text from a 200 reply, or raise `REFUSED`/`BAD_OUTPUT`."""
        raise NotImplementedError

    # -- the part that is the same ------------------------------------------------------

    def complete_json(self, *, system: str, user: str, schema: dict, max_tokens: int) -> dict:
        url, headers, body = self._request(system, user, schema, max_tokens)
        response, failure = None, None
        try:
            with httpx.Client(
                timeout=httpx.Timeout(self._timeout, connect=10.0),
                follow_redirects=False,
                trust_env=False,
                transport=self._transport,
            ) as client:
                response = client.post(url, headers=headers, json=body)
        except Exception:  # noqa: BLE001 - whatever the transport raised holds the request
            failure = LLMErrorKind.UNAVAILABLE
        if failure is not None:
            raise LLMError(self.provider, failure)

        if response.status_code != 200:
            kind = _classify_status(response.status_code, response.text[:2000].lower())
            raise LLMError(self.provider, kind, response.status_code)

        try:
            data = response.json()
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise LLMError(self.provider, LLMErrorKind.BAD_OUTPUT)
        return _parse_object(self.provider, self._extract_text(data))


class AnthropicClient(_HttpClient):
    provider = "anthropic"

    def __init__(self, *args, effort: Optional[str] = "low", **kwargs):
        super().__init__(*args, **kwargs)
        self._effort = effort

    def _request(self, system, user, schema, max_tokens):
        output_config: dict = {"format": {"type": "json_schema", "schema": schema}}
        if self._effort:
            output_config["effort"] = self._effort
        headers = {
            "x-api-key": self._api_key.get_secret_value(),
            "anthropic-version": ANTHROPIC_VERSION,
        }
        body = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "output_config": output_config,
        }
        return ANTHROPIC_URL, headers, body

    def _extract_text(self, data):
        stop_reason = data.get("stop_reason")
        if stop_reason == "refusal":
            raise LLMError(self.provider, LLMErrorKind.REFUSED)
        if stop_reason != "end_turn":  # max_tokens, schema_enforcement_failed, ...
            raise LLMError(self.provider, LLMErrorKind.BAD_OUTPUT)
        blocks = data.get("content")
        texts = [
            b.get("text")
            for b in (blocks if isinstance(blocks, list) else [])
            if isinstance(b, dict) and b.get("type") == "text"
        ]
        # Thinking blocks come first; the answer is the last text block.
        return texts[-1] if texts and isinstance(texts[-1], str) else None


class GeminiClient(_HttpClient):
    provider = "gemini"

    def _request(self, system, user, schema, max_tokens):
        headers = {"x-goog-api-key": self._api_key.get_secret_value()}
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "maxOutputTokens": max_tokens,
                "responseMimeType": "application/json",
                "responseJsonSchema": schema,
            },
        }
        return GEMINI_URL.format(model=self.model), headers, body

    def _extract_text(self, data):
        feedback = data.get("promptFeedback")
        if isinstance(feedback, dict) and feedback.get("blockReason"):
            raise LLMError(self.provider, LLMErrorKind.REFUSED)
        candidates = data.get("candidates")
        candidate = candidates[0] if isinstance(candidates, list) and candidates else None
        if not isinstance(candidate, dict):
            raise LLMError(self.provider, LLMErrorKind.BAD_OUTPUT)
        finish = candidate.get("finishReason")
        if finish in _GEMINI_REFUSALS:
            raise LLMError(self.provider, LLMErrorKind.REFUSED)
        if finish not in (None, "STOP"):  # MAX_TOKENS, MALFORMED_FUNCTION_CALL, ...
            raise LLMError(self.provider, LLMErrorKind.BAD_OUTPUT)
        content = candidate.get("content")
        parts = content.get("parts") if isinstance(content, dict) else None
        texts = [
            p["text"]
            for p in (parts if isinstance(parts, list) else [])
            if isinstance(p, dict) and isinstance(p.get("text"), str) and not p.get("thought")
        ]
        return "".join(texts) or None
