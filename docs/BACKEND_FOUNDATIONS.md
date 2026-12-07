# PreMortem AI — Backend Foundation

## 1. Overview

The FastAPI backend provides the foundational API infrastructure for PreMortem AI, an agentic AI-powered software change risk assessment and failure prediction system.

The backend is designed to be modular, maintainable, configurable, testable and extensible.

## 2. Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.12 | Backend programming language |
| FastAPI | REST API framework |
| Uvicorn | ASGI web server |
| Pydantic | Data validation and response schemas |
| Pydantic Settings | Environment configuration |
| Python Logging | Centralized application logging |
| Pytest | Automated testing |
| HTTPX | API testing through FastAPI TestClient |
| Pytest-cov | Test coverage |
| Ruff | Linting and formatting |
| Radon | Complexity and maintainability analysis |
| uv | Dependency and environment management |
| GitHub Actions | Continuous integration |

## 3. Backend Directory Structure

```text
app/
├── __init__.py
├── main.py
├── server.py
├── api/
│   ├── __init__.py
│   ├── router.py
│   └── routes/
│       ├── __init__.py
│       └── health.py
├── core/
│   ├── __init__.py
│   ├── config.py
│   ├── logging.py
│   └── exceptions.py
├── schemas/
│   ├── __init__.py
│   ├── health.py
│   └── error.py
├── services/
│   └── __init__.py
└── db/
    └── __init__.py

tests/
├── conftest.py
├── test_config.py
├── test_logging.py
├── test_exceptions.py
├── test_startup.py
├── test_health.py
├── test_backend_integration.py
└── test_quality_report.py
```

## 4. Module Responsibilities

| Module | Responsibility |
|---|---|
| `app/main.py` | Application factory, lifecycle and component registration |
| `app/server.py` | Configuration-driven Uvicorn launcher |
| `app/api/router.py` | Central API route registration |
| `app/api/routes/` | Individual API endpoints |
| `app/core/config.py` | Centralized application settings |
| `app/core/logging.py` | Logging configuration |
| `app/core/exceptions.py` | Standardized exception handling |
| `app/schemas/` | Pydantic request and response models |
| `app/services/` | Reserved for business logic |
| `app/db/` | Reserved for database integration |
| `tests/` | Automated unit and integration tests |

## 5. Application Architecture

```mermaid
flowchart TD
    Client[API Client] --> Uvicorn[Uvicorn Server]
    Uvicorn --> App[FastAPI Application]
    App --> Config[Pydantic Settings]
    App --> Logging[Centralized Logging]
    App --> Errors[Exception Handlers]
    App --> Router[Central API Router]
    Router --> Health[Health Endpoint]
    Health --> Schema[Health Response Schema]
    Schema --> Response[JSON Response]
    Router -. Future .-> Services[Business Services]
    Services -. Future .-> Database[Database Layer]
```

The application factory creates and configures the FastAPI application. Individual endpoints are registered through a centralized API router.

Business logic and database operations should remain separate from the API routing layer.

## 6. Environment Configuration

Configuration is managed through Pydantic Settings.

| Variable | Default | Description |
|---|---|---|
| APP_NAME | PreMortem AI | Application name |
| APP_VERSION | 0.1.0 | Application version |
| ENVIRONMENT | development | Runtime environment |
| DEBUG | false | Development debug configuration |
| HOST | 127.0.0.1 | Server binding address |
| PORT | 8000 | Server port |
| LOG_LEVEL | INFO | Logging severity |
| DATABASE_URL | Unset | Reserved database configuration |
| GITHUB_WEBHOOK_SECRET | Unset | Reserved webhook configuration |

Supported environments are development, testing and production.

The configuration system validates environment names, logging levels and server port ranges.

Operating-system environment variables take precedence over values in the local `.env` file. Explicit constructor arguments can override both.

Settings are cached within the process. Restart the application after changing runtime configuration.

The `.env.example` file contains safe configuration defaults and placeholders. The actual `.env` file must remain excluded from version control.

## 7. Application Lifecycle

FastAPI lifespan management controls startup and shutdown.

```mermaid
flowchart TD
    A[Start Server] --> B[Load Application Settings]
    B --> C[Create FastAPI Application]
    C --> D[Register Routers and Exception Handlers]
    D --> E[Configure Logging]
    E --> F[Mark Application Started]
    F --> G[Process API Requests]
    G --> H[Graceful Shutdown]
    H --> I[Reset Application Lifecycle State]
```

