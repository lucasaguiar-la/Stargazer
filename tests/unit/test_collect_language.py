from unittest.mock import MagicMock

import pytest

from collector import pipeline
from collector.github_client import RateLimitError
from db.models import CollectorRun, Repository


def _hit(n):
    return {"id": n, "name": f"r{n}", "full_name": f"o/r{n}", "owner": {"login": "o"}}


@pytest.fixture
def run(db_session, monkeypatch, isolated_run_tracker):
    """`collect_language` against a throwaway database, with the Postgres upserts replaced.

    The run row is written by collector/run_tracker.py, in its own (test) database."""
    monkeypatch.setattr(pipeline, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(pipeline, "_upsert_repository", lambda db, data: data["id"])
    monkeypatch.setattr(pipeline, "_insert_snapshot", lambda db, repo_id, data: None)

    def go(hits, get_repository=None):
        client = MagicMock()
        client.search_repositories.return_value = {"items": hits}
        client.get_repository.side_effect = get_repository or (lambda owner, name: _hit(int(name[1:])))
        try:
            result = pipeline.collect_language("python", client=client)
        except Exception as exc:  # the tests look at what it raised
            result = exc
        return result, isolated_run_tracker().query(CollectorRun).one()

    return go


def test_every_repository_stored_is_a_success(run):
    result, row = run([_hit(1), _hit(2), _hit(3)])

    assert (result["collected"], result["updated"], result["failed"]) == (3, 0, 0)
    assert (row.status, row.repos_collected, row.items_collected, row.repos_updated) == ("success", 3, 3, 0)
    assert row.error_message is None and row.finished_at is not None


def test_updated_counts_the_repositories_that_were_already_known(db_session, run):
    db_session.add_all([Repository(id=1, full_name="o/r1", name="r1"), Repository(id=3, full_name="o/r3", name="r3")])
    db_session.commit()

    result, row = run([_hit(1), _hit(2), _hit(3)])

    assert (result["collected"], result["updated"]) == (3, 2)
    assert (row.repos_collected, row.repos_updated) == (3, 2)


def test_some_repositories_failing_makes_the_run_partial(run):
    def get_repository(owner, name):
        if name == "r2":
            raise ConnectionError("boom")
        return _hit(int(name[1:]))

    result, row = run([_hit(1), _hit(2), _hit(3)], get_repository)

    assert (result["collected"], result["failed"]) == (2, 1)
    assert (row.status, row.repos_collected) == ("partial", 2)
    assert row.error_message == "1 of 3 repositories failed, the first: o/r2: boom"
    assert row.finished_at is not None


def test_every_repository_failing_is_an_error_and_raises(run):
    def get_repository(owner, name):
        raise ConnectionError("down")

    result, row = run([_hit(1), _hit(2)], get_repository)

    assert isinstance(result, RuntimeError)
    assert row.status == "error" and row.finished_at is not None
    assert row.error_message == "all 2 repositories failed, the first: o/r1: down"


def test_the_first_error_does_not_carry_a_credential(run):
    def get_repository(owner, name):
        raise ConnectionError("GET https://api.example.com/x?token=s3cret failed")

    _, row = run([_hit(1)], get_repository)

    assert "s3cret" not in row.error_message and "token=***" in row.error_message


def test_a_rate_limit_that_waits_once_is_retried(run):
    calls = {"r1": 0}

    def get_repository(owner, name):
        if name == "r1":
            calls["r1"] += 1
            if calls["r1"] == 1:
                raise RateLimitError("wait")
        return _hit(int(name[1:]))

    result, row = run([_hit(1), _hit(2)], get_repository)

    assert (result["collected"], result["failed"], row.status) == (2, 0, "success")


def test_a_rate_limit_that_comes_back_stops_the_language_as_partial(run):
    def get_repository(owner, name):
        if name == "r3":
            raise RateLimitError("still limited")
        return _hit(int(name[1:]))

    result, row = run([_hit(1), _hit(2), _hit(3), _hit(4), _hit(5)], get_repository)

    # r1 and r2 were stored; r3 and the two after it were left out.
    assert (result["collected"], result["failed"]) == (2, 3)
    assert row.status == "partial" and row.repos_collected == 2
    assert "3 of 5" in row.error_message and "rate limit" in row.error_message


def test_a_rate_limit_before_anything_is_stored_is_an_error(run):
    def get_repository(owner, name):
        raise RateLimitError("limited")

    result, row = run([_hit(1), _hit(2)], get_repository)

    assert isinstance(result, RuntimeError)
    assert row.status == "error" and "rate limit" in row.error_message


def test_an_empty_search_is_still_a_success(run):
    result, row = run([])

    assert result["collected"] == 0 and row.status == "success" and row.repos_collected == 0
