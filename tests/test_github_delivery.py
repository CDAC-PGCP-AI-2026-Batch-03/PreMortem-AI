"""Unit tests for GitHub webhook delivery registration."""

from unittest.mock import MagicMock

import pytest
from sqlalchemy.dialects import postgresql

from app.schemas.github_webhook import GitHubPullRequestEvent
from app.services.github_delivery import (
    mark_webhook_delivery_completed,
    mark_webhook_delivery_failed,
    mark_webhook_delivery_processing,
    register_webhook_delivery,
    transition_webhook_delivery,
)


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


def test_failed_delivery_can_be_reclaimed_for_retry(
    webhook_event,
    mock_database,
):
    """A previously failed delivery should be eligible for retry."""

    _, session = mock_database

    session.execute.return_value.scalar_one_or_none.return_value = webhook_event.delivery_id

    result = register_webhook_delivery(webhook_event)

    statement = session.execute.call_args.args[0]
    compiled_statement = str(statement.compile(dialect=postgresql.dialect()))

    assert result is True
    assert "ON CONFLICT (delivery_id) DO UPDATE" in compiled_statement
    assert "webhook_deliveries.status = " in compiled_statement
    assert session.commit.call_count == 1


def test_delivery_can_be_marked_processing(mock_database):
    _, session = mock_database
    session.execute.return_value.scalar_one_or_none.return_value = "delivery-123"

    result = mark_webhook_delivery_processing("delivery-123")

    assert result is True
    session.execute.assert_called_once()
    session.commit.assert_called_once()


def test_delivery_can_be_marked_completed(mock_database):
    _, session = mock_database
    session.execute.return_value.scalar_one_or_none.return_value = "delivery-123"

    result = mark_webhook_delivery_completed("delivery-123")

    assert result is True
    session.execute.assert_called_once()
    session.commit.assert_called_once()


def test_delivery_can_be_marked_failed(mock_database):
    _, session = mock_database
    session.execute.return_value.scalar_one_or_none.return_value = "delivery-123"

    result = mark_webhook_delivery_failed("delivery-123")

    assert result is True
    session.execute.assert_called_once()
    session.commit.assert_called_once()


def test_delivery_transition_fails_when_status_does_not_match(mock_database):
    _, session = mock_database
    session.execute.return_value.scalar_one_or_none.return_value = None

    result = mark_webhook_delivery_processing("delivery-123")

    assert result is False
    session.commit.assert_called_once()


def test_invalid_delivery_transition_raises_value_error():
    with pytest.raises(ValueError, match="Invalid webhook delivery transition"):
        transition_webhook_delivery(
            "delivery-123",
            expected_status="completed",
            new_status="processing",
        )
