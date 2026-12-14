"""Tests for GitHub webhook signature verification."""

import hashlib
import hmac

import pytest
from pydantic import SecretStr

from app.services.github_signature import verify_github_signature


@pytest.fixture
def webhook_secret():
    """Provide a test webhook secret."""
    return SecretStr("test-webhook-secret")


@pytest.fixture
def payload():
    """Provide a sample webhook payload."""
    return b'{"action":"opened","number":1}'


def generate_signature(payload: bytes, secret: str) -> str:
    """Generate a GitHub-compatible test signature."""
    digest = hmac.new(
        secret.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()

    return f"sha256={digest}"


def test_valid_signature_is_accepted(payload, webhook_secret):
    signature = generate_signature(
        payload,
        webhook_secret.get_secret_value(),
    )

    assert (
        verify_github_signature(
            payload,
            signature,
            webhook_secret,
        )
        is True
    )


def test_invalid_signature_is_rejected(payload, webhook_secret):
    signature = "sha256=" + ("0" * 64)

    assert (
        verify_github_signature(
            payload,
            signature,
            webhook_secret,
        )
        is False
    )


def test_missing_signature_is_rejected(payload, webhook_secret):
    assert (
        verify_github_signature(
            payload,
            None,
            webhook_secret,
        )
        is False
    )


def test_missing_secret_is_rejected(payload):
    signature = generate_signature(payload, "some-secret")

    assert (
        verify_github_signature(
            payload,
            signature,
            None,
        )
        is False
    )


def test_malformed_signature_is_rejected(payload, webhook_secret):
    assert (
        verify_github_signature(
            payload,
            "invalid-signature",
            webhook_secret,
        )
        is False
    )


def test_signature_for_different_payload_is_rejected(
    payload,
    webhook_secret,
):
    signature = generate_signature(
        payload,
        webhook_secret.get_secret_value(),
    )

    modified_payload = b'{"action":"closed","number":1}'

    assert (
        verify_github_signature(
            modified_payload,
            signature,
            webhook_secret,
        )
        is False
    )
