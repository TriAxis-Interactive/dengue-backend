"""Shared pytest fixtures."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app
from app.services.alert_service import alert_service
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
    # Mask .env as well as the shell before clearing any temporary stores.
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DENGUE_SEED_DEMO", "false")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret")
    monkeypatch.setenv("OFFICER_USERNAME", "officer")
    monkeypatch.setenv("OFFICER_PASSWORD", "officer-pass")
    monkeypatch.setenv("CITIZEN_USERNAME", "citizen")
    monkeypatch.setenv("CITIZEN_PASSWORD", "citizen-pass")
    get_settings.cache_clear()
    forecasting_service.clear()
    cnn_service.clear()
    report_service.clear()
    hitl_service.clear()
    alert_service.clear()
    yield
    forecasting_service.clear()
    cnn_service.clear()
    report_service.clear()
    hitl_service.clear()
    alert_service.clear()
    get_settings.cache_clear()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {SERVICE_TOKEN}"}


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    response = client.post(
        "/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['accessToken']}"}


@pytest.fixture
def officer_headers(client: TestClient) -> dict[str, str]:
    return _login(client, "officer", "officer-pass")


@pytest.fixture
def citizen_headers(client: TestClient) -> dict[str, str]:
    return _login(client, "citizen", "citizen-pass")
