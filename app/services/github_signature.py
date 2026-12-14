"""GitHub webhook signature verification utilities."""

import hashlib
import hmac
import re

from pydantic import SecretStr

_SIGNATURE_PATTERN = re.compile(r"^sha256=[0-9a-fA-F]{64}$")


def verify_github_signature(
    payload: bytes,
    signature_header: str | None,
    secret: SecretStr | None,
) -> bool:
    """Verify a GitHub webhook signature using HMAC-SHA256.

    Args:
        payload: Original, unmodified HTTP request body.
        signature_header: Value of the X-Hub-Signature-256 header.
        secret: Configured GitHub webhook secret.

    Returns:
        True if the signature is valid; otherwise, False.
    """
    if not secret or not signature_header:
        return False

    if not _SIGNATURE_PATTERN.fullmatch(signature_header):
        return False

    secret_bytes = secret.get_secret_value().encode("utf-8")

    expected_signature = hmac.new(
        secret_bytes,
        payload,
        hashlib.sha256,
    ).hexdigest()

    received_signature = signature_header.removeprefix("sha256=")

    return hmac.compare_digest(
        expected_signature,
        received_signature.lower(),
    )
