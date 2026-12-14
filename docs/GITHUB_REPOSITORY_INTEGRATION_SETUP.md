# PreMortem AI --- GitHub Repository Integration

## 1. Scope

This document covers only the GitHub repository integration work
completed in this session.

The feature allows PreMortem AI to authenticate with GitHub as a GitHub
App, retrieve repository metadata from GitHub, and save registered
repositories in the local PostgreSQL database.

It does not document the separate webhook implementation, the overall
PreMortem AI architecture, or downstream pull-request risk analysis.

## 2. What was implemented

The repository integration consists of these parts:

  ---------------------------------------------------------------------------------
  Component                                     Responsibility
  --------------------------------------------- -----------------------------------
  `app/integrations/github/auth.py`             Generates a signed GitHub App JWT
                                                using the App private key.

  `app/integrations/github/token_manager.py`    Exchanges the JWT for an
                                                installation access token, caches
                                                it, and refreshes it when needed.

  `app/integrations/github/client.py`           Makes authenticated GitHub API
                                                requests and handles token
                                                refresh/retry and API errors.

  `app/services/github_repository_service.py`   Retrieves repository metadata
                                                through the GitHub client and
                                                persists it.

  `app/models/github_repository.py`             SQLAlchemy model for registered
                                                GitHub repositories.

  `app/schemas/github_repository.py`            Request/response schemas for
                                                repository registration.

  `app/api/routes/github_repositories.py`       API route for registering a
                                                repository.

  `app/core/config.py`                          GitHub App configuration settings.
  ---------------------------------------------------------------------------------

The GitHub client is initialized by the application and made available
through application state.

## 3. GitHub App configuration

The integration uses a GitHub App rather than a personal access token.

The App used during implementation had:

-   App ID: `6193110`
-   Installation on the organization that owns the repositories.
-   Repository permissions:
    -   Metadata: read (required by GitHub)
    -   Contents: read-only
    -   Pull requests: read-only
    -   Commit statuses: read-only

The repositories registered during the session belonged to:

``` text
CDAC-PGCP-AI-2026-Batch-03
```

The App must be installed on the organization that owns the repositories
and must have access to each repository being registered.

Each developer should obtain the required App credentials through the
team's approved secure-sharing process. Installation IDs are specific to
an App installation; do not assume another developer's installation ID
applies to a different organization or installation.

## 4. Authentication flow

The authentication process works as follows:

1.  The backend reads the GitHub App ID and private-key path from
    application settings.
2.  `generate_app_jwt()` creates a short-lived JWT signed with RS256.
3.  The JWT is sent to GitHub to request an installation access token.
4.  The token manager caches the installation token and refreshes it
    before expiry.
5.  The GitHub client uses the installation token for API requests.
6.  If GitHub responds with an unauthorized response, the client
    refreshes the token and retries once.

Conceptually:

``` text
GitHub App ID + Private Key
            |
            v
     Generate App JWT
            |
            v
Exchange JWT for Installation Token
            |
            v
       GitHub Client
            |
            v
 Retrieve Repository Metadata
            |
            v
     Repository Service
            |
            v
        PostgreSQL
```

## 5. Repository registration API

The implemented endpoint is:

``` http
POST /github/repositories
Content-Type: application/json
```

Example request:

``` json
{
  "owner": "CDAC-PGCP-AI-2026-Batch-03",
  "repo": "ecommerce-order-service"
}
```

The service uses the authenticated GitHub client to fetch the repository
metadata. It then stores the relevant fields in the
`github_repositories` table.

The stored repository information includes:

-   GitHub repository ID
-   Owner
-   Repository name
-   Full repository name
-   HTML URL
-   Private/public visibility
-   Default branch
-   Installation ID
-   Creation and update timestamps

The GitHub repository ID is unique, preventing the same GitHub
repository from being registered more than once.

## 6. Repositories registered during implementation

The following five repositories were successfully registered in the
development database:

  Repository                         Organization
  ---------------------------------- ------------------------------
  `ecommerce-order-service`          `CDAC-PGCP-AI-2026-Batch-03`
  `ecommerce-inventory-service`      `CDAC-PGCP-AI-2026-Batch-03`
  `ecommerce-payment-service`        `CDAC-PGCP-AI-2026-Batch-03`
  `ecommerce-notification-service`   `CDAC-PGCP-AI-2026-Batch-03`
  `ecommerce-shared-contracts`       `CDAC-PGCP-AI-2026-Batch-03`

These records exist in the developer's local development database. They
are not automatically copied into another teammate's local database.

## 7. Local setup for another developer

### Prerequisites

-   Python 3.12
-   `uv`
-   Git
-   PostgreSQL
-   Access to the PreMortem AI repository
-   GitHub App credentials, if the developer needs to run authenticated
    repository registration locally

### Step 1 --- Get the latest project code

Use GitHub Desktop to clone the repository, or run:

``` powershell
git clone <PREMORTEM_AI_REPOSITORY_URL>
cd PreMortem-AI
```

Make sure the checkout includes the merged GitHub repository integration
and its Alembic migrations.

### Step 2 --- Install dependencies

From the project root:

``` powershell
uv sync
```

The project is configured for Python `>=3.12,<3.13`. Verify the
environment:

``` powershell
uv run python --version
```

### Step 3 --- Create a local PostgreSQL database

Create a development database, for example:

``` sql
CREATE DATABASE premortem_ai;
```

Use a local PostgreSQL role that can connect to the database and create
tables.

### Step 4 --- Configure `.env`

Copy the example environment file:

