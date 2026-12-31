"""GitHub REST API client for PreMortem AI."""

from typing import Any
from urllib.parse import quote, urlencode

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

    def _build_headers(
        self,
        access_token: str,
        accept: str = "application/vnd.github+json",
    ) -> dict[str, str]:
        """Build authenticated GitHub API request headers."""

        return {
            "Accept": accept,
            "Authorization": f"Bearer {access_token}",
            "X-GitHub-Api-Version": GITHUB_API_VERSION,
            "User-Agent": "PreMortem-AI",
        }

    async def _send_request(
        self,
        method: str,
        url: str,
        access_token: str,
        accept: str = "application/vnd.github+json",
    ) -> httpx.Response:
        """Execute the HTTP request and validate its status."""

        headers = self._build_headers(access_token, accept)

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

    def _parse_response(self, response: httpx.Response) -> Any:
        """Parse and validate a GitHub API JSON response."""

        try:
            data = response.json()
        except ValueError as exc:
            raise GitHubAPIError("GitHub returned an invalid JSON response.") from exc

        if not isinstance(data, (dict, list)):
            raise GitHubAPIError("GitHub returned an unexpected response format.")

        return data

    async def _request_response(
        self,
        method: str,
        url: str,
        accept: str = "application/vnd.github+json",
    ) -> httpx.Response:
        """Execute an authenticated request and return the HTTP response."""

        for attempt in range(2):
            access_token = await self._get_access_token(attempt)

            try:
                response = await self._send_request(
                    method,
                    url,
                    access_token,
                    accept,
                )
            except httpx.HTTPStatusError as exc:
                if self._should_retry_authentication(exc, attempt):
                    continue

                self._raise_http_error(exc)

            except httpx.RequestError as exc:
                raise GitHubAPIError("Could not communicate with the GitHub API.") from exc

            return response

        raise GitHubAPIError(
            "GitHub authentication failed.",
            status_code=401,
        )

    async def _request(
        self,
        method: str,
        endpoint: str,
    ) -> dict[str, Any]:
        """Execute a request expecting a dictionary response."""

        url = f"{GITHUB_API_URL}{endpoint}"

        response = await self._request_response(method, url)
        data = self._parse_response(response)

        if not isinstance(data, dict):
            raise GitHubAPIError("GitHub returned an unexpected response format.")

        return data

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

    async def get_pull_request(
        self,
        owner: str,
        repo: str,
        pull_number: int,
    ) -> dict[str, Any]:
        """Retrieve metadata for a GitHub Pull Request."""

        self._validate_pull_request_request(owner, repo, pull_number)

        endpoint = f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}/pulls/{pull_number}"

        return await self._request("GET", endpoint)

    async def get_pull_request_files(
        self,
        owner: str,
        repo: str,
        pull_number: int,
    ) -> list[dict[str, Any]]:
        """Retrieve all files changed in a Pull Request."""

        self._validate_pull_request_request(owner, repo, pull_number)

        endpoint = (
            f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}/pulls/{pull_number}/files"
        )

        return await self._get_paginated(endpoint)

    async def get_pull_request_commits(
        self,
        owner: str,
        repo: str,
        pull_number: int,
    ) -> list[dict[str, Any]]:
        """Retrieve all commits associated with a Pull Request."""

        self._validate_pull_request_request(owner, repo, pull_number)

        endpoint = (
            f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}/pulls/{pull_number}/commits"
        )

        return await self._get_paginated(endpoint)

    @staticmethod
    def _validate_pull_request_request(
        owner: str,
        repo: str,
        pull_number: int,
    ) -> None:
        """Validate Pull Request API request parameters."""

        if not owner.strip() or not repo.strip():
            raise ValueError("Repository owner and name are required.")

        if isinstance(pull_number, bool) or not isinstance(pull_number, int) or pull_number <= 0:
            raise ValueError("Pull Request number must be a positive integer.")

    async def _get_paginated(
        self,
        endpoint: str,
    ) -> list[dict[str, Any]]:
        """Retrieve all pages from a GitHub API endpoint."""

        url = f"{GITHUB_API_URL}{endpoint}"

        separator = "&" if "?" in url else "?"
        url = f"{url}{separator}{urlencode({'per_page': 100})}"

        results: list[dict[str, Any]] = []

        while url:
            response = await self._request_response("GET", url)
            data = self._parse_response(response)

            if not isinstance(data, list):
                raise GitHubAPIError("GitHub returned an unexpected paginated response.")

            if not all(isinstance(item, dict) for item in data):
                raise GitHubAPIError("GitHub returned invalid items in a paginated response.")

            results.extend(data)

            next_page = response.links.get("next")
            url = next_page["url"] if next_page else ""

        return results

    async def get_file_contents(
        self,
        owner: str,
        repo: str,
        file_path: str,
        commit_sha: str,
    ) -> bytes:
        """Retrieve the raw contents of a file at an exact Git commit."""

        if not owner.strip() or not repo.strip():
            raise ValueError("Repository owner and name are required.")

        if not file_path.strip():
            raise ValueError("File path is required.")

        if not commit_sha.strip():
            raise ValueError("Commit SHA is required.")

        encoded_owner = quote(owner, safe="")
        encoded_repo = quote(repo, safe="")
        encoded_path = quote(file_path, safe="/")

        query = urlencode({"ref": commit_sha})

        endpoint = f"/repos/{encoded_owner}/{encoded_repo}/contents/{encoded_path}?{query}"

        url = f"{GITHUB_API_URL}{endpoint}"

        response = await self._request_response(
            "GET",
            url,
            accept="application/vnd.github.raw+json",
        )

        return response.content
