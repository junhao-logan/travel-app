from fastapi import APIRouter, Response, status

from travelapp.core.deps import DbSession, RedisDep, StorageDep
from travelapp.schemas.health import HealthResponse
from travelapp.services.health import check_health

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": HealthResponse}},
)
async def health(
    response: Response, session: DbSession, redis: RedisDep, storage: StorageDep
) -> HealthResponse:
    """Reachability of the database, Redis and object storage. 503 if any is down.

    No login: monitors and load balancers call it. A status report rather than
    an error, so the 503 body keeps this shape (docs/architecture.md section 7).
    """
    result = await check_health(session, redis, storage)
    if result.status != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result
