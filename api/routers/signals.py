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
    SignalGrowthOut,
    SignalGrowthSeriesOut,
    SignalListMeta,
    SignalListOut,
    SignalOut,
    SignalSourceOut,
    TrendingOut,
)
from collector.free_space import result_from_row
from collector.signals.pipeline import collect_signals
from config.settings import settings
from core.github_text import repository_of
from core.pain_kinds import PainKind
from core.signal_growth import week_start, weekly_growth
from core.signal_sources import (
    GITHUB_ISSUES,
    SignalType,
    list_sources,
    non_analytics_sources,
    pain_sources,
)
from db.models import SignalRecord, SignalSnapshot
from db.queries.signals import (
    PAIN_STALE_AFTER_CYCLES,
    latest_keyword_checks,
    list_pains,
)
from services import rising, trending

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
        else {GITHUB_ISSUES: settings.signals_github_issues_min_reactions}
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
                repository=repository_of(r.url) if r.source == GITHUB_ISSUES else None,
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
    return TrendingOut(
        **trending.trending_topics(
            db,
            window_days=window_days,
            limit=limit,
            trending_only=trending_only,
            signal_type=signal_type.value if signal_type else None,
            language=language,
            category=category,
        )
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
    return RisingOut(**rising.rising_signals(db, window_days=window_days, limit=limit, topic=topic))


@router.post("/collect", dependencies=[Depends(require_admin)])
def collect_now() -> dict:
    """Run the enabled sources right now and return the per-source result.

    Needs the `X-Admin-Token` header: a collection spends the GitHub and Stack Exchange
    quotas and holds the request until every source is done."""
    return {"data": collect_signals()}
