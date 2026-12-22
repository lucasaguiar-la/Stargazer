from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
import requests

from api.routers.signals import PainSort, pain_signals
from collector.free_space import check_free_space, stored_check
from collector.github_client import RateLimitError
from collector.pain_free_space import link_pains_to_free_space, pain_keyword
from collector.signals import pipeline
from collector.signals.theme_matching import ThemeMatcher
from config.settings import settings
from db.models import KeywordCheck, SignalRecord

NOW = datetime.now(timezone.utc)
CATEGORIES = ("ai", "cli", "web")


def _repo(name="a/b", stars=100):
    return {
        "full_name": name, "html_url": f"https://github.com/{name}",
        "stargazers_count": stars, "pushed_at": "2026-12-01T10:00:00Z",
    }


def _client(total=40, active=7):
    """A GitHub client that answers every search: `total` repositories, `active` of them active."""
    client = MagicMock()

    def search(query):
        count = active if "pushed:" in query else total
        return {"total_count": count, "items": [_repo()]}

    client.search_repositories_by_query.side_effect = search
    return client


def _pain(db, sid, title="a pain", themes=("invoicing",), metric=10, source="github_issues"):
    db.add(
        SignalRecord(
            id=sid, source=source, signal_type="pain", title=title,
            url=f"https://github.com/o/r{sid}/issues/{sid}", tags=[], themes=list(themes),
            metric=metric, metric_label="thumbs_up", reactions_total=metric, comments_count=0,
            published_at=NOW - timedelta(days=1), collected_at=NOW,
        )
    )
    db.commit()


def _keywords(db):
    return {r.id: r.free_space_keyword for r in db.query(SignalRecord).all()}


@pytest.fixture
def matcher():
    return ThemeMatcher({"kubernetes", "dark-mode", "ai"})


# --- the keyword of a pain ---------------------------------------------------

def test_own_theme_comes_first_and_hyphens_become_spaces(matcher):
    assert pain_keyword(["machine-learning"], "Dark mode please", matcher, CATEGORIES) == "machine learning"


def test_title_is_read_when_the_pain_has_no_theme(matcher):
    assert pain_keyword([], "Run it on k8s", matcher, CATEGORIES) == "kubernetes"
    assert pain_keyword([], "Add a dark mode", matcher, CATEGORIES) == "dark mode"


def test_broad_categories_are_skipped_not_used(matcher):
    assert pain_keyword(["ai", "invoicing"], "x", matcher, CATEGORIES) == "invoicing"
    assert pain_keyword(["ai", "cli"], "an AI thing", matcher, CATEGORIES) is None


def test_no_theme_means_no_keyword(matcher):
    assert pain_keyword([], "Support exporting to a file", matcher, CATEGORIES) is None


def test_a_keyword_too_long_to_search_is_passed_over(matcher):
    assert pain_keyword(["x" * 61, "invoicing"], "x", matcher, CATEGORIES) == "invoicing"


# --- linking and the cap -----------------------------------------------------

def test_links_the_pain_and_stores_the_check(db_session):
    _pain(db_session, 1, themes=["invoicing"])
    client = _client(total=40, active=7)

    summary = link_pains_to_free_space(db_session, client=client, now=NOW)

    assert _keywords(db_session) == {1: "invoicing"}
    assert (summary["pains"], summary["linked"], summary["checked"]) == (1, 1, 1)
    row = db_session.query(KeywordCheck).one()
    assert (row.keyword, row.total_repos, row.active_repos) == ("invoicing", 40, 7)
    assert client.search_repositories_by_query.call_count == 2


def test_a_pain_without_a_keyword_is_left_unlinked(db_session):
    _pain(db_session, 1, themes=["ai"])
    client = _client()

    summary = link_pains_to_free_space(db_session, client=client, now=NOW)

    assert _keywords(db_session) == {1: None}
    assert summary["linked"] == 0 and summary["keywords"] == 0
    client.search_repositories_by_query.assert_not_called()


def test_a_stored_check_is_reused_and_costs_no_search(db_session):
    _pain(db_session, 1, themes=["invoicing"])
    check_free_space(db_session, "invoicing", client=_client(), now=NOW - timedelta(hours=3))
    client = _client()

    summary = link_pains_to_free_space(db_session, client=client, now=NOW)

    assert (summary["reused"], summary["checked"]) == (1, 0)
    client.search_repositories_by_query.assert_not_called()


