"""Utilities for normalizing GitHub webhook events."""

from typing import Literal

from app.schemas.github_webhook import (
    GitHubPullRequestEvent,
    GitHubPullRequestPayload,
)

PullRequestAction = Literal["opened", "synchronize", "reopened"]

SUPPORTED_PULL_REQUEST_ACTIONS: frozenset[str] = frozenset(
    {
        "opened",
        "synchronize",
        "reopened",
    }
)


def normalize_pull_request_event(
    payload: GitHubPullRequestPayload,
    delivery_id: str,
) -> GitHubPullRequestEvent | None:
    """Convert a supported GitHub PR payload into an internal event.

    Returns None when the action is not supported.
    """
    if payload.action not in SUPPORTED_PULL_REQUEST_ACTIONS:
        return None

    return GitHubPullRequestEvent(
        delivery_id=delivery_id,
        event_type="pull_request",
        action=payload.action,
        repository_id=payload.repository.id,
        pr_number=payload.pull_request.number,
        sender=payload.sender.login,
        installation_id=(payload.installation.id if payload.installation else None),
    )
