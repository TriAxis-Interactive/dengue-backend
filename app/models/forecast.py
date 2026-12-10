"""Pydantic models for ML → backend forecast payloads (OpenAPI v0.1.0)."""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator


class DistrictCode(str, Enum):
    """Administrative district codes (25). Kalmunai (KLM) is not included."""

    COL = "COL"
    GAM = "GAM"
    KAL = "KAL"
    KAN = "KAN"
    MAT = "MAT"
    NUE = "NUE"
    GAL = "GAL"
    MTR = "MTR"
    HAM = "HAM"
    JAF = "JAF"
    KIL = "KIL"
    MAN = "MAN"
    VAV = "VAV"
    MUL = "MUL"
    BAT = "BAT"
    AMP = "AMP"
    TRI = "TRI"
    KUR = "KUR"
    PUT = "PUT"
    ANU = "ANU"
    POL = "POL"
    BAD = "BAD"
    MON = "MON"
    RAT = "RAT"
    KEG = "KEG"


class RiskLevel(str, Enum):
    low = "low"
    moderate = "moderate"
    high = "high"
    very_high = "very_high"


class Forecast(BaseModel):
    """Single district × horizon forecast point."""

    districtCode: DistrictCode
    horizonDays: int = Field(ge=1)
    riskLevel: RiskLevel
    predictedIncidence: float = Field(ge=0)
    predictedDeaths: Optional[float] = Field(default=None, ge=0)
    confidenceLow: Optional[float] = None
    confidenceHigh: Optional[float] = None
    modelVersion: str = Field(min_length=1)
    generatedAt: datetime

    @field_validator("confidenceLow", "confidenceHigh")
    @classmethod
    def _non_negative_confidence(cls, value: Optional[float]) -> Optional[float]:
        if value is not None and value < 0:
            raise ValueError("confidence bounds must be >= 0")
        return value

    @model_validator(mode="after")
    def _confidence_order(self) -> "Forecast":
        lo, hi = self.confidenceLow, self.confidenceHigh
        if lo is not None and hi is not None and hi < lo:
            raise ValueError("confidenceHigh must be >= confidenceLow")
        return self


class ForecastBatch(BaseModel):
    """Batch published by dengue-ml to POST /internal/ml/forecasts."""

    modelVersion: str = Field(min_length=1)
    generatedAt: datetime
    items: list[Forecast] = Field(min_length=1)


class AcceptedResponse(BaseModel):
    accepted: bool
    count: int = Field(ge=0)


class Pagination(BaseModel):
    page: int = Field(ge=1)
    pageSize: int = Field(ge=1)
    total: int = Field(ge=0)


class ForecastListResponse(BaseModel):
    items: list[Forecast]
    pagination: Pagination
