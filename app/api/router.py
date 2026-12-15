"""Central API router for PreMortem AI."""

from fastapi import APIRouter

from app.api.routes.github_repositories import (
    router as github_repositories_router,
)
from app.api.routes.health import router as health_router
from app.api.routes.webhooks import router as webhooks_router

api_router = APIRouter()

api_router.include_router(health_router)
api_router.include_router(webhooks_router)
api_router.include_router(github_repositories_router)
