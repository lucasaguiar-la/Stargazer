"""Job-market demand per stack, from the newest postings of each source."""
from typing import Optional

from sqlalchemy.orm import Session

from config.settings import Settings, settings as default_settings
from core.market_demand import compute_demand, market_config_from_settings
from db.queries.market import latest_readings


def stack_demand(db: Session, cfg: Optional[Settings] = None) -> dict:
    """compute_demand on the newest snapshot of every (stack, source), with the settings'
    weights and floors: {"sources": [...], "stacks": {stack: {"demand_score": ...}}}."""
    return compute_demand(latest_readings(db), market_config_from_settings(cfg or default_settings))
