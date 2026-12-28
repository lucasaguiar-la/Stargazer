"""What a pain is asking for, read from the labels of its issue.

A feature request on GitHub is a pain of one of four kinds, and each one calls for
a different thing from whoever reads it:

- `maintenance`: bugs, regressions, refactors, performance, dependencies, docs,
  tests. Work on something that exists; nothing new to build.
- `new_tool`: a gap the project won't fill (out of scope, a separate package, "new
  tool"). It is open for someone to build outside of it.
- `extension`: a plugin, integration, adapter or add-on for a project that already
  has users.
- `contribution`: the maintainers ask for help ("good first issue", "help
  wanted"), with nothing in the labels that says what kind of work it is.

Only the labels are read. An issue none of them speaks for stays unclassified
(`None`), left for a later model-based labelling, because every issue that gets here is
already a feature request and "enhancement" says nothing about its kind.

When labels of more than one kind are present, the nature of the work wins over
the invitation to do it, in the order above: a "bug" labelled "help wanted" is
maintenance, and an "integration tests" label counts as tests, not as an
integration.
"""
import re
from enum import Enum
from typing import Iterable, Optional


class PainKind(str, Enum):
    NEW_TOOL = "new_tool"
    EXTENSION = "extension"
    CONTRIBUTION = "contribution"
    MAINTENANCE = "maintenance"


_WORDS = re.compile(r"[a-z0-9]+")


def _phrases(*phrases: str) -> frozenset[tuple[str, ...]]:
    return frozenset(tuple(_WORDS.findall(p.lower())) for p in phrases)


# Checked in this order; the first kind with a label that matches wins.
_RULES: tuple[tuple[PainKind, frozenset[tuple[str, ...]]], ...] = (
    (
        PainKind.MAINTENANCE,
        _phrases(
            "bug", "bugs", "bugfix", "regression", "crash", "refactor", "refactoring",
            "cleanup", "clean up", "chore", "maintenance", "tech debt", "technical debt",
            "dependencies", "dependency", "deps", "docs", "documentation", "performance",
            "perf", "security", "ci", "build", "test", "tests", "testing", "lint",
            "code quality", "deprecation", "deprecated",
        ),
    ),
    (
        PainKind.NEW_TOOL,
        _phrases(
            "new tool", "new project", "new package", "new library", "new app", "idea",
            "out of scope", "outside scope", "separate package", "separate project",
            "standalone", "wontfix", "wont fix", "won't fix", "not planned",
        ),
    ),
    (
        PainKind.EXTENSION,
        _phrases(
            "plugin", "plugins", "extension", "extensions", "addon", "addons", "add on",
            "add ons", "integration", "integrations", "new integration", "adapter",
            "adapters", "connector", "connectors", "middleware", "third party", "ecosystem",
        ),
    ),
    (
        PainKind.CONTRIBUTION,
        _phrases(
            "good first issue", "good first bug", "help wanted", "help needed",
            "up for grabs", "contributions welcome", "contribution welcome", "prs welcome",
            "pr welcome", "patches welcome", "hacktoberfest", "first timers only",
            "beginner", "beginner friendly", "easy", "low hanging fruit", "mentored",
            "looking for contributors",
        ),
    ),
)


def _words_of(label: str) -> tuple[str, ...]:
    return tuple(_WORDS.findall(label.lower()))


def _contains(words: tuple[str, ...], phrase: tuple[str, ...]) -> bool:
    """Whether `phrase` appears in `words`, as consecutive whole words."""
    n = len(phrase)
    return any(words[i : i + n] == phrase for i in range(len(words) - n + 1))


def classify_pain(labels: Iterable[str]) -> Optional[PainKind]:
    """The kind of pain the labels point to, or None when none of them does.

    Labels are read as words, so "type: bug", "kind/bug" and "🐛 Bug" are the same,
    and "debug" is not "bug".
    """
    label_words = [w for w in (_words_of(label) for label in labels) if w]
    for kind, phrases in _RULES:
        for words in label_words:
            if any(_contains(words, phrase) for phrase in phrases):
                return kind
    return None
