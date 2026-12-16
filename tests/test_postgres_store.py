"""JSON hub remains default when DATABASE_URL is unset; Postgres is opt-in."""

from __future__ import annotations

import io
import os

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import get_settings
from app.services.cnn_service import cnn_service
from app.services.forecasting_service import forecasting_service
from app.services.hitl_service import hitl_service
from app.services.report_service import report_service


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


def test_json_mode_persists_reports_when_database_url_unset(
    client: TestClient, citizen_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    get_settings.cache_clear()
    assert not get_settings().database_url

    created = client.post(
        "/v1/reports",
        headers=citizen_headers,
        data={"latitude": "6.9", "longitude": "79.8", "districtCode": "COL"},
        files={"photo": ("photo.png", _png(), "image/png")},
    )
    assert created.status_code == 201
    report_id = created.json()["id"]

    _simulate_restart()

    listed = client.get("/v1/reports", headers=citizen_headers)
    assert listed.status_code == 200
    assert listed.json()["pagination"]["total"] == 1
    assert listed.json()["items"][0]["id"] == report_id


@pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="DATABASE_URL not set")
def test_postgres_mode_persists_reports(
    client: TestClient, citizen_headers: dict[str, str]
) -> None:
    created = client.post(
        "/v1/reports",
        headers=citizen_headers,
        data={"latitude": "6.9", "longitude": "79.8", "districtCode": "COL"},
        files={"photo": ("photo.png", _png(), "image/png")},
    )
    assert created.status_code == 201
    report_id = created.json()["id"]
    _simulate_restart()
    listed = client.get("/v1/reports", headers=citizen_headers)
    assert listed.json()["items"][0]["id"] == report_id
