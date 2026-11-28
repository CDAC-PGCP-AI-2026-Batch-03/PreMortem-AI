# PreMortem AI — Python Coding Standards

## 1. General
- Use Python 3.12.
- Follow PEP 8 conventions, enforced through Ruff.
- Use 4-space indentation.
- Maximum line length: 100 characters.
- Use double quotes for strings by default.

## 2. Naming
- Files and directories: snake_case.
- Functions and variables: snake_case.
- Classes: PascalCase.
- Constants: UPPER_SNAKE_CASE.
- Test files: test_*.py.

## 3. Type Safety
- Add type hints to function parameters and return values.
- Use appropriate types instead of unnecessarily using Any.
- Use Pydantic for data validation at application boundaries where appropriate.

## 4. Functions and Classes
- Keep functions focused on one responsibility.
- Avoid unnecessarily large functions.
- Use classes when they provide meaningful structure or behavior.
- Avoid unnecessary abstraction.

## 5. Error Handling
- Handle expected exceptions explicitly.
- Do not silently swallow exceptions.
- Use meaningful error messages.
- Avoid exposing internal errors, credentials, or sensitive data.

## 6. Logging
- Use Python logging for application events.
- Avoid print statements in application code.
- Do not log secrets, tokens, or sensitive information.

## 7. Configuration and Secrets
- Do not hardcode API keys, credentials, or environment-specific settings.
- Store local secrets in environment variables.
- Use .env files locally and never commit them.

## 8. Testing
- Use pytest.
- Write unit tests for core logic.
- Add integration tests for interactions between modules.
- Mark slow or environment-dependent tests appropriately.
- Keep tests deterministic whenever possible.

## 9. Code Quality
- Run Ruff linting and formatting before submitting changes.
- Avoid duplicated code.
- Prefer readable code over clever code.
- Keep business logic separate from API routes and infrastructure.

## 10. Git Workflow
- Use feature branches.
- Submit changes through Pull Requests.
- Keep commits focused and descriptive.
- Do not commit virtual environments, secrets, datasets, model artifacts, or generated files.
