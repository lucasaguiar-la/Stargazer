"""The client the operator configured (`LLM_PROVIDER`, `LLM_MODEL`, the provider's key)."""
import logging
from typing import Optional

from ai.llm.base import LLMClient
from ai.llm.providers import AnthropicClient, GeminiClient
from config.settings import settings

logger = logging.getLogger("stargazer.llm")

PROVIDERS = ("anthropic", "gemini")
DEFAULT_MODELS = {"anthropic": "claude-haiku-5-5", "gemini": "gemini-3.5-flash-lite"}


def build_llm_client() -> Optional[LLMClient]:
    """A client for the configured provider, or None when it has no key.

    Raises ValueError for a provider that isn't supported.
    """
    provider = settings.llm_provider.strip().lower()
    if provider not in PROVIDERS:
        raise ValueError(f"LLM_PROVIDER must be one of {', '.join(PROVIDERS)}")
    model = settings.llm_model.strip() or DEFAULT_MODELS[provider]
    timeout = settings.llm_timeout_seconds

    if provider == "anthropic":
        key = settings.anthropic_api_key
        return AnthropicClient(key, model, timeout=timeout) if _has(key) else None
    key = settings.gemini_api_key
    return GeminiClient(key, model, timeout=timeout) if _has(key) else None


def _has(key) -> bool:
    return bool(key.get_secret_value().strip())
