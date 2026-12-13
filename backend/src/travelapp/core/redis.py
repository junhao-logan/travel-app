"""Async Redis client (redis-py's asyncio API) for sessions (ADR-0004) and checks.

Celery talks to Redis through its own connection; this client is for the API.
"""

from redis.asyncio import Redis

from travelapp.core.config import Settings

TIMEOUT_SECONDS = 2


def create_redis(settings: Settings) -> Redis:
    """A pooled client. Created once at startup; connects lazily on first command."""
    return Redis.from_url(
        settings.redis_url.get_secret_value(),
        socket_connect_timeout=TIMEOUT_SECONDS,
        socket_timeout=TIMEOUT_SECONDS,
    )
