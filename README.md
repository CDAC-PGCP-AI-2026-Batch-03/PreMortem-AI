# PreMortem AI

Agentic AI-powered software change risk assessment and failure prediction system.

PreMortem AI aims to analyze software changes before deployment, identify potential risks and failure scenarios, assess their impact, and provide explainable mitigation recommendations using software analysis, machine learning, graph-based intelligence, and multi-agent AI.

---

## 1. Development Environment

The current development environment is standardized on the following tools:

| Tool | Version / Choice | Purpose |
|---|---|---|
| Operating System | Windows | Local development |
| IDE | Visual Studio Code | Development environment |
| Python | 3.12.x | Project runtime |
| Package Manager | uv | Dependency and environment management |
| Environment | `.venv` | Isolated Python environment |
| Configuration | `pyproject.toml` | Project and tool configuration |
| Lockfile | `uv.lock` | Reproducible dependency resolution |
| Testing | pytest | Automated testing |
| Linting | Ruff | Code quality checks |
| Formatting | Ruff | Code formatting |
| Version Control | Git | Source control |
| Repository Hosting | GitHub | Collaboration and code reviews |

---

## 2. Prerequisites

Install the following on your Windows machine:

- Git
- Visual Studio Code
- PowerShell
- uv

Python 3.12 does not need to be manually installed system-wide. We use uv to manage the Python version required by the project.

---

## 3. Clone the Repository

Clone the PreMortem AI repository:

```powershell
git clone <REPOSITORY_URL>
```

Navigate into the repository:

```powershell
cd PreMortem-AI
```

Open the project in VS Code:

```powershell
code .
```

Replace `<REPOSITORY_URL>` with the actual GitHub repository URL.

---

## 4. Install uv

uv is our Python project and dependency manager. It manages Python versions, virtual environments, dependency resolution, and package installation.

### Install uv using PowerShell

Run:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Close and reopen your terminal after installation.

### Verify installation

```powershell
uv --version
```

If PowerShell reports that `uv` is not recognized, check whether it exists at the default Windows installation location:

```powershell
Test-Path "$HOME\.local\bin\uv.exe"
```

If the file exists, run uv directly:

```powershell
& "$HOME\.local\bin\uv.exe" --version
```

If uv works using its full path but not using `uv`, add the following directory to your user PATH:

```text
%USERPROFILE%\.local\bin
```

Restart VS Code completely after modifying PATH.

---

## 5. Python Version Management

PreMortem AI uses Python 3.12.

The repository contains a `.python-version` file that specifies the project's Python version.

Install the required Python version using uv:

```powershell
uv python install 3.12
```

Verify the installed Python versions:

```powershell
uv python list
```

You do not need to uninstall any other Python versions already present on your system.

---

## 6. Create the Virtual Environment and Install Dependencies

From the repository root, run:

```powershell
uv sync
```

This command will:

- Read `pyproject.toml`.
- Read the Python version pinned in `.python-version`.
- Create the local `.venv` virtual environment if it does not exist.
- Install the project dependencies.
- Synchronize the environment with `uv.lock`.

The virtual environment is automatically created inside the repository:

```text
PreMortem-AI/
└── .venv/
```

The `.venv` directory must not be committed to Git.

---

## 7. Verify Your Environment

### Verify Python version

```powershell
uv run python --version
```

Expected:

```text
Python 3.12.x
```

### Verify the interpreter location

```powershell
uv run python -c "import sys; print(sys.executable)"
```

The interpreter path should point to:

```text
PreMortem-AI\.venv\Scripts\python.exe
```

### Verify the environment exists

```powershell
Test-Path .venv
```

Expected output:

```text
True
```

---

## 8. Development Tools

The project currently uses pytest and Ruff.

These are managed as development dependencies in `pyproject.toml`.

### pytest — Testing

Verify installation:

```powershell
uv run pytest --version
```

Run all tests:

```powershell
uv run pytest
```

Run only unit tests:

```powershell
uv run pytest -m unit
```

Run tests excluding slow tests:

```powershell
uv run pytest -m "not slow"
```

Available custom markers:

| Marker | Purpose |
|---|---|
| `unit` | Unit tests |
| `integration` | Integration tests |
| `system` | System-level tests |
| `slow` | Slow-running tests |
| `hpc` | HPC-related tests |

### Ruff — Linting

Check code for linting errors:

```powershell
uv run ruff check .
```

### Ruff — Formatting

Check formatting:

