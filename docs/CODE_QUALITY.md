
# Automated Code Quality Checks

## Tools Used

### Ruff
Used for Python linting and formatting checks.

Detects:
- Unused imports
- Undefined variables
- Coding mistakes
- Import sorting issues
- Code style violations

### Radon
Used for code complexity and maintainability analysis.

Metrics:
- Cyclomatic Complexity
- Maintainability Index
- Halstead Metrics
- Raw code metrics

## Local Setup

Install development dependencies:

    uv sync

## Run Ruff

    uv run ruff check .

Fix supported issues:

    uv run ruff check --fix .

Check formatting:

    uv run ruff format --check .

## Run Radon

Complexity:

    uv run radon cc app/ -s -a

Maintainability:

    uv run radon mi app/ -s

Raw metrics:

    uv run radon raw app/ -s

## Generate JSON Reports

    mkdir -p reports

    uv run radon cc app/ -j > reports/complexity.json

    uv run radon mi app/ -j > reports/maintainability.json

Run the combined quality analyzer:

    uv run python scripts/quality_report.py

## CI/CD Integration

The GitHub Actions workflow runs automatically
when a Pull Request targets main or when changes
are pushed to main.

Quality reports are uploaded as GitHub Actions
artifacts.

Complexity above the configured threshold fails
the quality check.

Ruff violations also fail the quality check.

## Future Integration

The generated JSON reports can be consumed by
PreMortem AI for:

- Code quality summaries
- Complexity tracking
- Maintainability recommendations
- Historical quality analysis
- Automated code review insights
