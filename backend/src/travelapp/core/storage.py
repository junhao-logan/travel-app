"""Object storage behind one thin wrapper (ADR-0005): SeaweedFS locally, R2 in production.

Business code calls `Storage`, never boto3, so the provider can change here
alone. boto3 is synchronous: every call runs in a worker thread
(FastAPI's `run_in_threadpool`) so it never blocks the async event loop (ADR-0013).
"""

from typing import Any

import boto3
from botocore.config import Config
from fastapi.concurrency import run_in_threadpool

from travelapp.core.config import Settings

TIMEOUT_SECONDS = 2


class Storage:
    def __init__(self, client: Any, bucket: str) -> None:
        self._client = client  # boto3 S3 client (untyped)
        self.bucket = bucket

    async def check_bucket(self) -> None:
        """Raise if the bucket cannot be reached. Reads and writes nothing."""
        await run_in_threadpool(self._client.head_bucket, Bucket=self.bucket)

    def close(self) -> None:
        self._client.close()


def create_storage(settings: Settings) -> Storage:
    client = boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key_id,
        aws_secret_access_key=settings.s3_secret_access_key.get_secret_value(),
        config=Config(
            connect_timeout=TIMEOUT_SECONDS,
            read_timeout=TIMEOUT_SECONDS,
            # No automatic retries: a failing check should fail fast.
            retries={"max_attempts": 1, "mode": "standard"},
        ),
    )
    return Storage(client, settings.s3_bucket)
