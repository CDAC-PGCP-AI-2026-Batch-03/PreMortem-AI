"""Integration tests using an isolated PostgreSQL database."""

import os
import subprocess
import sys
from uuid import uuid4

import pytest
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.db.health import check_database_connection
from app.db.session import (
    dispose_database_engine,
    get_db,
    get_engine,
)

pytestmark = pytest.mark.integration


@pytest.fixture
def postgresql_database(monkeypatch):
    """Configure an isolated PostgreSQL test database."""

    database_url = os.getenv("PREMORTEM_TEST_DATABASE_URL")

    if not database_url:
        pytest.skip("PREMORTEM_TEST_DATABASE_URL is not configured")

    url = make_url(database_url)

    if url.drivername != "postgresql+psycopg" or url.database != "premortem_ai_test":
        pytest.fail("Integration tests require the premortem_ai_test database.")

    dispose_database_engine()
    get_settings.cache_clear()

    monkeypatch.setenv("DATABASE_URL", database_url)

    try:
        yield get_engine()
    finally:
        dispose_database_engine()
        get_settings.cache_clear()


@pytest.fixture
def migration_test_database(monkeypatch):
    """Create a temporary PostgreSQL database for migration testing."""

    database_url = os.getenv("PREMORTEM_TEST_DATABASE_URL")

    if not database_url:
        pytest.skip("PREMORTEM_TEST_DATABASE_URL is not configured")

    url = make_url(database_url)

    if url.drivername != "postgresql+psycopg" or url.database != "premortem_ai_test":
        pytest.fail("Integration tests require the premortem_ai_test database.")

    database_name = f"premortem_ai_migration_{uuid4().hex}"

    admin_engine = create_engine(
        url.set(database="postgres"),
        isolation_level="AUTOCOMMIT",
    )

    try:
        with admin_engine.connect() as connection:
            connection.exec_driver_sql(f'CREATE DATABASE "{database_name}"')

        temporary_url = url.set(database=database_name)

        dispose_database_engine()
        get_settings.cache_clear()
        monkeypatch.setenv("DATABASE_URL", temporary_url.render_as_string(hide_password=False))

        yield get_engine()

    finally:
        dispose_database_engine()
        get_settings.cache_clear()

        with admin_engine.connect() as connection:
            connection.exec_driver_sql(f'DROP DATABASE IF EXISTS "{database_name}"')

        admin_engine.dispose()


def test_real_postgresql_connectivity(postgresql_database):
    """Verify a real connection to PostgreSQL."""

    with postgresql_database.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar_one() == 1

        database = connection.execute(text("SELECT current_database()")).scalar_one()

        assert database == "premortem_ai_test"


def test_real_database_session(postgresql_database):
    """Verify real session creation and connection cleanup."""

    dependency = get_db()
    session = next(dependency)

    try:
        result = session.execute(text("SELECT 1"))
        assert result.scalar_one() == 1
    finally:
        dependency.close()

    assert not session.in_transaction()
    assert postgresql_database.pool.checkedout() == 0


def test_real_database_health(postgresql_database):
    """Verify real PostgreSQL health checks."""

    assert check_database_connection() is True
    assert postgresql_database.pool.checkedout() == 0


def run_alembic(*args):
    """Execute Alembic using the current Python environment."""

    subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        check=True,
    )


def get_current_revision(engine):
    """Retrieve the database migration revision."""

    with engine.connect() as connection:
        context = MigrationContext.configure(connection)

        return context.get_current_revision()


def test_initial_database_migration(migration_test_database):
    """Verify initial migration upgrade and downgrade."""

    engine = migration_test_database

    tables = set(inspect(engine).get_table_names())

    assert tables <= {"alembic_version"}

    assert get_current_revision(engine) in (None, "0001")

    run_alembic("upgrade", "0001")

    assert "alembic_version" in inspect(engine).get_table_names()

    assert get_current_revision(engine) == "0001"

    run_alembic("downgrade", "base")

    assert get_current_revision(engine) is None

    run_alembic("upgrade", "0001")

    assert get_current_revision(engine) == "0001"
