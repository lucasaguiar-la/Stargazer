from unittest.mock import MagicMock, patch

import pytest

from collector.signals.base import SignalType, SourceError
from collector.signals.registry import SOURCES
from core.signal_sources import pain_sources
from collector.signals.sources import (
    HackerNewsAskSource,
    StackOverflowUnansweredSource,
    ToolRequestsSource,
)
from collector.signals.tool_requests import is_tool_request
from config.settings import Settings

CREATED = 1763640000  # 2025-11-20


def _response(payload):
    resp = MagicMock()
    resp.json.return_value = payload
    resp.raise_for_status.return_value = None
    return resp


def _question(qid, score=10, **extra):
    return {
        "title": f"Question &amp; {qid}",
        "link": f"https://example.com/q/{qid}",
        "tags": ["python", "pandas"],
        "score": score,
        "answer_count": 0,
        "creation_date": CREATED,
        **extra,
    }


def _hit(oid, title, points=10, comments=3):
    return {
        "objectID": str(oid), "title": title, "points": points, "num_comments": comments,
        "created_at_i": CREATED,
    }


# --- what reads as a request for a tool -------------------------------------------

@pytest.mark.parametrize(
    "title",
    [
        "Ask HN: Is there a tool to categorize and summarize all of my bookmarks?",
        "Is there a tool for testing the performance of multiple LLMs / LLM APIs?",
        "Ask HN: Are there any open source libraries for PDF parsing?",
        "Ask HN: Is there an open source alternative to Notion?",
        "Ask HN: Is there anything like Obsidian but with real-time sync?",
        "Ask HN: Looking for a tool that turns screenshots into tests",
        "Ask HN: Searching for an app to track my reading",
        "Ask HN: Alternative to Heroku?",
        "Ask HN: What are alternatives to Upwork for side gigs?",
        "Ask HN: Any good alternative to MinIO?",
    ],
)
def test_titles_that_ask_whether_a_tool_exists(title):
    assert is_tool_request(title)


@pytest.mark.parametrize(
    "title",
    [
        "Ask HN: Why Did Python Win?",
        "Ask HN: What tool do you use for backups?",
        "Show HN: A tool for testing the performance of LLMs",
        "Ask HN: Is there a way to use a library from Go?",
        "Ask HN: Is there a future for Rust in games?",
        "Ask HN: How do you find the alternatives you trust",
        "TCNs as Alternative to Transformers?",
        "Show HN: An alternative to Redis written in Rust",
    ],
)
def test_other_titles_are_not_requests_for_a_tool(title):
    assert not is_tool_request(title)


# --- Stack Overflow, unanswered -------------------------------------------------------

def test_unanswered_questions_become_pain_signals():
    source = StackOverflowUnansweredSource(api_key="k", within_days=30, min_score=3)
    payload = {"items": [_question(1, score=9)]}
    with patch.object(source._session, "get", return_value=_response(payload)) as get:
        [signal] = source.fetch_topic("python", 5)

    assert get.call_args.args[0].endswith("/questions/no-answers")
    params = get.call_args.kwargs["params"]
    assert params["site"] == "stackoverflow" and params["tagged"] == "python"
    assert params["sort"] == "votes" and params["key"] == "k" and "fromdate" in params
    assert signal.source == "stackoverflow_unanswered" and signal.type is SignalType.PAIN
    assert signal.title == "Question & 1"  # HTML entities undone
    assert signal.url == "https://example.com/q/1" and signal.tags == ("python", "pandas")
    assert (signal.metric, signal.metric_label, signal.reactions_total) == (9, "score", 9)
    assert signal.comments_count is None and signal.topic == "python" and signal.pain_kind is None


def test_closed_answered_and_unloved_questions_are_dropped():
    source = StackOverflowUnansweredSource(api_key="", within_days=30, min_score=3)
    payload = {
        "items": [
            _question(1, score=9, closed_date=1763640100),
            _question(2, score=9, answer_count=1),
            _question(3, score=2),
            _question(4, score=3),
        ]
    }
    with patch.object(source._session, "get", return_value=_response(payload)):
        signals = source.fetch_topic("python", 5)
    assert [s.url for s in signals] == ["https://example.com/q/4"]


def test_unanswered_stops_at_the_limit_and_honours_backoff():
    source = StackOverflowUnansweredSource(api_key="", within_days=30, min_score=0)
    payload = {"items": [_question(i) for i in range(1, 6)]}
    with patch.object(source._session, "get", return_value=_response(payload)):
        assert len(source.fetch_topic("python", 2)) == 2
    with patch.object(source._session, "get", return_value=_response({"items": [], "backoff": 5})):
        with pytest.raises(RuntimeError, match="back off"):
            source.fetch_topic("python", 2)


# --- Ask HN ---------------------------------------------------------------------------

