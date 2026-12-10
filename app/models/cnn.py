"""Pydantic models for internal CNN jobs (OpenAPI v0.1.0)."""

from datetime import datetime
from enum import Enum
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.forecast import AcceptedResponse, DistrictCode, Pagination

__all__ = [
    "AcceptedResponse",
    "CnnLabel",
    "CnnAnalysis",
    "CnnResultBatch",
    "PendingPhotoJob",
    "PendingPhotoListResponse",
]


class CnnLabel(str, Enum):
    breeding_likely = "breeding_likely"
    breeding_unlikely = "breeding_unlikely"
    uncertain = "uncertain"
    invalid_image = "invalid_image"


class CnnAnalysis(BaseModel):
    reportId: UUID
    label: CnnLabel
    confidence: float = Field(ge=0, le=1)
    modelVersion: str = Field(min_length=1)
    analyzedAt: datetime
    extras: Optional[dict[str, Any]] = None


class CnnResultBatch(BaseModel):
    modelVersion: str = Field(min_length=1)
    items: list[CnnAnalysis] = Field(min_length=1)


class PendingPhotoJob(BaseModel):
    reportId: UUID
    photoUrl: str
    districtCode: Optional[DistrictCode] = None
    createdAt: datetime
    s3Key: Optional[str] = None
    s3Bucket: Optional[str] = None


class PendingPhotoListResponse(BaseModel):
    items: list[PendingPhotoJob]
    pagination: Pagination
