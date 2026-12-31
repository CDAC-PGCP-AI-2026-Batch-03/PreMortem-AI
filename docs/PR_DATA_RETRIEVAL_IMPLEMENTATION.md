# PreMortem AI — GitHub Pull Request Data Retrieval and Persistence

## 1. Purpose

This document explains the Pull Request (PR) retrieval and persistence work implemented in PreMortem AI. It is intended to help team members understand the code, the reason for each component, the local setup required to run it, and how the feature fits into the larger analysis pipeline.

The objective of this task is to obtain a consistent, structured snapshot of a GitHub Pull Request and store it in PostgreSQL so later PreMortem AI components can inspect the change, its files, diffs, commits, and history.

This task does **not** implement code-risk scoring, failure prediction, LLM analysis, or GNN analysis. It prepares and persists the source data those later components can consume.

## 2. High-level workflow

There are two ways the retrieval service can be invoked:

1. **Normal event-driven flow:** GitHub sends a webhook when a supported PR action occurs. FastAPI verifies and normalizes the event, then calls `PullRequestService`.
2. **Direct invocation:** A developer or another internal component constructs a `GitHubPullRequestEvent` and calls `PullRequestService` directly. This is how the live retrieval/persistence test in this task was performed.

Both paths converge on the same retrieval service:

```text
Normal production/event-driven path

Developer opens or updates a PR
              |
              v
       GitHub pull_request event
              |
              v
       POST /api/v1/webhooks/github
              |
              v
       Verify HMAC signature
              |
              v
       Validate and normalize payload
              |
              v
       Register/claim webhook delivery
              |
              +-------------------------------+
                                              |
Direct test/internal invocation              |
              |                               |
              v                               |
       GitHubPullRequestEvent                 |
              |                               |
              +---------------+---------------+
                              |
                              v
                    PullRequestService
                              |
                              v
                     GitHubClient
                              |
                              v
                      GitHub REST API
                              |
                              v
                Validate a consistent snapshot
                              |
                              v
                  PullRequestRepository
                              |
                              v
                         PostgreSQL
```

**Important:** A webhook is a trigger/notification. It does not normally contain the complete source diff and all the commit information needed for analysis. PreMortem AI uses identifiers from the event to call GitHub's REST API and retrieve the full data.

## 3. What is retrieved from GitHub?

The implementation calls these GitHub REST API endpoints:

| Purpose | Endpoint |
|---|---|
| PR metadata | `GET /repos/{owner}/{repo}/pulls/{pull_number}` |
| Changed files | `GET /repos/{owner}/{repo}/pulls/{pull_number}/files` |
| PR commits | `GET /repos/{owner}/{repo}/pulls/{pull_number}/commits` |

### 3.1 PR metadata

The metadata response includes information such as:

- GitHub PR ID and PR number
- Title, description/body, state, draft status, and HTML URL
- Author login and GitHub user ID
- Base branch name and base commit SHA
- Head branch name and head commit SHA
- Creation, update, and merge timestamps
- Total additions, deletions, changed-file count, and commit count

The base and head SHAs identify the code comparison represented by a particular PR revision.

### 3.2 Changed files and patches

For each changed file, the files endpoint can return:

- Current filename and previous filename (for renames)
- Change status (for example, added, modified, removed, renamed)
- Additions, deletions, and total changes
- `patch`, when GitHub provides it
- GitHub blob, raw, and contents URLs

The `patch` field contains the textual diff for that file when available. It is not guaranteed to be present for every file. For example, binary files or files for which GitHub does not return a textual patch may have `patch = null`.

The implementation stores the patch returned by GitHub. It does not currently download every complete file from the repository or reconstruct a diff when GitHub omits a patch.

### 3.3 Commits

For each PR commit, the implementation stores:

- Commit SHA and message
- Commit URL
- Git author and committer names, email addresses, and timestamps (when present)
- GitHub author and committer login/ID (when present)

