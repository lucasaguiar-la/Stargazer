"""Masks credentials that HTTP libraries copy into error messages.

`requests` puts the full URL, query string included, in the text of its
exceptions, and Adzuna takes its credentials there. These messages are logged,
stored in `collector_runs` and served by the public `/collector/status`.
"""
import re
from typing import Optional

_SECRET_PARAM = re.compile(
    r"(?i)(?<=[?&])(app_id|app_key|api_key|apikey|key|token|access_token|client_secret)=[^&\s'\"]+"
)


def redact_secrets(text: Optional[str]) -> Optional[str]:
    """`text` with the value of every credential query parameter replaced by `***`."""
    return _SECRET_PARAM.sub(r"\1=***", text) if text else text
