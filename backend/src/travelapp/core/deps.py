"""Dependency injection entry points: what endpoints ask FastAPI for.

    async def endpoint(session: DbSession, settings: SettingsDep) -> ...

Everything comes from the app being served (`create_app(settings)` and the
resources its lifespan created), never from module globals, so tests can pass
their own settings or replace any of these with `app.dependency_overrides`.

All are `async def` although they do not await: FastAPI runs plain `def`
dependencies in its shared thread pool, which slow storage calls also use.
"""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from travelapp.core.config import Settings
from travelapp.core.resources import Resources
from travelapp.core.storage import Storage


async def get_request_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


async def get_resources(request: Request) -> Resources:
    resources: Resources = request.app.state.resources
    return resources


async def get_db(
    resources: Annotated[Resources, Depends(get_resources)],
) -> AsyncIterator[AsyncSession]:
    """One session per request, closed (connection back to the pool) afterwards."""
    async with resources.session_factory() as session:
        yield session


async def get_redis(resources: Annotated[Resources, Depends(get_resources)]) -> Redis:
    return resources.redis


async def get_storage(resources: Annotated[Resources, Depends(get_resources)]) -> Storage:
    return resources.storage


SettingsDep = Annotated[Settings, Depends(get_request_settings)]
DbSession = Annotated[AsyncSession, Depends(get_db)]
RedisDep = Annotated[Redis, Depends(get_redis)]
StorageDep = Annotated[Storage, Depends(get_storage)]
