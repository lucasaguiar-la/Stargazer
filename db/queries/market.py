from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.market_demand import MarketReading
from db.models import JobMarketSnapshot
from db.queries.latest import latest_per


def latest_market_snapshots(language: Optional[str] = None):
    """The newest snapshot of every (stack, source), or of one stack (any case).

    An alias of JobMarketSnapshot to select from.
    """
    where = [func.lower(JobMarketSnapshot.language) == language.lower()] if language else []
    return latest_per(JobMarketSnapshot, ["language", "source"], *where)


def latest_readings(db: Session) -> list[MarketReading]:
    """Latest snapshot of every (stack, source), with languages lower-cased."""
    snap = latest_market_snapshots()
    rows = db.execute(select(snap.language, snap.source, snap.open_positions_count)).all()
    return [MarketReading(r.language.lower(), r.source, r.open_positions_count) for r in rows]