def test_ask_hn_posts_become_pain_signals_with_their_discussion():
    source = HackerNewsAskSource(within_days=30, min_points=5)
    payload = {
        "hits": [
            _hit(1, "Ask HN: Why Did Python Win?", points=53, comments=154),
            _hit(2, "Ask HN: Is there a tool to profile Python code?"),  # tool_requests' own
            _hit(3, "Ask HN: Is Pythonic code dead?"),  # not the whole word
            _hit(4, "Ask HN: Anyone using Rust at work?"),
        ]
    }
    with patch.object(source._session, "get", return_value=_response(payload)) as get:
        [signal] = source.fetch_topic("python", 5)

    params = get.call_args.kwargs["params"]
    assert params["tags"] == "ask_hn" and params["query"] == "python"
    assert params["restrictSearchableAttributes"] == "title"
    assert params["numericFilters"].endswith(",points>=5")
    assert signal.source == "hackernews_ask" and signal.type is SignalType.PAIN
    assert signal.url == "https://news.ycombinator.com/item?id=1"
    assert (signal.metric, signal.metric_label) == (53, "points")
    assert (signal.reactions_total, signal.comments_count) == (53, 154)
    assert signal.topic == "python" and signal.tags == ("python",)


# --- "is there a tool for...?" ----------------------------------------------------------

def _tool_source(**kwargs):
    kwargs.setdefault("api_key", "")
    kwargs.setdefault("within_days", 365)
    kwargs.setdefault("min_score", 1)
    return ToolRequestsSource(**kwargs)


def test_software_recommendations_questions_without_an_accepted_answer_are_new_tool_pains():
    source = _tool_source()
    payload = {
        "items": [
            _question(1, score=4),
            _question(2, score=4, accepted_answer_id=99),  # the tool was found
            _question(3, score=4, closed_date=1763640100),
            _question(4, score=0),
        ]
    }
    with patch.object(source._session, "get", return_value=_response(payload)) as get:
        [signal] = source.fetch_topic("python", 5)
    params = get.call_args.kwargs["params"]
    assert params["site"] == "softwarerecs" and params["tagged"] == "python"
    assert signal.source == "tool_requests" and signal.type is SignalType.PAIN
    assert signal.pain_kind == "new_tool" and signal.metric_label == "score"


def _hn_search(source, hits_by_phrase):
    """Make the Algolia calls of the source answer by the phrase they ask for."""

    def get(url, params, timeout):
        phrase = params["query"].strip('"')
        return _response({"hits": hits_by_phrase.get(phrase, [])})

    return patch.object(source._session, "get", side_effect=get)


def test_ask_hn_requests_are_filed_under_the_language_their_title_names():
    source = _tool_source()
    hits = {
        "is there a tool": [
            _hit(1, "Ask HN: Is there a tool to lint Python notebooks?", points=7),
            _hit(2, "Ask HN: Is there a tool to scrape a website for LLM reading?", points=9),
            _hit(3, "Ask HN: Why Did Python Win?"),  # not a request: dropped
        ],
        "is there a library": [
            _hit(1, "Ask HN: Is there a tool to lint Python notebooks?", points=7),  # again
            _hit(4, "Ask HN: Is there a library for Go and Python bindings?", points=3),
        ],
    }
    with _hn_search(source, hits):
        signals = source._ask_hn(["python", "go"], 10)

    by_topic = {}
    for s in signals:
        by_topic.setdefault(s.topic, []).append(s.url.rsplit("=", 1)[1])
    assert by_topic == {"python": ["1", "4"], "": ["2"], "go": ["4"]}
    languageless = next(s for s in signals if s.topic == "")
    assert languageless.tags == () and languageless.pain_kind == "new_tool"
    assert (languageless.metric, languageless.metric_label) == (9, "points")
    assert languageless.comments_count == 3


def test_each_language_keeps_its_most_voted_requests_up_to_the_limit():
    source = _tool_source()
    hits = {
        "is there a tool": [
            _hit(i, f"Ask HN: Is there a tool for Rust job {i}?", points=i) for i in range(1, 6)
        ]
    }
    with _hn_search(source, hits):
        signals = source._ask_hn(["rust"], 2)
    assert [s.metric for s in signals] == [5, 4]


def test_fetch_keeps_what_worked_and_reports_the_rest_as_partial():
    source = _tool_source()
    with patch.object(source, "_ask_hn", side_effect=RuntimeError("algolia down")), patch.object(
        source, "fetch_topic", side_effect=[["a"], RuntimeError("quota")]
    ):
        assert source.fetch(["python", "go"], 5) == ["a"]
    assert source.last_failures == ["ask-hn: algolia down", "go: quota"]


def test_fetch_fails_only_when_every_call_failed():
    source = _tool_source()
    with patch.object(source, "_ask_hn", side_effect=RuntimeError("down")), patch.object(
        source, "fetch_topic", side_effect=RuntimeError("down")
    ):
        with pytest.raises(SourceError):
            source.fetch(["python"], 5)


# --- registry and settings -----------------------------------------------------------------

def test_the_new_sources_are_pains_left_out_of_the_topic_analytics():
    for name in ("stackoverflow_unanswered", "hackernews_ask", "tool_requests"):
        assert name in pain_sources()
        assert SOURCES[name].signal_type is SignalType.PAIN
        assert SOURCES[name].in_topic_analytics is False


def test_run_names_fit_the_collector_runs_column():
    assert all(len(f"signals:{name}") <= 32 for name in SOURCES)


def test_defaults_and_validation():
    cfg = Settings(_env_file=None)
    assert cfg.signals_stackoverflow_unanswered_enabled and cfg.signals_hackernews_ask_enabled
    assert cfg.signals_tool_requests_enabled
    assert cfg.signals_stackoverflow_unanswered_min_score == 3
    assert cfg.signals_hackernews_ask_min_points == 5
    with pytest.raises(ValueError):
        Settings(_env_file=None, signals_tool_requests_within_days=0)
