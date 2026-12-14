"""Tests for GitHub webhook payload validation and normalization."""

import pytest
from pydantic import ValidationError

from app.schemas.github_webhook import GitHubPullRequestPayload
from app.services.github_webhook import normalize_pull_request_event


@pytest.fixture
def valid_payload():
    """Provide a sample GitHub Pull Request payload."""
    return {
        "action": "opened",
        "repository": {
            "id": 123456,
            "name": "demo-project",
        },
        "pull_request": {
            "number": 15,
            "title": "Add login functionality",
        },
        "sender": {
            "login": "developer",
        },
        "installation": {
            "id": 98765,
        },
    }


def test_valid_payload_is_accepted(valid_payload):
    payload = GitHubPullRequestPayload.model_validate(valid_payload)

    assert payload.action == "opened"
    assert payload.repository.id == 123456
    assert payload.pull_request.number == 15
    assert payload.sender.login == "developer"
    assert payload.installation.id == 98765


def test_extra_github_fields_are_ignored(valid_payload):
    payload = GitHubPullRequestPayload.model_validate(valid_payload)

    assert not hasattr(payload.repository, "name")
    assert not hasattr(payload.pull_request, "title")


def test_missing_repository_is_rejected(valid_payload):
    valid_payload.pop("repository")

    with pytest.raises(ValidationError):
        GitHubPullRequestPayload.model_validate(valid_payload)


def test_invalid_repository_id_is_rejected(valid_payload):
    valid_payload["repository"]["id"] = 0

    with pytest.raises(ValidationError):
        GitHubPullRequestPayload.model_validate(valid_payload)


def test_supported_payload_is_normalized(valid_payload):
    payload = GitHubPullRequestPayload.model_validate(valid_payload)

    event = normalize_pull_request_event(
        payload,
        delivery_id="github-delivery-123",
    )

    assert event is not None
    assert event.delivery_id == "github-delivery-123"
    assert event.event_type == "pull_request"
    assert event.action == "opened"
    assert event.repository_id == 123456
    assert event.pr_number == 15
    assert event.sender == "developer"
    assert event.installation_id == 98765


def test_unsupported_action_returns_none(valid_payload):
    valid_payload["action"] = "closed"

    payload = GitHubPullRequestPayload.model_validate(valid_payload)

    event = normalize_pull_request_event(
        payload,
        delivery_id="github-delivery-456",
    )

    assert event is None


def test_missing_installation_is_allowed(valid_payload):
    valid_payload.pop("installation")

    payload = GitHubPullRequestPayload.model_validate(valid_payload)

    event = normalize_pull_request_event(
        payload,
        delivery_id="github-delivery-789",
    )

    assert event is not None
    assert event.installation_id is None
