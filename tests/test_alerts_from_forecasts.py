"""Alerts derived from the latest ingested forecast batch."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _ingest(client: TestClient, auth_headers: dict[str, str], items: list[dict]) -> None:
    response = client.post(
        "/v1/internal/ml/forecasts",
        headers=auth_headers,
        json={
            "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
            "generatedAt": "2026-12-10T06:00:00Z",
            "items": items,
        },
    )
    assert response.status_code == 202, response.text


def test_very_high_forecast_creates_critical_alert(
    client: TestClient,
    auth_headers: dict[str, str],
    officer_headers: dict[str, str],
) -> None:
    _ingest(
        client,
        auth_headers,
        [
            {
                "districtCode": "COL",
                "horizonDays": 14,
                "riskLevel": "very_high",
                "predictedIncidence": 90.0,
                "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
                "generatedAt": "2026-12-10T06:00:00Z",
            }
        ],
    )
    response = client.get("/v1/alerts", headers=officer_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["pagination"]["total"] == 1
    alert = body["items"][0]
    assert alert["level"] == "critical"
    assert alert["districtCode"] == "COL"
    assert "COL" in alert["title"] or "Colombo" in alert["title"]
    assert "14" in alert["title"] or "14" in alert["message"]
    assert alert["createdAt"].startswith("2026-12-10T06:00:00")
    assert alert["status"] == "active"


def test_high_forecast_creates_warning_and_filters(
    client: TestClient,
    auth_headers: dict[str, str],
    citizen_headers: dict[str, str],
) -> None:
    _ingest(
        client,
        auth_headers,
        [
            {
                "districtCode": "COL",
                "horizonDays": 7,
                "riskLevel": "high",
                "predictedIncidence": 50.0,
                "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
                "generatedAt": "2026-12-10T06:00:00Z",
            },
            {
                "districtCode": "GAM",
                "horizonDays": 7,
                "riskLevel": "moderate",
                "predictedIncidence": 20.0,
                "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
                "generatedAt": "2026-12-10T06:00:00Z",
            },
        ],
    )
    listed = client.get("/v1/alerts", headers=citizen_headers)
    assert listed.status_code == 200
    assert listed.json()["pagination"]["total"] == 1
    assert listed.json()["items"][0]["level"] == "warning"

    filtered = client.get(
        "/v1/alerts",
        params={"districtCode": "COL", "level": "warning"},
        headers=citizen_headers,
    )
    assert filtered.json()["pagination"]["total"] == 1
    empty = client.get(
        "/v1/alerts",
        params={"districtCode": "GAM"},
        headers=citizen_headers,
    )
    assert empty.json()["pagination"]["total"] == 0
