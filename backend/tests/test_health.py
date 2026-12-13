"""GET /health with fake dependencies (no real services needed).

The real Postgres / Redis / S3 path is checked against Docker Compose
(see the PR description); a test database arrives with the M0 test-infra item.
"""

import asyncio
import io
import json
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from travelapp.core import deps
from travelapp.services import health as health_service

# A fake error message that must never reach the response or the log.
SECRET_DETAIL = "connection to postgres:5432 failed for user travelapp password=hunter2"  # noqa: S105


class FakeSession:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.statements: list[str] = []

    async def execute(self, statement: Any) -> None:
        self.statements.append(str(statement))
        if self.error:
            raise self.error


class FakeRedis:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error

    async def ping(self) -> bool:
        if self.error:
            raise self.error
        return True


class FakeStorage:
    def __init__(self, error: Exception | None = None, delay: float = 0) -> None:
        self.error = error
        self.delay = delay

    async def check_bucket(self) -> None:
        await asyncio.sleep(self.delay)
        if self.error:
            raise self.error


def use_fakes(
    app: FastAPI,
    session: FakeSession | None = None,
    redis: FakeRedis | None = None,
    storage: FakeStorage | None = None,
) -> None:
    fake_session = session or FakeSession()

    async def fake_db() -> Any:
        yield fake_session

    app.dependency_overrides[deps.get_db] = fake_db
    app.dependency_overrides[deps.get_redis] = lambda: redis or FakeRedis()
    app.dependency_overrides[deps.get_storage] = lambda: storage or FakeStorage()


def test_all_dependencies_up_returns_200(app: FastAPI, client: TestClient) -> None:
    session = FakeSession()
    use_fakes(app, session=session)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"database": "ok", "redis": "ok", "storage": "ok"},
    }
    assert session.statements == ["SELECT 1"]


@pytest.mark.parametrize(
    ("failing", "overrides"),
    [
        ("database", {"session": FakeSession(OSError(SECRET_DETAIL))}),
        ("redis", {"redis": FakeRedis(ConnectionError(SECRET_DETAIL))}),
        ("storage", {"storage": FakeStorage(RuntimeError(SECRET_DETAIL))}),
    ],
)
def test_one_dependency_down_returns_503_naming_it(
    app: FastAPI, client: TestClient, failing: str, overrides: dict[str, Any]
) -> None:
    use_fakes(app, **overrides)
    response = client.get("/health")
    assert response.status_code == 503
    expected = {"database": "ok", "redis": "ok", "storage": "ok", failing: "error"}
    assert response.json() == {"status": "error", "checks": expected}
    # The reason stays in the logs; the public response carries no detail.
    assert "hunter2" not in response.text
    assert "postgres:5432" not in response.text


def test_all_dependencies_down_reports_each(app: FastAPI, client: TestClient) -> None:
    use_fakes(
        app,
        session=FakeSession(OSError()),
        redis=FakeRedis(ConnectionError()),
        storage=FakeStorage(RuntimeError()),
    )
    response = client.get("/health")
    assert response.status_code == 503
    assert set(response.json()["checks"].values()) == {"error"}


def test_a_hanging_dependency_times_out(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(health_service, "CHECK_TIMEOUT_SECONDS", 0.05)
    use_fakes(app, storage=FakeStorage(delay=5))
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["checks"]["storage"] == "error"


def test_failure_is_logged_with_type_but_without_detail(
    app: FastAPI, client: TestClient, log_stream: io.StringIO
) -> None:
    use_fakes(app, redis=FakeRedis(ConnectionError(SECRET_DETAIL)))
    client.get("/health")
    events = [json.loads(line) for line in log_stream.getvalue().splitlines()]
    failures = [e for e in events if e["event"] == "health_check_failed"]
    assert len(failures) == 1
    assert failures[0]["check"] == "redis"
    assert failures[0]["error_type"] == "ConnectionError"
    assert "request_id" in failures[0]
    assert "hunter2" not in log_stream.getvalue()


def test_health_needs_no_login_and_rejects_other_methods(app: FastAPI, client: TestClient) -> None:
    use_fakes(app)
    assert client.post("/health").status_code == 405