## 4. Code changes and responsibilities

### 4.1 `app/integrations/github/auth.py`

**Responsibility:** Generate a short-lived GitHub App JWT.

`generate_app_jwt()`:

1. Loads `GITHUB_APP_ID` and `GITHUB_PRIVATE_KEY_PATH` from application settings.
2. Reads the private-key PEM file from the configured path.
3. Creates a JWT with issuer set to the GitHub App ID, a short expiry, and a small clock-skew allowance for the issued-at time.
4. Signs the JWT using RS256.

The JWT authenticates the GitHub App when requesting an installation access token. It is not the token used for the subsequent repository API calls.

### 4.2 `app/integrations/github/token_manager.py`

**Responsibility:** Obtain, cache, and refresh GitHub installation access tokens.

`GitHubInstallationTokenManager`:

1. Reads `GITHUB_INSTALLATION_ID`.
2. Generates an App JWT.
3. Calls GitHub's installation-token endpoint:
   `POST /app/installations/{installation_id}/access_tokens`.
4. Validates the returned token and expiry timestamp.
5. Caches the token in memory and reuses it while it remains valid beyond the refresh buffer.
6. Refreshes the token when needed.

An `asyncio.Lock` prevents concurrent callers from unnecessarily generating tokens at the same time.

### 4.3 `app/integrations/github/client.py`

**Responsibility:** Provide authenticated GitHub REST API methods.

The `GitHubClient` builds request headers, sends HTTP requests using `httpx`, parses responses, and converts HTTP/network failures into `GitHubAPIError`.

Relevant methods:

- `get_pull_request(owner, repo, pull_number)`
- `get_pull_request_files(owner, repo, pull_number)`
- `get_pull_request_commits(owner, repo, pull_number)`

The files and commits methods use the shared pagination helper. It requests up to 100 records per page and follows GitHub's `next` pagination link until no further page exists.

If an API request receives HTTP 401, the client refreshes the installation token and retries once. Other API and network errors are surfaced as `GitHubAPIError` with an appropriate status where available.

### 4.4 `app/schemas/github_pull_request.py`

**Responsibility:** Validate and normalize the external GitHub API responses.

The Pydantic models describe:

- `GitHubPRMetadata`
- `GitHubPRChangedFile`
- `GitHubPRCommit`
- Nested user, branch, author, and commit-detail objects
- `GitHubPullRequestData`, the aggregate snapshot

The aggregate object contains repository identity, PR metadata, changed files, and commits. This gives downstream application code a predictable internal structure rather than making every component work directly with raw GitHub JSON.

Unknown extra response fields are ignored by the relevant models, while required fields and types are validated.

### 4.5 `app/services/github_pull_request_service.py`

**Responsibility:** Coordinate repository lookup, GitHub retrieval, snapshot consistency, validation, and persistence.

`PullRequestService` accepts a SQLAlchemy session and an optional `GitHubClient`. If no client is passed, it creates one using the default GitHub installation token manager.

Public methods:

- `retrieve_pull_request(event)`: retrieves and validates the PR snapshot but does not persist it.
- `retrieve_and_persist_pull_request(event)`: retrieves the snapshot and passes it to `PullRequestRepository` for persistence.

The internal retrieval method performs these steps:

1. Looks up the registered repository in `github_repositories` using the GitHub repository ID from the event. An unregistered repository is rejected.
2. Fetches the initial PR metadata and validates it with `GitHubPRMetadata`.
3. Fetches changed files and commits concurrently using `asyncio.gather`.
4. Fetches PR metadata again after those collections have been retrieved.
5. Compares the initial and latest base SHA and head SHA.
6. If either SHA changed while retrieval was in progress, retries the snapshot, up to `MAX_SNAPSHOT_RETRIES` (3 attempts).
7. If a stable snapshot cannot be obtained after the retries, raises a service-unavailable error rather than persisting potentially inconsistent data.
8. Validates the aggregate `GitHubPullRequestData` and returns it with the registered repository.

