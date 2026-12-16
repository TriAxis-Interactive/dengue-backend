"""Tests for public GET /v1/forecasts (dashboard read path)."""

from __future__ import annotations

from fastapi.testclient import TestClient

INGEST = "/v1/internal/ml/forecasts"
LIST = "/v1/forecasts"


def _seed(client: TestClient, auth_headers: dict[str, str]) -> None:
    body = {
        "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
        "generatedAt": "2026-12-10T06:00:00Z",
        "items": [
            {
                "districtCode": "COL",
                "horizonDays": 7,
                "riskLevel": "moderate",
                "predictedIncidence": 42.5,
                "confidenceLow": 30.0,
                "confidenceHigh": 55.0,
                "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
                "generatedAt": "2026-12-10T06:00:00Z",
            },
            {
                "districtCode": "COL",
                "horizonDays": 14,
                "riskLevel": "high",
                "predictedIncidence": 50.0,
                "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
                "generatedAt": "2026-12-10T06:00:00Z",
            },
            {
                "districtCode": "AMP",
                "horizonDays": 14,
                "riskLevel": "low",
                "predictedIncidence": 3.0,
                "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
                "generatedAt": "2026-12-10T06:00:00Z",
            },
        ],
    }
    assert client.post(INGEST, json=body, headers=auth_headers).status_code == 202


def test_list_forecasts_defaults_to_horizon_14(
    client: TestClient, auth_headers: dict[str, str], officer_headers: dict[str, str]
) -> None:
    _seed(client, auth_headers)
    response = client.get(LIST, headers=officer_headers)
    assert response.status_code == 200
    payload = response.json()
    assert payload["pagination"]["total"] == 2
    assert all(item["horizonDays"] == 14 for item in payload["items"])


def test_list_forecasts_filter_horizon_7(
    client: TestClient, auth_headers: dict[str, str], officer_headers: dict[str, str]
) -> None:
    _seed(client, auth_headers)
    response = client.get(LIST, params={"horizonDays": 7}, headers=officer_headers)
    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 1
    assert items[0]["districtCode"] == "COL"
    assert items[0]["predictedIncidence"] == 42.5


def test_get_forecast_by_district(
    client: TestClient, auth_headers: dict[str, str], officer_headers: dict[str, str]
) -> None:
    _seed(client, auth_headers)
    response = client.get(
        f"{LIST}/COL", params={"horizonDays": 7}, headers=officer_headers
    )
    assert response.status_code == 200
    assert response.json()["riskLevel"] == "moderate"


def test_get_forecast_by_district_404(
    client: TestClient, auth_headers: dict[str, str], officer_headers: dict[str, str]
) -> None:
    _seed(client, auth_headers)
    response = client.get(
        f"{LIST}/COL", params={"horizonDays": 28}, headers=officer_headers
    )
    assert response.status_code == 404


def test_health(client: TestClient) -> None:
    response = client.get("/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
