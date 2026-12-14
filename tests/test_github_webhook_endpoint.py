"""Integration tests for the GitHub webhook endpoint."""

import hashlib
import hmac

import pytest
from pydantic import SecretStr

WEBHOOK_SECRET = "test-webhook-secret"


@pytest.fixture
def configured_webhook_client(backend_client, backend_app, monkeypatch):
    """Configure the webhook endpoint with an isolated delivery service."""
    backend_app.state.settings.github_webhook_secret = SecretStr(WEBHOOK_SECRET)

    monkeypatch.setattr(
        "app.api.routes.webhooks.register_webhook_delivery",
        lambda event: True,
    )

    return backend_client


def make_signature(payload: bytes) -> str:
    """Generate a GitHub-compatible signature for a test payload."""
    digest = hmac.new(
        WEBHOOK_SECRET.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()

    return f"sha256={digest}"


def make_headers(payload: bytes) -> dict[str, str]:
    """Create the required GitHub webhook headers."""
    return {
        "X-Hub-Signature-256": make_signature(payload),
        "X-GitHub-Event": "pull_request",
        "X-GitHub-Delivery": "test-delivery-123",
    }


@pytest.fixture
def valid_payload():
    """Provide a valid GitHub Pull Request payload."""
    return (
        b'{"action":"opened",'
        b'"repository":{"id":123456},'
        b'"pull_request":{"number":15},'
        b'"sender":{"login":"developer"},'
        b'"installation":{"id":98765}}'
    )


def test_valid_webhook_is_accepted(
    configured_webhook_client,
    valid_payload,
):
    response = configured_webhook_client.post(
        "/api/v1/webhooks/github",
        content=valid_payload,
        headers=make_headers(valid_payload),
    )

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
    assert response.json()["delivery_id"] == "test-delivery-123"


def test_invalid_signature_is_rejected(
    configured_webhook_client,
    valid_payload,
):
    headers = make_headers(valid_payload)
    headers["X-Hub-Signature-256"] = "sha256=" + ("0" * 64)

    response = configured_webhook_client.post(
        "/api/v1/webhooks/github",
        content=valid_payload,
        headers=headers,
    )

    assert response.status_code == 401


def test_missing_signature_is_rejected(
    configured_webhook_client,
    valid_payload,
):
    headers = make_headers(valid_payload)
    headers.pop("X-Hub-Signature-256")

    response = configured_webhook_client.post(
        "/api/v1/webhooks/github",
        content=valid_payload,
        headers=headers,
    )

    assert response.status_code == 401


def test_unsupported_event_type_is_ignored(
    configured_webhook_client,
    valid_payload,
):
    headers = make_headers(valid_payload)
    headers["X-GitHub-Event"] = "issues"

    response = configured_webhook_client.post(
        "/api/v1/webhooks/github",
        content=valid_payload,
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "ignored"


def test_malformed_json_is_rejected(configured_webhook_client):
    payload = b'{"action":'

    response = configured_webhook_client.post(
        "/api/v1/webhooks/github",
        content=payload,
        headers=make_headers(payload),
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "HTTP_400"
    assert response.json()["error"]["message"] == "Bad Request"


def test_invalid_payload_is_rejected(configured_webhook_client):
    payload = b'{"action":"opened","repository":{"id":123456}}'

    response = configured_webhook_client.post(
        "/api/v1/webhooks/github",
        content=payload,
        headers=make_headers(payload),
    )

    assert response.status_code == 400


def test_unsupported_pull_request_action_is_ignored(
    configured_webhook_client,
):
    payload = (
        b'{"action":"closed",'
        b'"repository":{"id":123456},'
        b'"pull_request":{"number":15},'
        b'"sender":{"login":"developer"}}'
    )

    response = configured_webhook_client.post(
        "/api/v1/webhooks/github",
        content=payload,
        headers=make_headers(payload),
    )

    assert response.status_code == 200
    assert response.json()["status"] == "ignored"
    assert response.json()["reason"] == "unsupported_pull_request_action"


def test_missing_delivery_header_is_rejected(
    configured_webhook_client,
    valid_payload,
):
    headers = make_headers(valid_payload)
    headers.pop("X-GitHub-Delivery")

    response = configured_webhook_client.post(
        "/api/v1/webhooks/github",
        content=valid_payload,
        headers=headers,
    )

    assert response.status_code == 400


def test_duplicate_webhook_is_ignored(
    configured_webhook_client,
    valid_payload,
    monkeypatch,
):
    """A previously registered delivery should be ignored."""

    monkeypatch.setattr(
        "app.api.routes.webhooks.register_webhook_delivery",
        lambda event: False,
    )

    response = configured_webhook_client.post(
        "/api/v1/webhooks/github",
        content=valid_payload,
        headers=make_headers(valid_payload),
    )

    assert response.status_code == 200
    assert response.json()["status"] == "duplicate"
    assert response.json()["reason"] == "duplicate_delivery"
    assert response.json()["delivery_id"] == "test-delivery-123"
