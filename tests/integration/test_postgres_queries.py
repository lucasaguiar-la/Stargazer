"""The queries that only run on PostgreSQL: `ON CONFLICT` upserts and window functions.

The unit tests run on SQLite or on mocks, which accept none of this syntax, so a typo in a
constraint name or in a `set_` clause would only show up in production. Here the code runs
against the real schema built by the migrations.
"""
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select

from collector.free_space import Competitor, FreeSpaceResult, _store, stored_check
from collector.pipeline import _insert_snapshot, _upsert_repository
from collector.signals.base import Signal, SignalType
from collector.signals.pipeline import store_signals
from config.settings import settings
from db.models import KeywordCheck, Repository, RepositorySnapshot, SignalRecord, SignalSnapshot
from db.queries.signals import list_pains

NOW = datetime(2026, 6, 10, 12, 0, tzinfo=timezone.utc)


def _signal(url: str = "https://example.org/1", **overrides) -> Signal:
    fields = dict(
        source="github_issues",
        type=SignalType.PAIN,
        title="Add a thing",
        url=url,
        tags=("bug",),
        metric=10,
        published_at=NOW,
        metric_label="thumbs up",
        topic="python",
        themes=("cli",),
        reactions_total=10,
        comments_count=2,
        created_at=NOW - timedelta(days=30),
        pain_kind="new_tool",
    )
    return Signal(**{**fields, **overrides})


def _repo_data(repo_id: int = 1, stars: int = 100) -> dict:
    return {
        "id": repo_id,
        "full_name": f"octo/repo{repo_id}",
        "name": f"repo{repo_id}",
        "description": "a repository",
        "language": "Python",
        "html_url": f"https://github.com/octo/repo{repo_id}",
        "owner": {"login": "octo"},
        "fork": False,
        "created_at": "2024-01-01T00:00:00Z",
        "stargazers_count": stars,
        "forks_count": 5,
        "open_issues_count": 3,
        "subscribers_count": 7,
    }


# --- signals --------------------------------------------------------------------------


def test_storing_the_same_signal_twice_keeps_one_row_and_updates_it(db):
    store_signals(db, [_signal(metric=10, reactions_total=10)])
    db.commit()
    store_signals(db, [_signal(metric=25, reactions_total=25, title="Renamed")])
    db.commit()

    rows = db.scalars(select(SignalRecord)).all()
    assert len(rows) == 1
    assert (rows[0].metric, rows[0].reactions_total, rows[0].title) == (25, 25, "Renamed")


def test_a_missing_created_at_does_not_erase_a_known_one(db):
    known = NOW - timedelta(days=30)
    store_signals(db, [_signal(created_at=known)])
    db.commit()
    store_signals(db, [_signal(created_at=None)])
    db.commit()

    assert db.scalar(select(SignalRecord.created_at)) == known


def test_the_pain_kind_follows_the_latest_reading(db):
    store_signals(db, [_signal(pain_kind="new_tool")])
    db.commit()
    store_signals(db, [_signal(pain_kind="maintenance")])
    db.commit()
    assert db.scalar(select(SignalRecord.pain_kind)) == "maintenance"

    store_signals(db, [_signal(pain_kind=None)])
    db.commit()
    assert db.scalar(select(SignalRecord.pain_kind)) is None


def test_a_labelled_signal_keeps_the_models_themes_and_kind_through_a_recollection(db):
    store_signals(db, [_signal(themes=("cli",), pain_kind=None)])
    db.commit()
    row = db.scalar(select(SignalRecord))
    row.themes, row.pain_kind, row.labeled_at = ["browser-automation"], "new_tool", NOW
    db.commit()

    # The heuristics read the same thing again: they must not undo the labels.
    store_signals(db, [_signal(themes=("web",), pain_kind=None, title="Renamed")])
    db.commit()
    db.refresh(row)
    assert row.title == "Renamed"
    assert row.themes == ["browser-automation"] and row.pain_kind == "new_tool"

    # What the issue's own labels say still wins over the model's reading.
    store_signals(db, [_signal(pain_kind="maintenance")])
    db.commit()
    db.refresh(row)
    assert row.pain_kind == "maintenance" and row.themes == ["browser-automation"]


def test_an_unlabelled_signal_still_takes_the_heuristic_themes_on_every_collection(db):
    store_signals(db, [_signal(themes=("cli",))])
    db.commit()
    store_signals(db, [_signal(themes=("web", "api"))])
    db.commit()
    row = db.scalar(select(SignalRecord))
    assert row.themes == ["web", "api"] and row.labeled_at is None


def test_an_item_found_under_two_topics_is_one_signal_with_two_snapshots(db):
    counts = store_signals(db, [_signal(topic="python"), _signal(topic="go", themes=("web",))])
    db.commit()

    assert counts == {"fetched": 1, "stored": 1, "snapshots": 2}
    signal = db.scalar(select(SignalRecord))
    assert sorted(signal.themes) == ["cli", "web"]
    assert sorted(db.scalars(select(SignalSnapshot.topic))) == ["go", "python"]


def test_storing_again_on_the_same_day_rewrites_the_snapshot(db):
    store_signals(db, [_signal(metric=10)])
    db.commit()
    store_signals(db, [_signal(metric=40)])
    db.commit()

    snapshots = db.scalars(select(SignalSnapshot)).all()
    assert [(s.topic, s.metric) for s in snapshots] == [("python", 40)]


