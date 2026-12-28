from datetime import date, timedelta

from sqlalchemy import event, select

from api.routers.languages import language_market, language_ranking, list_languages
from api.routers.reports import get_trending
from api.routers.repositories import get_repository, search_repositories
from db.models import JobMarketSnapshot, Repository, RepositorySnapshot
from db.queries.market import latest_market_snapshots, latest_readings
from db.queries.repositories import latest_repository_snapshots, latest_snapshots_of

TODAY = date.today()


def _repo(db, repo_id, name, language="Python", stars_by_days_ago=None):
    db.add(Repository(id=repo_id, full_name=f"owner/{name}", name=name, language=language))
    for days_ago, stars in (stars_by_days_ago or {}).items():
        db.add(
            RepositorySnapshot(
                id=repo_id * 100 + days_ago,
                repository_id=repo_id,
                snapshot_date=TODAY - timedelta(days=days_ago),
                stars_count=stars,
                forks_count=0,
                stars_delta_7d=stars // 10,
                stars_delta_30d=stars // 5,
            )
        )
    db.commit()


def _market(db, row_id, language, source, days_ago, count):
    db.add(
        JobMarketSnapshot(
            id=row_id,
            language=language,
            source=source,
            snapshot_date=TODAY - timedelta(days=days_ago),
            open_positions_count=count,
        )
    )
    db.commit()


def test_the_newest_snapshot_of_each_repository_is_picked(db_session):
    _repo(db_session, 1, "a", stars_by_days_ago={0: 300, 3: 200, 40: 100})
    _repo(db_session, 2, "b", stars_by_days_ago={10: 50})
    snap = latest_repository_snapshots()
    rows = db_session.execute(select(snap.repository_id, snap.stars_count)).all()
    assert sorted(rows) == [(1, 300), (2, 50)]


def test_the_newest_snapshot_is_the_newest_inside_the_window(db_session):
    _repo(db_session, 1, "a", stars_by_days_ago={0: 300, 3: 200, 40: 100})
    _repo(db_session, 2, "b", stars_by_days_ago={10: 50})
    snap = latest_repository_snapshots(since=TODAY - timedelta(days=30), until=TODAY - timedelta(days=1))
    rows = db_session.execute(select(snap.repository_id, snap.stars_count)).all()
    assert sorted(rows) == [(1, 200), (2, 50)]


def test_latest_snapshots_of_many_repositories_take_one_query(db_session):
    for repo_id in range(1, 6):
        _repo(db_session, repo_id, f"r{repo_id}", stars_by_days_ago={0: repo_id, 1: 0})
    statements = []
    listener = lambda *args: statements.append(args[2])  # noqa: E731
    event.listen(db_session.bind, "before_cursor_execute", listener)
    try:
        by_repo = latest_snapshots_of(db_session, [1, 2, 3, 4, 5])
    finally:
        event.remove(db_session.bind, "before_cursor_execute", listener)
    assert {repo_id: s.stars_count for repo_id, s in by_repo.items()} == {1: 1, 2: 2, 3: 3, 4: 4, 5: 5}
    assert len(statements) == 1
    assert latest_snapshots_of(db_session, []) == {}


def test_search_reads_the_snapshots_in_one_query_whatever_the_page_size(db_session):
    for repo_id in range(1, 9):
        _repo(db_session, repo_id, f"tool{repo_id}", stars_by_days_ago={0: repo_id * 10, 2: 1})
    _repo(db_session, 9, "tool9")  # no snapshot yet
    statements = []
    listener = lambda *args: statements.append(args[2])  # noqa: E731
    event.listen(db_session.bind, "before_cursor_execute", listener)
    try:
        out = search_repositories(q="tool", language=None, limit=20, offset=0, db=db_session)
    finally:
        event.remove(db_session.bind, "before_cursor_execute", listener)
    assert out.meta.total == 9
    assert [r.full_name for r in out.data][:2] == ["owner/tool1", "owner/tool2"]  # by id
    assert [r.latest_snapshot.stars_count if r.latest_snapshot else None for r in out.data] == [
        10, 20, 30, 40, 50, 60, 70, 80, None,
    ]
    assert len(statements) == 3  # the count, the page and its snapshots


