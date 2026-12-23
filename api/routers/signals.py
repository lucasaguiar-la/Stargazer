from collections import Counter
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Text, cast, func, select
from sqlalchemy.orm import Session

from api.dependencies import get_db
from api.security import require_admin
from api.schemas.signal import (
    PainListMeta,
    PainFreeSpaceOut,
    PainListOut,
    PainSignalOut,
    RisingOut,
    RisingSignalOut,
    SignalGrowthOut,
    SignalGrowthSeriesOut,
    SignalListMeta,
    SignalListOut,
    SignalOut,
    SignalSourceOut,
    TrendingAwaitingOut,
    TrendingCategoryOut,
    TrendingNoThemesOut,
    TrendingOut,
    TrendingStackDemandOut,
)
from collector.free_space import result_from_row
from collector.signals.base import SignalType
from collector.signals.pain_kinds import PainKind
from collector.signals.pipeline import collect_signals
from collector.signals.registry import (
    cumulative_sources,
    is_enabled,
    list_sources,
    non_analytics_sources,
    pain_sources,
    sources_without_themes,
)
from collector.signals.sources.github_issues import GitHubIssuesSource, repository_of
from collector.signals.themes import normalize_theme, theme_categories
from config.settings import settings
from core.market_demand import compute_demand, market_config_from_settings
from core.signal_growth import week_start, weekly_growth
from core.signal_scoring import ScoringConfig, SignalPoint, score_topics
from core.signal_velocity import ESTIMATED, growth_speed
from core.title_dedup import near_duplicates
from db.market_queries import latest_readings
from db.models import SignalRecord, SignalSnapshot
from db.signal_queries import (
    PAIN_STALE_AFTER_CYCLES,
    latest_keyword_checks,
    list_pains,
    window_series,
)

router = APIRouter(prefix="/signals", tags=["signals"])


class PainSort(str, Enum):
    THUMBS_UP = "thumbs_up"
    ENGAGEMENT = "engagement"  # reactions plus comments