Why fetch metadata twice? A PR can be updated while the files and commits are being fetched. Without the SHA comparison, metadata could describe one PR revision while the files or commits describe another. The comparison reduces the risk of storing a mixed snapshot.

The service translates GitHub API, authentication/configuration, and Pydantic validation failures into the application's exception types.

### 4.6 `app/repositories/pull_request_repository.py`

**Responsibility:** Persist the PR and its revision data transactionally.

`save_pull_request(repository, data)`:

1. Finds an existing PR using the internal registered repository ID and PR number, or creates it.
2. Updates the latest PR metadata.
3. Finds or creates a revision using the pair `(pull_request_id, base_sha, head_sha)`.
4. Records the expected number of files and commits from GitHub metadata.
5. Determines whether the returned file and commit collections are complete.
6. Replaces the stored file collection only when the incoming file collection is complete.
7. Replaces the stored commit collection only when the incoming commit collection is complete.
8. Commits the changes together. If any persistence operation fails, it rolls back the transaction.

Preserving a previously complete collection when a later retrieval is incomplete prevents a partial API response from destroying a good stored snapshot.

The current completeness calculation considers the file collection complete when the number retrieved equals GitHub's reported changed-file count and the reported count is no more than 3,000. Commits are complete when the number retrieved equals GitHub's reported commit count.

### 4.7 `app/models/pull_request.py`

**Responsibility:** Define the SQLAlchemy persistence model and relationships.

The four tables are:

| Table | Purpose |
|---|---|
| `pull_requests` | Latest metadata for a PR in a registered repository |
| `pull_request_revisions` | A distinct snapshot identified by base SHA and head SHA |
| `pull_request_files` | Changed-file metadata and available patches for a revision |
| `pull_request_commits` | Commit details associated with a revision |

Relationships:

```text
github_repositories
       |
       | one-to-many
       v
pull_requests
       |
       | one-to-many
       v
pull_request_revisions
       |                 |
       | one-to-many     | one-to-many
       v                 v
pull_request_files  pull_request_commits
```

Database uniqueness constraints prevent duplicate logical records:

- A PR is unique by `(repository_id, number)` and by GitHub PR ID.
- A revision is unique by `(pull_request_id, base_sha, head_sha)`.
- A file is unique by `(revision_id, filename)`.
- A commit is unique by `(revision_id, sha)`.

The revision model's `files_complete` and `commits_complete` flags indicate whether complete collections have been persisted for that revision.

### 4.8 Webhook integration files

The existing webhook path is implemented separately and invokes the same retrieval service:

- `app/api/routes/webhooks.py`
- `app/services/github_signature.py`
- `app/services/github_webhook.py`
- `app/services/github_delivery.py`
- `app/schemas/github_webhook.py`

The webhook endpoint verifies the raw request body using the configured HMAC-SHA256 secret, validates and normalizes the payload, registers/claims the delivery, invokes `retrieve_and_persist_pull_request()`, and marks the delivery completed or failed.

Supported PR actions in the normalizer are `opened`, `synchronize`, and `reopened`. Unsupported actions are ignored.

### 4.9 Source code retrieval

The Source Retrieval Service fetches the complete contents of changed files at the exact base and head commits of a persisted pull request revision.

Unlike patch retrieval, this service obtains the full source file contents from GitHub. This provides downstream code-analysis components with the actual source needed for structural and semantic analysis.

**Retrieval workflow**

1. Receives the repository ID, PR number, base SHA, and head SHA.
2. Retrieves the matching persisted PR revision using the repository, PR number, and exact SHA pair.
3. Checks the `files_complete` flag. Retrieval is rejected if the changed-file snapshot is incomplete.
4. Iterates over the persisted changed-file records.
5. Fetches the required file versions using GitHub's Contents API and the exact commit SHA.
6. Validates the returned content and constructs structured `SourceRetrievalResult` objects.

