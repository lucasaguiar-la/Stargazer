import json

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from collector.wait_for_db import _expected_head
from db.models import Base
from tests.integration.conftest import run_alembic


def _tables(url):
    engine = create_engine(url)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def _scalar(url, sql, **params):
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            return conn.execute(text(sql), params).scalar()
    finally:
        engine.dispose()


def test_upgrading_an_empty_database_builds_every_table_of_the_models(empty_database):
    run_alembic(empty_database, "upgrade", "head")

    assert set(Base.metadata.tables) <= _tables(empty_database)
    assert _scalar(empty_database, "SELECT version_num FROM alembic_version") == _expected_head()


def _differences(url):
    """What the models have and the migrated database lacks, or the reverse, flattened."""
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            diffs = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    finally:
        engine.dispose()
    return [d for item in diffs for d in (item if isinstance(item, list) else [item])]


def _is_known_difference(diff) -> bool:
    """The two kinds of difference that have always been there and change nothing.

    - an `id` column: the migrations make it GENERATED ALWAYS AS IDENTITY, the models say
      `autoincrement`;
    - a column with a server default (`now()`, 'running'): the models say NOT NULL, the
      migrations left it nullable. The default fills it on every insert.
    """
    kind = diff[0]
    if kind == "modify_default":
        return diff[3] == "id"
    if kind == "modify_nullable":
        existing_nullable, wanted_nullable = diff[5], diff[6]
        return existing_nullable and not wanted_nullable and diff[4].get("existing_server_default") is not None
    return False


def test_the_migrations_and_the_models_describe_the_same_schema(empty_database):
    """A table, column, index or constraint in the models that no migration creates (or the
    reverse) would only show up on a deploy: the unit tests build their schema from the models."""
    run_alembic(empty_database, "upgrade", "head")

    unexpected = [d for d in _differences(empty_database) if not _is_known_difference(d)]

    assert unexpected == []


def test_every_migration_can_be_undone_and_done_again(empty_database):
    run_alembic(empty_database, "upgrade", "head")

    run_alembic(empty_database, "downgrade", "base")
    assert _tables(empty_database) <= {"alembic_version"}

    run_alembic(empty_database, "upgrade", "head")
    assert set(Base.metadata.tables) <= _tables(empty_database)


def test_the_data_migrations_rewrite_the_themes_of_signals_already_stored(empty_database):
    """008 and 009 read every stored signal; the SQL they run can't be rendered offline."""
    run_alembic(empty_database, "upgrade", "007")
    engine = create_engine(empty_database)
    with engine.begin() as conn:
        for source, url, tags in (
            ("github", "https://github.com/o/a", ["python", "cli", "k8s", "webdev"]),
            ("devto", "https://dev.to/b", ["Machine Learning", "python3"]),
            ("reddit", "https://reddit.com/c", ["python", "rant"]),
        ):
            conn.execute(
                text(
                    "INSERT INTO signals (source, signal_type, title, url, tags, metric, metric_label, published_at) "
                    "VALUES (:source, 'trend', 't', :url, CAST(:tags AS json), 5, 'stars', now())"
                ),
                {"source": source, "url": url, "tags": json.dumps(tags)},
            )
    engine.dispose()

    run_alembic(empty_database, "upgrade", "head")

    engine = create_engine(empty_database)
    with engine.connect() as conn:
        themes = {
            source: sorted(t)
            for source, t in conn.execute(text("SELECT source, themes FROM signals"))
        }
    engine.dispose()
    # Languages and generic tags go, synonyms are merged; a source whose tags are not themes has none.
    assert themes == {"github": ["cli", "kubernetes"], "devto": ["machine-learning"], "reddit": []}
