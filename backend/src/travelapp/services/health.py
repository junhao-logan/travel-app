"""Checks that the API can reach every dependency it needs.

All checks run at the same time, each with its own timeout, so one hanging
dependency neither blocks the others nor the response. Why a check failed
goes to the log (exception type only); the response says just "error".
"""

import asyncio
from collections.abc import Awaitable

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from travelapp.core.logging import get_logger
from travelapp.core.storage import Storage
from travelapp.repositories import health as health_repository
from travelapp.schemas.health import CheckStatus, HealthChecks, HealthResponse

CHECK_TIMEOUT_SECONDS = 3.0

log = get_logger(__name__)


async def _run(name: str, check: Awaitable[object]) -> CheckStatus:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            await check
    except Exception as exc:
        # Type only: messages can contain hosts, usernames or passwords.
        log.warning("health_check_failed", check=name, error_type=type(exc).__name__)
        return "error"
    return "ok"


async def check_health(session: AsyncSession, redis: Redis, storage: Storage) -> HealthResponse:
    database, redis_status, storage_status = await asyncio.gather(
        _run("database", health_repository.ping(session)),
        _run("redis", redis.ping()),
        _run("storage", storage.check_bucket()),
    )
    checks = HealthChecks(database=database, redis=redis_status, storage=storage_status)
    healthy = all(value == "ok" for value in checks.model_dump().values())
    return HealthResponse(status="ok" if healthy else "error", checks=checks)
