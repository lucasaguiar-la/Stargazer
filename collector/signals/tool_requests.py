"""Telling a "is there a tool for...?" question from any other question.

A person asking whether a tool exists is a pain of the clearest kind: a need with
no known answer. Hacker News has no tag for it, so the title is read; the
questions of Software Recommendations (Stack Exchange) are all of this kind and
need no reading.
"""
import re

_THING = (
    r"(?:tool|tools|library|libraries|lib|app|apps|software|service|services|package|packages"
    r"|plugin|extension|framework|platform|solution|alternative|alternatives)"
)

# Up to three words between the article and the thing: "an open source library" is a
# request for one, "a way to use a library" is not.
_WORDS = r"(?:[\w/+#.-]+ ){0,3}?"

_PATTERNS = [
    # "Is there a tool to...", "Are there any open source libraries for..."
    re.compile(rf"\b(?:is|are) there (?:a|an|any|some) {_WORDS}{_THING}\b", re.IGNORECASE),
    # "Is there anything like X?", "Is there something similar to X?"
    re.compile(r"\b(?:is|are) there (?:anything|something) (?:like|similar)\b", re.IGNORECASE),
    # "Looking for a tool that...", "Searching for an alternative to..."
    re.compile(
        rf"\b(?:looking|searching|in search) for (?:a|an|any|some) {_WORDS}{_THING}\b",
        re.IGNORECASE,
    ),
    # "Alternative to Notion?" (a title that starts with it), "What are alternatives to X",
    # "Any good alternative to X": not "X as an alternative to Y", which is research.
    re.compile(r"(?:^|:\s*)(?:any |a |some )?(?:good |best |open[- ]source |free )*alternatives? (?:to|for)\b", re.IGNORECASE),
    re.compile(r"\b(?:any|good|best|open[- ]source|free|self-hosted) alternatives? (?:to|for)\b", re.IGNORECASE),
    re.compile(r"\bwhat (?:are|is) (?:some |the best |a good )?alternatives? (?:to|for)\b", re.IGNORECASE),
]

# Phrases Algolia is asked for: it matches whole words, so each one is a quoted search.
HN_SEARCH_PHRASES = (
    "is there a tool",
    "is there a library",
    "is there an app",
    "is there any tool",
    "is there software",
    "is there a service",
    "looking for a tool",
    "looking for software",
    "alternative to",
)


def is_tool_request(title: str) -> bool:
    """Whether a question title asks if a tool, library, app or service exists."""
    return any(pattern.search(title) for pattern in _PATTERNS)
