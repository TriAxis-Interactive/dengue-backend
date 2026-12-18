"""Citizen report models (OpenAPI v0.1.0 subset for create/get + CNN)."""

from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.cnn import CnnAnalysis
from app.models.forecast import DistrictCode, Pagination
from app.models.hitl import CnnLabelReview


class ReportStatus(str, Enum):
    submitted = "submitted"
    queued = "queued"
    analyzing = "analyzing"
    analyzed = "analyzed"
    rejected = "rejected"
    closed = "closed"


class GeoPoint(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracyMeters: Optional[float] = Field(default=None, ge=0)


class Report(BaseModel):
    id: UUID
    status: ReportStatus
    districtCode: Optional[DistrictCode] = None
    location: GeoPoint
    notes: Optional[str] = None
    photoUrl: Optional[str] = None
    capturedAt: Optional[datetime] = None
    createdAt: datetime
    updatedAt: datetime
    cnn: Optional[CnnAnalysis] = None
    needsReview: bool = False
    cnnReview: Optional[CnnLabelReview] = None


class ReportListResponse(BaseModel):
    items: list[Report]
    pagination: Pagination


class ReportStatusPatch(BaseModel):
    status: ReportStatus


OFFICER_WRITABLE_REPORT_STATUSES = {
    ReportStatus.analyzing,
    ReportStatus.analyzed,
    ReportStatus.rejected,
    ReportStatus.closed,
}
