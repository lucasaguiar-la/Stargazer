from collections import Counter
from datetime import date, datetime, timedelta
from typing import Mapping, Optional, Sequence

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session

from db.models import KeywordCheck, SignalRecord, SignalSnapshot

# A pain not seen for this many collection cycles is taken as closed (or no longer relevant).
PAIN_STALE_AFTER_CYCLES = 3


def window_series(
    db: Session,
    since: date,
    signal_type: Optional[str] = None,
    topic: Optional[str] = None,
    sources: Optional[list[str]] = None,
    exclude_sources: Optional[list[str]] = None,
) -> dict[tuple[int, str], dict]:
    """Snapshots since `since`, grouped per (signal, topic).

    Each value is {"latest": <row of the newest snapshot>, "points": [(date, metric)]}.
    """
    stmt = (
        select(
            SignalSnapshot.signal_id,
            SignalSnapshot.topic,
            SignalSnapshot.snapshot_date,
            SignalSnapshot.metric,
            SignalRecord.source,
            SignalRecord.signal_type,
            SignalRecord.title,
            SignalRecord.url,
            SignalRecord.tags,
            SignalRecord.themes,
            SignalRecord.metric_label,
            SignalRecord.published_at,
            SignalRecord.created_at,
        )
        .join(SignalRecord, SignalRecord.id == SignalSnapshot.signal_id)
        .where(SignalSnapshot.snapshot_date >= since)
    )
    if signal_type:
        stmt = stmt.where(SignalRecord.signal_type == signal_type)
    if topic:
        stmt = stmt.where(SignalSnapshot.topic == topic)
    if sources is not None:
        stmt = stmt.where(SignalRecord.source.in_(sources))
    if exclude_sources:
        stmt = stmt.where(SignalRecord.source.not_in(exclude_sources))

    series: dict[tuple[int, str], dict] = {}
    for row in db.execute(stmt):
        entry = series.setdefault((row.signal_id, row.topic), {"latest": row, "points": []})
        entry["points"].append((row.snapshot_date, row.metric))
        if row.snapshot_date >= entry["latest"].snapshot_date:
            entry["latest"] = row
    return series


def list_pains(
    db: Session,
    *,
    sources: Sequence[str],
    sort: str,
    floors: Mapping[str, int],
    language: Optional[str],
    fresh_for: timedelta,
    limit: int,
    offset: int,
    kind: Optional[str] = None,
) -> tuple[list[SignalRecord], int, Optional[datetime], dict[str, int]]:
    """Pains of `sources` still showing up in collections.

    Returns (page, total, last collection, count per pain kind).

    There is no open/closed state: a closed issue, or a question that got answered,
    just stops coming back from the search. So only rows seen within `fresh_for` of
    their own source's latest collection are listed. Measuring from that collection
    (not from now) keeps the list filled while the collector is stopped, and from
    each source's own keeps one that is switched off from hiding the others.

    `floors` is a floor on total reactions per source (a source missing from it, or
    at 0, has none): each source collects with its own, so one's floor must not hide
    the items of another.

    `sort` is "thumbs_up" (the source's own count: thumbs up, votes or points) or
    "engagement" (reactions plus comments). The counts of different sources are not
    comparable, so the order is by standing inside the source first: a source's best
    item comes before its middle one, whatever their numbers, and only then by the
    number. `language` matches the topic the pain was found under, not its tags: a
    label could be called "go". `kind` keeps one kind of pain; the counts per kind
    ignore it, so a filter can show how many pains each of its options has.
    """
    lasts = dict(
        db.execute(
            select(SignalRecord.source, func.max(SignalRecord.collected_at))
            .where(SignalRecord.source.in_(list(sources)))
            .group_by(SignalRecord.source)
        ).all()
    )
    if not lasts:
        return [], 0, None, {}

    reactions = func.coalesce(SignalRecord.reactions_total, 0)
    stmt = select(SignalRecord).where(
        or_(
            *[
                and_(SignalRecord.source == src, SignalRecord.collected_at >= last - fresh_for)
                for src, last in lasts.items()
            ]
        )
    )
    for src, floor in floors.items():
        if floor > 0:
            stmt = stmt.where(or_(SignalRecord.source != src, reactions >= floor))
    if language:
        stmt = stmt.where(
            exists().where(
                SignalSnapshot.signal_id == SignalRecord.id,
                func.lower(SignalSnapshot.topic) == language.lower(),
            )
        )

    base = stmt.subquery()
    kinds = {
        k: n
        for k, n in db.execute(select(base.c.pain_kind, func.count()).group_by(base.c.pain_kind))
        if k is not None
    }
    if kind:
        stmt = stmt.where(SignalRecord.pain_kind == kind)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    key = SignalRecord.metric
    if sort == "engagement":
        key = reactions + func.coalesce(SignalRecord.comments_count, 0)
    standing = func.cume_dist().over(partition_by=SignalRecord.source, order_by=key).label("standing")
    rows = db.execute(
        stmt.add_columns(standing)
        .order_by(standing.desc(), key.desc(), SignalRecord.metric.desc(), SignalRecord.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [row[0] for row in rows], total, max(lasts.values()), kinds


def latest_keyword_checks(db: Session, keywords: Sequence[str]) -> dict[str, KeywordCheck]:
    """The newest stored free-space check of each keyword that has one."""
    if not keywords:
        return {}
    rows = db.scalars(
        select(KeywordCheck)
        .where(KeywordCheck.keyword.in_(list(keywords)))
        .order_by(KeywordCheck.checked_at, KeywordCheck.id)
    )
    return {row.keyword: row for row in rows}  # oldest first: the newest overwrites


def theme_vocabulary(
    db: Session, *, exclude_source: str, since: datetime, min_signals: int
) -> set[str]:
    """The themes carried by at least `min_signals` signals collected since `since`.

    Signals of `exclude_source` are left out: a source's own guesses must not feed
    the vocabulary it is matched against.
    """
    counts: Counter = Counter()
    rows = db.scalars(
        select(SignalRecord.themes).where(
            SignalRecord.source != exclude_source, SignalRecord.collected_at >= since
        )
    )
    for themes in rows:
        counts.update(set(themes or []))
    return {theme for theme, n in counts.items() if n >= min_signals}
