"""A stand-in for a model that answers from a script: tests, evaluations and dry runs.

It implements `LLMClient`, so the code under test calls it exactly as it calls a provider,
but it needs no key, no network and costs nothing. It keeps every call it received.

    FakeLLM({"labels": []})                       # the same answer every time
    FakeLLM([first, LLMError(...), third])        # one answer per call, in order
    FakeLLM(lambda n, user: {...})                # computed from the call number and the user message
    FakeLLM.echo()                                # repeats what it was given (the worst-case "model")

An answer that is an exception is raised instead of returned, the way a provider's failure is.
"""
import copy
import re
from typing import Any, Callable, Union

Answer = Union[dict, Exception, list, Callable[[int, str], Any]]

_ECHO = object()
_IDS = re.compile(r'"id":\s*(\d+)')


def instance_from_schema(schema: dict, *, text: str = "", integers=()) -> Any:
    """A value that satisfies `schema`: the first enum value, `text` in every free string,
    the numbers of `integers` in order (then 0), one element per array.

    It is what a model that just repeats its input would answer. Only the keywords the
    schemas of this project use are read: type, properties, items, enum, maxLength, minItems.
    """
    numbers = iter(integers)

    def build(node: dict) -> Any:
        if "enum" in node:
            return node["enum"][0]
        kind = node.get("type")
        if kind == "object":
            return {name: build(child) for name, child in node.get("properties", {}).items()}
        if kind == "array":
            return [build(node.get("items", {})) for _ in range(max(1, node.get("minItems", 0)))]
        if kind == "string":
            limit = node.get("maxLength")
            return text[:limit] if limit else text
        if kind == "integer":
            return next(numbers, 0)
        if kind == "number":
            return 0
        if kind == "boolean":
            return False
        return None

    return build(schema)


def _copy(answer: Any) -> Any:
    return answer if isinstance(answer, Exception) else copy.deepcopy(answer)


class FakeLLM:
    """An `LLMClient` that answers from `answer` (see the module docstring)."""

    def __init__(self, answer: Answer, *, provider: str = "fake", model: str = "fake-model"):
        self._answer = answer
        self.provider = provider
        self.model = model
        # One dict per call: system, user, schema, max_tokens.
        self.calls: list[dict] = []

    @classmethod
    def echo(cls, **kwargs) -> "FakeLLM":
        """Answers with a valid object whose every string is the user message it was given and
        whose integers are the ids found in it: whatever the data says reaches the output."""
        return cls(_ECHO, **kwargs)

    def complete_json(self, *, system: str, user: str, schema: dict, max_tokens: int) -> dict:
        self.calls.append({"system": system, "user": user, "schema": schema, "max_tokens": max_tokens})
        result = self._next(len(self.calls), user, schema)
        if isinstance(result, Exception):
            raise result
        return result

    def _next(self, number: int, user: str, schema: dict) -> Any:
        answer = self._answer
        if answer is _ECHO:
            ids = [int(found) for found in _IDS.findall(user)]
            return instance_from_schema(schema, text=user, integers=ids)
        if isinstance(answer, list):
            if number > len(answer):
                raise AssertionError(f"FakeLLM was called {number} times but has {len(answer)} answers")
            return _copy(answer[number - 1])
        if callable(answer):
            return answer(number, user)
        return _copy(answer)
