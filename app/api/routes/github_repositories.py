"""GitHub repository registration endpoints."""

from fastapi import APIRouter, Request, status

from app.db.session import DatabaseSession
from app.schemas.error import ErrorResponse
from app.schemas.github_repository import (
    GitHubRepositoryCreate,
    GitHubRepositoryResponse,
)
from app.services.github_repository_service import GitHubRepositoryService

router = APIRouter(
    prefix="/github/repositories",
    tags=["GitHub Repositories"],
)


@router.post(
    "",
    response_model=GitHubRepositoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a GitHub repository",
    description=(
        "Retrieve repository metadata through the GitHub App "
        "and register the repository in PreMortem AI."
    ),
    responses={
        404: {
            "model": ErrorResponse,
            "description": "GitHub repository not found or inaccessible.",
        },
        409: {
            "model": ErrorResponse,
            "description": "Repository is already registered.",
        },
        502: {
            "model": ErrorResponse,
            "description": "GitHub authentication or external API error.",
        },
        503: {
            "model": ErrorResponse,
            "description": "GitHub service is temporarily unavailable.",
        },
    },
)
async def register_github_repository(
    repository: GitHubRepositoryCreate,
    request: Request,
    db: DatabaseSession,
) -> GitHubRepositoryResponse:
    """Register a GitHub repository."""

    service = GitHubRepositoryService(
        db,
        github_client=request.app.state.github_client,
    )

    registered_repository = await service.register_repository(
        owner=repository.owner,
        repo=repository.repo,
    )

    return GitHubRepositoryResponse.model_validate(registered_repository)
