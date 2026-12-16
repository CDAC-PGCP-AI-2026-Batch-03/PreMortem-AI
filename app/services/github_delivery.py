"""Database operations for GitHub webhook delivery tracking."""

from typing import Literal

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert

from app.db.models import WebhookDelivery
from app.db.session import get_session_factory
from app.schemas.github_webhook import GitHubPullRequestEvent


def register_webhook_delivery(event: GitHubPullRequestEvent) -> bool:
    """Register a new delivery or reclaim a previously failed delivery.

    Returns:
        True: The delivery is new or was previously failed and can be retried.
        False: The delivery is already received, processing, or completed.
    """

    statement = (
        insert(WebhookDelivery)
        .values(
            delivery_id=event.delivery_id,
            event_type=event.event_type,
            action=event.action,
            repository_id=event.repository_id,
            pr_number=event.pr_number,
            sender=event.sender,
            installation_id=event.installation_id,
            status="received",
        )
        .on_conflict_do_update(
            index_elements=[WebhookDelivery.delivery_id],
            set_={"status": "received"},
            where=WebhookDelivery.status == "failed",
        )
        .returning(WebhookDelivery.delivery_id)
    )

    session_factory = get_session_factory()

    with session_factory() as session:
        registered_id = session.execute(statement).scalar_one_or_none()
        session.commit()

    return registered_id is not None


DeliveryStatus = Literal["received", "processing", "completed", "failed"]

_ALLOWED_TRANSITIONS = {
    ("received", "processing"),
    ("processing", "completed"),
    ("processing", "failed"),
}


def transition_webhook_delivery(
    delivery_id: str,
    expected_status: DeliveryStatus,
    new_status: DeliveryStatus,
) -> bool:
    """Atomically transition a webhook delivery to a new status.

    Returns True if the transition succeeded, False if the delivery
    was missing or its current status did not match expected_status.
    """

    if (expected_status, new_status) not in _ALLOWED_TRANSITIONS:
        raise ValueError(f"Invalid webhook delivery transition: {expected_status} -> {new_status}")

    statement = (
        update(WebhookDelivery)
        .where(
            WebhookDelivery.delivery_id == delivery_id,
            WebhookDelivery.status == expected_status,
        )
        .values(status=new_status)
        .returning(WebhookDelivery.delivery_id)
    )

    session_factory = get_session_factory()

    with session_factory() as session:
        updated_id = session.execute(statement).scalar_one_or_none()
        session.commit()

    return updated_id is not None


def mark_webhook_delivery_processing(delivery_id: str) -> bool:
    """Mark a received delivery as processing."""

    return transition_webhook_delivery(
        delivery_id,
        expected_status="received",
        new_status="processing",
    )


def mark_webhook_delivery_completed(delivery_id: str) -> bool:
    """Mark a processing delivery as completed."""

    return transition_webhook_delivery(
        delivery_id,
        expected_status="processing",
        new_status="completed",
    )


def mark_webhook_delivery_failed(delivery_id: str) -> bool:
    """Mark a processing delivery as failed."""

    return transition_webhook_delivery(
        delivery_id,
        expected_status="processing",
        new_status="failed",
    )
