from collections import Counter
from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from db.models import SignalRecord, SignalSnapshot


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
    source: str,
    sort: str,
    min_reactions: int,
    language: Optional[str],
    fresh_for: timedelta,
    limit: int,
    offset: int,
    kind: Optional[str] = None,
) -> tuple[list[SignalRecord], int, Optional[datetime], dict[str, int]]:
    """Issues of `source` still showing up in collections.

    Returns (page, total, last collection, count per pain kind).

    There is no open/closed state: a closed issue just stops coming back from the
    search. So only rows seen within `fresh_for` of the source's latest collection
    are listed. Measuring from that collection (not from now) keeps the list
    filled while the collector is stopped.

    `sort` is "thumbs_up" or "engagement" (reactions plus comments). `language`
    matches the topic the issue was found under, not its tags: a label could be
    called "go". `kind` keeps one kind of pain; the counts per kind ignore it, so a
    filter can show how many pains each of its options has.
    """
    last = db.scalar(
        select(func.max(SignalRecord.collected_at)).where(SignalRecord.source == source)
    )
    if last is None:
        return [], 0, None, {}

    reactions = func.coalesce(SignalRecord.reactions_total, 0)
    stmt = select(SignalRecord).where(
        SignalRecord.source == source, SignalRecord.collected_at >= last - fresh_for
    )
    if min_reactions > 0:
        stmt = stmt.where(reactions >= min_reactions)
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
    order = [SignalRecord.metric.desc(), SignalRecord.id.desc()]
    if sort == "engagement":
        order.insert(0, (reactions + func.coalesce(SignalRecord.comments_count, 0)).desc())
    rows = db.scalars(stmt.order_by(*order).limit(limit).offset(offset)).all()
    return list(rows), total, last, kinds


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
