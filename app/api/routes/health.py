"""Application health-check endpoints."""

from fastapi import APIRouter, Request, status

from app.schemas.error import ErrorResponse
from app.schemas.health import HealthResponse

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