# --- list_pains -----------------------------------------------------------------------


def _pains(db, **overrides):
    args = dict(
        sources=["github_issues", "stackoverflow"],
        sort="thumbs_up",
        floors={},
        language=None,
        fresh_for=timedelta(days=30),
        limit=50,
        offset=0,
    )
    return list_pains(db, **{**args, **overrides})


def test_pains_are_ranked_by_standing_inside_their_own_source(db):
    # GitHub counts are in the hundreds, Stack Overflow's in the units: by raw number the
    # first three would all be GitHub's. By standing, each source's best comes first.
    store_signals(
        db,
        [
            _signal(f"https://example.org/gh{n}", metric=n, reactions_total=n)
            for n in (100, 200, 300)
        ]
        + [
            _signal(
                f"https://example.org/so{n}", source="stackoverflow", metric=n,
                reactions_total=n, pain_kind=None,
            )
            for n in (1, 2, 3)
        ],
    )
    db.commit()

    rows, total, last, kinds = _pains(db)

    assert total == 6
    assert last is not None
    # Equal standing is broken by the number, so each pair has GitHub's item first.
    assert [r.metric for r in rows] == [300, 3, 200, 2, 100, 1]
    assert kinds == {"new_tool": 3}


def test_pains_can_be_filtered_by_kind_and_language(db):
    store_signals(
        db,
        [
            _signal("https://example.org/a", pain_kind="new_tool", topic="python"),
            _signal("https://example.org/b", pain_kind="maintenance", topic="go"),
        ],
    )
    db.commit()

    by_kind, total, _, kinds = _pains(db, kind="maintenance")
    assert [r.url for r in by_kind] == ["https://example.org/b"]
    assert total == 1
    assert kinds == {"new_tool": 1, "maintenance": 1}  # the counts ignore the filter

    by_language, total, _, _ = _pains(db, language="Python")
    assert [r.url for r in by_language] == ["https://example.org/a"]
    assert total == 1


def test_pains_below_the_floor_or_not_seen_lately_are_left_out(db):
    store_signals(
        db,
        [
            _signal("https://example.org/low", reactions_total=1, metric=1),
            _signal("https://example.org/high", reactions_total=9, metric=9),
            _signal("https://example.org/old", reactions_total=9, metric=9),
        ],
    )
    # `old` was last seen 40 days before the source's latest collection.
    db.execute(
        SignalRecord.__table__.update()
        .where(SignalRecord.url == "https://example.org/old")
        .values(collected_at=func.now() - timedelta(days=40))
    )
    db.commit()

    rows, total, _, _ = _pains(db, floors={"github_issues": 5})

    assert [r.url for r in rows] == ["https://example.org/high"]
    assert total == 1


# --- repositories ---------------------------------------------------------------------


def test_a_repository_is_upserted_and_today_has_one_snapshot(db):
    for stars in (100, 150):
        repo_id = _upsert_repository(db, _repo_data(stars=stars))
        _insert_snapshot(db, repo_id, _repo_data(stars=stars))
        db.commit()

    assert db.scalar(select(func.count()).select_from(Repository)) == 1
    snapshots = db.scalars(select(RepositorySnapshot)).all()
    assert len(snapshots) == 1
    assert snapshots[0].snapshot_date == date.today()
    assert snapshots[0].stars_count == 150


def test_a_repository_keeps_one_snapshot_per_day(db):
    repo_id = _upsert_repository(db, _repo_data())
    db.add(
        RepositorySnapshot(
            repository_id=repo_id, snapshot_date=date.today() - timedelta(days=7), stars_count=70
        )
    )
    db.commit()

    _insert_snapshot(db, repo_id, _repo_data(stars=100))
    db.commit()

    snapshots = db.scalars(
        select(RepositorySnapshot).order_by(RepositorySnapshot.snapshot_date)
    ).all()
    assert [s.stars_count for s in snapshots] == [70, 100]
    assert snapshots[1].stars_delta_7d == 30


# --- free space -----------------------------------------------------------------------


def _check(keyword: str = "log viewer", checked_at: datetime = NOW, total: int = 40):
    top = Competitor("octo/viewer", "https://github.com/octo/viewer", 900, checked_at)
    return FreeSpaceResult(
        keyword=keyword,
        checked_at=checked_at,
        active_days=settings.free_space_active_days,
        total_repos=total,
        active_repos=4,
        top=top,
        top_active=None,
    )


def test_a_keyword_checked_twice_on_a_day_keeps_one_row(db):
    _store(db, _check(total=40), NOW.date())
    _store(db, _check(total=55), NOW.date())

    rows = db.scalars(select(KeywordCheck)).all()
    assert len(rows) == 1
    assert rows[0].total_repos == 55
    assert rows[0].top_name == "octo/viewer"
    assert rows[0].top_active_name is None


def test_a_stored_check_answers_until_the_cache_expires(db):
    _store(db, _check(), NOW.date())

    fresh = stored_check(db, "Log Viewer", now=NOW + timedelta(hours=1))
    assert fresh is not None and fresh.cached and fresh.total_repos == 40

    expired = NOW + timedelta(hours=settings.free_space_cache_hours + 1)
    assert stored_check(db, "log viewer", now=expired) is None
    assert stored_check(db, "something else", now=NOW) is None
