"""Liveness / readiness (OpenAPI health tag)."""

from datetime import datetime, timezone

from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str = Field(pattern="^(ok|degraded|unavailable)$")
    version: str | None = None
    time: datetime | None = None


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Liveness check",
    operation_id="getHealth",
)
def get_health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version="0.1.0",
        time=datetime.now(timezone.utc),
    )


@router.get(
    "/ready",
    response_model=HealthResponse,
    summary="Readiness check",
    operation_id="getReady",
)
def get_ready() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version="0.1.0",
        time=datetime.now(timezone.utc),
    )
