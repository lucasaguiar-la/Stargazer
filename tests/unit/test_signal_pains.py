from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from api.routers.signals import (
    PainSort,
    pain_signals,
    rising_signals,
    signal_growth,
    trending_topics,
)
from collector.signals.pain_kinds import PainKind
from db.models import SignalRecord, SignalSnapshot

NOW = datetime.now(timezone.utc)
TODAY = NOW.date()


def _add(db, sid, source="github_issues", topic="python", thumbs=10, total=None, comments=0,
         collected_at=NOW, tags=None, signal_type="pain", themes=None, pain_kind=None):
    has_reactions = signal_type == "pain"
    label = {"stackoverflow_unanswered": "score", "hackernews_ask": "points"}.get(source, "thumbs_up")
    db.add(
        SignalRecord(
            id=sid, source=source, signal_type=signal_type, title=f"s{sid}",
            url=f"https://github.com/o/r{sid}/issues/{sid}", tags=tags or [topic],
            themes=themes or [topic],
            metric=thumbs, metric_label=label,
            reactions_total=(thumbs if total is None else total) if has_reactions else None,
            comments_count=comments if has_reactions else None,
            published_at=NOW - timedelta(days=1), collected_at=collected_at,
            pain_kind=pain_kind,
        )
    )
    db.add(SignalSnapshot(id=sid, signal_id=sid, topic=topic, snapshot_date=TODAY, metric=thumbs))
    db.commit()


def _pains(db, sort=PainSort.THUMBS_UP, language=None, min_reactions=None, limit=50, offset=0,
           kind=None, source=None):
    return pain_signals(
        sort=sort, language=language, source=source, min_reactions=min_reactions, kind=kind,
        limit=limit, offset=offset, db=db,
    )


def _titles(out):
    return [p.title for p in out.data]


def test_empty_database(db_session):
    out = _pains(db_session)
    assert out.data == [] and out.meta.total == 0 and out.meta.last_collected_at is None


def test_both_orders(db_session):
    _add(db_session, 1, thumbs=50)
    _add(db_session, 2, thumbs=10, comments=300)
    _add(db_session, 3, thumbs=30, total=35)
    assert _titles(_pains(db_session)) == ["s1", "s3", "s2"]
    assert _titles(_pains(db_session, sort=PainSort.ENGAGEMENT)) == ["s2", "s1", "s3"]  # 310, 50, 35
    first = _pains(db_session).data[0]
    assert first.repository == "o/r1" and first.metric == 50


def test_reaction_floor_counts_every_reaction(db_session):
    _add(db_session, 1, thumbs=0, total=8)
    _add(db_session, 2, thumbs=2, total=2, comments=900)
    assert _titles(_pains(db_session, sort=PainSort.ENGAGEMENT)) == ["s1"]
    assert _titles(_pains(db_session, min_reactions=0)) == ["s2", "s1"]
    assert _pains(db_session, min_reactions=9).data == []


def test_language_matches_the_searched_topic_not_a_label(db_session):
    _add(db_session, 1, topic="go")
    _add(db_session, 2, topic="python", tags=["python", "go"])
    assert _titles(_pains(db_session, language="Go")) == ["s1"]


def test_pains_carry_their_kind_and_can_be_filtered_by_it(db_session):
    _add(db_session, 1, thumbs=50, pain_kind="maintenance")
    _add(db_session, 2, thumbs=40, pain_kind="new_tool")
    _add(db_session, 3, thumbs=30)
    _add(db_session, 4, thumbs=20, pain_kind="maintenance")
    out = _pains(db_session)
    assert [p.kind for p in out.data] == ["maintenance", "new_tool", None, "maintenance"]
    assert _titles(_pains(db_session, kind=PainKind.MAINTENANCE)) == ["s1", "s4"]
    assert _titles(_pains(db_session, kind=PainKind.EXTENSION)) == []


def test_kind_counts_ignore_the_kind_filter_but_not_the_other_ones(db_session):
    _add(db_session, 1, thumbs=50, pain_kind="maintenance")
    _add(db_session, 2, thumbs=40, pain_kind="new_tool")
    _add(db_session, 3, thumbs=30)
    _add(db_session, 4, thumbs=20, pain_kind="maintenance", topic="go")
    _add(db_session, 5, thumbs=1, total=1, pain_kind="extension")
    zero = {"new_tool": 0, "extension": 0, "contribution": 0, "maintenance": 0}
    assert _pains(db_session).meta.kinds == {**zero, "new_tool": 1, "maintenance": 2}
    filtered = _pains(db_session, kind=PainKind.NEW_TOOL, language="python")
    assert filtered.meta.total == 1
    assert filtered.meta.kinds == {**zero, "new_tool": 1, "maintenance": 1}
    assert _pains(db_session, min_reactions=0).meta.kinds["extension"] == 1


