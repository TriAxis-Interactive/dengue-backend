"""Alert models (OpenAPI v0.1.0 listAlerts stub)."""

from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel

from app.models.forecast import DistrictCode, Pagination


class AlertLevel(str, Enum):
    info = "info"
    watch = "watch"
    warning = "warning"
    critical = "critical"


class Alert(BaseModel):
    id: UUID
    level: AlertLevel
    districtCode: Optional[DistrictCode] = None
    title: str
    message: str
    relatedReportId: Optional[UUID] = None
    createdAt: datetime
    expiresAt: Optional[datetime] = None


class AlertListResponse(BaseModel):
    items: list[Alert]
    pagination: Pagination
