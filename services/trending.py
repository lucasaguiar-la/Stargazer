"""Themes ranked across sources (GET /signals/trending)."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from config.settings import Settings, settings as default_settings
from core.market_demand import compute_demand, market_config_from_settings
from core.signal_scoring import ScoringConfig, SignalPoint, score_topics
from core.signal_sources import (
    cumulative_sources,
    is_enabled,
    non_analytics_sources,
    sources_without_themes,
)
from core.signal_velocity import ESTIMATED, growth_speed
from core.themes import normalize_theme, theme_categories
from core.title_dedup import near_duplicates
from db.queries.market import latest_readings
from db.queries.signals import window_series


def repeated_signals(entries: list[dict], threshold: float) -> dict[int, int]:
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


def trending_topics(
    db: Session,
    *,
    window_days: int,
    limit: int,
    trending_only: bool = False,
    signal_type: Optional[str] = None,
    language: Optional[str] = None,
    category: Optional[str] = None,
    now: Optional[datetime] = None,
    cfg: Optional[Settings] = None,
) -> dict:
    """Themes ranked across sources, optionally within one language or category.

    Each metric becomes a percentile inside its own source and window, decays with the
    signal's age, and a theme is `trending` only when at least
    `SIGNALS_TRENDING_MIN_SOURCES` independent sources back it (core/signal_scoring.py).
    For cumulative metrics (GitHub stars) the percentile ranks the growth speed,
    measured on our snapshots or, before there are two, estimated from the age.
    Near-identical titles of one source count as one signal, which keeps the themes of
    its repeats. Category themes (`SIGNALS_THEME_CATEGORIES`) are not ranked: they are
    counted in `categories`, to be used as filters. The API documents the fields
    (api/routers/signals.py).
    """
    cfg = cfg or default_settings
    now = now or datetime.now(timezone.utc)
    since = now.date() - timedelta(days=window_days - 1)
    cumulative = set(cumulative_sources())
    language = language.strip().lower() if language and language.strip() else None
    category = normalize_theme(category) if category and category.strip() else None
    categories = set(theme_categories(cfg.signals_theme_categories))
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
            signal_type,
            topic=language,
            exclude_sources=non_analytics_sources(),
        ).values()
    )
    repeated = repeated_signals(entries, cfg.signals_title_dedup_similarity)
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
            speed = growth_speed(entry["points"], row.created_at, cfg.signals_velocity_min_days)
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
            half_life_days=cfg.signals_decay_half_life_days,
            min_sources=cfg.signals_trending_min_sources,
            min_percentile=cfg.signals_trending_min_percentile,
            top_n=cfg.signals_trending_top_n,
            min_sample=cfg.signals_percentile_min_sample,
        ),
    )
    for topic in result["topics"]:
        counts = languages_by_theme[topic["topic"]]
        topic["languages"] = [lang for lang, _ in sorted(counts.items(), key=lambda c: (-c[1], c[0]))]
    topics = result["topics"]
    stack_demand = None
    if language:
        demand = compute_demand(latest_readings(db), market_config_from_settings(cfg))["stacks"]
        stack_demand = {
            "language": language,
            "demand_score": (demand.get(language) or {}).get("demand_score"),
        }
    if trending_only:
        topics = [t for t in topics if t["trending"]]
    return {
        "window_days": window_days,
        "language": language,
        "category": category,
        "categories": [
            {"theme": theme, "signal_count": len(ids)}
            for theme, ids in sorted(category_signals.items(), key=lambda c: (-len(c[1]), c[0]))
        ],
        "generated_at": now,
        "stack_demand": stack_demand,
        "sources_without_themes": [
            {"source": name, "reason": reason, "signal_count": len(left_out.get(name, ()))}
            for name, reason in no_themes.items()
            if name in left_out or is_enabled(name, cfg)
        ],
        "sources_scored": result["sources_scored"],
        "sources_skipped": result["sources_skipped"],
        "awaiting_history": [
            {
                "source": name,
                "signals": awaiting[name],
                "estimated": len(estimated_signals.get(name, ())),
            }
            for name in sorted(set(awaiting) | set(estimated_signals))
        ],
        "data": topics[:limit],
    }
