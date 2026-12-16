"""Liveness / readiness (OpenAPI health tag)."""

from datetime import datetime, timezone

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.services.s3_storage import PhotoStorageError, check_s3_ready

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
def get_ready():
    cfg = get_settings()
    try:
        check_s3_ready(cfg)
    except PhotoStorageError:
        body = HealthResponse(
            status="unavailable",
            version="0.1.0",
            time=datetime.now(timezone.utc),
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=body.model_dump(mode="json"),
        )
    return HealthResponse(
        status="ok",
        version="0.1.0",
        time=datetime.now(timezone.utc),
    )
