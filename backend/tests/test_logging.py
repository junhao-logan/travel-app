import io
import json
import logging
from typing import Any

from fastapi.testclient import TestClient

from travelapp.core.config import Settings
from travelapp.core.logging import configure_logging, get_logger


def records(stream: io.StringIO) -> list[dict[str, Any]]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_access_log_is_one_json_line_per_request(
    client: TestClient, log_stream: io.StringIO
) -> None:
    client.get("/missing?token=abc123")
    (access,) = [r for r in records(log_stream) if r["event"] == "request"]
    assert access["method"] == "GET"
    assert access["path"] == "/missing"
    assert access["status"] == 404
    assert isinstance(access["duration_ms"], float)
    assert access["level"] == "info"
    assert access["timestamp"].endswith("Z")
    # Query strings can carry tokens; client IPs are personal data.
    # (The test client's own "httpx" log line is not ours and is ignored.)
    ours = [r for r in records(log_stream) if r["logger"] != "httpx"]
    assert "abc123" not in json.dumps(ours)
    assert "client" not in access
    assert "ip" not in access


def test_app_logger_writes_json_with_fields(settings: Settings) -> None:
    stream = io.StringIO()
    configure_logging(settings, stream=stream)
    get_logger("travelapp.test").info("upload_started", photo_id="p1")
    (record,) = records(stream)
    assert record["event"] == "upload_started"
    assert record["photo_id"] == "p1"
    assert record["logger"] == "travelapp.test"


def test_third_party_stdlib_logs_are_json_too(settings: Settings) -> None:
    stream = io.StringIO()
    configure_logging(settings, stream=stream)
    logging.getLogger("uvicorn.error").warning("server %s", "starting")
    (record,) = records(stream)
    assert record["event"] == "server starting"
    assert record["level"] == "warning"


def test_log_level_filters_lower_levels(settings: Settings) -> None:
    stream = io.StringIO()
    configure_logging(settings.model_copy(update={"log_level": "WARNING"}), stream=stream)
    get_logger("travelapp.test").info("hidden")
    get_logger("travelapp.test").warning("shown")
    assert [r["event"] for r in records(stream)] == ["shown"]


def test_uvicorn_access_log_is_silenced(settings: Settings) -> None:
    stream = io.StringIO()
    configure_logging(settings, stream=stream)
    logging.getLogger("uvicorn.access").info('127.0.0.1:5000 - "GET / HTTP/1.1" 200')
    assert stream.getvalue() == ""


def test_development_uses_readable_output(settings: Settings) -> None:
    stream = io.StringIO()
    configure_logging(settings.model_copy(update={"app_env": "development"}), stream=stream)
    get_logger("travelapp.test").info("hello", photo_id="p1")
    line = stream.getvalue()
    assert "hello" in line
    assert "photo_id" in line
    assert not line.lstrip().startswith("{")


def test_development_exceptions_never_show_local_variables(settings: Settings) -> None:
    stream = io.StringIO()
    configure_logging(settings.model_copy(update={"app_env": "development"}), stream=stream)
    try:
        token = "local-variable-secret"  # noqa: S105
        raise ValueError("boom" + token[:0])
    except ValueError:
        get_logger("travelapp.test").exception("failed")
    assert "ValueError" in stream.getvalue()
    assert "local-variable-secret" not in stream.getvalue()
