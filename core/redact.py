"""Masks credentials that libraries copy into error messages and logs.

`requests` puts the full URL, query string included, in the text of its
exceptions, and Adzuna takes its credentials there. These messages are logged,
stored in `collector_runs` and served by the public `/collector/status`.

API keys of the LLM providers are masked by their shape, wherever they show up
(a header dump, a URL, a message), so a slip elsewhere still doesn't leak one.
"""
import re
from typing import Optional

_SECRET_PARAM = re.compile(
    r"(?i)(?<=[?&])(app_id|app_key|api_key|apikey|key|token|access_token|client_secret)=[^&\s'\"]+"
)

# Anthropic (`sk-ant-...`), OpenAI-style (`sk-...`, `sk-proj-...`) and Google (`AIza...`) keys,
# and `Bearer` tokens.
_API_KEY = re.compile(
    r"(?i)\bsk-[a-z0-9_\-]{8,}|\bAIza[0-9a-z_\-]{20,}|\bBearer\s+[a-z0-9._~+/\-]{8,}=*"
)

# The value of a key header, whatever its shape: `x-api-key: ...`, `'x-goog-api-key': '...'`.
_KEY_HEADER = re.compile(
    r"(?i)(\bx-(?:user-|goog-)?api-key['\"]?\s*[:=]\s*['\"]?)[^\s'\",;}]{4,}"
)


def redact_secrets(text: Optional[str]) -> Optional[str]:
    """`text` with credential query parameters, key headers and API keys replaced by `***`."""
    if not text:
        return text
    text = _SECRET_PARAM.sub(r"\1=***", text)
    text = _KEY_HEADER.sub(r"\1***", text)
    return _API_KEY.sub("***", text)
