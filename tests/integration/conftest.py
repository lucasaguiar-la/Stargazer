"""Tests against a real PostgreSQL, for what SQLite can't check: the migrations, and the
queries that use Postgres-only syntax (`ON CONFLICT`, window functions on JSON rows...).

They need `INTEGRATION_DATABASE_URL`, and skip without it, so a plain `pytest` still passes
on a machine with no Postgres. CI sets it to a throwaway service container. Locally:

    INTEGRATION_DATABASE_URL=postgresql://postgres@127.0.0.1:5432/stargazer_test pytest tests/integration

The tests DROP every table of that database, so it must be a database made for them: the
name has to contain "test", and it is a different variable from `DATABASE_URL` on purpose,
so the application's own database can't be passed by accident.

Alembic runs in a subprocess with `DATABASE_URL` set to that database: the application's
settings are read once per process (and may come from a `.env`), and a migration must never
reach another database.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def pg_url() -> str:
    url = os.environ.get("INTEGRATION_DATABASE_URL")
    if not url:
        pytest.skip("INTEGRATION_DATABASE_URL is not set: no PostgreSQL to test against")
    name = make_url(url).database or ""
    if "test" not in name.lower():
        pytest.fail(
            f"INTEGRATION_DATABASE_URL points to {name!r}: the tests drop every table of "
            "their database, so its name must contain 'test'."
        )
    return url


def run_alembic(url: str, *args: str) -> subprocess.CompletedProcess:
    """`alembic <args>` against `url`; fails the test with alembic's output if it fails."""
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=ROOT,
        env={**os.environ, "DATABASE_URL": url, "PYTHONUTF8": "1"},
        capture_output=True,
        text=True,
        timeout=300,
    )
    if result.returncode != 0:
        pytest.fail(f"alembic {' '.join(args)} failed:\n{result.stdout}\n{result.stderr}")
    return result


def reset_schema(url: str) -> None:
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    engine.dispose()


@pytest.fixture
def empty_database(pg_url):
    """A database with no tables, for the tests that drive the migrations themselves."""
    reset_schema(pg_url)
    return pg_url


@pytest.fixture(scope="module")
def engine(pg_url):
    """A database migrated to the head, shared by the tests of a module."""
    reset_schema(pg_url)
    run_alembic(pg_url, "upgrade", "head")
    engine = create_engine(pg_url)
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine):
    """A session on the migrated database; every table is emptied after the test."""
    session = sessionmaker(bind=engine, autoflush=False)()
    yield session
    session.close()
    with engine.begin() as conn:
        tables = conn.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'")
        ).scalars().all()
        if tables:
            conn.execute(text("TRUNCATE " + ", ".join(f'"{t}"' for t in tables) + " RESTART IDENTITY CASCADE"))