def test_an_empty_database_still_lists_every_kind(db_session):
    assert _pains(db_session).meta.kinds == {
        "new_tool": 0, "extension": 0, "contribution": 0, "maintenance": 0,
    }


def test_pains_of_every_pain_source_are_listed_and_filtered_by_source(db_session):
    _add(db_session, 1, thumbs=50)
    _add(db_session, 2, source="stackoverflow_unanswered", thumbs=8)
    _add(db_session, 3, source="hackernews_ask", thumbs=30, comments=12)
    _add(db_session, 4, source="github", signal_type="trend", thumbs=999)
    assert sorted(_titles(_pains(db_session))) == ["s1", "s2", "s3"]
    assert _titles(_pains(db_session, source="hackernews_ask")) == ["s3"]
    by_title = {p.title: p for p in _pains(db_session).data}
    assert by_title["s1"].repository == "o/r1"
    assert by_title["s2"].repository is None
    assert (by_title["s2"].metric, by_title["s2"].metric_label) == (8, "score")
    assert (by_title["s3"].metric, by_title["s3"].metric_label) == (30, "points")
    assert by_title["s3"].comments_count == 12


def test_a_source_that_is_not_a_pain_source_is_refused(db_session):
    with pytest.raises(HTTPException) as refused:
        _pains(db_session, source="github")
    assert refused.value.status_code == 422


def test_each_source_best_comes_first_whatever_its_numbers(db_session):
    # 900 thumbs up and 5 votes cannot be compared: the standing inside the source decides.
    _add(db_session, 1, thumbs=900)
    _add(db_session, 2, thumbs=800)
    _add(db_session, 3, source="stackoverflow_unanswered", thumbs=6)
    _add(db_session, 4, source="stackoverflow_unanswered", thumbs=5)
    titles = _titles(_pains(db_session))
    assert set(titles[:2]) == {"s1", "s3"} and set(titles[2:]) == {"s2", "s4"}
    assert titles[:2] == ["s1", "s3"]  # a tie of standing goes to the larger number


def test_the_reaction_floor_of_the_collection_only_binds_github_issues(db_session):
    _add(db_session, 1, thumbs=2, total=2)  # an issue under the collection floor (5)
    _add(db_session, 2, source="stackoverflow_unanswered", thumbs=3)
    assert _titles(_pains(db_session)) == ["s2"]
    assert sorted(_titles(_pains(db_session, min_reactions=0))) == ["s1", "s2"]
    assert _titles(_pains(db_session, min_reactions=3)) == ["s2"]  # an explicit floor binds all


def test_a_source_that_stopped_does_not_hide_the_others(db_session):
    _add(db_session, 1, collected_at=NOW)
    _add(db_session, 2, source="hackernews_ask", collected_at=NOW - timedelta(days=30))
    _add(db_session, 3, source="hackernews_ask", collected_at=NOW - timedelta(days=30, hours=1))
    _add(db_session, 4, source="hackernews_ask", collected_at=NOW - timedelta(days=40))
    # each is measured from the latest collection of its own source
    assert sorted(_titles(_pains(db_session))) == ["s1", "s2", "s3"]


def test_issues_that_stopped_coming_back_are_hidden(db_session):
    _add(db_session, 1, collected_at=NOW)
    _add(db_session, 2, collected_at=NOW - timedelta(hours=12))
    _add(db_session, 3, collected_at=NOW - timedelta(days=3))
    assert sorted(_titles(_pains(db_session))) == ["s1", "s2"]


def test_a_stopped_collector_does_not_empty_the_list(db_session):
    _add(db_session, 1, collected_at=NOW - timedelta(days=30))
    assert _titles(_pains(db_session)) == ["s1"]


def test_only_issues_are_listed_and_pages_work(db_session):
    _add(db_session, 1, thumbs=30)
    _add(db_session, 2, thumbs=20)
    _add(db_session, 3, source="github", signal_type="trend", thumbs=999)
    out = _pains(db_session, limit=1, offset=1)
    assert _titles(out) == ["s2"] and out.meta.total == 2


def test_issues_stay_out_of_trending_growth_and_rising(db_session):
    for i in range(1, 6):
        _add(db_session, i, source="reddit", thumbs=i)

    def trending():
        out = trending_topics(
            window_days=7, limit=20, trending_only=False, signal_type=None, language=None, category=None, db=db_session
        )
        return out.sources_scored, [(t.theme, t.score) for t in out.data]

    before = trending()
    for i in range(10, 16):
        _add(db_session, i, thumbs=i)

    assert trending() == before and before[0] == ["reddit"]
    growth = signal_growth(topic="python", source=None, signal_type=None, weeks=2, db=db_session)
    assert [s.source for s in growth.series] == ["reddit"]
    rising = rising_signals(topic=None, window_days=7, limit=20, db=db_session)
    assert rising.data == [] and rising.awaiting_history == 0
