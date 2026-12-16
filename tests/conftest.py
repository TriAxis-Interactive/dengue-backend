"""Shared pytest fixtures."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app
from app.services.cnn_service import cnn_service
from app.services.forecasting_service import forecasting_service
from app.services.hitl_service import hitl_service
from app.services.report_service import report_service

SERVICE_TOKEN = "test-ml-service-token"


@pytest.fixture(autouse=True)
def _reset_state(monkeypatch: pytest.MonkeyPatch, tmp_path):
    hub = tmp_path / "hub"
    uploads = tmp_path / "uploads"
    hitl = tmp_path / "hitl"
    hub.mkdir()
    uploads.mkdir()
    hitl.mkdir()
    monkeypatch.setenv("SERVICE_TOKEN", SERVICE_TOKEN)
    monkeypatch.setenv("HUB_DATA_DIR", str(hub))
    monkeypatch.setenv("UPLOAD_DIR", str(uploads))
    monkeypatch.setenv("HITL_REVIEWS_DIR", str(hitl))
    monkeypatch.setenv("S3_BUCKET", "")
    monkeypatch.setenv("PHOTO_LOCAL_CACHE", "true")
    monkeypatch.setenv("CNN_DELIVERY", "pull")
    get_settings.cache_clear()
    forecasting_service.clear()
    cnn_service.clear()
    report_service.clear()
    hitl_service.clear()
    yield
    forecasting_service.clear()
    cnn_service.clear()
    report_service.clear()
    hitl_service.clear()
    get_settings.cache_clear()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {SERVICE_TOKEN}"}
