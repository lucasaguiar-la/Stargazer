from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from api.schemas.free_space import CompetitorOut


class SignalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    source: str
    type: str = Field(validation_alias="signal_type")
    title: str
    url: str
    tags: list[str]
    themes: list[str]
    metric: int
    metric_label: str
    published_at: datetime


class SignalListMeta(BaseModel):
    total: int
    limit: int
    offset: int


class SignalListOut(BaseModel):
    data: list[SignalOut]
    meta: SignalListMeta


class PainFreeSpaceOut(BaseModel):
    """What was found on GitHub for the keyword of a pain (the newest stored check)."""

    model_config = ConfigDict(from_attributes=True)

    keyword: str
    checked_at: datetime
    active_days: int  # "active" = not archived and pushed within this many days
    total_repos: int
    active_repos: int
    top: Optional[CompetitorOut] = None  # most starred, active or not
    top_active: Optional[CompetitorOut] = None


class PainSignalOut(BaseModel):
    source: str
    repository: Optional[str] = None  # "owner/repo", only for GitHub issues
    title: str
    url: str
    tags: list[str]
    metric: int  # the source's own count: thumbs up, score (votes) or points
    metric_label: str  # "thumbs_up", "score" or "points"
    reactions_total: int  # every reaction of an issue; the score or points of the others
    comments_count: int  # 0 where the source doesn't tell
    published_at: datetime  # when the issue or question was opened
    collected_at: datetime
    # new_tool | extension | contribution | maintenance; null when its labels don't say.
    kind: Optional[str] = None
    # How crowded the pain's keyword is on GitHub; null until it is checked (main pains only).
    free_space: Optional[PainFreeSpaceOut] = None


class PainListMeta(BaseModel):
    total: int
    limit: int
    offset: int
    last_collected_at: Optional[datetime] = None
    # How many of the pains (before the `kind` filter) are of each kind; the ones
    # missing from these counts have labels that don't say.
    kinds: dict[str, int] = {}


class PainListOut(BaseModel):
    data: list[PainSignalOut]
    meta: PainListMeta


class SignalSourceOut(BaseModel):
    name: str
    type: str
    enabled: bool
    configured: bool


class SignalGrowthPointOut(BaseModel):
    week_start: date
    partial: bool
    signal_count: int
    metric_total: int
    signal_count_change_pct: Optional[float] = None
    metric_total_change_pct: Optional[float] = None


class SignalGrowthSeriesOut(BaseModel):
    source: str
    type: str
    metric_label: str
    points: list[SignalGrowthPointOut]


class SignalGrowthOut(BaseModel):
    topic: str
    weeks: int
    series: list[SignalGrowthSeriesOut]


class TrendingTopSignalOut(BaseModel):
    title: str
    url: str
    percentile: float
    decay_weight: float
    metric: int
    metric_label: str
    velocity_per_day: Optional[float] = None  # set when the source is ranked by growth speed
    velocity_estimated: bool = False  # average since creation, not measured on snapshots yet


class TrendingSourceOut(BaseModel):
    source: str
    type: str
    score: float
    signal_count: int
    corroborates: bool
    basis: str  # "velocity" (growth per day) or "metric" (raw number)
    top_signal: TrendingTopSignalOut


class TrendingTopicOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    theme: str = Field(validation_alias="topic")
    languages: list[str] = []  # languages its signals were found under, most signals first
    score: float
    trending: bool
    source_count: int  # sources that corroborate the topic
    sources: list[TrendingSourceOut]


class TrendingCategoryOut(BaseModel):
    theme: str
    signal_count: int  # distinct signals carrying it in the window (and language, if filtered)


class TrendingStackDemandOut(BaseModel):
    language: str
    demand_score: Optional[float] = None  # 0-1, null when no job source is usable for it


class TrendingNoThemesOut(BaseModel):
    source: str
    reason: str  # why its signals can't be ranked by theme
    signal_count: int  # its signals in the window, left out of the ranking


class TrendingSkippedSourceOut(BaseModel):
    source: str
    reason: str
    signal_count: int
    min_sample: int


class TrendingAwaitingOut(BaseModel):
    """A source whose growth speeds are still waiting for snapshot history."""

    source: str
    signals: int  # no speed at all (one snapshot and no creation date): left out
    estimated: int = 0  # ranked on an estimate until the speed can be measured


class RisingSignalOut(BaseModel):
    source: str
    topic: str
    title: str
    url: str
    tags: list[str]
    metric: int  # latest total (e.g. stars)
    metric_label: str
    velocity_per_day: float
    basis: str  # "measured" (our snapshots) or "estimated" (total / days since creation)
    age_days: Optional[int] = None  # days since creation, only on estimates
    days_observed: int
    # Total gained (or lost) between the first and the last snapshot; null on estimates.
    change: Optional[int] = None
    first_seen: date
    last_seen: date


class RisingOut(BaseModel):
    window_days: int
    generated_at: datetime
    awaiting_history: int  # signals with no speed at all, not even an estimate
    # How the ranked signals got their speed, counting all of them, not only `data`.
    measured: int
    estimated: int  # still awaiting history
    data: list[RisingSignalOut]


class TrendingOut(BaseModel):
    window_days: int
    language: Optional[str] = None  # the language filter, when one was given
    category: Optional[str] = None  # the category filter, when one was given
    # Themes too broad to rank (SIGNALS_THEME_CATEGORIES): offered as filters instead.
    categories: list[TrendingCategoryOut] = []
    generated_at: datetime
    # The stack's job-market demand when `language` is set. Context only: it is not in any score.
    stack_demand: Optional[TrendingStackDemandOut] = None
    sources_without_themes: list[TrendingNoThemesOut] = []
    sources_scored: list[str]
    sources_skipped: list[TrendingSkippedSourceOut]
    awaiting_history: list[TrendingAwaitingOut]
    data: list[TrendingTopicOut]