@router.get("", response_model=SignalListOut)
def list_signals(
    source: Optional[str] = Query(None, description="Filter by source name"),
    signal_type: Optional[SignalType] = Query(None, alias="type"),
    tag: Optional[str] = Query(None, description="Filter by tag (exact, case-insensitive)"),
    theme: Optional[str] = Query(None, description="Filter by theme (exact, case-insensitive)"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> SignalListOut:
    stmt = select(SignalRecord)
    if source:
        stmt = stmt.where(SignalRecord.source == source)
    if signal_type:
        stmt = stmt.where(SignalRecord.signal_type == signal_type.value)
    # tags and themes are JSON lists; match the quoted element in their text form
    # so the same query works on Postgres and SQLite.
    for column, value in ((SignalRecord.tags, tag), (SignalRecord.themes, theme)):
        if value:
            stmt = stmt.where(
                func.lower(cast(column, Text)).contains(f'"{value.lower()}"', autoescape=True)
            )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(SignalRecord.published_at.desc(), SignalRecord.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    return SignalListOut(
        data=[SignalOut.model_validate(r) for r in rows],
        meta=SignalListMeta(total=total, limit=limit, offset=offset),
    )


@router.get("/pains", response_model=PainListOut)
def pain_signals(
    sort: PainSort = Query(PainSort.THUMBS_UP, description="thumbs_up, or engagement"),
    language: Optional[str] = Query(None, description="e.g. python"),
    source: Optional[str] = Query(None, description="Only the pains of one source"),
    min_reactions: Optional[int] = Query(
        None, ge=0, description="Floor on total reactions (default: the collection floor)"
    ),
    kind: Optional[PainKind] = Query(
        None, description="What the pain asks for: new_tool, extension, contribution or maintenance"
    ),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> PainListOut:
    """Pains: open feature requests, unanswered questions and requests for a tool.

    The pains of every pain source (GET /signals/sources), ordered by the source's
    own count (`thumbs_up`: thumbs up, votes or points) or by reactions plus
    comments (`engagement`). The counts of different sources are not comparable, so
    each source's best comes first. `source` keeps one source.

    A `min_reactions` below a source's collection floor adds nothing: those items
    were never collected. Each pain carries its `kind` (new_tool, extension,
    contribution or maintenance; null when nothing says), and `meta.kinds` counts
    the pains of each.

    The main pains also carry `free_space`: how many repositories on GitHub already
    cover the keyword the pain talks about, and the biggest one (checked by the
    collector after each cycle, see collector/pain_free_space.py). It is null for a
    pain without a known keyword or not checked yet.
    """
    if source and source not in pain_sources():
        raise HTTPException(422, f"{source!r} is not a pain source: {', '.join(pain_sources())}")
    sources = [source] if source else pain_sources()
    # The collection floor of GitHub issues only: the other sources have their own.
    floors = (
        {name: min_reactions for name in sources}
        if min_reactions is not None
        else {GitHubIssuesSource.name: settings.signals_github_issues_min_reactions}
    )
    rows, total, last_collected_at, kinds = list_pains(
        db,
        sources=sources,
        sort=sort.value,
        floors=floors,
        language=language.strip() if language else None,
        kind=kind.value if kind else None,
        fresh_for=timedelta(
            hours=PAIN_STALE_AFTER_CYCLES * settings.signals_collect_interval_hours
        ),
        limit=limit,
        offset=offset,
    )
    checks = latest_keyword_checks(
        db, sorted({r.free_space_keyword for r in rows if r.free_space_keyword})
    )
    return PainListOut(
        data=[
            PainSignalOut(
                source=r.source,
                repository=repository_of(r.url) if r.source == GitHubIssuesSource.name else None,
                title=r.title,
                url=r.url,
                tags=list(r.tags or []),
                metric=r.metric,
                metric_label=r.metric_label,
                reactions_total=r.reactions_total or 0,
                comments_count=r.comments_count or 0,
                published_at=r.published_at,
                collected_at=r.collected_at,
                kind=r.pain_kind,
                free_space=(
                    PainFreeSpaceOut.model_validate(result_from_row(checks[r.free_space_keyword]))
                    if r.free_space_keyword in checks
                    else None
                ),
            )
            for r in rows
        ],
        meta=PainListMeta(
            total=total,
            limit=limit,
            offset=offset,
            last_collected_at=last_collected_at,
            kinds={k.value: kinds.get(k.value, 0) for k in PainKind},
        ),
    )


@router.get("/sources", response_model=list[SignalSourceOut])
def signal_sources() -> list[dict]:
    return list_sources()


@router.get("/growth", response_model=SignalGrowthOut)
def signal_growth(
    topic: str = Query(..., min_length=1, description="Theme, e.g. a language such as python"),
    source: Optional[str] = Query(None),
    signal_type: Optional[SignalType] = Query(None, alias="type"),
    weeks: int = Query(8, ge=1, le=52),
    db: Session = Depends(get_db),
) -> SignalGrowthOut:
    """Weekly growth of a topic, one series per source (metrics differ by source)."""
    topic = topic.strip().lower()
    today = datetime.now(timezone.utc).date()
    since = week_start(today) - timedelta(weeks=weeks - 1)

    stmt = (
        select(
            SignalSnapshot.signal_id,
            SignalSnapshot.snapshot_date,
            SignalSnapshot.metric,
            SignalRecord.source,
            SignalRecord.signal_type,
            SignalRecord.metric_label,
        )
        .join(SignalRecord, SignalRecord.id == SignalSnapshot.signal_id)
        .where(
            SignalSnapshot.topic == topic,
            SignalSnapshot.snapshot_date >= since,
            SignalRecord.source.not_in(non_analytics_sources()),
        )
    )
    if source:
        stmt = stmt.where(SignalRecord.source == source)
    if signal_type:
        stmt = stmt.where(SignalRecord.signal_type == signal_type.value)

    by_source: dict[str, dict] = {}
    for row in db.execute(stmt):
        entry = by_source.setdefault(
            row.source,
            {"type": row.signal_type, "metric_label": row.metric_label, "rows": []},
        )
        entry["rows"].append((row.signal_id, row.snapshot_date, row.metric))

    series = [
        SignalGrowthSeriesOut(
            source=name,
            type=entry["type"],
            metric_label=entry["metric_label"],
            points=weekly_growth(entry["rows"], weeks, today),
        )
        for name, entry in sorted(by_source.items())
    ]
    return SignalGrowthOut(topic=topic, weeks=weeks, series=series)


def _repeated_signals(entries: list[dict], threshold: float) -> dict[int, int]:
    """{id of a repeat: id of the signal that stays}, per source (see core/title_dedup.py).

    The best of a group of near-identical titles is the one with the highest raw
    metric. Only signals with themes are compared, since only those are ranked.
    """
    per_source: dict[str, dict[int, tuple[str, int]]] = {}
    for entry in entries:
        row = entry["latest"]
        if not row.themes:
            continue
        signals = per_source.setdefault(row.source, {})
        if row.signal_id not in signals or row.metric > signals[row.signal_id][1]:
            signals[row.signal_id] = (row.title, row.metric)
    repeated: dict[int, int] = {}
    for signals in per_source.values():
        items = [(sid, title, metric) for sid, (title, metric) in sorted(signals.items())]
        repeated.update(near_duplicates(items, threshold))
    return repeated


@router.get("/trending", response_model=TrendingOut)
def trending_topics(
    window_days: int = Query(7, ge=1, le=90, description="Time window of the percentiles"),
    limit: int = Query(20, ge=1, le=200),
    trending_only: bool = Query(False, description="Only topics backed by enough sources"),
    signal_type: Optional[SignalType] = Query(None, alias="type"),
    language: Optional[str] = Query(
        None, description="Only signals found under this language, e.g. python"
    ),
    category: Optional[str] = Query(
        None, description="Only signals carrying this category theme, e.g. ai (see `categories`)"
    ),
    db: Session = Depends(get_db),
) -> TrendingOut:
    """Themes ranked across sources, optionally within one language.

    A theme is what the items say they are about (repository topics, article and
    question tags, synonyms merged: `llm`, `kubernetes`, `mcp`...). Each metric
    becomes a percentile inside its own source and window, decays with the
    signal's age, and a theme is `trending` only when at least
    `SIGNALS_TRENDING_MIN_SOURCES` independent sources back it. `language` keeps
    only the signals found under that language, so the ranking and the
    percentiles are those of the language. For GitHub the percentile ranks stars
    gained per day (not total stars): measured on our snapshots once a repository
    has two, and until then estimated from its age (`velocity_estimated`).
    `awaiting_history` says, per source, how many are on an estimate and how many
    have neither and were left out.
    Sources whose signals have no themes (Reddit) don't take part, and
    `sources_without_themes` says which ones were left out and why. Hacker News
    stories get theirs from their titles.

    The rule behind `trending` is applied to the theme: it needs
    `SIGNALS_TRENDING_MIN_SOURCES` distinct sources that each have a signal of that
    theme above the percentile floor and not too old, whatever the language of
    those signals (`llm` in a Python repository and in a Go article is two
    sources). With a `language` filter, the sources have to agree within it.
    Near-identical titles of one source (the same story posted again) count as one
    signal, the one with the most points (`SIGNALS_TITLE_DEDUP_SIMILARITY`).
    The job-market demand of the filtered language comes back in `stack_demand`,
    as context only: it does not change any score.

    Themes too broad to rank (`SIGNALS_THEME_CATEGORIES`: ai, devops, security...)
    are left out of the ranking and returned in `categories` with their signal
    count, to be used as a filter: `category=ai` ranks the themes of the signals
    that carry `ai`.
    """
    now = datetime.now(timezone.utc)
    since = now.date() - timedelta(days=window_days - 1)
    cumulative = set(cumulative_sources())
    language = language.strip().lower() if language and language.strip() else None
    category = normalize_theme(category) if category and category.strip() else None
    categories = set(theme_categories())
    unranked = categories | ({category} if category else set())

    # Each (signal, language) is ranked by its latest snapshot in the window,
    # except for cumulative metrics (GitHub stars): those are ranked by growth
    # speed, measured on the snapshots or, before there are two, estimated from
    # the age. The signal then counts once under each of its themes (the same one
    # under two languages keeps a measured speed over an estimate, then the best).
    points: dict[tuple[int, str], SignalPoint] = {}
    languages_by_theme: dict[str, Counter] = {}
    awaiting: Counter = Counter()
    category_signals: dict[str, set[int]] = {}
    no_themes = sources_without_themes()
    left_out: dict[str, set[int]] = {}
    entries = list(
        window_series(
            db,
            since,
            signal_type.value if signal_type else None,
            topic=language,
            exclude_sources=non_analytics_sources(),
        ).values()
    )
    repeated = _repeated_signals(entries, settings.signals_title_dedup_similarity)
    # The story that stays also carries the themes of its repeats: two questions with
    # the same title can be tagged differently, and no theme should lose its signal.
    themes_of: dict[int, list[str]] = {}
    for entry in entries:
        row = entry["latest"]
        themes_of.setdefault(repeated.get(row.signal_id, row.signal_id), []).extend(row.themes or [])
    for entry in entries:
        row = entry["latest"]
        if row.source in no_themes:
            left_out.setdefault(row.source, set()).add(row.signal_id)
        if not row.themes or row.signal_id in repeated:
            continue
        themes = list(dict.fromkeys(themes_of[row.signal_id]))
        for theme in categories.intersection(themes):
            category_signals.setdefault(theme, set()).add(row.signal_id)
        if category and category not in themes:
            continue
        ranked_themes = [theme for theme in themes if theme not in unranked]
        if not ranked_themes:
            continue
        rank_value = None
        estimated = False
        if row.source in cumulative:
            speed = growth_speed(
                entry["points"], row.created_at, settings.signals_velocity_min_days
            )
            if speed is None:
                awaiting[row.source] += 1
                continue
            rank_value = speed["per_day"]
            estimated = speed["basis"] == ESTIMATED
        for theme in ranked_themes:
            languages_by_theme.setdefault(theme, Counter())[row.topic] += 1
            point = SignalPoint(
                signal_id=row.signal_id,
                source=row.source,
                signal_type=row.signal_type,
                topic=theme,
                title=row.title,
                url=row.url,
                metric=row.metric,
                metric_label=row.metric_label,
                published_at=row.published_at,
                rank_value=rank_value,
                estimated=estimated,
            )
            key = (row.signal_id, theme)
            kept = points.get(key)
            if kept is None or (not point.estimated, point.value) > (not kept.estimated, kept.value):
                points[key] = point
    estimated_signals: dict[str, set[int]] = {}
    for point in points.values():
        if point.estimated:
            estimated_signals.setdefault(point.source, set()).add(point.signal_id)
    result = score_topics(
        points.values(),
        now,
        ScoringConfig(
            half_life_days=settings.signals_decay_half_life_days,
            min_sources=settings.signals_trending_min_sources,
            min_percentile=settings.signals_trending_min_percentile,
            top_n=settings.signals_trending_top_n,
            min_sample=settings.signals_percentile_min_sample,
        ),
    )
    for topic in result["topics"]:
        counts = languages_by_theme[topic["topic"]]
        topic["languages"] = [lang for lang, _ in sorted(counts.items(), key=lambda c: (-c[1], c[0]))]
    topics = result["topics"]
    stack_demand = None
    if language:
        demand = compute_demand(latest_readings(db), market_config_from_settings(settings))["stacks"]
        stack_demand = TrendingStackDemandOut(
            language=language, demand_score=(demand.get(language) or {}).get("demand_score")
        )
    if trending_only:
        topics = [t for t in topics if t["trending"]]
    return TrendingOut(
        window_days=window_days,
        language=language,
        category=category,
        categories=[
            TrendingCategoryOut(theme=theme, signal_count=len(ids))
            for theme, ids in sorted(category_signals.items(), key=lambda c: (-len(c[1]), c[0]))
        ],
        generated_at=now,
        stack_demand=stack_demand,
        sources_without_themes=[
            TrendingNoThemesOut(
                source=name, reason=reason, signal_count=len(left_out.get(name, ()))
            )
            for name, reason in no_themes.items()
            if name in left_out or is_enabled(name)
        ],
        sources_scored=result["sources_scored"],
        sources_skipped=result["sources_skipped"],
        awaiting_history=[
            TrendingAwaitingOut(
                source=name,
                signals=awaiting[name],
                estimated=len(estimated_signals.get(name, ())),
            )
            for name in sorted(set(awaiting) | set(estimated_signals))
        ],
        data=topics[:limit],
    )


@router.get("/rising", response_model=RisingOut)
def rising_signals(
    topic: Optional[str] = Query(None, description="Theme, e.g. a language such as python"),
    window_days: int = Query(7, ge=2, le=90, description="Window the speed is measured on"),
    limit: int = Query(20, ge=1, le=200),
    db: Session = Depends(get_db),
) -> RisingOut:
    """Repositories ordered by growth speed (stars gained per day).

    GitHub's search can't sort by this, so it is measured on our snapshots:
    (stars in the last snapshot - stars in the first) / days between them,
    inside the window (`basis: measured`). A repository without two snapshots on
    different days is ranked by an estimate, its stars / days since it was
    created (`basis: estimated`). Only those with neither are left out and
    counted in `awaiting_history`. `measured` and `estimated` count the ranked
    ones by basis, beyond the `limit`.
    """
    now = datetime.now(timezone.utc)
    since = now.date() - timedelta(days=window_days - 1)
    series = window_series(
        db,
        since,
        topic=topic.strip().lower() if topic else None,
        sources=cumulative_sources(),
    )

    ranked, awaiting = [], 0
    for entry in series.values():
        row = entry["latest"]
        speed = growth_speed(
            entry["points"], row.created_at, settings.signals_velocity_min_days
        )
        if speed is None:
            awaiting += 1
            continue
        ranked.append(
            RisingSignalOut(
                source=row.source,
                topic=row.topic,
                title=row.title,
                url=row.url,
                tags=list(row.tags or []),
                metric=row.metric,
                metric_label=row.metric_label,
                velocity_per_day=speed["per_day"],
                basis=speed["basis"],
                age_days=speed["age_days"],
                days_observed=speed["days_observed"],
                change=speed["change"],
                first_seen=speed["first_date"],
                last_seen=speed["last_date"],
            )
        )
    ranked.sort(key=lambda r: (-r.velocity_per_day, -r.metric, r.url))
    estimated = sum(1 for r in ranked if r.basis == ESTIMATED)
    return RisingOut(
        window_days=window_days,
        generated_at=now,
        awaiting_history=awaiting,
        measured=len(ranked) - estimated,
        estimated=estimated,
        data=ranked[:limit],
    )


@router.post("/collect", dependencies=[Depends(require_admin)])
def collect_now() -> dict:
    """Run the enabled sources right now and return the per-source result.

    Needs the `X-Admin-Token` header: a collection spends the GitHub and Stack Exchange
    quotas and holds the request until every source is done."""
    return {"data": collect_signals()}
