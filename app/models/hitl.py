"""HITL CNN label review models (ADR 005)."""

from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.cnn import CnnLabel
from app.models.forecast import Pagination


class CnnReviewAction(str, Enum):
    confirm = "confirm"
    relabel = "relabel"
    drop = "drop"


class CnnLabelReviewCreate(BaseModel):
    correctedLabel: CnnLabel
    action: CnnReviewAction = CnnReviewAction.relabel
    notes: Optional[str] = None
    reviewer: Optional[str] = Field(default="authority", min_length=1)


class CnnLabelReview(BaseModel):
    reportId: UUID
    correctedLabel: CnnLabel
    action: CnnReviewAction
    notes: Optional[str] = None
    reviewer: str = "authority"
    reviewedAt: datetime
    modelLabel: Optional[CnnLabel] = None
    modelConfidence: Optional[float] = None
    photoUrl: Optional[str] = None


class CnnReviewExportResponse(BaseModel):
    items: list[CnnLabelReview]
    pagination: Pagination
