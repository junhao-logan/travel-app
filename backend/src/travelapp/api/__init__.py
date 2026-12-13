"""HTTP layer: parse requests, call services, return schemas. No business logic,
no database access (docs/architecture.md section 2).

Each module adds its router here, e.g. `api_router.include_router(users.router)`.
"""

from fastapi import APIRouter

from travelapp.api import health

api_router = APIRouter()
api_router.include_router(health.router)
