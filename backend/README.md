# backend

Python 3.12 + FastAPI API server **and** Celery worker/beat (ADR-0003). They share one
codebase and one Docker image, started with different commands (API, worker, beat),
so the worker reuses the same `services/` and `repositories/` as the API.
(One image for all three was decided in the M0 directory-structure plan, not in an ADR.)

## Commands

Dependencies are managed with [uv](https://docs.astral.sh/uv/) (ADR-0011). Run these from `backend/`:

| What | Command |
|---|---|
| Install (creates `.venv`) | `uv sync` |
| Tests | `uv run pytest` |
| Lint + format check | `uv run ruff check . && uv run ruff format --check .` |
| Type check (strict) | `uv run mypy` |
| Add a dependency (needs an accepted ADR first) | `uv add <package>` |

The whole stack (API on http://127.0.0.1:8000, worker, beat, postgres, redis, s3) runs with
`docker compose up -d` from the repository root; see the root README.
API docs: http://127.0.0.1:8000/docs (disabled when `APP_ENV=production`).

## Layout

The Python package uses the code name `travelapp` (ADR-0009) and the **src layout**,
so tests always import the installed package, i.e. the same code that ships in the image.

```
backend/
├── src/travelapp/
│   ├── main.py        create_app(): the FastAPI application factory
│   ├── api/           request parsing and responses only
│   ├── services/      business logic and permission checks
│   ├── repositories/  the only place that queries the database
│   ├── models/        SQLAlchemy ORM models
│   ├── schemas/       Pydantic request/response models
│   ├── core/          config.py (settings), logging.py (structlog, ADR-0012),
│   │                  errors.py (AppError + unified error format),
│   │                  request_context.py (request_id, access log, 500 handler);
│   │                  later: security, storage.py, email.py
│   └── workers/       celery_app.py and Celery tasks
├── tests/
├── Dockerfile         one image: API (default command), worker, beat
└── migrations/        Alembic (M0 "Alembic" item)
```

Layering rules: [`docs/architecture.md`](../docs/architecture.md) section 2.
Conventions (errors, logging, request_id, config): section 7.

## Raising errors

Services raise `AppError`; the API turns it into the unified format:

```python
from travelapp.core.errors import AppError

raise AppError("PHOTO_NOT_FOUND", "Photo not found", status_code=404)
# -> 404 {"error": {"code": "PHOTO_NOT_FOUND", "message": "Photo not found"}}
```

## Logging

```python
from travelapp.core.logging import get_logger

log = get_logger(__name__)
log.info("upload_started", photo_id=str(photo.id))  # request_id is added automatically
```

Never log passwords, tokens, email addresses or IPs.
