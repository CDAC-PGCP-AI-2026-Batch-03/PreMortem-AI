# GitHub Webhook Integration

## 1. Overview

This document describes the GitHub webhook integration implemented for **PreMortem AI**. The work was assigned to one member of a five-person project team as an individual contribution to the shared backend.

The objective was to let PreMortem AI receive Pull Request (PR) events from GitHub securely, validate and normalize those events, record each delivery in PostgreSQL, and prevent the same GitHub delivery from being registered more than once.

The integration currently receives and records supported PR events. It does **not** yet perform downstream code analysis or risk prediction.

## 2. Scope and supported events

The webhook endpoint is:

```text
POST /api/v1/webhooks/github
```

The implementation supports the GitHub `pull_request` event for these actions:

- `opened`
- `synchronize`
- `reopened`

Unsupported event types and unsupported PR actions are safely ignored. The normalized event contains the delivery ID, event type, action, repository ID, PR number, sender login, and optional GitHub App installation ID.

## 3. What, why, and how

### 3.1 GitHub signature verification

**What we implemented**

A service that verifies GitHub's `X-Hub-Signature-256` request header using HMAC-SHA256.

**Why it is needed**

The webhook URL is reachable over the internet. The backend must not trust arbitrary requests sent to it. Signature verification checks that the request body was signed using the shared webhook secret configured in GitHub and the backend. It also detects changes to the signed body.

**How it works**

1. The endpoint reads the original raw request body.
2. It reads the `X-Hub-Signature-256` header.
3. The service calculates the expected HMAC-SHA256 signature using the configured secret and raw body.
4. It compares the expected and supplied signatures using `hmac.compare_digest`, a constant-time comparison function.
5. Missing secrets, missing signatures, malformed signatures, and invalid signatures are rejected.

The raw body is used because GitHub signs the original bytes. Parsing and serializing JSON again could change its byte representation.

**Implementation files**

- `app/services/github_signature.py`
- `tests/test_github_signature.py`

The secret is supplied through the `GITHUB_WEBHOOK_SECRET` environment variable (configured locally in `.env`). The actual secret must never be committed, logged, or included in documentation.

### 3.2 Payload validation and normalization

**What we implemented**

Pydantic schemas for the required parts of a GitHub Pull Request payload, plus a service that converts a GitHub payload into a smaller internal event contract.

**Why it is needed**

External webhook payloads can be large and may contain fields that PreMortem AI does not need. Validation catches malformed or incomplete data. Normalization gives the rest of the application a consistent structure without requiring it to depend on GitHub's full payload format.

**How it works**

The schemas validate fields such as:

- Repository ID: positive integer.
- Pull Request number: positive integer.
- Sender login: non-empty string.
- Action: required action value.
- Installation ID: optional positive integer.

The normalization service accepts only the supported actions (`opened`, `synchronize`, and `reopened`) and creates a `GitHubPullRequestEvent` containing:

- `delivery_id`
- `event_type`
- `action`
- `repository_id`
- `pr_number`
- `sender`
- `installation_id` (optional)

Unsupported actions return no normalized event and are ignored by the endpoint.

**Implementation files**

- `app/schemas/github_webhook.py`
- `app/services/github_webhook.py`
- The schema and normalization tests under `tests/`

### 3.3 FastAPI webhook endpoint

**What we implemented**

A FastAPI route at `POST /api/v1/webhooks/github`, registered with the application's central API router.

**Why it is needed**

GitHub needs a publicly reachable HTTP endpoint to deliver webhook events. The route is the entry point that coordinates verification, validation, normalization, delivery registration, and the HTTP response.

**How it works**

The endpoint follows this sequence:

1. Read the raw request body and relevant GitHub headers.
2. Verify the HMAC signature.
3. Require the GitHub event type and delivery ID headers.
4. Ignore unsupported event types safely.
5. Parse the JSON body; malformed JSON is rejected.
6. Validate the payload with Pydantic; invalid payloads are rejected.
7. Normalize supported Pull Request actions; unsupported actions are ignored.
8. Register a supported delivery in PostgreSQL.
9. Return an accepted or duplicate response.

The endpoint keeps the request path lightweight. It does not run code analysis or risk prediction during webhook receipt.

Synchronous SQLAlchemy database work is executed through Starlette's `run_in_threadpool` so that it does not directly block the asynchronous FastAPI event loop.

**Implementation files**

- `app/api/routes/webhooks.py`
- `app/api/router.py`

### 3.4 Database model and Alembic migration

**What we implemented**

A SQLAlchemy model named `WebhookDelivery` and an Alembic migration that creates the `webhook_deliveries` table.

**Why it is needed**

The backend needs a persistent record of deliveries so that it can identify events it has already received. A database primary key provides a durable uniqueness constraint for GitHub delivery IDs.

**How it works**

The table stores:

| Column | Purpose |
|---|---|
| `delivery_id` | GitHub delivery identifier; primary key |
| `event_type` | GitHub event type |
| `action` | Pull Request action |
| `repository_id` | GitHub repository ID |
| `pr_number` | Pull Request number |
| `sender` | Sender's GitHub login |
| `installation_id` | Optional GitHub App installation ID |
| `status` | Initial delivery status, `received` |
| `received_at` | Database timestamp for receipt |

