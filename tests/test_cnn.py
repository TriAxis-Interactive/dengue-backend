"""Tests for internal CNN pending + results."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi.testclient import TestClient

from app.models.cnn import PendingPhotoJob
from app.services.cnn_service import cnn_service

PENDING = "/v1/internal/ml/photos/pending"
RESULTS = "/v1/internal/ml/cnn-results"
REPORT_ID = "11111111-1111-1111-1111-111111111111"


def test_pending_requires_auth(client: TestClient) -> None:
    assert client.get(PENDING).status_code == 401


def test_list_pending_and_submit_results(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    cnn_service.enqueue_pending(
        PendingPhotoJob(
            reportId=UUID(REPORT_ID),
            photoUrl="https://example.com/photo.png",
            createdAt=datetime.now(timezone.utc),
        )
    )
    listed = client.get(PENDING, headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()["pagination"]["total"] == 1

    body = {
        "modelVersion": "cnn-heuristic-v0-2026.12.10",
        "items": [
            {
                "reportId": REPORT_ID,
                "label": "breeding_likely",
                "confidence": 0.8,
                "modelVersion": "cnn-heuristic-v0-2026.12.10",
                "analyzedAt": "2026-12-10T12:00:00Z",
            }
        ],
    }
    posted = client.post(RESULTS, json=body, headers=auth_headers)
    assert posted.status_code == 202
    assert posted.json() == {"accepted": True, "count": 1}

    after = client.get(PENDING, headers=auth_headers)
    assert after.json()["pagination"]["total"] == 0
    assert cnn_service.get_result(UUID(REPORT_ID)) is not None
