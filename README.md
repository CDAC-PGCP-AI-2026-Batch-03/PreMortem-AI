
# PreMortem AI

> Predict deployment risks before they become production failures.

Agentic AI-powered software change risk assessment and failure prediction system.

PreMortem AI aims to analyze software changes before deployment, identify potential risks and failure scenarios, assess their impact, and provide explainable mitigation recommendations using software analysis, machine learning, graph-based intelligence, and multi-agent AI.

---

## 1. Development Environment

| Tool | Version / Choice | Purpose |
|---|---|---|
| Operating System | Windows / macOS / Linux | Local development |
| IDE | Visual Studio Code | Development environment |
| Python | 3.12.x | Project runtime |
| Package Manager | uv | Dependency management |
| Virtual Environment | `.venv` | Isolated Python environment |
| Configuration | `pyproject.toml` | Project configuration |
| Lockfile | `uv.lock` | Reproducible dependencies |
| Backend Framework | FastAPI | REST API development |
| ASGI Server | Uvicorn | Application server |
| Configuration Management | Pydantic Settings | Environment validation |
| Testing | pytest | Automated testing |
| Test Coverage | pytest-cov | Coverage analysis |
| Linting | Ruff | Code quality checks |
| Formatting | Ruff | Code formatting |
| Complexity Analysis | Radon | Maintainability analysis |
| Version Control | Git | Source control |
| Repository Hosting | GitHub | Collaboration and reviews |

---

## 2. Prerequisites

Install the following tools:

- Git
- Visual Studio Code
- uv package manager
- PowerShell (Windows) or Terminal (macOS/Linux)

Python 3.12 does not need to be installed manually. The uv package manager manages the required Python version.

---

## 3. Install uv

### Windows

Open PowerShell:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

### macOS and Linux

Open Terminal:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Alternatively, macOS users with Homebrew can run:

```bash
brew install uv
```

Restart your terminal after installation.

### Verify Installation

```bash
uv --version
```

### Windows PATH Troubleshooting

If uv is not recognized:

```powershell
Test-Path "$HOME\.local\bin\uv.exe"
```

Run uv directly:

```powershell
& "$HOME\.local\bin\uv.exe" --version
```

If this works, add the following directory to your user PATH:

```text
%USERPROFILE%\.local\bin
```

Restart Visual Studio Code after modifying PATH.

---

## 4. Clone the Repository

```bash
git clone https://github.com/CDAC-PGCP-AI-2026-Batch-03/PreMortem-AI.git
```

Navigate into the repository:

```bash
cd PreMortem-AI
```

Open the project in Visual Studio Code:

```bash
code .
```

---

## 5. Python Version Management

PreMortem AI uses Python 3.12.

The `.python-version` file specifies the project's Python version.

Install Python:

```bash
uv python install 3.12
```

List available Python versions:

```bash
uv python list
```

Verify the project Python version:

```bash
uv run python --version
```

Expected output:

```text
Python 3.12.x
```

---

## 6. Install Project Dependencies

From the repository root, run:

```bash
uv sync --locked
```

This command:

- Reads `pyproject.toml`.
- Uses the configured Python version.
- Creates the `.venv` virtual environment.
- Installs runtime and development dependencies.
- Ensures dependency consistency with `uv.lock`.
- Prevents unintended lockfile changes.

Verify the Python interpreter:

```bash
uv run python -c "import sys; print(sys.executable)"
```

The interpreter should point to the project's `.venv` directory.

### Windows

```text
PreMortem-AI\.venv\Scripts\python.exe
```

### macOS/Linux

```text
PreMortem-AI/.venv/bin/python
```

The `.venv` directory must never be committed to Git.

---

## 7. Environment Configuration

Application configuration is managed using Pydantic Settings.

Create a local `.env` file using `.env.example`.

### Windows PowerShell

```powershell
if (!(Test-Path .env)) {
    Copy-Item .env.example .env
}
```

### macOS/Linux

```bash
test -f .env || cp .env.example .env
```

### Configuration Features

- Centralized application settings.
- Environment variable support.
- Local `.env` file support.
- Automatic configuration validation.
- Environment variable precedence.
- Sensitive value masking.
- Cached settings instances.
- Fail-fast application initialization.

