"""FastAPI application factory.

uvicorn --factory travelapp.main:create_app
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from travelapp.api import api_router
from travelapp.core.config import Settings, get_settings
from travelapp.core.errors import register_error_handlers
from travelapp.core.logging import configure_logging
from travelapp.core.request_context import RequestContextMiddleware
from travelapp.core.resources import create_resources


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)

    # The API docs list every endpoint: only outside production (security checklist).
    docs_enabled = not settings.is_production

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Connection pools live as long as the process, shared by all requests.
        app.state.resources = create_resources(settings)
        try:
            yield
        finally:
            resources = app.state.resources
            del app.state.resources
            await resources.close()

    app = FastAPI(
        lifespan=lifespan,
        title=f"{settings.site_name} API",
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    # Read by endpoints through core/deps.py, so tests can pass their own settings.
    app.state.settings = settings
    app.add_middleware(RequestContextMiddleware)
    register_error_handlers(app)
    app.include_router(api_router)
    return app