Future database connections, HTTP clients and machine learning resources can be initialized during startup and released during shutdown.

## 8. Logging

Application-wide logging is configured using Python's standard logging module.

Example log format:

```text
2026-12-07 10:30:00 | INFO | app.main | Starting PreMortem AI
```

Supported logging levels:

- DEBUG
- INFO
- WARNING
- ERROR
- CRITICAL

Application modules should obtain their logger through the centralized `get_logger()` function.

```python
from app.core.logging import get_logger

logger = get_logger(__name__)
logger.info("Operation completed")
```

Never log credentials, authentication tokens or complete sensitive request payloads.

## 9. Centralized Exception Handling

The backend provides consistent JSON error responses for expected application exceptions, HTTP errors, request validation errors and unexpected internal failures.

Example response:

```json
{
    "error": {
        "code": "INTERNAL_SERVER_ERROR",
        "message": "An unexpected error occurred."
    }
}
```

### Supported Error Categories

| Error | HTTP Status | Error Code |
|---|---:|---|
| Resource not found | 404 | RESOURCE_NOT_FOUND |
| Resource conflict | 409 | RESOURCE_CONFLICT |
| Request validation | 422 | VALIDATION_ERROR |
| Unexpected exception | 500 | INTERNAL_SERVER_ERROR |
| Service unavailable | 503 | SERVICE_UNAVAILABLE |

Custom application exceptions should contain only messages that are safe to expose to API consumers.

Production and testing environments disable FastAPI debug traceback responses. Development debug mode may expose tracebacks and should only be used in a trusted local environment.

## 10. Health Check API

### GET /health

Returns the application's liveness status.

Successful response — HTTP 200:

```json
{
    "status": "healthy",
    "service": "PreMortem AI",
    "version": "0.1.0"
}
```

Application metadata is retrieved from centralized settings rather than hardcoded in the route.

The endpoint does not expose credentials or perform external network calls.

This is a liveness check, not a readiness check. It does not verify database, GitHub or AI service availability.

## 11. API Documentation

When the application is running locally:

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc
- OpenAPI specification: http://127.0.0.1:8000/openapi.json

FastAPI generates API documentation using route definitions and Pydantic schemas.

## 12. Extending the Backend

New features should follow the existing modular architecture.

For example, to add a future GitHub integration:

1. Create request and response schemas inside `app/schemas/`.
2. Implement business logic inside `app/services/`.
3. Create an API route inside `app/api/routes/`.
4. Register the new router in `app/api/router.py`.
5. Add configuration fields in `app/core/config.py` if required.
6. Use centralized logging and exception handling.
7. Add automated tests.

Avoid placing business logic directly inside `app/main.py`.

## 13. Testing Strategy

The backend test suite covers:

- Configuration loading and validation
- Logging behavior
- Centralized exception handling
- Application startup and shutdown
- Health endpoint response contracts
- Swagger and OpenAPI availability
- Sensitive information protection
- Integration between backend components
- Recovery after failed requests

Run all tests:

```bash
uv run python -m pytest -v
```

Run integration tests:

```bash
uv run python -m pytest -m integration -v
```

Generate coverage reports:

```bash
uv run python -m pytest --cov=app --cov-branch --cov-report=term-missing --cov-report=html
```

The proposed local statement coverage target is 90%. Repository CI thresholds are governed by the existing GitHub Actions workflows.

## 14. Continuous Integration

The backend is intended to work with the existing repository testing, code quality and security workflows.

Developers should verify dependency consistency, automated tests, Ruff checks, Radon metrics and configured security scans before submitting changes.

Actual CI results are recorded in GitHub Actions and the corresponding pull request.

## 15. Security Considerations

- No hardcoded production credentials.
- Environment-based configuration.
- Sensitive settings represented using Pydantic SecretStr.
- Local `.env` excluded from version control.
- Standardized API error responses.
- Production debug mode disabled.
- Explicit health response fields.
- Temporary testing routes excluded from the deployed application.

SecretStr masks values during normal representation; it does not encrypt stored credentials.

## 16. Current Scope and Future Enhancements

The current implementation establishes the backend foundation.

Future enhancements may include:

- GitHub webhook integration
- Database connection management
- Authentication and authorization
- Code analysis service integration
- Risk assessment endpoints
- AI engine integration
- Readiness checks
- Request correlation IDs
- Structured logging and monitoring
- Rate limiting and deployment hardening

These features are outside the initial backend foundation scope.