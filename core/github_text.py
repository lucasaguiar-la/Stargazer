"""Pure text helpers for GitHub: issue URLs and issue labels.

Used by the collector (to build searches and to cap issues per owner) and by the API
(to show the repository of an issue), so they live here and not in a client.
"""
import re
from typing import Sequence
from urllib.parse import urlsplit

# Characters that could break out of a quoted search term: quotes, backslashes and
# control characters.
UNSAFE_LABEL_CHARS_RE = re.compile(r'["\\\x00-\x1f\x7f]')


def repository_of(issue_url: str) -> str:
    """"owner/repo" from an issue URL such as https://github.com/owner/repo/issues/1."""
    return "/".join(urlsplit(issue_url).path.strip("/").split("/")[:2])


def owner_of(issue_url: str) -> str:
    """Lower-case owner (organization or user) of the repository an issue URL points to."""
    return repository_of(issue_url).split("/")[0].lower()


def parse_labels(value: "str | Sequence[str] | None") -> list[str]:
    """Normalise issue labels from a comma-separated string or a list.

    Unlike repository topics, labels may contain spaces, colons or emoji. Quotes,
    backslashes and control characters are removed so a label can't break out of
    its quoted form and change the query. Duplicates are dropped ignoring case.
    """
    if not value:
        return []
    items = value.split(",") if isinstance(value, str) else value
    labels: dict[str, str] = {}
    for item in items:
        label = UNSAFE_LABEL_CHARS_RE.sub("", str(item)).strip()
        if label:
            labels.setdefault(label.lower(), label)
    return list(labels.values())
