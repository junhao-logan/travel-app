from typing import Literal

from pydantic import BaseModel

CheckStatus = Literal["ok", "error"]


class HealthChecks(BaseModel):
    database: CheckStatus
    redis: CheckStatus
    storage: CheckStatus


class HealthResponse(BaseModel):
    """Status report for monitoring: which dependency is down, never why."""

    status: CheckStatus
    checks: HealthChecks
