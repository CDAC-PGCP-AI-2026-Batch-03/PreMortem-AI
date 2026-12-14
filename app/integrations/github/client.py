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

    async def _request(
        self,
        method: str,
        endpoint: str,
    ) -> dict[str, Any]:
        """Execute an authenticated GitHub API request."""

        url = f"{GITHUB_API_URL}{endpoint}"

        for attempt in range(2):
            if attempt == 0:
                access_token = await self._token_manager.get_access_token()
            else:
                access_token = await self._token_manager.refresh_access_token()

            headers = {
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {access_token}",
                "X-GitHub-Api-Version": GITHUB_API_VERSION,
                "User-Agent": "PreMortem-AI",
            }

            try:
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

            except httpx.HTTPStatusError as exc:
                status_code = exc.response.status_code

                if status_code == 401 and attempt == 0:
                    continue

                if status_code == 401:
                    message = "GitHub authentication failed."

                elif status_code == 403:
                    message = (
                        "GitHub denied the request. Check app permissions and API rate limits."
                    )

                elif status_code == 404:
                    message = (
                        "GitHub resource was not found or is inaccessible to this installation."
                    )

                else:
                    message = f"GitHub API request failed with status {status_code}."

                raise GitHubAPIError(
                    message,
                    status_code=status_code,
                ) from exc

            except httpx.RequestError as exc:
                raise GitHubAPIError("Could not communicate with the GitHub API.") from exc

            try:
                data = response.json()
            except ValueError as exc:
                raise GitHubAPIError("GitHub returned an invalid JSON response.") from exc

            if not isinstance(data, dict):
                raise GitHubAPIError("GitHub returned an unexpected response format.")

            return data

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
