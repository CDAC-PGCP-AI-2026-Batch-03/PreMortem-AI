"""Response schemas for application health checks."""

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Represent the application's liveness status."""

    status: Literal["healthy"] = Field(
        default="healthy",
        description="Application liveness status.",
    )

    service: str = Field(
        description="Name of the running application.",
        examples=["PreMortem AI"],
    )

    version: str = Field(
        description="Current application version.",
        examples=["0.1.0"],
    )


class DatabaseHealthResponse(BaseModel):
    """Represent the database connectivity status."""

    status: Literal["healthy"] = Field(
        default="healthy",
        description="Database health status.",
    )

    database: Literal["connected"] = Field(
        default="connected",
        description="Database connectivity status.",
    )