**File-change handling**

| GitHub file status | Base version | Head version |
|---|---|---|
| Added | Not required | New file |
| Modified | Existing file | Updated file |
| Removed | Existing file | Not required |
| Renamed | Previous filename | New filename |

Renamed files use `previous_filename` to retrieve the old version. If the previous filename is unavailable, the service retrieves the head version where possible and reports a partial result.

**Source validation and error handling**

- Maximum supported source file size: 1 MiB.
- Binary files containing null bytes are skipped.
- Files that cannot be decoded as UTF-8 are skipped.
- Files with extensions other than `.py` are retrieved with `UNKNOWN` language classification.
- GitHub HTTP errors, missing files, permission failures, rate limits, and server errors are reported in the structured result.
- Retrieval can be complete, partial, failed, or skipped.

Each result includes the file path, previous filename where applicable, change type, detected language, base/head commit SHAs, optional source objects, status, warnings, and errors.

**Implementation files**

- `app/services/source_retrieval_service.py` — orchestrates source retrieval and validates file contents.
- `app/schemas/code_analysis/retrieval.py` — defines the structured retrieval result.
- `app/schemas/code_analysis/source.py` — defines the source-file and metadata contracts.
- `app/schemas/code_analysis/enums.py` — defines change types, supported languages, and retrieval statuses.
- `app/integrations/github/client.py` — provides `get_file_contents()` for retrieving raw file bytes at a specified commit.
- `app/repositories/pull_request_repository.py` — retrieves the persisted PR revision and its changed-file records.

Source retrieval is kept separate from AST parsing and structural comparison. It provides validated source contents for downstream analysis components; it does not itself calculate code risk or produce a risk score.

**Tests**

Run the focused source retrieval tests:

```powershell
uv run pytest -v tests/test_source_retrieval_service.py
```

Run the complete project test suite:

```powershell
uv run pytest -v
```
## 5. Database migrations

The PR persistence schema is managed by Alembic migrations in `migrations/versions/`.

Relevant migrations include:

- `f7e36ca5d60e_add_pull_request_persistence_tables.py` — creates the PR, revision, file, and commit tables.
- `ffe8c9ddfa5f_add_previous_filename_to_pull_request_.py` — adds the previous filename field used for renamed files.
- `a670c3e4801f_add_snapshot_completeness_tracking.py` — adds expected file/commit counts and completeness flags.

After pulling the feature branch, each developer should apply the repository's migrations to their configured local database:

```powershell
uv run alembic upgrade head
```

Do not manually create these tables in pgAdmin. Alembic is the source of truth for schema changes.

## 6. Developer setup

The following setup is for a developer who wants to run the backend and test live GitHub PR retrieval locally.

### 6.1 Prerequisites

- Git and the PreMortem-AI repository.
- Python version specified by the repository's `.python-version` / `pyproject.toml` (the implementation environment used Python 3.12).
- `uv` installed.
- PostgreSQL running and a local PreMortem AI database created.
- Access to the team's GitHub App installation and a repository installed/accessible by that App.
- GitHub App private key supplied through the team's approved secure-sharing process.

### 6.2 Get the branch and install dependencies

```powershell
git checkout <feature-branch>
uv sync
```

Run commands from the repository root.

### 6.3 Configure environment variables

Create a local `.env` file from the example:

```powershell
Copy-Item .env.example .env
```

Configure at least:

```dotenv
DATABASE_URL=postgresql+psycopg://<DB_USER>:<DB_PASSWORD>@localhost:5432/<DB_NAME>
DATABASE_CONNECT_TIMEOUT=5

GITHUB_APP_ID=<GITHUB_APP_ID>
GITHUB_INSTALLATION_ID=<GITHUB_INSTALLATION_ID>
GITHUB_PRIVATE_KEY_PATH=C:/Users/<WINDOWS_USER>/.config/premortem-ai/<PRIVATE_KEY_FILE>.pem
```

