"""Long-lived connections shared by all requests: created at startup, closed at shutdown."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from travelapp.core.config import Settings
from travelapp.core.db import create_engine, create_session_factory
from travelapp.core.logging import get_logger
from travelapp.core.redis import create_redis
from travelapp.core.storage import Storage, create_storage

log = get_logger(__name__)


@dataclass
class Resources:
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    redis: Redis
    storage: Storage
    closed: bool = field(default=False, init=False)

    async def close(self) -> None:
        """Close everything, even if one of them fails (logged, not raised)."""
        closers: list[tuple[str, Callable[[], Awaitable[None] | None]]] = [
            ("database", self.engine.dispose),
            ("redis", self.redis.aclose),
            ("storage", self.storage.close),
        ]
        for name, close in closers:
            try:
                result = close()
                if result is not None:
                    await result
            except Exception as exc:
                log.warning("resource_close_failed", resource=name, error_type=type(exc).__name__)
        self.closed = True


def create_resources(settings: Settings) -> Resources:
    """Nothing connects here: pools and clients connect on first use."""
    engine = create_engine(settings)
    return Resources(
        engine=engine,
        session_factory=create_session_factory(engine),
        redis=create_redis(settings),
        storage=create_storage(settings),
    )