```powershell
uv run ruff format --check .
```

Automatically format files:

```powershell
uv run ruff format .
```

Automatically fix supported linting issues:

```powershell
uv run ruff check . --fix
```

---

## 9. Dependency Management with uv

Do not install project dependencies using regular `pip install`.

Use uv to maintain dependency consistency across the team.

### Add a runtime dependency

```powershell
uv add package-name
```

Example:

```powershell
uv add fastapi
```

### Add a development dependency

```powershell
uv add --dev package-name
```

Example:

```powershell
uv add --dev pytest
```

### Remove a dependency

```powershell
uv remove package-name
```

### Synchronize the environment

```powershell
uv sync
```

### Update the lockfile

```powershell
uv lock
```

### Check lockfile consistency

```powershell
uv lock --check
```

Whenever dependencies are added, removed, or updated, ensure that both `pyproject.toml` and `uv.lock` are included in the commit.

---

## 10. Working with the Repository

The initial repository structure is organized into modules.

```text
PreMortem-AI/
│
├── backend/
├── analysis_engine/
├── risk_engine/
├── graph_engine/
├── ml_engine/
├── ai_engine/
├── frontend/
├── data/
├── experiments/
├── docs/
│   ├── architecture/
│   ├── design/
│   └── research/
│
├── .github/
├── .gitignore
├── .python-version
├── pyproject.toml
├── uv.lock
└── README.md
```

The module responsibilities will be finalized collaboratively as the project architecture is designed.

---

## 11. Python Coding Standards

All team members are expected to follow the established coding conventions.

### Naming

| Element | Convention |
|---|---|
| Files | `snake_case` |
| Directories | `snake_case` |
| Functions | `snake_case` |
| Variables | `snake_case` |
| Classes | `PascalCase` |
| Constants | `UPPER_SNAKE_CASE` |
| Test files | `test_*.py` |

### General guidelines

- Use Python 3.12.
- Use 4-space indentation.
- Keep line length within 100 characters.
- Use type hints for function parameters and return values.
- Prefer focused functions with a single responsibility.
- Avoid duplicated code.
- Use meaningful names.
- Handle exceptions explicitly.
- Use logging instead of `print()` in application code.
- Do not hardcode API keys, credentials, or environment-specific configuration.
- Write tests for important functionality.
- Run Ruff before submitting changes.

Detailed standards are documented in:

```text
docs/design/python-coding-standards.md
```

---

## 12. Git Workflow

Work on feature branches instead of directly modifying `main`.

### Create a branch

```powershell
git checkout main
git pull origin main
git checkout -b feature/your-feature-name
```

### Before committing

Run:

```powershell
uv sync
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

### Commit your changes

```powershell
git add .
git commit -m "feat: add feature description"
```

### Push your branch

```powershell
git push -u origin feature/your-feature-name
```

### Pull Request

Create a Pull Request from your feature branch into `main`.

Changes should be reviewed before merging.

---

## 13. Important Files

| File | Purpose |
|---|---|
| `.python-version` | Specifies the project's Python version |
| `.gitignore` | Excludes local, generated, and sensitive files |
| `pyproject.toml` | Project metadata, dependencies, and tooling configuration |
| `uv.lock` | Locked dependency versions |
| `README.md` | Project information and setup guide |
| `docs/design/python-coding-standards.md` | Team coding conventions |

---

## 14. Common Commands Cheat Sheet

| Task | Command |
|---|---|
| Check uv | `uv --version` |
| Install Python | `uv python install 3.12` |
| Sync environment | `uv sync` |
| Run Python | `uv run python` |
| Run a Python file | `uv run python filename.py` |
| Add dependency | `uv add package-name` |
| Add dev dependency | `uv add --dev package-name` |
| Remove dependency | `uv remove package-name` |
| Run tests | `uv run pytest` |
| Run unit tests | `uv run pytest -m unit` |
| Lint | `uv run ruff check .` |
| Format check | `uv run ruff format --check .` |
| Format code | `uv run ruff format .` |
| Check lockfile | `uv lock --check` |

---

## 15. Development Principle

PreMortem AI is being developed as a modular, multi-agent AI system.

The architecture, agent responsibilities, workflow orchestration, AI/ML components, graph intelligence, and infrastructure will be defined collaboratively and incrementally.

Do not introduce new architectural patterns, major dependencies, or frameworks without discussing them with the team and ensuring they align with the project direction.

---

**PreMortem AI — Predict deployment risks before they become production failures.**
