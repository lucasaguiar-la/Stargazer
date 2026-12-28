"""What is known about each signal source without running it.

The adapters that fetch the signals live in the collector (collector/signals/sources,
registered in collector/signals/registry.py). Their kind, how their metric behaves and
whether the settings turn them on is read here, so the API and the collector share one
answer without the API importing the adapters.

A source named `x` is enabled by the setting `signals_x_enabled` (env var
SIGNALS_X_ENABLED). To add a source: add it to SOURCES, write the adapter, register it in
collector/signals/registry.py and add the matching `signals_<name>_enabled` flag to the
settings.
"""
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Optional

from config.settings import Settings, settings as default_settings
from core.github_text import parse_labels


class SignalType(str, Enum):
    TREND = "trend"
    PAIN = "pain"
    QUESTION = "question"


def _always(_cfg: Settings) -> bool:
    return True


def _reddit_configured(cfg: Settings) -> bool:
    subreddits = [s for s in cfg.reddit_subreddits.split(",") if s.strip()]
    return bool(cfg.reddit_client_id and cfg.reddit_client_secret and subreddits)


def _github_issues_configured(cfg: Settings) -> bool:
    # Without labels the search would return any issue, not feature requests.
    return bool(parse_labels(cfg.signals_github_issues_labels))


@dataclass(frozen=True)
class SourceInfo:
    name: str
    signal_type: SignalType
    # True when the metric only ever accumulates (GitHub stars). Then its growth speed
    # (per day, from our snapshots) says more than the raw total does.
    cumulative_metric: bool = False
    # False keeps the source out of the per-topic analytics (/signals/trending and
    # /signals/growth): its signals are only listed.
    in_topic_analytics: bool = True
    # Why its signals carry no themes (they can't take part in the theme ranking), or ""
    # when they do (see core/themes.py).
    no_themes_reason: str = ""
    # Whether the settings give the source what it needs to run (credentials, labels).
    configured: Callable[[Settings], bool] = _always


# In the order the collector runs them and the API lists them.
SOURCES: dict[str, SourceInfo] = {
    info.name: info
    for info in (
        SourceInfo("github", SignalType.TREND, cumulative_metric=True),
        SourceInfo(
            "github_issues",
            SignalType.PAIN,
            in_topic_analytics=False,
            configured=_github_issues_configured,
        ),
        SourceInfo("stackoverflow", SignalType.QUESTION),
        SourceInfo("stackoverflow_unanswered", SignalType.PAIN, in_topic_analytics=False),
        SourceInfo("hackernews", SignalType.TREND),
        SourceInfo("hackernews_ask", SignalType.PAIN, in_topic_analytics=False),
        SourceInfo("tool_requests", SignalType.PAIN, in_topic_analytics=False),
        SourceInfo("devto", SignalType.TREND),
        SourceInfo(
            "reddit",
            SignalType.PAIN,
            no_themes_reason="a subreddit is not a theme, and posts have no tags",
            configured=_reddit_configured,
        ),
    )
}

GITHUB_ISSUES = "github_issues"


def is_enabled(name: str, cfg: Optional[Settings] = None) -> bool:
    return bool(getattr(cfg or default_settings, f"signals_{name}_enabled", False))


def is_configured(name: str, cfg: Optional[Settings] = None) -> bool:
    """False when the settings lack what the source needs (e.g. credentials)."""
    return SOURCES[name].configured(cfg or default_settings)


def cumulative_sources() -> list[str]:
    """Names of the sources whose metric accumulates (growth speed applies)."""
    return [name for name, info in SOURCES.items() if info.cumulative_metric]


def pain_sources() -> list[str]:
    """Names of the sources whose signals are pains, enabled or not (old rows stay)."""
    return [name for name, info in SOURCES.items() if info.signal_type is SignalType.PAIN]


def non_analytics_sources() -> list[str]:
    """Sources left out of the per-topic analytics, enabled or not (old rows stay)."""
    return [name for name, info in SOURCES.items() if not info.in_topic_analytics]


def sources_without_themes() -> dict[str, str]:
    """{source: reason} for the per-topic sources whose signals carry no themes."""
    return {
        name: info.no_themes_reason
        for name, info in SOURCES.items()
        if info.no_themes_reason and info.in_topic_analytics
    }


def list_sources(cfg: Optional[Settings] = None) -> list[dict]:
    """Every known source with its toggle state and whether it can run."""
    return [
        {
            "name": name,
            "type": info.signal_type.value,
            "enabled": is_enabled(name, cfg),
            "configured": is_configured(name, cfg),
        }
        for name, info in SOURCES.items()
    ]
