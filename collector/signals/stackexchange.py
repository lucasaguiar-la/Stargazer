"""The Stack Exchange API call the Stack Overflow and Software Recommendations sources share."""
import logging
from typing import Optional

import requests

API_BASE = "https://api.stackexchange.com/2.3"

# Quota: 300 requests/day without a key, 10,000 with the free one.
LOW_QUOTA = 30

logger = logging.getLogger("stargazer.signals")


def get_questions(
    session: requests.Session, path: str, params: dict, api_key: Optional[str]
) -> list[dict]:
    """The `items` of a questions endpoint (`path` such as "/questions/no-answers").

    Raises when the API asks to back off: it asks clients to pause after a throttled
    call, and honouring it avoids a temporary ban. `SignalSource.fetch` isolates the
    failure to the topic that hit it.
    """
    params = dict(params)
    if api_key:
        params["key"] = api_key
    response = session.get(API_BASE + path, params=params, timeout=30)
    response.raise_for_status()
    payload = response.json()
    if payload.get("backoff"):
        raise RuntimeError(f"Stack Exchange asked to back off {payload['backoff']}s")
    quota = payload.get("quota_remaining")
    if quota is not None and quota < LOW_QUOTA:
        logger.warning(
            "Stack Exchange quota is low (%s requests left today); set STACKEXCHANGE_KEY "
            "for 10,000/day", quota,
        )
    return payload.get("items", [])