For the real webhook flow, also configure:

```dotenv
GITHUB_WEBHOOK_SECRET=<WEBHOOK_SECRET>
```

Notes:

- The private key path must point to the PEM file on the developer's machine. Keep the private key outside the repository.
- The installation ID must belong to the GitHub App installation that has access to the target organization/repositories. Do not assume every developer uses the same installation ID.
- `GITHUB_WEBHOOK_SECRET` is needed to validate real webhook requests; it is not needed for the direct PR retrieval script described later.
- Never commit `.env`, private keys, installation tokens, App JWTs, or webhook secrets.
- Confirm `.env` is ignored by Git:

```powershell
git check-ignore .env
```

### 6.4 GitHub App permissions and repository access

The GitHub App must be installed on the organization that owns the target repository, and the installation must be granted access to that repository.

The integration documentation records these repository permissions:

- Metadata: read (required by GitHub)
- Contents: read-only
- Pull requests: read-only
- Commit statuses: read-only

For this PR retrieval feature, the key permissions are Metadata (read), Contents (read), and Pull requests (read). If permissions are changed, the App owner may need to approve the updated permissions and the installation may need to be updated.

### 6.5 Ensure the repository is registered in PreMortem AI

`PullRequestService` does not accept an arbitrary owner/repository pair from the event. It first looks up the GitHub repository ID in the `github_repositories` table.

Therefore, the target repository must already be registered in the local PreMortem AI database. Use the existing repository registration API documented in `docs/GITHUB_REPOSITORY_REGISTRATION.md` (the route is under `/api/v1/github/repositories`) or confirm that the team has already registered it.

If the repository is not registered, retrieval stops with a resource-not-found error before making the PR API calls.

### 6.6 Apply migrations

```powershell
uv run alembic upgrade head
```

Confirm the database is at the latest Alembic revision:

```powershell
uv run alembic current
```

### 6.7 Start the backend (optional for direct invocation)

```powershell
uv run python -m app.server
```

The API is normally available at `http://127.0.0.1:8000`, with Swagger UI at `http://127.0.0.1:8000/docs`.

The direct retrieval script does not require the FastAPI server to be running. It uses the configured database and GitHub credentials directly. The server is needed when testing API endpoints or receiving webhooks.

## 7. How to test PR retrieval directly (without a webhook)

This is useful for development and for isolating GitHub API retrieval/persistence from webhook delivery.

The direct test constructs the same internal event model that the webhook path would produce, then invokes the service. It does **not** send a webhook to FastAPI.

Run this from the repository root in PowerShell, after configuring `.env`, applying migrations, and registering the target repository. Replace the repository ID and PR number with values that the configured GitHub App can access. The `sender` value is a non-empty event field; use the actual sender login when available.

```powershell
@'
import asyncio

from app.db.session import get_session_factory
from app.schemas.github_webhook import GitHubPullRequestEvent
from app.services.github_pull_request_service import PullRequestService

REPOSITORY_GITHUB_ID = <GITHUB_REPOSITORY_ID>
PR_NUMBER = <PULL_REQUEST_NUMBER>
INSTALLATION_ID = <GITHUB_INSTALLATION_ID>

async def main():
    session = get_session_factory()()
    try:
        event = GitHubPullRequestEvent(
            delivery_id="manual-pr-retrieval-test-001",
            action="opened",
            repository_id=REPOSITORY_GITHUB_ID,
            pr_number=PR_NUMBER,
            sender="manual-test",
            installation_id=INSTALLATION_ID,
        )

        service = PullRequestService(db=session)
        data = await service.retrieve_and_persist_pull_request(event)

        print("PR:", data.pull_request.number, data.pull_request.title)
        print("Changed files:", len(data.changed_files))
        print("Commits:", len(data.commits))
        print(
            "Files with patches:",
            sum(file.patch is not None for file in data.changed_files),
        )
        print("Retrieval and persistence completed.")
    finally:
        session.close()

asyncio.run(main())
'@ | uv run python -
```

