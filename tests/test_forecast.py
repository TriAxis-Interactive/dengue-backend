"""Tests for POST /v1/internal/ml/forecasts (ashmax77 ingest path)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.services.forecasting_service import forecasting_service

PATH = "/v1/internal/ml/forecasts"


def _sample_batch(**overrides):
    body = {
        "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
        "generatedAt": "2026-12-10T06:00:00Z",
        "items": [
            {
                "districtCode": "COL",
                "horizonDays": 7,
                "riskLevel": "moderate",
                "predictedIncidence": 42.5,
                "predictedDeaths": None,
                "confidenceLow": 30.0,
                "confidenceHigh": 55.0,
                "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
                "generatedAt": "2026-12-10T06:00:00Z",
            },
            {
                "districtCode": "AMP",
                "horizonDays": 14,
                "riskLevel": "high",
                "predictedIncidence": 80.0,
                "confidenceLow": 50.0,
                "confidenceHigh": 120.0,
                "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
                "generatedAt": "2026-12-10T06:00:00Z",
            },
        ],
    }
    body.update(overrides)
    return body


def test_submit_forecast_batch_accepted(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    response = client.post(PATH, json=_sample_batch(), headers=auth_headers)
    assert response.status_code == 202
    assert response.json() == {"accepted": True, "count": 2}
    stored = forecasting_service.latest_items()
    assert len(stored) == 2
    assert stored[0].districtCode.value == "COL"
    assert stored[1].horizonDays == 14


def test_submit_forecast_batch_unauthorized(client: TestClient) -> None:
    response = client.post(PATH, json=_sample_batch())
    assert response.status_code == 401


def test_submit_forecast_batch_wrong_token(client: TestClient) -> None:
    response = client.post(
        PATH,
        json=_sample_batch(),
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert response.status_code == 401


def test_submit_forecast_batch_rejects_empty_items(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    body = _sample_batch(items=[])
    response = client.post(PATH, json=body, headers=auth_headers)
    assert response.status_code == 400
    payload = response.json()
    assert payload["code"] == "validation_error"


def test_submit_forecast_batch_rejects_rdhs_only_klm(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """KLM is RDHS-only; product DistrictCode maps Kalmunai → AMP upstream."""
    body = _sample_batch(
        items=[
            {
                "districtCode": "KLM",
                "horizonDays": 7,
                "riskLevel": "low",
                "predictedIncidence": 1.0,
                "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
                "generatedAt": "2026-12-10T06:00:00Z",
            }
        ]
    )
    response = client.post(PATH, json=body, headers=auth_headers)
    assert response.status_code == 400


def test_submit_forecast_batch_rejects_bad_confidence(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    body = _sample_batch(
        items=[
            {
                "districtCode": "COL",
                "horizonDays": 7,
                "riskLevel": "low",
                "predictedIncidence": 10.0,
                "confidenceLow": 20.0,
                "confidenceHigh": 5.0,
                "modelVersion": "forecast-hybrid-h1-covidexcl-2026.12.10",
                "generatedAt": "2026-12-10T06:00:00Z",
            }
        ]
    )
    response = client.post(PATH, json=body, headers=auth_headers)
    assert response.status_code == 400
