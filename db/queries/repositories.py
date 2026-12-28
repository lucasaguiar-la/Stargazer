"""Queries on the repositories of the language collection and their daily snapshots."""
from datetime import date
from typing import Optional, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import RepositorySnapshot
from db.queries.latest import latest_per


def latest_repository_snapshots(since: Optional[date] = None, until: Optional[date] = None):
    """The newest snapshot of each repository, among those taken in [since, until].

    An alias of RepositorySnapshot to select from and join on `repository_id`.
    """
    where = []
    if since is not None:
        where.append(RepositorySnapshot.snapshot_date >= since)
    if until is not None:
        where.append(RepositorySnapshot.snapshot_date <= until)
    return latest_per(RepositorySnapshot, ["repository_id"], *where)


def latest_snapshot_of(db: Session, repository_id: int) -> Optional[RepositorySnapshot]:
    return latest_snapshots_of(db, [repository_id]).get(repository_id)


def latest_snapshots_of(
    db: Session, repository_ids: Sequence[int]
) -> dict[int, RepositorySnapshot]:
    """{repository id: its newest snapshot} for many repositories, in one query."""
    if not repository_ids:
        return {}
    snap = latest_per(
        RepositorySnapshot,
        ["repository_id"],
        RepositorySnapshot.repository_id.in_(list(repository_ids)),
    )
    return {row.repository_id: row for row in db.scalars(select(snap))}