This test exercises:

- GitHub App JWT and installation-token authentication.
- GitHub REST API calls for PR metadata, files, and commits.
- Pagination for file and commit collections.
- Snapshot consistency validation.
- Pydantic validation.
- SQLAlchemy persistence into PostgreSQL.

It bypasses the FastAPI webhook endpoint, signature verification, webhook delivery registration, and delivery status updates.

## 8. How to test the real webhook path

A real webhook test requires GitHub to reach a publicly accessible HTTPS endpoint that forwards to the running FastAPI application. A local address such as `127.0.0.1:8000` is not reachable by GitHub.

For an individual developer test, a temporary tunnel can expose the local server. However, **do not replace a shared organization GitHub App webhook URL with an individual's temporary tunnel URL** unless the team explicitly agrees to the change. Doing so redirects webhook deliveries for the App to that developer's machine and can interrupt the team's integration.

Preferred team approach:

1. Deploy the backend to a stable shared staging environment.
2. Configure the GitHub App webhook URL to the staging endpoint, with the agreed webhook secret.
3. Ensure the staging environment has database connectivity, GitHub App credentials, and the required migrations.
4. Open or update a disposable test PR in a repository accessible to the App.
5. Inspect the webhook delivery in GitHub and the corresponding delivery record and PR snapshot in PostgreSQL.

The existing webhook endpoint tests use simulated HTTP requests and signatures. They validate endpoint behavior in tests, but they are not equivalent to receiving an actual GitHub delivery over the network.

## 9. What was verified during this task

A live direct-service test was run against a real PR in the registered `ecommerce-inventory-service` repository. It used the actual GitHub App credentials and configured PostgreSQL database.

Observed retrieval result:

| Item | Observed result |
|---|---:|
| PR number | 1 |
| PR state | Open |
| Changed files returned by GitHub | 5 |
| Commits returned by GitHub | 1 |
| Files with a patch returned | 2 |

Observed database result:

| Table/data | Observed result |
|---|---:|
| `pull_requests` | 1 PR record |
| `pull_request_revisions` | 1 revision record |
| `pull_request_files` | 5 file records |
| `pull_request_commits` | 1 commit record |
| Revision `files_complete` | `True` |
| Revision `commits_complete` | `True` |
| Persisted non-null patches | 2 |

The CSV exports from PostgreSQL were also inspected. The PR, revision, file, and commit records had consistent foreign-key relationships and matched the retrieval counts.

The project test suite and Ruff checks were run during implementation.

- Full test suite: **289 passed, 14 skipped, 0 failed**.
- The 14 skipped tests require `PREMORTEM_TEST_DATABASE_URL`, which was not configured for that test run.
- Source retrieval service tests: **16 passed**.
- Ruff checks and formatting checks passed for the source retrieval implementation and its tests.

The live test above specifically verifies direct GitHub retrieval and persistence. It is separate from the automated source-retrieval tests.

**Not verified by that live direct test:** an actual GitHub webhook delivery reaching the FastAPI endpoint. The webhook endpoint's automated tests are separate from the direct live retrieval test.

## 10. Important limitations and implementation notes

