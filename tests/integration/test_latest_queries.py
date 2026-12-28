"""The newest-snapshot queries (db/queries/latest.py) on PostgreSQL, as production runs them."""
from datetime import date, timedelta

from api.routers.languages import language_market, language_ranking, list_languages
from api.routers.reports import get_trending
from api.routers.repositories import search_repositories
from collector.report_generator import _top_repos
from db.models import JobMarketSnapshot, Repository, RepositorySnapshot

TODAY = date.today()


def _seed(db):
    for repo_id, name, language, stars_by_days_ago in (
        (1, "a", "Python", {0: 100, 20: 9000}),
        (2, "b", "Python", {1: 500}),
        (3, "c", "Go", {0: 999}),
    ):
        db.add(Repository(id=repo_id, full_name=f"owner/{name}", name=name, language=language))
        for days_ago, stars in stars_by_days_ago.items():
            db.add(
                RepositorySnapshot(
                    repository_id=repo_id,
                    snapshot_date=TODAY - timedelta(days=days_ago),
                    stars_count=stars,
                    forks_count=0,
                    stars_delta_7d=stars // 10,
                    stars_delta_30d=stars // 5,
                )
            )
    for language, source, days_ago, count in (
        ("python", "adzuna", 3, 100),
        ("python", "adzuna", 0, 120),
        ("python", "remoteok", 5, 7),
    ):
        db.add(
            JobMarketSnapshot(
                language=language,
                source=source,
                snapshot_date=TODAY - timedelta(days=days_ago),
                open_positions_count=count,
            )
        )
    db.commit()


def test_repository_queries_read_the_newest_snapshot(db):
    _seed(db)
    ranking = language_ranking(language="python", metric="stars", limit=20, offset=0, db=db)
    assert [(r.full_name, r.latest_snapshot.stars_count) for r in ranking.data] == [
        ("owner/b", 500), ("owner/a", 100),
    ]
    found = search_repositories(q="owner/", language=None, limit=20, offset=0, db=db)
    assert [r.latest_snapshot.stars_count for r in found.data] == [100, 500, 999]
    trending = get_trending(language="Python", days=7, limit=20, db=db)
    assert [r.full_name for r in trending["data"]] == ["owner/b", "owner/a"]
    tops = _top_repos(db, "python", TODAY - timedelta(days=30), TODAY, "stars")
    assert [t["stars_count"] for t in tops] == [500, 100]


def test_market_queries_read_the_newest_snapshot_of_each_source(db):
    _seed(db)
    out = language_market(language="PYTHON", db=db)
    assert sorted((s.source, s.open_positions_count) for s in out.data) == [
        ("adzuna", 120), ("remoteok", 7),
    ]
    by_language = {r["language"]: r for r in list_languages(db=db)["data"]}
    assert by_language["Python"]["open_positions_count"] == 127
