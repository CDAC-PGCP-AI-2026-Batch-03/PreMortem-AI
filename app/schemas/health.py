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
