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


class AlertStatus(str, Enum):
    active = "active"
    acknowledged = "acknowledged"
    resolved = "resolved"


class Alert(BaseModel):
    id: UUID
    level: AlertLevel
    districtCode: Optional[DistrictCode] = None
    title: str
    message: str
    relatedReportId: Optional[UUID] = None
    createdAt: datetime
    expiresAt: Optional[datetime] = None
    status: AlertStatus = AlertStatus.active
    acknowledgedAt: Optional[datetime] = None
    resolvedAt: Optional[datetime] = None


class AlertStatusPatch(BaseModel):
    status: AlertStatus


class AlertListResponse(BaseModel):
    items: list[Alert]
    pagination: Pagination
