"""Shared test fixtures.

Tests never read a developer's `.env`: the environment below is set before any
`travelapp` module is imported, so importing modules that read settings at
import time (the Celery app) is deterministic.
"""

import io
import os
from collections.abc import Callable, Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

TEST_ENV = {
    "APP_ENV": "test",
    "LOG_LEVEL": "INFO",
    "SITE_NAME": "TravelApp",
    "DATABASE_URL": "postgresql://travelapp:test_password@localhost:5432/travelapp_test",
    "REDIS_URL": "redis://:test_password@localhost:6379/0",
    "S3_ENDPOINT_URL": "http://localhost:8333",
    "S3_REGION": "us-east-1",
    "S3_ACCESS_KEY_ID": "travelapp",
    "S3_SECRET_ACCESS_KEY": "test_password",
    "S3_BUCKET": "travelapp-test",
}
os.environ.update(TEST_ENV)

from travelapp.core.config import Settings  # noqa: E402
from travelapp.core.logging import configure_logging  # noqa: E402
from travelapp.main import create_app  # noqa: E402


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    """Override environment variables for one test (restored afterwards)."""

    def _set(**values: str | None) -> None:
        for key, value in values.items():
            if value is None:
                monkeypatch.delenv(key, raising=False)
            else:
                monkeypatch.setenv(key, value)

    return _set


@pytest.fixture
def settings() -> Settings:
    return Settings()


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def log_stream(app: FastAPI, settings: Settings) -> io.StringIO:
    """Collects everything the app logs, as rendered output lines."""
    stream = io.StringIO()
    configure_logging(settings, stream=stream)
    return stream


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
