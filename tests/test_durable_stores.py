"""Hub JSON stores survive in-memory reset (simulated restart)."""

from __future__ import annotations

import io

from fastapi.testclient import TestClient
from PIL import Image

from app.services.cnn_service import cnn_service
from app.services.forecasting_service import forecasting_service
from app.services.hitl_service import hitl_service
from app.services.report_service import report_service

PENDING = "/v1/internal/ml/photos/pending"


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), (20, 160, 40)).save(buf, format="PNG")
    return buf.getvalue()


def _simulate_restart() -> None:
    report_service._reports.clear()
    report_service._photo_suffix.clear()
    report_service._loaded = False
    cnn_service._pending.clear()
    cnn_service._results.clear()
    cnn_service._loaded = False
    forecasting_service._batches.clear()
    forecasting_service._loaded = False
    hitl_service._by_report.clear()
    hitl_service._loaded = False
    report_service.reload()
    cnn_service.reload()
    forecasting_service.reload()
    hitl_service.reload()


def test_reports_pending_cnn_forecasts_survive_restart(
    client: TestClient,
    auth_headers: dict[str, str],
    citizen_headers: dict[str, str],
    officer_headers: dict[str, str],
) -> None:
    created = client.post(
        "/v1/reports",
        headers=citizen_headers,
        data={"latitude": "6.9", "longitude": "79.8", "districtCode": "COL"},
        files={"photo": ("photo.png", _png(), "image/png")},
    )
    assert created.status_code == 201
    report_id = created.json()["id"]

    ingest_forecast = client.post(
        "/v1/internal/ml/forecasts",
        headers=auth_headers,
        json={
            "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
            "generatedAt": "2026-12-10T06:00:00Z",
            "items": [
                {
                    "districtCode": "COL",
                    "horizonDays": 14,
                    "riskLevel": "moderate",
                    "predictedIncidence": 42.5,
                    "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
                    "generatedAt": "2026-12-10T06:00:00Z",
                }
            ],
        },
    )
    assert ingest_forecast.status_code == 202

    _simulate_restart()

    listed = client.get("/v1/reports", headers=citizen_headers)
    assert listed.status_code == 200
    assert listed.json()["pagination"]["total"] == 1
    assert listed.json()["items"][0]["id"] == report_id

    pending = client.get(PENDING, headers=auth_headers)
    assert pending.json()["pagination"]["total"] == 1
    assert pending.json()["items"][0]["reportId"] == report_id
    assert pending.json()["items"][0]["photoUrl"].endswith(
        f"/media/reports/{report_id}/photo"
    )

    photo = client.get(f"/v1/media/reports/{report_id}/photo")
    assert photo.status_code == 200

    forecasts = client.get(
        "/v1/forecasts",
        params={"horizonDays": 14},
        headers=officer_headers,
    )
    assert forecasts.status_code == 200
    assert forecasts.json()["pagination"]["total"] == 1

    ingest_cnn = client.post(
        "/v1/internal/ml/cnn-results",
        headers=auth_headers,
        json={
            "modelVersion": "cnn-torch-v1-2026.12.10",
            "items": [
                {
                    "reportId": report_id,
                    "label": "uncertain",
                    "confidence": 0.4,
                    "modelVersion": "cnn-torch-v1-2026.12.10",
                    "analyzedAt": "2026-12-10T00:00:00Z",
                }
            ],
        },
    )
    assert ingest_cnn.status_code == 202

    _simulate_restart()
    detail = client.get(f"/v1/reports/{report_id}", headers=citizen_headers)
    assert detail.status_code == 200
    assert detail.json()["cnn"]["label"] == "uncertain"
    pending_after = client.get(PENDING, headers=auth_headers)
    assert pending_after.json()["pagination"]["total"] == 0


def test_hitl_reviews_reload_from_jsonl(
    client: TestClient,
    auth_headers: dict[str, str],
    citizen_headers: dict[str, str],
    officer_headers: dict[str, str],
) -> None:
    created = client.post(
        "/v1/reports",
        headers=citizen_headers,
        data={"latitude": "6.9", "longitude": "79.8"},
        files={"photo": ("photo.png", _png(), "image/png")},
    )
    report_id = created.json()["id"]
    client.post(
        "/v1/internal/ml/cnn-results",
        headers=auth_headers,
        json={
            "modelVersion": "cnn-torch-v1-2026.12.10",
            "items": [
                {
                    "reportId": report_id,
                    "label": "uncertain",
                    "confidence": 0.4,
                    "modelVersion": "cnn-torch-v1-2026.12.10",
                    "analyzedAt": "2026-12-10T00:00:00Z",
                }
            ],
        },
    )
    review = client.post(
        f"/v1/reports/{report_id}/cnn-review",
        headers=officer_headers,
        json={
            "correctedLabel": "breeding_likely",
            "action": "relabel",
            "notes": "tires with water",
        },
    )
    assert review.status_code == 201
    assert review.json()["photoUrl"].startswith("http")
    assert "s3://" not in (review.json().get("photoUrl") or "")

    _simulate_restart()
    export = client.get("/v1/internal/ml/cnn-reviews/export", headers=auth_headers)
    assert export.status_code == 200
    items = export.json()["items"]
    assert len(items) == 1
    assert items[0]["correctedLabel"] == "breeding_likely"
    assert items[0]["photoUrl"].endswith(f"/media/reports/{report_id}/photo")

    detail = client.get(f"/v1/reports/{report_id}", headers=officer_headers)
    assert detail.json()["needsReview"] is False