def test_an_expired_check_is_made_again(db_session):
    _pain(db_session, 1, themes=["invoicing"])
    check_free_space(db_session, "invoicing", client=_client(), now=NOW - timedelta(hours=30))
    client = _client()

    summary = link_pains_to_free_space(db_session, client=client, now=NOW)

    assert (summary["reused"], summary["checked"]) == (0, 1)
    assert client.search_repositories_by_query.call_count == 2


def test_a_keyword_shared_by_pains_is_checked_once(db_session):
    _pain(db_session, 1, themes=["invoicing"], metric=30)
    _pain(db_session, 2, themes=["invoicing"], metric=20)
    client = _client()

    summary = link_pains_to_free_space(db_session, client=client, now=NOW)

    assert summary["linked"] == 2 and summary["keywords"] == 1 and summary["checked"] == 1
    assert client.search_repositories_by_query.call_count == 2


def test_the_cap_spends_searches_on_the_best_pains_first(db_session, monkeypatch):
    monkeypatch.setattr(settings, "free_space_max_checks_per_cycle", 2)
    _pain(db_session, 1, themes=["alpha"], metric=10)
    _pain(db_session, 2, themes=["beta"], metric=30)
    _pain(db_session, 3, themes=["gamma"], metric=20)
    client = _client()

    summary = link_pains_to_free_space(db_session, client=client, now=NOW)

    assert (summary["checked"], summary["deferred"]) == (2, 1)
    assert client.search_repositories_by_query.call_count == 4
    assert {r.keyword for r in db_session.query(KeywordCheck)} == {"beta", "gamma"}
    # The one left out is still linked: its check comes in a later cycle.
    assert _keywords(db_session) == {1: "alpha", 2: "beta", 3: "gamma"}


def test_a_cap_of_zero_only_reuses_stored_checks(db_session, monkeypatch):
    monkeypatch.setattr(settings, "free_space_max_checks_per_cycle", 0)
    _pain(db_session, 1, themes=["alpha"], metric=30)
    _pain(db_session, 2, themes=["beta"], metric=20)
    check_free_space(db_session, "beta", client=_client(), now=NOW)
    client = _client()

    summary = link_pains_to_free_space(db_session, client=client, now=NOW)

    assert (summary["reused"], summary["checked"], summary["deferred"]) == (1, 0, 1)
    client.search_repositories_by_query.assert_not_called()


def test_reused_checks_do_not_count_toward_the_cap(db_session, monkeypatch):
    monkeypatch.setattr(settings, "free_space_max_checks_per_cycle", 1)
    _pain(db_session, 1, themes=["alpha"], metric=30)
    _pain(db_session, 2, themes=["beta"], metric=20)
    _pain(db_session, 3, themes=["gamma"], metric=10)
    check_free_space(db_session, "beta", client=_client(), now=NOW)

    summary = link_pains_to_free_space(db_session, client=_client(), now=NOW)

    assert (summary["reused"], summary["checked"], summary["deferred"]) == (1, 1, 1)


def test_only_the_main_pains_are_looked_at(db_session, monkeypatch):
    monkeypatch.setattr(settings, "free_space_pains_top", 1)
    _pain(db_session, 1, themes=["alpha"], metric=10)
    _pain(db_session, 2, themes=["beta"], metric=30)

    summary = link_pains_to_free_space(db_session, client=_client(), now=NOW)

    assert summary["pains"] == 1
    assert _keywords(db_session) == {1: None, 2: "beta"}


def test_the_quota_running_out_defers_the_rest_without_raising(db_session):
    _pain(db_session, 1, themes=["alpha"], metric=30)
    _pain(db_session, 2, themes=["beta"], metric=20)
    client = MagicMock()
    client.search_repositories_by_query.side_effect = RateLimitError("slow down")

    summary = link_pains_to_free_space(db_session, client=client, now=NOW)

    assert (summary["checked"], summary["deferred"]) == (0, 2)
    assert client.search_repositories_by_query.call_count == 1  # it stopped asking
    assert _keywords(db_session) == {1: "alpha", 2: "beta"}


