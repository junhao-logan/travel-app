"""FastAPI application factory.

uvicorn --factory travelapp.main:create_app
"""

from fastapi import FastAPI

from travelapp.api import api_router
from travelapp.core.config import Settings, get_settings
from travelapp.core.errors import register_error_handlers
from travelapp.core.logging import configure_logging
from travelapp.core.request_context import RequestContextMiddleware


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)

    # The API docs list every endpoint: only outside production (security checklist).
    docs_enabled = not settings.is_production
    app = FastAPI(
        title=f"{settings.site_name} API",
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    app.add_middleware(RequestContextMiddleware)
    register_error_handlers(app)
    app.include_router(api_router)
    return app
