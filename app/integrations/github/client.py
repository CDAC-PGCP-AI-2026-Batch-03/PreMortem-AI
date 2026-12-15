"""GitHub REST API client for PreMortem AI."""

from typing import Any
from urllib.parse import quote

import httpx

from app.integrations.github.token_manager import (
    GitHubInstallationTokenManager,
)

GITHUB_API_URL = "https://api.github.com"
GITHUB_API_VERSION = "2026-03-10"


class GitHubAPIError(RuntimeError):
    """Raised when a GitHub API request fails."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code


class GitHubClient:
    """Client for interacting with the GitHub REST API."""

    def __init__(
        self,
        token_manager: GitHubInstallationTokenManager | None = None,
    ) -> None:
        self._token_manager = token_manager or GitHubInstallationTokenManager()

    async def _get_access_token(self, attempt: int) -> str:
        """Retrieve or refresh the GitHub installation access token."""

        if attempt == 0:
            return await self._token_manager.get_access_token()

        return await self._token_manager.refresh_access_token()

    def _build_headers(self, access_token: str) -> dict[str, str]:
        """Build authenticated GitHub API request headers."""

        return {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {access_token}",
            "X-GitHub-Api-Version": GITHUB_API_VERSION,
            "User-Agent": "PreMortem-AI",
        }

    async def _send_request(
        self,
        method: str,
        url: str,
        access_token: str,
    ) -> httpx.Response:
        """Execute the HTTP request and validate its status."""

        headers = self._build_headers(access_token)

        async with httpx.AsyncClient(
            timeout=15.0,
            follow_redirects=True,
        ) as client:
            response = await client.request(
                method,
                url,
                headers=headers,
            )
            response.raise_for_status()

        return response

    def _should_retry_authentication(
        self,
        exc: httpx.HTTPStatusError,
        attempt: int,
    ) -> bool:
        """Determine whether an authentication failure can be retried."""

        return exc.response.status_code == 401 and attempt == 0

    def _raise_http_error(self, exc: httpx.HTTPStatusError) -> None:
        """Translate GitHub HTTP errors into GitHubAPIError."""

        status_code = exc.response.status_code

        messages = {
            401: "GitHub authentication failed.",
            403: ("GitHub denied the request. Check app permissions and API rate limits."),
            404: ("GitHub resource was not found or is inaccessible to this installation."),
        }

        message = messages.get(
            status_code,
            f"GitHub API request failed with status {status_code}.",
        )

        raise GitHubAPIError(
            message,
            status_code=status_code,
        ) from exc

    def _parse_response(
        self,
        response: httpx.Response,
    ) -> dict[str, Any]:
        """Parse and validate the GitHub API JSON response."""

        try:
            data = response.json()
        except ValueError as exc:
            raise GitHubAPIError("GitHub returned an invalid JSON response.") from exc

        if not isinstance(data, dict):
            raise GitHubAPIError("GitHub returned an unexpected response format.")

        return data

    async def _request(
        self,
        method: str,
        endpoint: str,
    ) -> dict[str, Any]:
        """Execute an authenticated GitHub API request."""

        url = f"{GITHUB_API_URL}{endpoint}"

        for attempt in range(2):
            access_token = await self._get_access_token(attempt)

            try:
                response = await self._send_request(
                    method,
                    url,
                    access_token,
                )
            except httpx.HTTPStatusError as exc:
                if self._should_retry_authentication(exc, attempt):
                    continue

                self._raise_http_error(exc)

            except httpx.RequestError as exc:
                raise GitHubAPIError("Could not communicate with the GitHub API.") from exc

            return self._parse_response(response)

        raise GitHubAPIError(
            "GitHub authentication failed.",
            status_code=401,
        )

    async def get_repository(
        self,
        owner: str,
        repo: str,
    ) -> dict[str, Any]:
        """Retrieve metadata for a GitHub repository."""

        if not owner.strip() or not repo.strip():
            raise ValueError("Repository owner and name are required.")

        endpoint = f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"

        return await self._request("GET", endpoint)