Never commit the actual `.env` file or sensitive credentials.

---

## 8. FastAPI Backend

PreMortem AI provides a modular FastAPI backend foundation that serves as the central API entry point for future:

- GitHub integrations.
- Database operations.
- Automated code analysis.
- Software risk assessment.
- Graph-based intelligence.
- Machine learning services.
- Multi-agent AI workflows.

### Start the Backend

```bash
uv run python -m app.server
```

Alternatively, start the development server directly:

```bash
uv run uvicorn app.main:app --reload --port 8000
```

Default server address:

```text
http://127.0.0.1:8000
```

Stop the server using:

```text
Ctrl + C
```

---

## 9. Available API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Application liveness check |
| GET | `/docs` | Interactive Swagger documentation |
| GET | `/redoc` | ReDoc API documentation |
| GET | `/openapi.json` | OpenAPI specification |

### Swagger UI

http://127.0.0.1:8000/docs

### ReDoc

http://127.0.0.1:8000/redoc

### Health Check

```bash
curl http://127.0.0.1:8000/health
```

Example response:

```json
{
    "status": "healthy",
    "service": "PreMortem AI",
    "version": "0.1.0"
}
```

---

## 10. Backend Architecture

The backend foundation follows a modular architecture with separation of responsibilities.

```text
Client / Frontend
        |
        v
FastAPI Application
        |
        v
API Router
        |
        v
API Endpoints
        |
        v
Services / Business Logic
        |
        v
Future Database and AI Components
```

Cross-cutting backend components include:

- Application configuration.
- Structured logging.
- Centralized exception handling.
- Request and response validation.
- Application lifecycle management.
- Automated testing.

---

## 11. Repository Structure

The following structure combines the backend foundation with the broader project modules.

```text
PreMortem-AI/
│
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── server.py
│   │
│   ├── api/
│   │   ├── __init__.py
│   │   ├── router.py
│   │   └── routes/
│   │       ├── __init__.py
│   │       └── health.py
│   │
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── exceptions.py
│   │   └── logging.py
│   │
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── error.py
│   │   └── health.py
│   │
│   ├── db/
│   └── services/
│
├── tests/
│   ├── conftest.py
│   ├── test_config.py
│   ├── test_exceptions.py
│   ├── test_logging.py
│   ├── test_quality_report.py
│   └── test_backend_integration.py
│
├── scripts/
│   └── quality_report.py
│
├── analysis_engine/
├── risk_engine/
├── graph_engine/
├── ml_engine/
├── ai_engine/
├── frontend/
├── data/
├── experiments/
│
├── docs/
│   ├── architecture/
│   ├── design/
│   ├── research/
│   └── BACKEND_FOUNDATION.md
│
├── .github/
├── .env.example
├── .gitignore
├── .python-version
├── pyproject.toml
├── uv.lock
└── README.md
```

### Backend Component Responsibilities

| Component | Responsibility |
|---|---|
| `app/main.py` | FastAPI application initialization |
| `app/server.py` | Application server entry point |
| `app/api/` | API routing and endpoints |
| `app/core/config.py` | Centralized application settings |
| `app/core/logging.py` | Application logging |
| `app/core/exceptions.py` | Centralized exception handling |
| `app/schemas/` | Pydantic request and response models |
| `app/services/` | Business logic and future integrations |
| `app/db/` | Future database integration |
| `tests/` | Automated tests |
| `scripts/` | Development and analysis utilities |
| `docs/` | Technical documentation |

The remaining module responsibilities will be finalized collaboratively.

---

## 12. Automated Testing

PreMortem AI uses pytest for automated testing.

### Verify pytest Installation

```bash
uv run pytest --version
```

### Run All Tests

```bash
uv run python -m pytest -v
```

### Run Unit Tests

```bash
uv run python -m pytest -m unit -v
```

### Run Integration Tests

```bash
uv run python -m pytest -m integration -v
```

### Run System Tests

```bash
uv run python -m pytest -m system -v
```

### Exclude Slow Tests

