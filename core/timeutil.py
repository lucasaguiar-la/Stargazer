"""Datetimes in UTC.

SQLite (the unit tests) gives back naive datetimes for `DateTime(timezone=True)` columns,
and the APIs send ISO 8601 with a trailing "Z", which `fromisoformat` reads only from
Python 3.11. Both end here, so every comparison is between aware UTC datetimes.
"""
from datetime import datetime, timezone
from typing import Optional, overload


@overload
def as_utc(value: datetime) -> datetime: ...
@overload
def as_utc(value: None) -> None: ...
def as_utc(value: Optional[datetime]) -> Optional[datetime]:
    """`value` with UTC as its zone when it has none (a database's naive datetime)."""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def from_iso(value: str) -> datetime:
    """An ISO 8601 timestamp such as "2026-12-01T10:00:00Z", in UTC."""
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
