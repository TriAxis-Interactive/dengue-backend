"""Officer report and alert triage (OpenAPI 0.1.3)."""

from __future__ import annotations

from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image


def _png() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (32, 32), (20, 160, 40)).save(buf, format="PNG")
    return buf.getvalue()


def _create_report(client: TestClient, citizen_headers: dict[str, str]) -> str:
    created = client.post(
        "/v1/reports",
        headers=citizen_headers,
        data={"latitude": "6.9271", "longitude": "79.8612", "districtCode": "COL"},
        files={"photo": ("a.png", _png(), "image/png")},
    )
    assert created.status_code == 201, created.text
    return created.json()["id"]


def test_officer_patch_report_status_analyzed(
    client: TestClient,
    citizen_headers: dict[str, str],
    officer_headers: dict[str, str],
) -> None:
    report_id = _create_report(client, citizen_headers)
    response = client.patch(
        f"/v1/reports/{report_id}",
        headers=officer_headers,
        json={"status": "analyzed"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "analyzed"


def test_citizen_patch_report_returns_403(
    client: TestClient,
    citizen_headers: dict[str, str],
) -> None:
    report_id = _create_report(client, citizen_headers)
    response = client.patch(
        f"/v1/reports/{report_id}",
        headers=citizen_headers,
        json={"status": "analyzed"},
    )
    assert response.status_code == 403


def test_patch_report_without_token_returns_401(
    client: TestClient,
    citizen_headers: dict[str, str],
) -> None:
    report_id = _create_report(client, citizen_headers)
    response = client.patch(
        f"/v1/reports/{report_id}",
        json={"status": "analyzed"},
    )
    assert response.status_code == 401


def test_patch_report_queued_status_returns_400(
    client: TestClient,
    citizen_headers: dict[str, str],
    officer_headers: dict[str, str],
) -> None:
    report_id = _create_report(client, citizen_headers)
    response = client.patch(
        f"/v1/reports/{report_id}",
        headers=officer_headers,
        json={"status": "queued"},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"


def test_cnn_result_does_not_reopen_closed_report(
    client: TestClient,
    citizen_headers: dict[str, str],
    officer_headers: dict[str, str],
    auth_headers: dict[str, str],
) -> None:
    report_id = _create_report(client, citizen_headers)
    closed = client.patch(
        f"/v1/reports/{report_id}",
        headers=officer_headers,
        json={"status": "closed"},
    )
    assert closed.status_code == 200
    posted = client.post(
        "/v1/internal/ml/cnn-results",
        headers=auth_headers,
        json={
            "modelVersion": "cnn-heuristic-v0-2026.12.10",
            "items": [
                {
                    "reportId": report_id,
                    "label": "breeding_likely",
                    "confidence": 0.8,
                    "modelVersion": "cnn-heuristic-v0-2026.12.10",
                    "analyzedAt": "2026-12-10T12:00:00Z",
                }
            ],
        },
    )
    assert posted.status_code == 202, posted.text
    fetched = client.get(f"/v1/reports/{report_id}", headers=officer_headers)
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "closed"
    assert fetched.json()["cnn"]["label"] == "breeding_likely"


def test_cnn_result_marks_queued_report_analyzed(
    client: TestClient,
    citizen_headers: dict[str, str],
    officer_headers: dict[str, str],
    auth_headers: dict[str, str],
) -> None:
    report_id = _create_report(client, citizen_headers)
    before = client.get(f"/v1/reports/{report_id}", headers=officer_headers)
    assert before.json()["status"] == "queued"
    posted = client.post(
        "/v1/internal/ml/cnn-results",
        headers=auth_headers,
        json={
            "modelVersion": "cnn-heuristic-v0-2026.12.10",
            "items": [
                {
                    "reportId": report_id,
                    "label": "breeding_likely",
                    "confidence": 0.8,
                    "modelVersion": "cnn-heuristic-v0-2026.12.10",
                    "analyzedAt": "2026-12-10T12:00:00Z",
                }
            ],
        },
    )
    assert posted.status_code == 202, posted.text
    fetched = client.get(f"/v1/reports/{report_id}", headers=officer_headers)
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "analyzed"
    assert fetched.json()["cnn"]["label"] == "breeding_likely"


def test_reload_backfills_analyzed_when_cnn_exists_and_status_is_queued(
    client: TestClient,
    citizen_headers: dict[str, str],
    officer_headers: dict[str, str],
    auth_headers: dict[str, str],
) -> None:
    import json
    from pathlib import Path

    from app.core.config import get_settings
    from app.services.hub_state import reload_hub_stores

    report_id = _create_report(client, citizen_headers)
    posted = client.post(
        "/v1/internal/ml/cnn-results",
        headers=auth_headers,
        json={
            "modelVersion": "cnn-heuristic-v0-2026.12.10",
            "items": [
                {
                    "reportId": report_id,
                    "label": "uncertain",
                    "confidence": 0.55,
                    "modelVersion": "cnn-heuristic-v0-2026.12.10",
                    "analyzedAt": "2026-12-10T12:00:00Z",
                }
            ],
        },
    )
    assert posted.status_code == 202, posted.text
    reports_path = Path(get_settings().hub_data_dir) / "reports.json"
    payload = json.loads(reports_path.read_text(encoding="utf-8"))
    payload["items"][0]["status"] = "queued"
    reports_path.write_text(json.dumps(payload), encoding="utf-8")
    reload_hub_stores()
    fetched = client.get(f"/v1/reports/{report_id}", headers=officer_headers)
    assert fetched.json()["status"] == "analyzed"
    assert fetched.json()["cnn"]["label"] == "uncertain"


def _ingest_very_high(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    response = client.post(
        "/v1/internal/ml/forecasts",
        headers=auth_headers,
        json={
            "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
            "generatedAt": "2026-12-10T06:00:00Z",
            "items": [
                {
                    "districtCode": "COL",
                    "horizonDays": 14,
                    "riskLevel": "very_high",
                    "predictedIncidence": 90.0,
                    "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
                    "generatedAt": "2026-12-10T06:00:00Z",
                }
            ],
        },
    )
    assert response.status_code == 202, response.text


def test_forecast_alert_defaults_to_active(
    client: TestClient,
    auth_headers: dict[str, str],
    officer_headers: dict[str, str],
) -> None:
    _ingest_very_high(client, auth_headers)
    alert = client.get("/v1/alerts", headers=officer_headers).json()["items"][0]
    assert alert["status"] == "active"
    assert alert["acknowledgedAt"] is None


def test_officer_can_acknowledge_alert(
    client: TestClient,
    auth_headers: dict[str, str],
    officer_headers: dict[str, str],
) -> None:
    _ingest_very_high(client, auth_headers)
    alert_id = client.get("/v1/alerts", headers=officer_headers).json()["items"][0]["id"]
    patched = client.patch(
        f"/v1/alerts/{alert_id}",
        headers=officer_headers,
        json={"status": "acknowledged"},
    )
    assert patched.status_code == 200
    assert patched.json()["status"] == "acknowledged"
    assert patched.json()["acknowledgedAt"]


def test_citizen_patch_alert_returns_403(
    client: TestClient,
    auth_headers: dict[str, str],
    officer_headers: dict[str, str],
    citizen_headers: dict[str, str],
) -> None:
    _ingest_very_high(client, auth_headers)
    alert_id = client.get("/v1/alerts", headers=officer_headers).json()["items"][0]["id"]
    response = client.patch(
        f"/v1/alerts/{alert_id}",
        headers=citizen_headers,
        json={"status": "acknowledged"},
    )
    assert response.status_code == 403


def test_rebuild_preserves_acknowledged_status(
    client: TestClient,
    auth_headers: dict[str, str],
    officer_headers: dict[str, str],
) -> None:
    _ingest_very_high(client, auth_headers)
    alert_id = client.get("/v1/alerts", headers=officer_headers).json()["items"][0]["id"]
    patched = client.patch(
        f"/v1/alerts/{alert_id}",
        headers=officer_headers,
        json={"status": "acknowledged"},
    )
    assert patched.status_code == 200
    _ingest_very_high(client, auth_headers)
    listed = client.get("/v1/alerts", headers=officer_headers).json()["items"]
    match = next(item for item in listed if item["id"] == alert_id)
    assert match["status"] == "acknowledged"
