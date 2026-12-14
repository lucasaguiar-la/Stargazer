"""Growth speed of a signal.

GitHub's search can't sort by "stars gained per day", so the speed comes from
the history `signal_snapshots` keeps: (last count - first count) / days between
them, inside the window ("measured"). A signal without that history yet, just
found, gets an "estimated" speed: its total divided by the days since it was
created, which is its average over its whole life. Both only make sense for a
*cumulative* metric such as stars (see `SignalSource.cumulative_metric`); votes
or points aren't comparable this way.

Pure functions: no DB, no clock.
"""
from datetime import date, datetime, timezone
from typing import Iterable, Optional

MEASURED = "measured"
ESTIMATED = "estimated"


def velocity_per_day(points: Iterable[tuple[date, int]], min_days: int = 1) -> Optional[dict]:
    """Speed from (snapshot_date, count) points of one signal, or None.

    None means "no speed measured yet": fewer than two snapshots, or the first
    and the last one are less than `min_days` apart. The value can be negative
    when the count went down.
    """
    ordered = sorted(points)
    if len(ordered) < 2:
        return None
    (first_date, first), (last_date, last) = ordered[0], ordered[-1]
    days = (last_date - first_date).days
    if days < max(min_days, 1):
        return None
    return {
        "per_day": round((last - first) / days, 3),
        "days_observed": days,
        "first_date": first_date,
        "last_date": last_date,
        "first_metric": first,
        "last_metric": last,
        "change": last - first,
    }


def age_in_days(created_at: datetime, on: date) -> int:
    """Whole days from the creation date (UTC) to `on`, never less than 1."""
    if created_at.tzinfo:
        created_at = created_at.astimezone(timezone.utc)
    return max((on - created_at.date()).days, 1)


def growth_speed(
    points: Iterable[tuple[date, int]], created_at: Optional[datetime], min_days: int = 1
) -> Optional[dict]:
    """Speed of one signal: measured when the snapshots allow it, else estimated.

    None when neither works: not enough snapshots and no creation date. `basis`
    tells which one it is. An estimate has no `change` (nothing was compared) and
    carries `age_days`, the divisor it used.
    """
    ordered = sorted(points)
    measured = velocity_per_day(ordered, min_days)
    if measured is not None:
        return {**measured, "basis": MEASURED, "age_days": None}
    if created_at is None or not ordered:
        return None
    (first_date, first), (last_date, last) = ordered[0], ordered[-1]
    age_days = age_in_days(created_at, last_date)
    return {
        "per_day": round(last / age_days, 3),
        "basis": ESTIMATED,
        "age_days": age_days,
        "days_observed": (last_date - first_date).days,
        "first_date": first_date,
        "last_date": last_date,
        "first_metric": first,
        "last_metric": last,
        "change": None,
    }
