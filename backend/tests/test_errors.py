import io
import json

import pytest
from fastapi import FastAPI, HTTPException, status
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from travelapp.core.config import Settings
from travelapp.core.errors import AppError
from travelapp.main import create_app


class Item(BaseModel):
    name: str = Field(max_length=10)


@pytest.fixture
def routes(app: FastAPI) -> FastAPI:
    """Throwaway routes that exercise each error path."""

    @app.get("/_test/app-error")
    def app_error() -> None:
        raise AppError("PHOTO_NOT_FOUND", "Photo not found", status_code=404)

    @app.get("/_test/crash")
    def crash() -> None:
        password = "local-variable-secret"  # noqa: S105
        raise RuntimeError("secret internal detail /srv/app/db.py " + password[:0])

    @app.get("/_test/teapot")
    def teapot() -> None:
        raise HTTPException(status_code=499)

    @app.post("/_test/items")
    def create_item(item: Item) -> Item:
        return item

    return app


def test_unknown_path_returns_unified_404(client: TestClient) -> None:
    response = client.get("/does-not-exist")
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json() == {"error": {"code": "NOT_FOUND", "message": "Not found"}}
    assert response.headers["x-request-id"]


def test_wrong_method_returns_unified_405(routes: FastAPI, client: TestClient) -> None:
    response = client.delete("/_test/app-error")
    assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert response.headers["allow"] == "GET"


def test_validation_error_lists_fields_without_echoing_input(
    routes: FastAPI, client: TestClient
) -> None:
    response = client.post("/_test/items", json={"name": "much-too-long-secret-value"})
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"] == [{"field": "name", "issue": error["details"][0]["issue"]}]
    assert "much-too-long-secret-value" not in response.text


def test_invalid_json_body_is_a_validation_error(routes: FastAPI, client: TestClient) -> None:
    response = client.post(
        "/_test/items", content="{not json", headers={"content-type": "application/json"}
    )
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"] == [{"field": "body", "issue": "Invalid JSON"}]


def test_non_standard_status_code_keeps_its_status(routes: FastAPI, client: TestClient) -> None:
    response = client.get("/_test/teapot")
    assert response.status_code == 499
    assert response.json() == {"error": {"code": "HTTP_ERROR", "message": "Error"}}


def test_app_error_uses_its_code_and_status(routes: FastAPI, client: TestClient) -> None:
    response = client.get("/_test/app-error")
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json() == {"error": {"code": "PHOTO_NOT_FOUND", "message": "Photo not found"}}


def test_unexpected_error_hides_details_from_client(
    routes: FastAPI, client: TestClient, log_stream: io.StringIO
) -> None:
    response = client.get("/_test/crash")
    assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
    assert response.json() == {
        "error": {"code": "INTERNAL_ERROR", "message": "Internal server error"}
    }
    assert "secret internal detail" not in response.text
    assert "Traceback" not in response.text

    request_id = response.headers["x-request-id"]
    records = [json.loads(line) for line in log_stream.getvalue().splitlines()]
    crash = next(r for r in records if r["event"] == "unhandled_exception")
    assert crash["request_id"] == request_id
    assert crash["level"] == "error"
    assert "RuntimeError" in json.dumps(crash["exception"])
    # Local variables of the failing code (passwords, tokens) never reach the log.
    assert "local-variable-secret" not in log_stream.getvalue()
    assert '"locals"' not in log_stream.getvalue()


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_api_docs_are_hidden_in_production(settings: Settings, path: str) -> None:
    production = settings.model_copy(update={"app_env": "production"})
    with TestClient(create_app(production)) as client:
        response = client.get(path)
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_api_docs_are_available_in_development(settings: Settings) -> None:
    development = settings.model_copy(update={"app_env": "development"})
    with TestClient(create_app(development)) as client:
        assert client.get("/docs").status_code == status.HTTP_200_OK
        assert client.get("/openapi.json").status_code == status.HTTP_200_OK
