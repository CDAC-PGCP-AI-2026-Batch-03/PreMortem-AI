
# PostgreSQL Database Foundation

## Overview

PreMortem AI uses PostgreSQL as its relational database,
SQLAlchemy for database access and session management,
Psycopg 3 as the PostgreSQL driver, and Alembic for schema
migrations.

The initial database foundation does not introduce any
business-specific tables.

## Prerequisites

- Python 3.12
- uv package manager
- PostgreSQL
- Git

## Install Dependencies

```bash
uv sync --locked --all-groups
```

## PostgreSQL Setup

Connect to PostgreSQL using an administrative account.

```sql
CREATE ROLE premortem_user WITH LOGIN;
```

Set the password interactively in psql:

```text
\password premortem_user
```

Create the application database:

```sql
CREATE DATABASE premortem_ai
    OWNER premortem_user;
```

## Environment Configuration

Copy `.env.example` to `.env` if a local `.env` file
does not already exist.

Configure the following variables:

```dotenv
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/premortem_ai
DATABASE_CONNECT_TIMEOUT=5
```

Replace the placeholders with local credentials.
URL-encode special characters in the password.

Never commit the actual `.env` file.

## Database Architecture

| Component | Responsibility |
|---|---|
| app/core/config.py | Environment-based configuration |
| app/db/base.py | Shared SQLAlchemy ORM base |
| app/db/session.py | Engine and session management |
| app/db/health.py | Database connectivity checks |
| migrations/ | Database schema migration history |
| alembic.ini | Alembic configuration |

## Database Migrations

Apply pending migrations:

```bash
uv run alembic upgrade head
```

Check the current revision:

```bash
uv run alembic current
```

Check schema consistency:

```bash
uv run alembic check
```

Future ORM models must inherit from the shared Base and
be imported into Alembic's migration environment before
generating migrations.

Review generated migrations before applying them.

## Database Session Usage

FastAPI endpoints can use the shared database dependency:

```python
from fastapi import APIRouter
from sqlalchemy import text

from app.db.session import DatabaseSession

router = APIRouter()


@router.get("/example")
def example(db: DatabaseSession):
    result = db.execute(text("SELECT 1")).scalar_one()
    return {"result": result}
```

The database session dependency handles session creation,
rollback on exceptions, and cleanup.

Write operations must explicitly commit their transactions.

The SQLAlchemy engine is synchronous. Database operations
should not block asynchronous endpoints.

## Health Checks

Start the backend:

```bash
uv run python -m app.server
```

| Endpoint | Purpose |
|---|---|
| GET /health | Application liveness |
| GET /health/db | PostgreSQL connectivity |

The database endpoint returns HTTP 200 when PostgreSQL
is reachable and HTTP 503 when it is unavailable.

Application liveness is independent of database availability.

Database connection failures are logged without exposing
raw database credentials.

## Testing

Run the regular test suite:

```bash
uv run pytest -q
```

Unit tests do not require a running PostgreSQL database.

For PostgreSQL integration tests, create a separate,
disposable test database:

```sql
CREATE DATABASE premortem_ai_test
    OWNER premortem_user;
```

Set PREMORTEM_TEST_DATABASE_URL in the terminal environment
using the test database credentials.

PowerShell example, using a URL-encoded password placeholder:

```powershell
$env:PREMORTEM_TEST_DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@localhost:5432/premortem_ai_test"
```

Run the integration tests:

```bash
uv run pytest tests/test_postgresql_integration.py -v
```

Integration tests are skipped when the test database
environment variable is not configured.

Never use a development or production database for
automated migration downgrade tests.

## Code Coverage

```bash
uv run pytest --cov=app --cov-report=term-missing -q
```

## Continuous Integration

GitHub Actions runs regular tests and PostgreSQL
integration tests in separate jobs.

The PostgreSQL integration job uses an isolated temporary
database service.

## Security Considerations

- Use environment variables for database credentials.
- Do not use the PostgreSQL superuser in the application.
- Do not commit local passwords or connection strings.
- Review migration files before applying them.
- Release database sessions after every request.
- Do not log sensitive database parameters.
