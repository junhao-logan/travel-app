import io
import json
import uuid

import pytest
from fastapi.testclient import TestClient


def test_generates_a_request_id_when_none_is_sent(client: TestClient) -> None:
    request_id = client.get("/").headers["x-request-id"]
    assert uuid.UUID(request_id)


def test_each_request_gets_a_new_id(client: TestClient) -> None:
    first = client.get("/").headers["x-request-id"]
    second = client.get("/").headers["x-request-id"]
    assert first != second


def test_reuses_a_well_formed_incoming_id(client: TestClient) -> None:
    response = client.get("/", headers={"X-Request-ID": "cf-ray-8a1b2c3d4e5f-LHR"})
    assert response.headers["x-request-id"] == "cf-ray-8a1b2c3d4e5f-LHR"


@pytest.mark.parametrize(
    "incoming",
    [
        "a" * 65,  # too long
        "abc def",  # space
        'abc"}{"level":"error',  # attempt to inject log fields
        "",
    ],
)
def test_replaces_a_malformed_incoming_id(client: TestClient, incoming: str) -> None:
    response = client.get("/", headers={"X-Request-ID": incoming})
    assert response.headers["x-request-id"] != incoming
    assert uuid.UUID(response.headers["x-request-id"])


def test_logs_and_response_share_the_request_id(
    client: TestClient, log_stream: io.StringIO
) -> None:
    response = client.get("/")
    records = [json.loads(line) for line in log_stream.getvalue().splitlines()]
    access = [r for r in records if r["event"] == "request"]
    assert [r["request_id"] for r in access] == [response.headers["x-request-id"]]
