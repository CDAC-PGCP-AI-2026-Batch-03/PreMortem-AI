"""Unit tests for GitHub webhook delivery registration."""

from unittest.mock import MagicMock

import pytest

from app.schemas.github_webhook import GitHubPullRequestEvent
from app.services.github_delivery import register_webhook_delivery


@pytest.fixture
def webhook_event():
    """Create a normalized GitHub Pull Request event."""
    return GitHubPullRequestEvent(
        delivery_id="test-delivery-456",
        event_type="pull_request",
        action="opened",
        repository_id=123456,
        pr_number=15,
        sender="developer",
        installation_id=98765,
    )


@pytest.fixture
def mock_database(monkeypatch):
    """Provide a mocked SQLAlchemy session."""
    session_factory = MagicMock()
    session = session_factory.return_value.__enter__.return_value

    monkeypatch.setattr(
        "app.services.github_delivery.get_session_factory",
        lambda: session_factory,
    )

    return session_factory, session


def test_new_delivery_is_registered(webhook_event, mock_database):
    """A new delivery should be registered successfully."""
    session_factory, session = mock_database

    session.execute.return_value.scalar_one_or_none.return_value = webhook_event.delivery_id

    result = register_webhook_delivery(webhook_event)

    assert result is True
    session.execute.assert_called_once()
    session.commit.assert_called_once()
    session_factory.assert_called_once()


def test_duplicate_delivery_is_not_registered(webhook_event, mock_database):
    """A duplicate delivery should not be inserted again."""
    session_factory, session = mock_database

    session.execute.return_value.scalar_one_or_none.return_value = None

    result = register_webhook_delivery(webhook_event)

    assert result is False
    session.execute.assert_called_once()
    session.commit.assert_called_once()
    session_factory.assert_called_once()
