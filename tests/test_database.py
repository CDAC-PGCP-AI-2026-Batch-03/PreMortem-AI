"""Unit tests for database engine and session management."""

from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

from app.db import session as db_session
from app.db.base import Base

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def clear_database_cache():
    """Isolate cached database resources between tests."""

    db_session.get_session_factory.cache_clear()
    db_session.get_engine.cache_clear()

    yield

    db_session.get_session_factory.cache_clear()
    db_session.get_engine.cache_clear()


def test_engine_creation(monkeypatch):
    """Verify database engine configuration."""

    settings = SimpleNamespace(
        database_url=SecretStr("postgresql+psycopg://test:test@localhost/test_db"),
        database_connect_timeout=5,
    )

    engine = MagicMock()
    create_engine = Mock(return_value=engine)

    monkeypatch.setattr(db_session, "get_settings", lambda: settings)
    monkeypatch.setattr(db_session, "create_engine", create_engine)

    assert db_session.get_engine() is engine

    create_engine.assert_called_once_with(
        settings.database_url.get_secret_value(),
        connect_args={"connect_timeout": 5},
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        pool_timeout=30,
        hide_parameters=True,
    )


def test_engine_is_cached(monkeypatch):
    """Verify the engine is reused."""

    settings = SimpleNamespace(
        database_url=SecretStr("postgresql+psycopg://test:test@localhost/test_db"),
        database_connect_timeout=5,
    )

    create_engine = Mock(return_value=MagicMock())

    monkeypatch.setattr(db_session, "get_settings", lambda: settings)
    monkeypatch.setattr(db_session, "create_engine", create_engine)

    assert db_session.get_engine() is db_session.get_engine()
    create_engine.assert_called_once()


def test_missing_database_url(monkeypatch):
    """Verify missing database configuration is rejected."""

    settings = SimpleNamespace(database_url=None)

    monkeypatch.setattr(db_session, "get_settings", lambda: settings)

    with pytest.raises(RuntimeError, match="DATABASE_URL is not configured"):
        db_session.get_engine()


def test_session_factory_configuration(monkeypatch):
    """Verify the session factory uses the configured engine."""

    engine = MagicMock()
    factory = Mock()
    sessionmaker = Mock(return_value=factory)

    monkeypatch.setattr(db_session, "get_engine", lambda: engine)
    monkeypatch.setattr(db_session, "sessionmaker", sessionmaker)

    assert db_session.get_session_factory() is factory
    assert db_session.get_session_factory() is factory

    sessionmaker.assert_called_once_with(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )


def test_independent_sessions(monkeypatch):
    """Verify separate requests receive separate sessions."""

    first_session = MagicMock()
    second_session = MagicMock()

    factory = Mock(side_effect=[first_session, second_session])

    monkeypatch.setattr(db_session, "get_session_factory", lambda: factory)

    first_dependency = db_session.get_db()
    second_dependency = db_session.get_db()

    try:
        assert next(first_dependency) is first_session
        assert next(second_dependency) is second_session
        assert first_session is not second_session
    finally:
        first_dependency.close()
        second_dependency.close()

    first_session.close.assert_called_once()
    second_session.close.assert_called_once()


def test_session_cleanup(monkeypatch):
    """Verify sessions are closed after successful execution."""

    session = MagicMock()
    factory = Mock(return_value=session)

    monkeypatch.setattr(db_session, "get_session_factory", lambda: factory)

    dependency = db_session.get_db()

    assert next(dependency) is session

    with pytest.raises(StopIteration):
        next(dependency)

    session.close.assert_called_once()
    session.rollback.assert_not_called()
    session.commit.assert_not_called()


def test_session_rollback_on_error(monkeypatch):
    """Verify failed operations trigger rollback and cleanup."""

    session = MagicMock()
    factory = Mock(return_value=session)

    monkeypatch.setattr(db_session, "get_session_factory", lambda: factory)

    dependency = db_session.get_db()
    next(dependency)

    with pytest.raises(ValueError, match="Simulated failure"):
        dependency.throw(ValueError("Simulated failure"))

    session.rollback.assert_called_once()
    session.close.assert_called_once()
    session.commit.assert_not_called()


def test_engine_disposal(monkeypatch):
    """Verify database resources are released on shutdown."""

    settings = SimpleNamespace(
        database_url=SecretStr("postgresql+psycopg://test:test@localhost/test_db"),
        database_connect_timeout=5,
    )

    engine = MagicMock()

    monkeypatch.setattr(db_session, "get_settings", lambda: settings)
    monkeypatch.setattr(
        db_session,
        "create_engine",
        Mock(return_value=engine),
    )

    db_session.get_engine()
    db_session.dispose_database_engine()

    engine.dispose.assert_called_once()

    assert db_session.get_engine.cache_info().currsize == 0
    assert db_session.get_session_factory.cache_info().currsize == 0


def test_disposal_without_engine(monkeypatch):
    """Verify shutdown does not create an unnecessary engine."""

    create_engine = Mock()

    monkeypatch.setattr(db_session, "create_engine", create_engine)

    db_session.dispose_database_engine()

    create_engine.assert_not_called()


def test_declarative_base():
    """Verify the shared ORM base and metadata."""

    assert issubclass(Base, DeclarativeBase)
    assert isinstance(Base.metadata, MetaData)


def test_database_dependency_per_request(monkeypatch):
    """Verify FastAPI creates and closes a session per request."""

    first_session = MagicMock()
    second_session = MagicMock()

    first_session.info = {"name": "first"}
    second_session.info = {"name": "second"}

    factory = Mock(side_effect=[first_session, second_session])

    monkeypatch.setattr(
        db_session,
        "get_session_factory",
        lambda: factory,
    )

    app = FastAPI()

    @app.get("/test-db")
    def test_endpoint(
        db: db_session.DatabaseSession,
    ) -> dict[str, str]:
        return {"session": db.info["name"]}

    with TestClient(app) as client:
        first_response = client.get("/test-db")
        second_response = client.get("/test-db")

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    assert first_response.json() == {"session": "first"}
    assert second_response.json() == {"session": "second"}

    assert factory.call_count == 2

    first_session.close.assert_called_once()
    second_session.close.assert_called_once()
