"""Repositories ordered by growth speed (GET /signals/rising)."""
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from config.settings import Settings, settings as default_settings
from core.signal_sources import cumulative_sources
from core.signal_velocity import ESTIMATED, growth_speed
from db.queries.signals import window_series


def rising_signals(
    db: Session,
    *,
    window_days: int,
    limit: int,
    topic: Optional[str] = None,
    now: Optional[datetime] = None,
    cfg: Optional[Settings] = None,
) -> dict:
    """The signals of the cumulative sources, fastest first.

    The speed is measured on our snapshots inside the window, or estimated from the
    age before there are two (core/signal_velocity.py); those with neither are only
    counted. The API documents the fields (api/routers/signals.py).
    """
    cfg = cfg or default_settings
    now = now or datetime.now(timezone.utc)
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
        speed = growth_speed(entry["points"], row.created_at, cfg.signals_velocity_min_days)
        if speed is None:
            awaiting += 1
            continue
        ranked.append(
            {
                "source": row.source,
                "topic": row.topic,
                "title": row.title,
                "url": row.url,
                "tags": list(row.tags or []),
                "metric": row.metric,
                "metric_label": row.metric_label,
                "velocity_per_day": speed["per_day"],
                "basis": speed["basis"],
                "age_days": speed["age_days"],
                "days_observed": speed["days_observed"],
                "change": speed["change"],
                "first_seen": speed["first_date"],
                "last_seen": speed["last_date"],
            }
        )
    ranked.sort(key=lambda r: (-r["velocity_per_day"], -r["metric"], r["url"]))
    estimated = sum(1 for r in ranked if r["basis"] == ESTIMATED)
    return {
        "window_days": window_days,
        "generated_at": now,
        "awaiting_history": awaiting,
        "measured": len(ranked) - estimated,
        "estimated": estimated,
        "data": ranked[:limit],
    }
