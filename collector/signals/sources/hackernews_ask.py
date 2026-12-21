import time
from typing import Optional

import requests

from collector.market_client import LANGUAGE_KEYWORD_OVERRIDES
from collector.signals.base import (
    USER_AGENT,
    Signal,
    SignalSource,
    SignalType,
    from_timestamp,
)
from collector.signals.sources.hackernews import API_URL, ITEM_URL, title_matches
from collector.signals.tool_requests import is_tool_request
from config.settings import settings


class HackerNewsAskSource(SignalSource):
    """Pain: Ask HN posts that mention a language, by points.

    What people ask the community about a language, with the discussion it caused:
    the comments are the engagement. The "is there a tool for...?" questions are
    left to the `tool_requests` source, so one question is not listed twice.
    """

    name = "hackernews_ask"
    signal_type = SignalType.PAIN
    in_topic_analytics = False

    def __init__(self, within_days: Optional[int] = None, min_points: Optional[int] = None) -> None:
        self._within_days = (
            settings.signals_hackernews_ask_within_days if within_days is None else within_days
        )
        self._min_points = (
            settings.signals_hackernews_ask_min_points if min_points is None else min_points
        )
        self._session = requests.Session()
        self._session.headers.update({"Accept": "application/json", "User-Agent": USER_AGENT})

    def fetch_topic(self, topic: str, limit: int) -> list[Signal]:
        keyword = LANGUAGE_KEYWORD_OVERRIDES.get(topic, topic)
        since = int(time.time()) - self._within_days * 86400
        response = self._session.get(
            API_URL,
            params={
                "query": keyword,
                "tags": "ask_hn",
                "restrictSearchableAttributes": "title",
                "numericFilters": f"created_at_i>{since},points>={self._min_points}",
                # Fetch extra: the title filters below drop false matches.
                "hitsPerPage": min(limit * 3, 100),
            },
            timeout=30,
        )
        response.raise_for_status()

        signals: list[Signal] = []
        for hit in response.json().get("hits", []):
            title = (hit.get("title") or "").strip()
            if not title or not title_matches(title, topic) or is_tool_request(title):
                continue
            points = int(hit.get("points") or 0)
            signals.append(
                Signal(
                    source=self.name,
                    type=self.signal_type,
                    title=title,
                    # Ask HN has no external link: the discussion is the item.
                    url=ITEM_URL.format(hit["objectID"]),
                    tags=(topic,),
                    metric=points,
                    metric_label="points",
                    reactions_total=points,
                    comments_count=int(hit.get("num_comments") or 0),
                    topic=topic,
                    published_at=from_timestamp(hit["created_at_i"]),
                )
            )
            if len(signals) >= limit:
                break
        return signals
