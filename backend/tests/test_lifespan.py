"""Connection pools are created at startup and released at shutdown."""

import asyncio
import io
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncEngine

from travelapp.core.config import Settings
from travelapp.core.deps import SettingsDep
from travelapp.core.resources import Resources
from travelapp.main import create_app


def test_resources_exist_only_while_the_app_runs(app: FastAPI) -> None:
    assert not hasattr(app.state, "resources")
    with TestClient(app):
        resources = app.state.resources
        assert isinstance(resources, Resources)
    assert resources.closed


def test_endpoints_receive_the_settings_passed_to_create_app(settings: Settings) -> None:
    app = create_app(settings)
    seen: list[Settings] = []

    @app.get("/_settings_probe")
    def probe(request_settings: SettingsDep) -> dict[str, str]:
        seen.append(request_settings)
        return {}

    with TestClient(app) as client:
        client.get("/_settings_probe")
    assert len(seen) == 1
    assert seen[0] is settings


def test_closing_continues_after_one_resource_fails(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch, log_stream: io.StringIO
) -> None:
    closed: list[str] = []

    class BrokenEngine:
        async def dispose(self) -> None:
            raise RuntimeError("boom")

    with TestClient(app):
        resources = app.state.resources
        real_engine = resources.engine
        real_storage_close = resources.storage.close
        real_redis_close = resources.redis.aclose

        async def redis_close() -> None:
            closed.append("redis")
            await real_redis_close()

        def storage_close() -> None:
            closed.append("storage")
            real_storage_close()

        monkeypatch.setattr(resources, "engine", BrokenEngine())
        monkeypatch.setattr(resources.redis, "aclose", redis_close)
        monkeypatch.setattr(resources.storage, "close", storage_close)
    assert closed == ["redis", "storage"]
    assert resources.closed
    events = [json.loads(line) for line in log_stream.getvalue().splitlines()]
    failures = [e for e in events if e["event"] == "resource_close_failed"]
    assert [(e["resource"], e["error_type"]) for e in failures] == [("database", "RuntimeError")]
    await_dispose(real_engine)


def await_dispose(engine: AsyncEngine) -> None:
    asyncio.run(engine.dispose())
