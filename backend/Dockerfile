# syntax=docker/dockerfile:1
# One image for the API, the Celery worker and Celery beat (M0 directory plan);
# compose.yaml picks the command. Config comes only from environment variables,
# so the same image runs locally, on the VPS, on Render or on AWS (ADR-0007).

# ---- build: install locked dependencies into a virtualenv ----------------------
FROM python:3.12-slim AS build

# uv pinned (ADR-0011: 0.x, commands can change between versions).
RUN pip install --no-cache-dir --disable-pip-version-check uv==0.13.15

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv

# Dependencies first, so editing source code doesn't re-download them.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

# ---- runtime: only the virtualenv, no build tools ------------------------------
FROM python:3.12-slim AS runtime

# Run as an unprivileged user, not root.
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home app

WORKDIR /app
COPY --from=build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

USER app
EXPOSE 8000

# API by default. Worker and beat override the command (see compose.yaml).
# --no-access-log: uvicorn's access log records client IPs; our middleware
# logs each request instead (core/request_context.py).
CMD ["uvicorn", "--factory", "travelapp.main:create_app", \
     "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
