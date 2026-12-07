"""Standardized API error response schemas."""

from pydantic import BaseModel, Field


class ValidationIssue(BaseModel):
    """Represent an individual request validation issue."""

    location: list[str | int]
    message: str
    type: str


class ErrorDetail(BaseModel):
    """Represent the details of an API error."""

    code: str = Field(description="Machine-readable application error code.")

    message: str = Field(description="Human-readable error message.")

    details: list[ValidationIssue] | None = None


class ErrorResponse(BaseModel):
    """Standard response structure for API errors."""

    error: ErrorDetail
