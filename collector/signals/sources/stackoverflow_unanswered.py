import html
import time
from typing import Optional

import requests

from collector.signals.base import Signal, SignalSource, SignalType, from_timestamp
from collector.signals.stackexchange import get_questions
from collector.signals.themes import extract_themes
from config.settings import settings


class StackOverflowUnansweredSource(SignalSource):
    """Pain: questions tagged with a language that nobody has answered, by votes.

    A question with votes and no answer is a need the community has not met. One
    that gets answered drops out of the Stack Exchange `no-answers` list, and so out
    of the pains list, like a closed GitHub issue. Closed questions (duplicates,
    off-topic) are left out and so are the ones under `min_score` votes.
    """

    name = "stackoverflow_unanswered"
    signal_type = SignalType.PAIN
    in_topic_analytics = False

    def __init__(
        self,
        api_key: Optional[str] = None,
        within_days: Optional[int] = None,
        min_score: Optional[int] = None,
    ) -> None:
        self._api_key = settings.stackexchange_key if api_key is None else api_key
        self._within_days = (
            settings.signals_stackoverflow_unanswered_within_days
            if within_days is None
            else within_days
        )
        self._min_score = (
            settings.signals_stackoverflow_unanswered_min_score
            if min_score is None
            else min_score
        )
        self._session = requests.Session()
        self._session.headers.update({"Accept": "application/json"})

    def fetch_topic(self, topic: str, limit: int) -> list[Signal]:
        params = {
            "site": "stackoverflow",
            "tagged": topic,
            "sort": "votes",
            "order": "desc",
            "pagesize": min(limit * 2, 100),  # some are closed, and dropped below
            "fromdate": int(time.time()) - self._within_days * 86400,
        }
        items = get_questions(self._session, "/questions/no-answers", params, self._api_key)

        signals: list[Signal] = []
        for item in items:
            score = int(item.get("score", 0))
            if item.get("closed_date") or item.get("answer_count") or score < self._min_score:
                continue
            signals.append(
                Signal(
                    source=self.name,
                    type=self.signal_type,
                    title=html.unescape(item["title"]),
                    url=item["link"],
                    tags=tuple(item.get("tags") or [topic]),
                    themes=extract_themes(item.get("tags") or []),
                    metric=score,
                    metric_label="score",
                    reactions_total=score,
                    topic=topic,
                    published_at=from_timestamp(item["creation_date"]),
                )
            )
            if len(signals) >= limit:
                break
        return signals
