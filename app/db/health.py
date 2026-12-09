"""Database health checks for PreMortem AI."""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import get_engine

logger = get_logger(__name__)


def check_database_connection() -> bool:
    """Check whether PostgreSQL is configured and reachable."""

    settings = get_settings()

    if settings.database_url is None:
        logger.warning("Database health check failed: DATABASE_URL is not configured.")
        return False

    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1")).scalar_one()

    except SQLAlchemyError as exc:
        logger.error(
            "Database connectivity check failed | error_type=%s",
            type(exc).__name__,
        )
        return False

    return True