The model is exported from `app/db/models/__init__.py` and imported by `migrations/env.py` so Alembic can include it in migration metadata.

The migration created for this work is:

```text
403fcc55d498_add_webhook_deliveries_table.py
```

Its revision is `403fcc55d498`, with the previous revision `0001`.

**Implementation files**

- `app/db/models/webhook_delivery.py`
- `app/db/models/__init__.py`
- `migrations/env.py`
- `migrations/versions/403fcc55d498_add_webhook_deliveries_table.py`

### 3.5 Duplicate delivery detection

**What we implemented**

A database service that registers a delivery once and reports whether it was new or already present.

**Why it is needed**

Webhook providers may retry deliveries, and operators can manually redeliver an event. Without deduplication, the same delivery could be recorded or acted upon repeatedly.

**How it works**

The service uses PostgreSQL's atomic insert operation:

```python
insert(WebhookDelivery) \
    .values(...) \
    .on_conflict_do_nothing(
        index_elements=[WebhookDelivery.delivery_id]
    ) \
    .returning(WebhookDelivery.delivery_id)
```

- If the ID is new, PostgreSQL inserts the row and returns the ID. The service returns `True`.
- If the ID already exists, PostgreSQL does nothing and returns no ID. The service returns `False`.

This is safer than a separate `SELECT` followed by `INSERT`, because the database handles simultaneous attempts against the unique key atomically.

The endpoint responds with:

- New delivery: `{"status": "accepted", "delivery_id": "..."}`
- Duplicate delivery: `{"status": "duplicate", "reason": "duplicate_delivery", "delivery_id": "..."}`

Both successful handling paths return HTTP 200.

**Implementation files**

- `app/services/github_delivery.py`
- `tests/test_github_delivery.py`
- `tests/test_github_webhook_endpoint.py`

### 3.6 Ruff linting and formatting

**What we did**

Ran Ruff lint checks and formatting checks across the repository.

**Why it is needed**

Linting catches common code-quality problems, while formatting checks keep the codebase consistent with the team's Python style. These checks reduce avoidable review issues and help keep the contribution consistent with existing project conventions.

**Commands used**

```powershell
uv run ruff check .
uv run ruff format --check .
```

Both checks passed after the implementation was complete.

### 3.7 End-to-end GitHub webhook testing

**What we tested**

We tested a real GitHub Pull Request webhook delivery from the `ecommerce-order-service` demo repository to the locally running PreMortem AI backend.

**Why it is needed**

Unit tests verify individual functions, but an end-to-end test verifies that the external GitHub service, public HTTPS route, FastAPI endpoint, signature verification, payload processing, and PostgreSQL registration work together.

**How we tested it**

1. Configured `GITHUB_WEBHOOK_SECRET` in the local `.env` file and entered the same value in the GitHub webhook settings. The secret value was not shared or committed.
2. Started the backend:

   ```powershell
   uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

3. Verified the local API documentation at `http://127.0.0.1:8000/docs`.
4. Started a Cloudflare Quick Tunnel to forward public HTTPS requests to the local server:

   ```powershell
   & "C:\Program Files (x86)\cloudflared\cloudflared.exe" tunnel --url http://localhost:8000
   ```

5. Verified that the temporary public HTTPS URL could open the FastAPI documentation.
6. Added a webhook to the demo repository, using the public URL followed by `/api/v1/webhooks/github`, JSON content type, the shared secret, SSL verification, and the Pull requests event.
7. Created a harmless test branch and opened a Pull Request. GitHub sent a `pull_request` event with action `opened`.
8. Confirmed that GitHub received HTTP 200 and that the backend accepted and registered the delivery.
9. Used GitHub's **Redeliver** action on the same delivery. The backend recognized the same delivery ID and returned a duplicate response with HTTP 200.

**Observed result**

| Test | Result |
|---|---|
| Public tunnel reached the local FastAPI application | Passed |
| Real Pull Request `opened` event delivered | Passed; HTTP 200 |
| Valid signature accepted | Passed |
| Payload validated and normalized | Passed |
| Delivery registered in PostgreSQL | Passed |
| Same delivery redelivered | Passed; duplicate response with HTTP 200 |

The Cloudflare Quick Tunnel URL is temporary and should not be treated as a permanent deployment URL. Both the backend and tunnel processes must remain running during this style of local test.

## 4. Automated and manual verification results

The final checks recorded during this implementation were:

| Check | Result |
|---|---|
| `uv run pytest -v` | 125 passed, 4 skipped, 0 failed |
| `uv run ruff check .` | Passed |
| `uv run ruff format --check .` | Passed |
| `uv run alembic heads` | `403fcc55d498 (head)` |
| PostgreSQL duplicate registration check | First registration `True`; second registration `False` |

The four skipped automated tests were PostgreSQL integration tests requiring `PREMORTEM_TEST_DATABASE_URL`. A separate manual check against the configured PostgreSQL database verified sequential new/duplicate registration and cleaned up its test record.