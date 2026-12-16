"""Alerts stub, CNN delivery adapter, weekly ingest stub."""

from __future__ import annotations

from uuid import UUID

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.models.cnn import PendingPhotoJob
from app.services.image_delivery import adapt_pending_job, maybe_push_cnn_image
from datetime import datetime, timezone


def test_alerts_empty_list_stub(
    client: TestClient, citizen_headers: dict[str, str]
) -> None:
    response = client.get("/v1/alerts", headers=citizen_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["pagination"]["total"] == 0


def test_pending_adapter_rewrites_s3_url(monkeypatch) -> None:
    monkeypatch.setenv("PUBLIC_BASE_URL", "http://hub.example/v1")
    get_settings.cache_clear()
    job = PendingPhotoJob(
        reportId=UUID("11111111-1111-1111-1111-111111111111"),
        photoUrl="s3://bucket/reports/x/photo.jpg",
        createdAt=datetime.now(timezone.utc),
        s3Key="reports/x/photo.jpg",
        s3Bucket="bucket",
    )
    adapted = adapt_pending_job(job)
    assert adapted.photoUrl == (
        "http://hub.example/v1/media/reports/"
        "11111111-1111-1111-1111-111111111111/photo"
    )
    assert adapted.s3Key is None
    assert adapted.s3Bucket is None


def test_push_hook_is_noop_on_default_pull(monkeypatch) -> None:
    monkeypatch.setenv("CNN_DELIVERY", "pull")
    get_settings.cache_clear()
    job = PendingPhotoJob(
        reportId=UUID("11111111-1111-1111-1111-111111111111"),
        photoUrl="http://127.0.0.1:8000/v1/media/reports/11111111-1111-1111-1111-111111111111/photo",
        createdAt=datetime.now(timezone.utc),
    )
    maybe_push_cnn_image(job)


def test_weekly_ingest_stub_runs() -> None:
    from scripts.weekly_ingest_stub import main

    assert main([]) == 0
    # scripts package import path is the backend root (pytest cwd)