```bash
uv run python -m pytest -m "not slow"
```

### Available Test Markers

| Marker | Purpose |
|---|---|
| `unit` | Individual component tests |
| `integration` | Component interaction tests |
| `system` | System-level tests |
| `slow` | Long-running tests |
| `hpc` | HPC-related tests |

### Backend Testing Scope

The backend test suite covers:

- Default configuration values.
- Environment variable loading.
- `.env` file loading.
- Configuration precedence.
- Invalid configuration rejection.
- Sensitive value masking.
- Settings caching.
- Custom exception handling.
- HTTP error handling.
- Request validation.
- Internal error protection.
- Logging configuration.
- Duplicate logging prevention.
- Backend integration.
- Code quality report generation.

---

## 13. Test Coverage

Generate a coverage report:

```bash
uv run python -m pytest --cov=app --cov=scripts --cov-branch --cov-report=term-missing
```

Generate an HTML coverage report:

```bash
uv run python -m pytest --cov=app --cov-branch --cov-report=html
```

The HTML report is generated inside:

```text
htmlcov/index.html
```

Generate a machine-readable JSON coverage report:

```bash
uv run python -m pytest --cov=app --cov-report=json
```

Generated coverage reports should not be committed unless explicitly required by the team.

---

## 14. Code Quality

### Ruff — Linting

Check the entire repository:

```bash
uv run ruff check .
```

Automatically fix supported linting issues:

```bash
uv run ruff check . --fix
```

### Ruff — Formatting

Check formatting:

```bash
uv run ruff format --check .
```

Automatically format the repository:

```bash
uv run ruff format .
```

### Radon — Cyclomatic Complexity

```bash
uv run radon cc app -s -a
```

### Radon — Maintainability Index

```bash
uv run radon mi app -s
```

All code quality checks should pass before submitting a Pull Request.

---

## 15. Dependency Management

Use uv to maintain dependency consistency across the team.

Avoid installing project dependencies directly using `pip install`.

### Add a Runtime Dependency

```bash
uv add package-name
```

Example:

```bash
uv add pydantic-settings
```

### Add a Development Dependency

```bash
uv add --dev package-name
```

Example:

```bash
uv add --dev pytest
```

### Remove a Runtime Dependency

```bash
uv remove package-name
```

### Remove a Development Dependency

```bash
uv remove --dev package-name
```

### Synchronize Dependencies

```bash
uv sync --locked
```

### Update the Lockfile

```bash
uv lock
```

### Verify Lockfile Consistency

```bash
uv lock --check
```

Whenever dependencies are added, removed, or updated, commit both files:

```text
pyproject.toml
uv.lock
```

### Runtime Dependencies

| Dependency | Purpose |
|---|---|
| FastAPI | REST API framework |
| Uvicorn | ASGI application server |
| Pydantic Settings | Configuration management |

### Development Dependencies

| Dependency | Purpose |
|---|---|
| pytest | Automated testing |
| pytest-cov | Test coverage |
| HTTPX | HTTP testing utilities |
| HTTPX2 | Starlette TestClient support |
| Ruff | Linting and formatting |
| Radon | Complexity and maintainability analysis |

---

## 16. Python Coding Standards

All team members are expected to follow the established coding conventions.

### Naming Conventions

| Element | Convention |
|---|---|
| Files | `snake_case` |
| Directories | `snake_case` |
| Functions | `snake_case` |
| Variables | `snake_case` |
| Classes | `PascalCase` |
| Constants | `UPPER_SNAKE_CASE` |
| Test Files | `test_*.py` |

### General Guidelines

- Use Python 3.12.
- Use four-space indentation.
- Maintain a maximum line length of 100 characters.
- Use double quotes for strings.
- Use type hints for function parameters and return values.
- Prefer focused functions with a single responsibility.
- Avoid duplicated code.
- Use meaningful variable and function names.
- Handle exceptions explicitly.
- Use logging instead of `print()` in application code.
- Never hardcode credentials or environment-specific settings.
- Write automated tests for important functionality.
- Run Ruff before submitting changes.

Detailed coding standards:

[Python Coding Standards](docs/design/python-coding-standards.md)

---

