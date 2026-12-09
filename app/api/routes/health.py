"""Application health-check endpoints."""

from fastapi import APIRouter, Request, status

from app.core.exceptions import ServiceUnavailableError
from app.db.health import check_database_connection
from app.schemas.error import ErrorResponse
from app.schemas.health import DatabaseHealthResponse, HealthResponse

router = APIRouter(
    tags=["System"],
)


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Check application health",
    description=(
        "Return the application's liveness status, "
        "service name, and version. This endpoint does "
        "not check external service availability."
    ),
    responses={
        500: {
            "model": ErrorResponse,
            "description": "Unexpected internal server error.",
        },
    },
)
async def health_check(request: Request) -> HealthResponse:
    """Return the current application liveness status."""

    settings = request.app.state.settings

    return HealthResponse(
        status="healthy",
        service=settings.app_name,
        version=settings.app_version,
    )


@router.get(
    "/health/db",
    response_model=DatabaseHealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Check database health",
    description=("Verify PostgreSQL connectivity by executing a lightweight database query."),
    responses={
        503: {
            "model": ErrorResponse,
            "description": "Database is temporarily unavailable.",
        },
        500: {
            "model": ErrorResponse,
            "description": "Unexpected internal server error.",
        },
    },
)
def database_health_check() -> DatabaseHealthResponse:
    """Return the current database connectivity status."""

    if not check_database_connection():
        raise ServiceUnavailableError(
            message="Database is temporarily unavailable.",
        )

    return DatabaseHealthResponse(
        status="healthy",
        database="connected",
    )
