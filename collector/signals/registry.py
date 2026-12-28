"""The adapter of each signal source, and the ones the settings turn on.

What a source is (its kind, its metric, its toggle) is described in
core/signal_sources.py; this module maps each of those names to the class that fetches
it. To add a source: add it to core/signal_sources.py, write the adapter, register it
in SOURCES and add the matching `signals_<name>_enabled` flag to the settings.
"""
from collector.signals.base import SignalSource
from collector.signals.sources import (
    DevToSource,
    GitHubIssuesSource,
    GitHubSource,
    HackerNewsAskSource,
    HackerNewsSource,
    RedditSource,
    StackOverflowSource,
    StackOverflowUnansweredSource,
    ToolRequestsSource,
)
from core import signal_sources

SOURCES: dict[str, type[SignalSource]] = {
    cls.name: cls
    for cls in (
        GitHubSource,
        GitHubIssuesSource,
        StackOverflowSource,
        StackOverflowUnansweredSource,
        HackerNewsSource,
        HackerNewsAskSource,
        ToolRequestsSource,
        DevToSource,
        RedditSource,
    )
}

if list(SOURCES) != list(signal_sources.SOURCES):
    raise RuntimeError(
        "collector/signals/registry.py and core/signal_sources.py must list the same "
        "sources in the same order"
    )


def build_enabled_sources() -> tuple[list[SignalSource], list[dict]]:
    """Instantiate enabled and configured sources.

    Returns (sources, skipped), where `skipped` reports enabled sources that
    can't run yet (missing credentials). Disabled sources are left out entirely.
    """
    sources: list[SignalSource] = []
    skipped: list[dict] = []
    for name, cls in SOURCES.items():
        if not signal_sources.is_enabled(name):
            continue
        source = cls()
        if source.is_configured():
            sources.append(source)
        else:
            skipped.append({"source": name, "type": cls.signal_type.value, "skipped": "not configured"})
    return sources, skipped
