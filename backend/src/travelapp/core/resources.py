"""Long-lived connections shared by all requests: created at startup, closed at shutdown."""

from dataclasses import dataclass, field

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from travelapp.core.config import Settings
from travelapp.core.db import create_engine, create_session_factory
from travelapp.core.redis import create_redis
from travelapp.core.storage import Storage, create_storage


@dataclass
class Resources:
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    redis: Redis
    storage: Storage
    closed: bool = field(default=False, init=False)

    async def close(self) -> None:
        await self.engine.dispose()
        await self.redis.aclose()
        self.storage.close()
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
