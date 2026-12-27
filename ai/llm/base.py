"""A provider-neutral way to ask an LLM for a JSON object.

Everything that talks to a model goes through `LLMClient.complete_json`: the batch
labelling of the signals (operator key) and, later, the idea generation (also with a
key a visitor brings). So one code path carries every key, and its tests cover it.

Errors are built from fixed text only: provider, kind and HTTP status. The text of a
provider's reply and the text of the transport's exceptions can echo what was sent
(headers, URL), so neither ever reaches an `LLMError`, a log line or a stored run.
"""
from enum import Enum
from typing import Optional, Protocol


class LLMErrorKind(str, Enum):
    # 401/403/402/429 or an invalid/expired key or exhausted quota. The provider's own
    # distinction between those is deliberately not passed on: telling a wrong key from
    # a right one would make an endpoint that takes keys into a way of testing them.
    REJECTED = "rejected"
    BAD_REQUEST = "bad_request"  # the provider refused what we sent (model name, schema)
    UNAVAILABLE = "unavailable"  # timeout, network failure, 5xx, overloaded
    REFUSED = "refused"  # the model (or its safety filter) declined to answer
    BAD_OUTPUT = "bad_output"  # truncated, not JSON, or not a JSON object


_MESSAGES = {
    LLMErrorKind.REJECTED: "rejected by the provider (invalid, expired or out of quota)",
    LLMErrorKind.BAD_REQUEST: "the provider refused the request",
    LLMErrorKind.UNAVAILABLE: "the provider is unavailable or timed out",
    LLMErrorKind.REFUSED: "the model declined to answer",
    LLMErrorKind.BAD_OUTPUT: "the model did not return a usable JSON object",
}


class LLMError(Exception):
    """A failed model call, described without anything the provider or the network said."""

    def __init__(self, provider: str, kind: LLMErrorKind, status: Optional[int] = None):
        self.provider = provider
        self.kind = kind
        self.status = status
        suffix = f" (HTTP {status})" if status else ""
        super().__init__(f"{provider}: {_MESSAGES[kind]}{suffix}")


class LLMClient(Protocol):
    provider: str
    model: str

    def complete_json(
        self, *, system: str, user: str, schema: dict, max_tokens: int
    ) -> dict:
        """The model's answer as a JSON object that follows `schema`.

        `schema` is a JSON Schema (object at the top, `additionalProperties: false`,
        enums for closed sets). Providers enforce it on their side, but a caller must
        validate what it uses anyway. Raises `LLMError`, nothing else.
        """
        ...
