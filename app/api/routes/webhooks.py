"""GitHub webhook API endpoints."""

import json

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app.core.logging import get_logger
from app.schemas.github_webhook import GitHubPullRequestPayload
from app.services.github_delivery import register_webhook_delivery
from app.services.github_signature import verify_github_signature
from app.services.github_webhook import normalize_pull_request_event

logger = get_logger(__name__)

router = APIRouter(
    prefix="/api/v1/webhooks",
    tags=["Webhooks"],
)


@router.post(
    "/github",
    status_code=status.HTTP_200_OK,
    summary="Receive GitHub webhooks",
)
async def receive_github_webhook(request: Request) -> dict[str, str]:
    """Verify and validate incoming GitHub webhook events."""

    # 1. Read the original request body and GitHub headers.
    payload_bytes = await request.body()

    signature = request.headers.get("X-Hub-Signature-256")
    event_type = request.headers.get("X-GitHub-Event")
    delivery_id = request.headers.get("X-GitHub-Delivery")

    # 2. Verify the GitHub signature before trusting the payload.
    settings = request.app.state.settings

    is_valid = verify_github_signature(
        payload=payload_bytes,
        signature_header=signature,
        secret=settings.github_webhook_secret,
    )

    if not is_valid:
        logger.warning("Rejected GitHub webhook: invalid or missing signature")

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing GitHub webhook signature",
        )

    # 3. Check required GitHub headers.
    if not event_type or not delivery_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing required GitHub webhook headers",
        )

    # 4. Ignore event types that we do not currently support.
    if event_type != "pull_request":
        logger.info(
            "Ignored GitHub webhook: event_type=%s delivery_id=%s",
            event_type,
            delivery_id,
        )

        return {
            "status": "ignored",
            "reason": "unsupported_event",
        }

    # 5. Parse the JSON request body.
    try:
        payload_data = json.loads(payload_bytes)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Malformed JSON payload",
        ) from exc

    # 6. Validate the incoming GitHub payload.
    try:
        payload = GitHubPullRequestPayload.model_validate(payload_data)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid GitHub Pull Request payload",
        ) from exc

    # 7. Normalize supported Pull Request events.
    event = normalize_pull_request_event(
        payload=payload,
        delivery_id=delivery_id,
    )

    if event is None:
        logger.info(
            "Ignored GitHub Pull Request action: action=%s delivery_id=%s",
            payload.action,
            delivery_id,
        )

        return {
            "status": "ignored",
            "reason": "unsupported_pull_request_action",
        }

        # Register the delivery and detect duplicates.
    is_new_delivery = await run_in_threadpool(
        register_webhook_delivery,
        event,
    )

    if not is_new_delivery:
        logger.info(
            "Ignored duplicate GitHub webhook: delivery_id=%s",
            event.delivery_id,
        )
        return {
            "status": "duplicate",
            "reason": "duplicate_delivery",
            "delivery_id": event.delivery_id,
        }

    # 8. Log safe event metadata. Never log the secret or raw payload.
    logger.info(
        "Validated GitHub Pull Request event: delivery_id=%s "
        "repository_id=%s pr_number=%s action=%s",
        event.delivery_id,
        event.repository_id,
        event.pr_number,
        event.action,
    )

    # The event is prepared for the next processing stage.
    # Durable queuing and duplicate-delivery protection are not
    # implemented in this step.
    return {
        "status": "accepted",
        "delivery_id": event.delivery_id,
    }