def test_a_failed_check_counts_toward_the_cap_and_the_next_one_goes_on(db_session, monkeypatch):
    monkeypatch.setattr(settings, "free_space_max_checks_per_cycle", 2)
    _pain(db_session, 1, themes=["alpha"], metric=30)
    _pain(db_session, 2, themes=["beta"], metric=20)
    _pain(db_session, 3, themes=["gamma"], metric=10)
    client = MagicMock()
    ok = {"total_count": 3, "items": [_repo()]}
    client.search_repositories_by_query.side_effect = [requests.ConnectionError("down"), ok, ok]

    summary = link_pains_to_free_space(db_session, client=client, now=NOW)

    assert (summary["failed"], summary["checked"], summary["deferred"]) == (1, 1, 1)
    assert [r.keyword for r in db_session.query(KeywordCheck)] == ["beta"]


def test_it_can_be_turned_off(db_session, monkeypatch):
    monkeypatch.setattr(settings, "free_space_pains_enabled", False)
    _pain(db_session, 1, themes=["alpha"])
    client = _client()

    summary = link_pains_to_free_space(db_session, client=client, now=NOW)

    assert summary["disabled"] is True
    assert _keywords(db_session) == {1: None}
    client.search_repositories_by_query.assert_not_called()


def test_the_pains_of_other_sources_are_linked_too(db_session):
    _pain(db_session, 1, source="stackoverflow_unanswered", themes=["sqlalchemy"], metric=8)

    link_pains_to_free_space(db_session, client=_client(), now=NOW)

    assert _keywords(db_session) == {1: "sqlalchemy"}


def test_stored_check_tells_whether_a_search_can_be_skipped(db_session):
    assert stored_check(db_session, "invoicing", now=NOW) is None
    check_free_space(db_session, "Invoicing", client=_client(), now=NOW - timedelta(hours=1))
    assert stored_check(db_session, "invoicing", now=NOW).cached is True
    assert stored_check(db_session, "invoicing", now=NOW + timedelta(hours=24)) is None


# --- the pipeline ------------------------------------------------------------

def test_a_failure_linking_free_space_does_not_break_the_collection(monkeypatch):
    session = MagicMock()
    monkeypatch.setattr(pipeline, "SessionLocal", lambda: session)
    monkeypatch.setattr(pipeline, "collect_signals", lambda: [{"source": "x"}])

    def boom(db):
        raise RuntimeError("boom")

    monkeypatch.setattr("collector.pain_free_space.link_pains_to_free_space", boom)

    assert pipeline.run_full_signal_collection() == [{"source": "x"}]
    session.rollback.assert_called_once()
    session.close.assert_called_once()


# --- the API -----------------------------------------------------------------

def _list(db):
    return pain_signals(
        sort=PainSort.THUMBS_UP, language=None, source=None, min_reactions=None,
        kind=None, limit=50, offset=0, db=db,
    )


def test_the_pain_list_carries_the_newest_check_of_its_keyword(db_session):
    _pain(db_session, 1, themes=["invoicing"], metric=30)
    _pain(db_session, 2, themes=["alpha"], metric=20)
    _pain(db_session, 3, themes=["beta"], metric=10)
    link_pains_to_free_space(db_session, client=_client(total=40, active=7), now=NOW)
    # A newer check of the same keyword (another day) wins over the older one.
    db_session.add(
        KeywordCheck(
            keyword="invoicing", check_date=(NOW + timedelta(days=1)).date(),
            checked_at=NOW + timedelta(days=1), active_days=365, total_repos=55, active_repos=9,
            top_name="x/y", top_url="https://github.com/x/y", top_stars=999,
            top_active_name="x/y", top_active_url="https://github.com/x/y", top_active_stars=999,
        )
    )
    db_session.query(KeywordCheck).filter(KeywordCheck.keyword == "beta").delete()
    db_session.commit()

    by_title = {p.url.rsplit("/", 1)[-1]: p for p in _list(db_session).data}

    space = by_title["1"].free_space
    assert (space.keyword, space.total_repos, space.active_repos) == ("invoicing", 55, 9)
    assert space.top_active.full_name == "x/y" and space.top_active.stars == 999
    assert by_title["2"].free_space.total_repos == 40
    assert by_title["3"].free_space is None  # linked, but its check is gone


def test_a_pain_without_a_keyword_has_no_free_space(db_session):
    _pain(db_session, 1, themes=["ai"])
    link_pains_to_free_space(db_session, client=_client(), now=NOW)

    assert _list(db_session).data[0].free_space is None