## 17. Configuration and Security

The backend follows the following configuration and security practices:

- Centralized configuration using Pydantic Settings.
- Environment variable validation.
- Sensitive configuration value masking.
- Fail-fast initialization for invalid settings.
- Centralized exception handling.
- Prevention of internal error detail exposure.
- Prevention of sensitive request input exposure.
- Debug mode disabled in production and testing environments.

### Verify Invalid Configuration Rejection

#### macOS/Linux

```bash
PORT=99999 uv run python -c "from app.main import app"
```

#### Windows PowerShell

```powershell
$env:PORT = "99999"
uv run python -c "from app.main import app"
Remove-Item Env:PORT
```

Expected behaviour:

```text
ValidationError
Input should be less than or equal to 65535
```

The application must reject invalid configuration before initialization.

---

## 18. Git Workflow

All development must take place on feature branches instead of directly modifying `main`.

### Update the Main Branch

```bash
git switch main
git pull --ff-only origin main
```

### Create a Feature Branch

```bash
git switch -c feature/your-feature-name
```

### Check Current Branch

```bash
git branch --show-current
```

### Check Repository Status

```bash
git status
```

### Before Committing

Run the following checks:

```bash
uv sync --locked
uv run python -m pytest -v
uv run ruff check .
uv run ruff format --check .
```

### Stage Changes

Stage only the intended files:

```bash
git add path/to/file
```

Review staged changes:

```bash
git diff --cached --stat
git diff --cached
```

### Commit Changes

```bash
git commit -m "feat: add feature description"
```

### Commit Message Conventions

| Prefix | Purpose |
|---|---|
| `feat` | New functionality |
| `fix` | Bug fixes |
| `docs` | Documentation changes |
| `test` | Automated tests |
| `refactor` | Code restructuring |
| `chore` | Maintenance tasks |
| `ci` | CI/CD configuration |
| `perf` | Performance improvements |

### Check Synchronization with Main

```bash
git fetch origin
git rev-list --left-right --count HEAD...origin/main
```

The first number represents commits ahead of `origin/main`.

The second number represents commits behind `origin/main`.

### Push Feature Branch

```bash
git push -u origin HEAD
```

### Create a Pull Request

1. Open the repository on GitHub.
2. Select the feature branch.
3. Create a Pull Request targeting `main`.
4. Add a meaningful title and description.
5. Verify automated CI checks.
6. Request a team review.
7. Merge only after approval.

---

## 19. Clean Environment Verification

A clean environment verification ensures that the project works using only committed files and locked dependencies.

This prevents issues where the application works locally but fails in GitHub Actions.

### macOS/Linux

Run from the repository root:

```bash
CI_CHECK_DIR="$(mktemp -d)"

git worktree add --detach "$CI_CHECK_DIR" HEAD

(
    cd "$CI_CHECK_DIR" || exit 1

    unset VIRTUAL_ENV

    uv sync --locked &&
    uv run python -m pytest -v &&
    uv run ruff check . &&
    uv run ruff format --check .
)
```

After verification, remove the temporary worktree if it contains no changes that need to be retained:

```bash
git worktree remove --force "$CI_CHECK_DIR"
```

### Windows PowerShell

```powershell
$CI_CHECK_DIR = Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())

git worktree add --detach $CI_CHECK_DIR HEAD

if ($LASTEXITCODE -eq 0) {
    Push-Location $CI_CHECK_DIR

    try {
        Remove-Item Env:VIRTUAL_ENV -ErrorAction SilentlyContinue

        uv sync --locked

        if ($LASTEXITCODE -eq 0) {
            uv run python -m pytest -v
        }

        if ($LASTEXITCODE -eq 0) {
            uv run ruff check .
        }

        if ($LASTEXITCODE -eq 0) {
            uv run ruff format --check .
        }
    }
    finally {
        Pop-Location
    }
}
```

Remove the temporary worktree after reviewing the results:

```powershell
git worktree remove --force $CI_CHECK_DIR
```

### Verification Checklist

