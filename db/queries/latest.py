"""The newest snapshot of each group, written once.

Snapshots are one row per group and day (`uq_snapshot_per_day`,
`uq_market_snapshot_per_day`), so the row whose `snapshot_date` is the group's newest is
unique: a join on the maximum date needs no tie-breaking. It runs the same on Postgres
and on SQLite (the unit tests), unlike `DISTINCT ON`.
"""
from typing import Sequence

from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.orm import aliased


def latest_per(model, group_by: Sequence[str], *where: ColumnElement[bool]):
    """An alias of `model` holding only the newest row (by `snapshot_date`) of each group.

    `group_by` names the columns of a group, e.g. ("repository_id",). `where` restricts the
    snapshots taken into account before the newest is picked (a date window, a language):
    the newest of a window is not the newest overall.

    Select from it and join it like the model itself:

        snap = latest_per(RepositorySnapshot, ["repository_id"])
        select(Repository, snap).join(snap, snap.repository_id == Repository.id)
    """
    keys = [getattr(model, name) for name in group_by]
    newest = (
        select(*keys, func.max(model.snapshot_date).label("max_date"))
        .where(*where)
        .group_by(*keys)
        .subquery()
    )
    rows = select(model).join(
        newest,
        and_(
            *(key == newest.c[name] for key, name in zip(keys, group_by)),
            model.snapshot_date == newest.c.max_date,
        ),
    )
    return aliased(model, rows.subquery(), adapt_on_names=True)
