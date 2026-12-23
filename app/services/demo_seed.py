"""Synthetic hub records for local live demos without dengue-ml."""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO

from PIL import Image

from app.models.cnn import CnnAnalysis, CnnLabel, CnnResultBatch
from app.models.forecast import DistrictCode, Forecast, ForecastBatch, RiskLevel
from app.services.alert_service import alert_service
from app.services.cnn_service import cnn_service
from app.services.forecasting_service import forecasting_service
from app.services.report_service import report_service

DEMO_GENERATED_AT = datetime(2026, 12, 18, 6, 0, tzinfo=timezone.utc)
CNN_MODEL = "demo-seed-cnn"
FORECAST_MODEL = "demo-seed-forecast"

_SEED_REPORTS: tuple[tuple[DistrictCode, float, float, CnnLabel, float], ...] = (
    (DistrictCode.COL, 6.9271, 79.8612, CnnLabel.breeding_likely, 0.85),
    (DistrictCode.GAM, 6.9990, 79.9500, CnnLabel.uncertain, 0.55),
    (DistrictCode.KAL, 6.5854, 79.9607, CnnLabel.breeding_unlikely, 0.70),
    (DistrictCode.KAN, 7.2906, 80.6337, CnnLabel.breeding_likely, 0.40),
)


def _placeholder_png() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (32, 32), (20, 160, 40)).save(buf, format="PNG")
    return buf.getvalue()


def _forecast_item(code: DistrictCode) -> Forecast:
    if code == DistrictCode.COL:
        risk = RiskLevel.very_high
        incidence = 90.0
    elif code == DistrictCode.GAM:
        risk = RiskLevel.high
        incidence = 50.0
    else:
        risk = RiskLevel.moderate
        incidence = 10.0
    return Forecast(
        districtCode=code,
        horizonDays=14,
        riskLevel=risk,
        predictedIncidence=incidence,
        modelVersion=FORECAST_MODEL,
        generatedAt=DEMO_GENERATED_AT,
    )


def seed_demo_hub() -> bool:
    """Write synthetic reports, CNN, forecasts, and alerts. No-op if reports exist."""
    if report_service.list_reports():
        return False

    photo = _placeholder_png()
    cnn_items: list[CnnAnalysis] = []
    for district, lat, lng, label, confidence in _SEED_REPORTS:
        report = report_service.create_report(
            latitude=lat,
            longitude=lng,
            photo_bytes=photo,
            photo_filename="demo.png",
            photo_content_type="image/png",
            district_code=district,
            notes=f"Demo seed report for {district.value}",
        )
        cnn_items.append(
            CnnAnalysis(
                reportId=report.id,
                label=label,
                confidence=confidence,
                modelVersion=CNN_MODEL,
                analyzedAt=DEMO_GENERATED_AT,
            )
        )

    cnn_service.accept_results(CnnResultBatch(modelVersion=CNN_MODEL, items=cnn_items))
    for item in cnn_items:
        report_service.apply_cnn_status(item.reportId)

    # An empty reports store does not imply an empty forecast history.
    if forecasting_service.latest_items():
        return True

    batch = ForecastBatch(
        modelVersion=FORECAST_MODEL,
        generatedAt=DEMO_GENERATED_AT,
        items=[_forecast_item(code) for code in DistrictCode],
    )
    forecasting_service.accept_batch(batch)
    alert_service.rebuild_from_forecasts()
    return True