``` powershell
Copy-Item .env.example .env
```

Set the local database URL and GitHub App configuration in `.env`.

Example:

``` dotenv
DATABASE_URL=postgresql+psycopg://<USERNAME>:<PASSWORD>@localhost:5432/premortem_ai
DATABASE_CONNECT_TIMEOUT=5

GITHUB_APP_ID=6193110
GITHUB_INSTALLATION_ID=<INSTALLATION_ID>
GITHUB_PRIVATE_KEY_PATH=C:/Users/<WINDOWS_USER>/.config/premortem-ai/<PRIVATE_KEY_FILE>.pem
```

Replace placeholders with the correct values for the developer's machine
and App installation.

Notes:

-   Obtain the private key securely. Do not commit it to Git.
-   Keep the private key outside the repository.
-   The installation ID must correspond to the GitHub App installation
    that can access the target repositories.
-   `.env` must be ignored by Git. Verify with:

``` powershell
git check-ignore .env
```

Do not commit `.env`, private keys, tokens, or passwords.

### Step 5 --- Apply database migrations

Run:

``` powershell
uv run alembic upgrade head
```

This creates the tables represented by the project's migration history,
including `github_repositories`.

Verify the migration state:

``` powershell
uv run alembic current
uv run alembic heads
uv run alembic check
```

At the time of this integration, the merged migration head was:

``` text
2b41c5eb4bf5
```

Expected checks:

-   `alembic current` reports the current head.
-   `alembic heads` reports one head.
-   `alembic check` reports no new upgrade operations.

### Step 6 --- Run the application

For the current FastAPI application entry point:

``` powershell
uv run uvicorn app.main:app --reload
```

Open the API documentation:

``` text
http://127.0.0.1:8000/docs
```

Find `POST /github/repositories` and submit a repository owner and name
that the configured GitHub App installation can access.

## 8. Configuration and troubleshooting

### GitHub API returns 401

Check:

-   App ID is correct.
-   Private key path exists and points to the matching App private key.
-   The private key file is readable.
-   The installation ID is correct.

### GitHub API returns 403

Check:

-   The App is installed on the organization.
-   The installation has access to the requested repository.
-   The App has the required repository permissions.
-   GitHub API rate limits have not been exceeded.

### GitHub API returns 404

Check the repository owner and repository name. For private
repositories, a 404 can also mean the App installation cannot access the
repository.

Use the full owner name. During implementation, the correct owner was
`CDAC-PGCP-AI-2026-Batch-03`, not `premortem-ai`.

### Database connection fails

Check that PostgreSQL is running, the database exists, and
`DATABASE_URL` has the correct username, password, host, port, and
database name.

### Alembic reports multiple heads

Inspect the migration graph before making changes:

``` powershell
uv run alembic heads
uv run alembic history --verbose
uv run alembic current
```

The repository integration and webhook work initially introduced
separate migration branches from the same baseline. These were joined
using merge revision `2b41c5eb4bf5`. Do not create another merge
migration unless the current migration graph actually has multiple
heads.

## 9. Migration history relevant to repository registration

The repository integration introduced these migrations:

  Revision         Purpose
  ---------------- ----------------------------------------------
  `0001`           Initial database baseline
  `7d7fcb047095`   Add `github_repositories` table
  `c95687fa2dad`   Name the GitHub repository unique constraint

The webhook work, merged separately into `main`, introduced revision
`403fcc55d498`. Since both feature histories descended from `0001`,
Alembic initially reported two heads.

A merge revision was generated:

``` text
2b41c5eb4bf5
```

Its `down_revision` contains both `403fcc55d498` and `c95687fa2dad`. Its
`upgrade()` and `downgrade()` functions are empty; it joins the
histories without recreating tables.

The merge migration was applied successfully to the development
database. The final checks reported:

``` text
2b41c5eb4bf5 (head)
No new upgrade operations detected.
```

## 10. Tests and checks performed

The repository integration was tested alongside the merged webhook code.

The test suite included coverage for:

-   GitHub App JWT generation.
-   Installation access-token acquisition and caching.
-   Token refresh.
-   GitHub API client success and error handling.
-   Repository registration endpoint validation and responses.
-   Repository service behavior and database persistence.

After configuring `PREMORTEM_TEST_DATABASE_URL` through `.env` loading
in `tests/conftest.py`, the selected test run completed with:

``` text
177 passed, 16 deselected
```

The command used was:

``` powershell
uv run pytest -m "not integration" -v
```

Sixteen tests were deselected by the marker expression. The 177 selected
tests passed with no failures or skips in that run.

Code-quality commands:

``` powershell
uv run ruff check .
uv run ruff format --check .
```

Run these checks on the latest checkout before submitting further
changes.

## 11. Security notes

-   Never commit `.env`.
-   Never commit the GitHub App private key.
-   Do not paste private keys, access tokens, webhook secrets, or
    database passwords into source files or team documentation.
-   Share credentials only through the team's approved secret-sharing
    mechanism.
-   Keep the GitHub App permissions limited to what the integration
    needs.
-   Do not use a production or shared database for local development.

## 12. What this integration currently does

The repository integration establishes the GitHub connection needed by
PreMortem AI:

1.  Authenticates as the GitHub App.
2.  Obtains and manages an installation access token.
3.  Fetches repository metadata from GitHub.
4.  Registers and stores repository metadata in PostgreSQL.

It does not yet perform code-change risk assessment merely by
registering a repository. Pull-request analysis, dependency impact
analysis, risk scoring, and agent orchestration are separate downstream
capabilities.