- [ ] All required dependencies are installed.
- [ ] Lockfile is consistent.
- [ ] All required source files are committed.
- [ ] Automated tests pass.
- [ ] Ruff linting passes.
- [ ] Ruff formatting passes.
- [ ] No sensitive files are committed.
- [ ] No unintended generated artifacts are committed.

---

## 20. Important Files

| File | Purpose |
|---|---|
| `.python-version` | Required Python version |
| `.gitignore` | Excludes generated and sensitive files |
| `.env.example` | Environment configuration template |
| `pyproject.toml` | Dependencies and tooling configuration |
| `uv.lock` | Reproducible dependency versions |
| `README.md` | Project setup and development guide |
| `app/main.py` | FastAPI application initialization |
| `app/server.py` | Backend server entry point |
| `app/core/config.py` | Application configuration |
| `docs/BACKEND_FOUNDATION.md` | Backend technical documentation |
| `docs/design/python-coding-standards.md` | Team coding standards |

---

## 21. Files That Must Not Be Committed

The following local, sensitive, and generated files should be excluded from Git:

```gitignore
# Virtual environment
.venv/

# Environment variables
.env
.env.*
!.env.example

# Python cache
__pycache__/
*.py[cod]

# Testing and tooling cache
.pytest_cache/
.ruff_cache/

# Coverage reports
.coverage
.coverage.*
coverage.json
coverage.xml
htmlcov/

# Operating system files
.DS_Store
Thumbs.db
```

These are recommended ignore entries. Preserve any additional project-specific rules already present in `.gitignore`.

---

## 22. Common Commands Cheat Sheet

| Task | Command |
|---|---|
| Check uv | `uv --version` |
| Install Python | `uv python install 3.12` |
| Check Python | `uv run python --version` |
| Sync environment | `uv sync --locked` |
| Run Python | `uv run python` |
| Run Python file | `uv run python filename.py` |
| Start backend | `uv run python -m app.server` |
| Add dependency | `uv add package-name` |
| Add dev dependency | `uv add --dev package-name` |
| Remove dependency | `uv remove package-name` |
| Update lockfile | `uv lock` |
| Verify lockfile | `uv lock --check` |
| Run all tests | `uv run python -m pytest -v` |
| Run unit tests | `uv run python -m pytest -m unit` |
| Run integration tests | `uv run python -m pytest -m integration` |
| Lint code | `uv run ruff check .` |
| Fix linting | `uv run ruff check . --fix` |
| Check formatting | `uv run ruff format --check .` |
| Format code | `uv run ruff format .` |
| Complexity analysis | `uv run radon cc app -s -a` |
| Maintainability analysis | `uv run radon mi app -s` |
| Git status | `git status` |
| Current branch | `git branch --show-current` |
| Fetch remote changes | `git fetch origin` |
| Push feature branch | `git push -u origin HEAD` |

---

## 23. Detailed Documentation

Refer to the following documentation for additional technical details:

- [Backend Foundation Documentation](docs/BACKEND_FOUNDATION.md)
- [Python Coding Standards](docs/design/python-coding-standards.md)

The backend foundation documentation covers:

- Backend architecture.
- Application initialization.
- Configuration management.
- Logging.
- Exception handling.
- API routing.
- Application lifecycle management.
- Automated testing.
- Instructions for extending the backend.

---

## 24. Development Principles

PreMortem AI is being developed as a modular, multi-agent AI system.

The project follows these engineering principles:

- Modular architecture.
- Separation of responsibilities.
- Reproducible development environments.
- Configuration-driven applications.
- Fail-fast validation.
- Automated testing.
- Maintainable code.
- Secure configuration management.
- Collaborative development.
- Incremental implementation.

The architecture, agent responsibilities, workflow orchestration, AI/ML components, graph intelligence, and infrastructure will be defined collaboratively.

Do not introduce major architectural patterns, dependencies, or frameworks without discussing them with the team.

---

**PreMortem AI — Predict deployment risks before they become production failures.**

## 25. Database Setup

PreMortem AI uses PostgreSQL, SQLAlchemy, Psycopg 3,
and Alembic for database infrastructure.

For database configuration, migrations, session management,
and testing instructions, see the
[Database Foundation Guide](docs/DATABASE_FOUNDATION.md).