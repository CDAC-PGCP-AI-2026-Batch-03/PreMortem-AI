"""GitHub App authentication using JSON Web Tokens (JWT)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt

from app.core.config import get_settings


def generate_app_jwt() -> str:
    """Generate a signed JWT for GitHub App authentication."""

    settings = get_settings()

    if settings.github_app_id is None:
        raise ValueError("GITHUB_APP_ID is not configured.")

    if settings.github_private_key_path is None:
        raise ValueError("GITHUB_PRIVATE_KEY_PATH is not configured.")

    private_key_path: Path = settings.github_private_key_path

    if not private_key_path.is_file():
        raise FileNotFoundError(f"GitHub App private key not found: {private_key_path}")

    private_key = private_key_path.read_text(encoding="utf-8")

    now = datetime.now(UTC)

    payload = {
        "iat": int((now - timedelta(seconds=60)).timestamp()),
        "exp": int((now + timedelta(minutes=8)).timestamp()),
        "iss": str(settings.github_app_id),
    }

    token = jwt.encode(
        payload,
        private_key,
        algorithm="RS256",
    )

    return token
