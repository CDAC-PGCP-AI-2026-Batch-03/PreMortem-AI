"""Database operations for GitHub webhook delivery tracking."""

from sqlalchemy.dialects.postgresql import insert

from app.db.models import WebhookDelivery
from app.db.session import get_session_factory
from app.schemas.github_webhook import GitHubPullRequestEvent


def register_webhook_delivery(event: GitHubPullRequestEvent) -> bool:
    """Register a webhook delivery.

    Returns True for a new delivery and False for a duplicate.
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
        .on_conflict_do_nothing(index_elements=[WebhookDelivery.delivery_id])
        .returning(WebhookDelivery.delivery_id)
    )

    session_factory = get_session_factory()

    with session_factory() as session:
        registered_id = session.execute(statement).scalar_one_or_none()
        session.commit()

    return registered_id is not None
