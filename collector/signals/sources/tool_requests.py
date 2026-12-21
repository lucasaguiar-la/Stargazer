import html
import time
from typing import Optional, Sequence

import requests

from collector.signals.base import (
    USER_AGENT,
    Signal,
    SignalSource,
    SignalType,
    SourceError,
    from_timestamp,
    logger,
)
from collector.signals.pain_kinds import PainKind
from collector.signals.sources.hackernews import API_URL, ITEM_URL, title_matches
from collector.signals.stackexchange import get_questions
from collector.signals.themes import extract_themes
from collector.signals.tool_requests import HN_SEARCH_PHRASES, is_tool_request
from config.settings import settings

HN_PAGE_SIZE = 100


class ToolRequestsSource(SignalSource):
    """Pain: people asking whether a tool exists ("is there a tool for...?").

    Two places, both a gap by definition, so each item is a `new_tool` pain:

    - Ask HN titles that read as a request for a tool, library, app or service.
      Those have no language tag, so they are searched once, not per language,
      and filed under the language their title names; the ones that name none are
      kept with no language.
    - Software Recommendations (Stack Exchange), tagged with the language. Questions
      that already have an accepted answer are left out: the tool was found.
    """

    name = "tool_requests"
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
            settings.signals_tool_requests_within_days if within_days is None else within_days
        )
        self._min_score = (
            settings.signals_tool_requests_min_score if min_score is None else min_score
        )
        self._session = requests.Session()
        self._session.headers.update({"Accept": "application/json", "User-Agent": USER_AGENT})

    # --- Software Recommendations, one call per language ------------------------

    def fetch_topic(self, topic: str, limit: int) -> list[Signal]:
        params = {
            "site": "softwarerecs",
            "tagged": topic,
            "sort": "votes",
            "order": "desc",
            "pagesize": min(limit * 2, 100),  # some are closed or solved, and dropped below
            "fromdate": int(time.time()) - self._within_days * 86400,
        }
        items = get_questions(self._session, "/questions", params, self._api_key)

        signals: list[Signal] = []
        for item in items:
            score = int(item.get("score", 0))
            if item.get("closed_date") or item.get("accepted_answer_id") or score < self._min_score:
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
                    pain_kind=PainKind.NEW_TOOL.value,
                )
            )
            if len(signals) >= limit:
                break
        return signals

    # --- Ask HN, once for all languages ----------------------------------------

    def _ask_hn_hits(self) -> list[dict]:
        """Ask HN posts whose title asks for a tool, one search per phrase, deduplicated."""
        since = int(time.time()) - self._within_days * 86400
        hits: dict[str, dict] = {}
        for phrase in HN_SEARCH_PHRASES:
            response = self._session.get(
                API_URL,
                params={
                    "query": f'"{phrase}"',
                    "tags": "ask_hn",
                    "restrictSearchableAttributes": "title",
                    "numericFilters": f"created_at_i>{since},points>={self._min_score}",
                    "hitsPerPage": HN_PAGE_SIZE,
                },
                timeout=30,
            )
            response.raise_for_status()
            for hit in response.json().get("hits", []):
                title = (hit.get("title") or "").strip()
                if title and is_tool_request(title):
                    hits.setdefault(hit["objectID"], hit)
        return list(hits.values())

    def _ask_hn(self, topics: Sequence[str], limit: int) -> list[Signal]:
        per_topic: dict[str, list[Signal]] = {}
        for hit in self._ask_hn_hits():
            title = hit["title"].strip()
            points = int(hit.get("points") or 0)
            # Under every language its title names; "" when it names none.
            named = [t for t in topics if title_matches(title, t)] or [""]
            for topic in named:
                per_topic.setdefault(topic, []).append(
                    Signal(
                        source=self.name,
                        type=self.signal_type,
                        title=title,
                        url=ITEM_URL.format(hit["objectID"]),
                        tags=(topic,) if topic else (),
                        metric=points,
                        metric_label="points",
                        reactions_total=points,
                        comments_count=int(hit.get("num_comments") or 0),
                        topic=topic,
                        published_at=from_timestamp(hit["created_at_i"]),
                        pain_kind=PainKind.NEW_TOOL.value,
                    )
                )
        signals: list[Signal] = []
        for found in per_topic.values():
            found.sort(key=lambda s: (s.metric, s.comments_count or 0), reverse=True)
            signals.extend(found[:limit])
        return signals

    # --- both ---------------------------------------------------------------------

    def fetch(self, topics: Sequence[str], limit_per_topic: int) -> list[Signal]:
        """Ask HN once, then Software Recommendations per language, isolating each failure.

        Raises SourceError only when every call failed. What failed is kept in
        `last_failures`, so a run that lost part of it is reported as partial.
        """
        signals: list[Signal] = []
        failures: list[str] = []
        self.last_failures = failures
        calls = 1 + len(topics)
        try:
            signals.extend(self._ask_hn(topics, limit_per_topic))
        except Exception as exc:
            logger.warning("Signal source %s failed for Ask HN: %s", self.name, exc)
            failures.append(f"ask-hn: {exc}")
        for topic in topics:
            try:
                signals.extend(self.fetch_topic(topic, limit_per_topic))
            except Exception as exc:
                logger.warning("Signal source %s failed for topic %s: %s", self.name, topic, exc)
                failures.append(f"{topic}: {exc}")
        if len(failures) == calls:
            raise SourceError(f"{self.name} failed for all calls ({failures[0]})")
        return signals
