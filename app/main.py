"""FastAPI application entry point for PreMortem AI."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool

from app.api.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.db.session import dispose_database_engine
from app.integrations.github.client import GitHubClient

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown."""

    configure_logging()

    settings = app.state.settings

    app.state.is_started = True

    logger.info(
        "Starting %s | version=%s | environment=%s",
        settings.app_name,
        settings.app_version,
        settings.environment,
    )

    try:
        yield
    finally:
        app.state.is_started = False

    try:
        await run_in_threadpool(dispose_database_engine)
    finally:
        logger.info(
            "Shutting down %s",
            settings.app_name,
        )


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""

    settings = get_settings()

    debug_enabled = settings.debug and settings.environment == "development"

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Agentic AI-powered software change risk assessment and failure prediction system."
        ),
        debug=debug_enabled,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    application.state.settings = settings
    application.state.github_client = GitHubClient()
    application.state.is_started = False

    register_exception_handlers(application)

    application.include_router(api_router)

    return application


app = create_app()