- GitHub may omit `patch` for some files. A missing patch is stored as `NULL`; it does not mean the file was omitted from the changed-files response.
- The current completeness logic treats a file collection with more than 3,000 reported changed files as incomplete. This avoids marking an oversized/limited response as complete.
- A PR revision is identified by its base and head commit SHAs. If either changes, a new revision record is created.
- The `pull_requests` row represents the latest metadata, while `pull_request_revisions` preserves distinct snapshots.
- The retrieval service currently obtains data from GitHub's REST API. It does not yet perform semantic code analysis or calculate a risk score.
- The live test PR included generated `.pyc` files. These are test-repository hygiene issues, not a retrieval defect. Avoid committing `__pycache__/` and `*.pyc` files in normal source changes.
- The direct test's `delivery_id` is only part of the normalized event object. Because the webhook endpoint was bypassed, that direct test did not register a row in the webhook-delivery tracking flow.
- Source retrieval is limited to files of up to 1 MiB. Larger files are skipped.
- Binary files and files that cannot be decoded as UTF-8 are not provided for source analysis.
- Python (`.py`) files are currently classified as `PYTHON`; other extensions are classified as `UNKNOWN`.
- Source retrieval requires a complete persisted changed-file snapshot (`files_complete=True`).
- A renamed file without `previous_filename` cannot have its base version retrieved and is reported as a partial result when its head version is available.
- Source retrieval returns structured source results; AST parsing, structural comparison, and risk scoring are separate downstream responsibilities.

## 11. Suggested next integration steps

The PR metadata, changed-file snapshots, and source-code retrieval capabilities are now implemented. The next stages can consume these capabilities to perform deeper code analysis:

1. Retrieve the persisted PR and revision records from PostgreSQL.
2. Read changed-file metadata and patches to understand the changes.
3. Use `SourceRetrievalService` to obtain complete source files at the exact base and head commits.
4. Pass the retrieved source files to the code-analysis and AST parsing components.
5. Connect changed files and symbols to the repository dependency graph.
6. Retrieve relevant historical incidents and prior changes.
7. Pass the gathered evidence to the analysis and risk-assessment components.

These are downstream integration steps. Source retrieval itself is already implemented; semantic code analysis, dependency analysis, and risk scoring are separate responsibilities.

## 12. Quick reference: files to know

| File | Responsibility |
|---|---|
| `app/integrations/github/auth.py` | GitHub App JWT generation |
| `app/integrations/github/token_manager.py` | Installation token acquisition, caching, refresh |
| `app/integrations/github/client.py` | Authenticated GitHub REST API and pagination |
| `app/schemas/github_pull_request.py` | Validation models for PR metadata, files, commits, aggregate data |
| `app/services/github_pull_request_service.py` | Retrieval orchestration and snapshot consistency |
| `app/repositories/pull_request_repository.py` | Transactional PR/revision/file/commit persistence |
| `app/models/pull_request.py` | SQLAlchemy PR persistence models and relationships |
| `app/api/routes/webhooks.py` | Webhook entry point that invokes the retrieval service |
| `app/services/github_signature.py` | Webhook signature verification |
| `app/services/github_webhook.py` | Webhook payload normalization |
| `app/services/github_delivery.py` | Webhook delivery registration and status management |
| `migrations/versions/` | Alembic database schema changes |
| `tests/test_github_client.py` | GitHub client tests |
| `tests/test_github_pull_request_schema.py` | PR schema validation tests |
| `tests/test_github_pull_request_service.py` | Retrieval service tests |
| `tests/test_pull_request_repository.py` | Persistence tests |
| `tests/test_github_webhook_endpoint.py` | Webhook endpoint tests |
| `app/services/source_retrieval_service.py` | Retrieves complete source files at exact base/head commits |
| `app/schemas/code_analysis/retrieval.py` | Structured source retrieval result contract |
| `app/schemas/code_analysis/source.py` | Source file and metadata contracts |
| `app/schemas/code_analysis/enums.py` | Change types, supported languages, retrieval statuses |
| `tests/test_source_retrieval_service.py` | Source retrieval service tests |

---

**Summary:** GitHub webhooks notify PreMortem AI when a PR action occurs. The GitHub App authenticates REST API requests. `GitHubClient` retrieves PR metadata, changed files, patches, commits, and complete source-file contents at exact commit SHAs. `PullRequestService` validates the PR revision snapshot, while `SourceRetrievalService` retrieves the corresponding base and head source files. `PullRequestRepository` stores PR and revision metadata transactionally in PostgreSQL.

Together, these components provide downstream code-analysis and risk-assessment components with structured PR change information and the source-code context needed for further analysis.