def test_one_repository_comes_with_its_newest_snapshot(db_session):
    _repo(db_session, 1, "a", stars_by_days_ago={0: 300, 3: 200})
    assert get_repository(repo_id=1, db=db_session).latest_snapshot.stars_count == 300


def test_language_ranking_sorts_on_the_newest_snapshots(db_session):
    _repo(db_session, 1, "a", stars_by_days_ago={0: 100, 5: 900})
    _repo(db_session, 2, "b", stars_by_days_ago={0: 200})
    _repo(db_session, 3, "c", language="Go", stars_by_days_ago={0: 999})
    out = language_ranking(language="PYTHON", metric="stars", limit=20, offset=0, db=db_session)
    assert [(r.full_name, r.latest_snapshot.stars_count) for r in out.data] == [
        ("owner/b", 200), ("owner/a", 100),
    ]
    assert out.meta.total == 2


def test_reports_trending_ranks_the_newest_snapshot_inside_the_period(db_session):
    _repo(db_session, 1, "a", stars_by_days_ago={0: 100, 20: 9000})
    _repo(db_session, 2, "b", stars_by_days_ago={1: 500})
    _repo(db_session, 3, "c", stars_by_days_ago={20: 7000})  # outside 7 days: left out
    out = get_trending(language="python", days=7, limit=20, db=db_session)
    assert [(r.full_name, r.stars_count) for r in out["data"]] == [("owner/b", 500), ("owner/a", 100)]


def test_market_takes_the_newest_snapshot_per_stack_and_source(db_session):
    _market(db_session, 1, "python", "adzuna", 3, 100)
    _market(db_session, 2, "python", "adzuna", 0, 120)
    _market(db_session, 3, "python", "remoteok", 5, 7)
    _market(db_session, 4, "go", "adzuna", 0, 40)
    readings = sorted((r.language, r.source, r.open_positions) for r in latest_readings(db_session))
    assert readings == [("go", "adzuna", 40), ("python", "adzuna", 120), ("python", "remoteok", 7)]

    snap = latest_market_snapshots("PYTHON")
    assert sorted(db_session.execute(select(snap.source, snap.open_positions_count)).all()) == [
        ("adzuna", 120), ("remoteok", 7),
    ]
    out = language_market(language="Python", db=db_session)
    assert sorted((s.source, s.open_positions_count) for s in out.data) == [
        ("adzuna", 120), ("remoteok", 7),
    ]


def test_languages_sum_the_newest_postings_of_each_source(db_session):
    _repo(db_session, 1, "a", language="python")
    _market(db_session, 1, "python", "adzuna", 3, 100)
    _market(db_session, 2, "python", "adzuna", 0, 120)
    _market(db_session, 3, "python", "remoteok", 5, 7)
    [row] = list_languages(db=db_session)["data"]
    assert (row["language"], row["repository_count"], row["open_positions_count"]) == ("python", 1, 127)


def test_report_tops_rank_the_newest_snapshot_of_the_period_in_one_language(db_session):
    from collector.report_generator import _top_repos

    _repo(db_session, 1, "a", stars_by_days_ago={0: 100, 20: 9000})
    _repo(db_session, 2, "b", stars_by_days_ago={1: 500})
    _repo(db_session, 3, "c", language="Go", stars_by_days_ago={0: 999})
    tops = _top_repos(db_session, "python", TODAY - timedelta(days=7), TODAY, "stars")
    assert [(t["rank"], t["full_name"], t["stars_count"]) for t in tops] == [
        (1, "owner/b", 500), (2, "owner/a", 100),
    ]
