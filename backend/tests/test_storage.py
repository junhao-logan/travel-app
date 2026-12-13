from typing import Any

import pytest

from travelapp.core.config import Settings
from travelapp.core.storage import Storage, create_storage


class FakeS3Client:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def head_bucket(self, **kwargs: Any) -> None:
        self.calls.append(kwargs)
        if self.error:
            raise self.error


@pytest.mark.anyio
async def test_check_bucket_asks_for_the_configured_bucket() -> None:
    client = FakeS3Client()
    await Storage(client, "travelapp-media").check_bucket()
    assert client.calls == [{"Bucket": "travelapp-media"}]


@pytest.mark.anyio
async def test_check_bucket_raises_when_the_bucket_is_unreachable() -> None:
    with pytest.raises(ConnectionError):
        await Storage(FakeS3Client(ConnectionError()), "travelapp-media").check_bucket()


def test_create_storage_uses_the_configured_endpoint_and_bucket(settings: Settings) -> None:
    storage = create_storage(settings)
    assert storage.bucket == "travelapp-test"
    assert storage._client.meta.endpoint_url == "http://localhost:8333"
    storage.close()


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
