"""Manage GitHub App installation access tokens."""

import asyncio
from datetime import UTC, datetime, timedelta

import httpx

from app.core.config import get_settings
from app.integrations.github.auth import generate_app_jwt

GITHUB_API_URL = "https://api.github.com"
GITHUB_API_VERSION = "2026-03-10"
TOKEN_REFRESH_BUFFER = timedelta(minutes=5)


class GitHubInstallationTokenManager:
    """Generate and cache GitHub App installation access tokens."""

    def __init__(self) -> None:
        self._access_token: str | None = None
        self._expires_at: datetime | None = None
        self._lock = asyncio.Lock()

    async def get_access_token(self) -> str:
        """Return a valid cached token or generate a new one."""

        async with self._lock:
            now = datetime.now(UTC)

            if (
                self._access_token is not None
                and self._expires_at is not None
                and self._expires_at > now + TOKEN_REFRESH_BUFFER
            ):
                return self._access_token

            return await self._generate_access_token()

    async def _generate_access_token(self) -> str:
        """Exchange the GitHub App JWT for an installation token."""

        installation_id = self._get_installation_id()
        app_jwt = generate_app_jwt()

        response = await self._request_installation_token(
            installation_id,
            app_jwt,
        )

        access_token, parsed_expiration = self._parse_token_response(response)

        self._access_token = access_token
        self._expires_at = parsed_expiration

        return self._access_token

    @staticmethod
    def _get_installation_id() -> int:
        """Return the configured GitHub App installation ID."""

        settings = get_settings()

        if settings.github_installation_id is None:
            raise ValueError("GITHUB_INSTALLATION_ID is not configured.")

        return settings.github_installation_id

    @staticmethod
    async def _request_installation_token(
        installation_id: int,
        app_jwt: str,
    ) -> httpx.Response:
        """Request an installation access token from GitHub."""

        url = f"{GITHUB_API_URL}/app/installations/{installation_id}/access_tokens"

        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {app_jwt}",
            "X-GitHub-Api-Version": GITHUB_API_VERSION,
        }

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(url, headers=headers)
                response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                "GitHub rejected the installation token request "
                f"with status {exc.response.status_code}."
            ) from exc

        except httpx.RequestError as exc:
            raise RuntimeError("Could not communicate with the GitHub API.") from exc

        return response

    @classmethod
    def _parse_token_response(
        cls,
        response: httpx.Response,
    ) -> tuple[str, datetime]:
        """Validate and extract the token and expiration from GitHub's response."""

        try:
            data = response.json()
        except ValueError as exc:
            raise RuntimeError("GitHub returned an invalid installation token response.") from exc

        if not isinstance(data, dict):
            raise RuntimeError("GitHub returned an unexpected installation token response.")

        access_token = data.get("token")
        expires_at = data.get("expires_at")

        if not isinstance(access_token, str) or not access_token:
            raise RuntimeError("GitHub returned an invalid installation access token.")

        if not isinstance(expires_at, str) or not expires_at:
            raise RuntimeError("GitHub returned an invalid token expiration timestamp.")

        parsed_expiration = cls._parse_expiration(expires_at)

        return access_token, parsed_expiration

    @staticmethod
    def _parse_expiration(expires_at: str) -> datetime:
        """Parse and validate the token expiration timestamp."""

        try:
            parsed_expiration = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise RuntimeError("GitHub returned an invalid token expiration timestamp.") from exc

        if parsed_expiration.tzinfo is None:
            raise RuntimeError("GitHub returned a timezone-naive token expiration timestamp.")

        return parsed_expiration

    def invalidate_access_token(self) -> None:
        """Invalidate the cached installation access token."""

        self._access_token = None
        self._expires_at = None

    async def refresh_access_token(self) -> str:
        """Invalidate the cached token and generate a fresh one."""

        async with self._lock:
            self._access_token = None
            self._expires_at = None

            return await self._generate_access_token()
