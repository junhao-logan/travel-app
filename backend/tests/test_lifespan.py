"""Connection pools are created at startup and released at shutdown."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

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
