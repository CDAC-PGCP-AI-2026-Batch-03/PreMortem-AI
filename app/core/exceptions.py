"""Centralized exception handling for PreMortem AI."""

from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_logger
from app.schemas.error import ErrorDetail, ErrorResponse, ValidationIssue

logger = get_logger(__name__)


# ==========================================
# Custom Application Exceptions
# ==========================================


class AppException(Exception):
    """Base exception for expected application errors."""

    def __init__(
        self,
        message: str,
        code: str = "APPLICATION_ERROR",
        status_code: int = 400,
    ) -> None:
        super().__init__(message)

        self.message = message
        self.code = code
        self.status_code = status_code


class ResourceNotFoundError(AppException):
    """Raised when a requested resource does not exist."""

    def __init__(
        self,
        message: str = "The requested resource was not found.",
    ) -> None:
        super().__init__(
            message=message,
            code="RESOURCE_NOT_FOUND",
            status_code=404,
        )


class ConflictError(AppException):
    """Raised when an operation conflicts with existing data."""

    def __init__(
        self,
        message: str = "The requested operation conflicts with existing data.",
    ) -> None:
        super().__init__(
            message=message,
            code="RESOURCE_CONFLICT",
            status_code=409,
        )


class ServiceUnavailableError(AppException):
    """Raised when a required service is unavailable."""

    def __init__(
        self,
        message: str = "The requested service is temporarily unavailable.",
    ) -> None:
        super().__init__(
            message=message,
            code="SERVICE_UNAVAILABLE",
            status_code=503,
        )


class ExternalServiceError(AppException):
    """Raised when an external service returns an unexpected response."""

    def __init__(
        self,
        message: str = "An external service returned an unexpected response.",
    ) -> None:
        super().__init__(
            message=message,
            code="EXTERNAL_SERVICE_ERROR",
            status_code=502,
        )


# ==========================================
# Standardized Error Response
# ==========================================


def create_error_response(
    status_code: int,
    code: str,
    message: str,
    details: list[ValidationIssue] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Create a standardized JSON error response."""

    response = ErrorResponse(
        error=ErrorDetail(
            code=code,
            message=message,
            details=details,
        )
    )

    return JSONResponse(
        status_code=status_code,
        content=response.model_dump(
            mode="json",
            exclude_none=True,
        ),
        headers=headers,
    )


# ==========================================
# Exception Handlers
# ==========================================


async def app_exception_handler(
    request: Request,
    exc: AppException,
) -> JSONResponse:
    """Handle expected application exceptions."""

    logger.warning(
        "Application error | method=%s | code=%s | status=%s",
        request.method,
        exc.code,
        exc.status_code,
    )

    return create_error_response(
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
    )


async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    """Handle HTTP exceptions raised by FastAPI or Starlette."""

    logger.warning(
        "HTTP error | method=%s | status=%s",
        request.method,
        exc.status_code,
    )

    try:
        message = HTTPStatus(exc.status_code).phrase
    except ValueError:
        message = "HTTP request failed."

    if exc.status_code >= 500:
        message = "A server error occurred."

    return create_error_response(
        status_code=exc.status_code,
        code=f"HTTP_{exc.status_code}",
        message=message,
        headers=exc.headers,
    )


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Handle invalid request data without exposing raw input."""

    issues = [
        ValidationIssue(
            location=list(error["loc"]),
            message="Invalid value.",
            type=error["type"],
        )
        for error in exc.errors()
    ]

    logger.warning(
        "Request validation failed | method=%s | issues=%s",
        request.method,
        len(issues),
    )

    return create_error_response(
        status_code=422,
        code="VALIDATION_ERROR",
        message="Request validation failed.",
        details=issues,
    )


async def unexpected_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    """Handle unexpected internal application errors."""

    logger.error(
        "Unexpected application error | method=%s | type=%s",
        request.method,
        type(exc).__name__,
    )

    return create_error_response(
        status_code=500,
        code="INTERNAL_SERVER_ERROR",
        message="An unexpected error occurred.",
    )


# ==========================================
# Handler Registration
# ==========================================


def register_exception_handlers(app: FastAPI) -> None:
    """Register all centralized exception handlers."""

    app.add_exception_handler(
        AppException,
        app_exception_handler,
    )

    app.add_exception_handler(
        StarletteHTTPException,
        http_exception_handler,
    )

    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,
    )

    app.add_exception_handler(
        Exception,
        unexpected_exception_handler,
    )
