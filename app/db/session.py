"""Database engine and session management for PreMortem AI."""

from collections.abc import Generator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Create and return a cached PostgreSQL database engine."""

    settings = get_settings()

    if settings.database_url is None:
        raise RuntimeError("DATABASE_URL is not configured.")

    return create_engine(
        settings.database_url.get_secret_value(),
        connect_args={
            "connect_timeout": settings.database_connect_timeout,
        },
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        pool_timeout=30,
        hide_parameters=True,
    )


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Create and return a reusable database session factory."""

    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    """Provide a database session and ensure proper cleanup."""

    session_factory = get_session_factory()
    session = session_factory()

    try:
        yield session

    except Exception:
        session.rollback()
        raise

    finally:
        session.close()


DatabaseSession = Annotated[Session, Depends(get_db)]


def dispose_database_engine() -> None:
    """Dispose of the database engine and clear cached resources."""

    get_session_factory.cache_clear()

    if get_engine.cache_info().currsize > 0:
        get_engine().dispose()

    get_engine.cache_clear()
