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
def _reset_state(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SERVICE_TOKEN", SERVICE_TOKEN)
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
