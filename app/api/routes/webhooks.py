"""GitHub webhook API endpoints."""

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app.core.logging import get_logger
from app.db.session import DatabaseSession
from app.schemas.github_webhook import GitHubPullRequestPayload
from app.services.github_delivery import (
    mark_webhook_delivery_completed,
    mark_webhook_delivery_failed,
    mark_webhook_delivery_processing,
    register_webhook_delivery,
)
from app.services.github_pull_request_service import PullRequestService
from app.services.github_signature import verify_github_signature
from app.services.github_webhook import normalize_pull_request_event

logger = get_logger(__name__)

router = APIRouter(
    prefix="/api/v1/webhooks",
    tags=["Webhooks"],
)


def _validate_webhook_signature(
    payload_bytes: bytes,
    request: Request,
) -> None:
    """Verify the GitHub webhook signature."""

    signature = request.headers.get("X-Hub-Signature-256")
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


def _validate_webhook_headers(request: Request) -> tuple[str, str]:
    """Validate and return the GitHub event type and delivery ID."""

    event_type = request.headers.get("X-GitHub-Event")
    delivery_id = request.headers.get("X-GitHub-Delivery")

    if not event_type or not delivery_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing required GitHub webhook headers",
        )

    return event_type, delivery_id


def _parse_pull_request_payload(
    payload_bytes: bytes,
) -> GitHubPullRequestPayload:
    """Parse and validate the GitHub Pull Request payload."""

    try:
        payload_data = json.loads(payload_bytes)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Malformed JSON payload",
        ) from exc

    try:
        return GitHubPullRequestPayload.model_validate(payload_data)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid GitHub Pull Request payload",
        ) from exc


async def _register_and_claim_delivery(event) -> str | None:
    """Register and claim a webhook delivery."""

    is_new_delivery = await run_in_threadpool(
        register_webhook_delivery,
        event,
    )

    if not is_new_delivery:
        logger.info(
            "Ignored duplicate GitHub webhook: delivery_id=%s",
            event.delivery_id,
        )
        return "duplicate_delivery"

    is_processing = await run_in_threadpool(
        mark_webhook_delivery_processing,
        event.delivery_id,
    )

    if not is_processing:
        logger.info(
            "Webhook delivery could not be claimed: delivery_id=%s",
            event.delivery_id,
        )
        return "delivery_already_claimed"

    return None


async def _mark_delivery_failed(event) -> None:
    """Mark a webhook delivery as failed."""

    try:
        marked_failed = await run_in_threadpool(
            mark_webhook_delivery_failed,
            event.delivery_id,
        )

        if not marked_failed:
            logger.error(
                "Could not mark webhook delivery as failed: delivery_id=%s",
                event.delivery_id,
            )
    except Exception:
        logger.exception(
            "Failed to update webhook delivery status: delivery_id=%s",
            event.delivery_id,
        )


async def _retrieve_pull_request_data(
    request: Request,
    db: Any,
    event,
):
    """Retrieve and persist Pull Request data from GitHub."""

    pull_request_service = PullRequestService(
        db=db,
        github_client=request.app.state.github_client,
    )

    try:
        return await pull_request_service.retrieve_and_persist_pull_request(event)
    except Exception:
        await _mark_delivery_failed(event)

        logger.exception(
            "Pull Request data retrieval failed: delivery_id=%s",
            event.delivery_id,
        )
        raise


async def _complete_webhook_delivery(event) -> None:
    """Mark a webhook delivery as completed."""

    is_completed = await run_in_threadpool(
        mark_webhook_delivery_completed,
        event.delivery_id,
    )

    if not is_completed:
        logger.error(
            "Could not mark webhook delivery as completed: delivery_id=%s",
            event.delivery_id,
        )
        raise RuntimeError("Webhook delivery status could not be updated to completed.")


def _log_processing_event(event) -> None:
    """Log the start of Pull Request processing."""

    logger.info(
        "Processing GitHub Pull Request event: delivery_id=%s "
        "repository_id=%s pr_number=%s action=%s",
        event.delivery_id,
        event.repository_id,
        event.pr_number,
        event.action,
    )


def _log_successful_retrieval(event, pull_request_data) -> None:
    """Log successful Pull Request data retrieval."""

    logger.info(
        "Pull Request data retrieved successfully: delivery_id=%s "
        "repository_id=%s pr_number=%s changed_files=%s commits=%s",
        event.delivery_id,
        event.repository_id,
        event.pr_number,
        len(pull_request_data.changed_files),
        len(pull_request_data.commits),
    )


@router.post(
    "/github",
    status_code=status.HTTP_200_OK,
    summary="Receive GitHub webhooks",
)
async def receive_github_webhook(
    request: Request,
    db: DatabaseSession,
) -> dict[str, str]:
    """Verify, validate, and retrieve data for GitHub Pull Request events."""

    payload_bytes = await request.body()

    _validate_webhook_signature(payload_bytes, request)

    event_type, delivery_id = _validate_webhook_headers(request)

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

    payload = _parse_pull_request_payload(payload_bytes)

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

    claim_failure = await _register_and_claim_delivery(event)

    if claim_failure:
        return {
            "status": "duplicate",
            "reason": claim_failure,
            "delivery_id": event.delivery_id,
        }

    _log_processing_event(event)

    pull_request_data = await _retrieve_pull_request_data(
        request=request,
        db=db,
        event=event,
    )

    await _complete_webhook_delivery(event)

    _log_successful_retrieval(event, pull_request_data)

    return {
        "status": "accepted",
        "delivery_id": event.delivery_id,
    }
