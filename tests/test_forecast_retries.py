"""Offline weekly publication rehearsal using TestClient and the temporary hub."""

import json
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.models.forecast import DistrictCode, ForecastBatch
from app.services import alert_service as alerts
from app.services import forecasting_service as forecasts
from app.services.hub_state import reload_hub_stores

PATH = "/v1/internal/ml/forecasts"
FIRST = "2026-12-12T06:00:00Z"
SECOND = "2026-12-19T06:00:00Z"


def _weekly(generated, incidence, version="weekly-v1"):
    issue = {"modelVersion": version, "generatedAt": generated}
    return {
        **issue,
        "items": [
            {
                **issue,
                "districtCode": district.value,
                "horizonDays": horizon,
                "riskLevel": "high" if district == DistrictCode.COL else "low",
                "predictedIncidence": incidence,
            }
            for district in DistrictCode
            for horizon in (7, 14, 28)
        ],
    }


def _publish(client, headers, body):
    response = client.post(PATH, headers=headers, json=body)
    assert response.status_code == 202, response.text
    assert response.json() == {"accepted": True, "count": 75}


def _history():
    return Path(get_settings().hub_data_dir) / "forecasts.json"


def test_two_weekly_publications_with_retries(client, auth_headers, officer_headers):
    first, second = _weekly(FIRST, 10), _weekly(SECOND, 20)
    for batch in (first, second):
        _publish(client, auth_headers, batch)
        _publish(client, auth_headers, batch)
        for horizon in (7, 14, 28):
            page = client.get(
                "/v1/forecasts", params={"horizonDays": horizon}, headers=officer_headers
            ).json()
            assert page["pagination"]["total"] == 25

    alert = client.get("/v1/alerts", headers=officer_headers).json()["items"][0]
    resolved = client.patch(
        f"/v1/alerts/{alert['id']}", headers=officer_headers, json={"status": "resolved"}
    ).json()
    assert resolved["resolvedAt"]
    before = _history().read_bytes()
    reload_hub_stores()
    _publish(client, auth_headers, first)
    assert client.get("/v1/alerts", headers=officer_headers).json()["items"][0] == resolved
    assert forecasts.forecasting_service.latest_items()[0].predictedIncidence == 20
    _publish(client, auth_headers, second)
    reload_hub_stores()
    assert _history().read_bytes() == before
    assert len(json.loads(before)["batches"]) == 2
    assert client.get("/v1/alerts", headers=officer_headers).json()["items"][0] == resolved
    latest = client.get("/v1/forecasts/COL", headers=officer_headers).json()
    assert latest["predictedIncidence"] == 20


@pytest.mark.parametrize("change", ["current", "confidence", "order", "missing", "stale"])
def test_reject_conflicting_or_unseen_older_batch(client, auth_headers, change):
    _publish(client, auth_headers, _weekly(FIRST, 10))
    _publish(client, auth_headers, _weekly(SECOND, 20))
    reload_hub_stores()
    before = _history().read_bytes()
    body = _weekly(FIRST, 10)
    if change == "current":
        body = _weekly(SECOND, 21)
    elif change == "confidence":
        body["items"][-1]["confidenceHigh"] = 17
    elif change == "order":
        body["items"].reverse()
    elif change == "missing":
        body["items"].pop()
    else:
        body = _weekly("2026-12-19T10:00:00+05:30", 15, version="weekly-v2")
    response = client.post(PATH, headers=auth_headers, json=body)
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert _history().read_bytes() == before
    assert forecasts.forecasting_service.latest_items()[0].predictedIncidence == 20
    assert alerts.alert_service.list_alerts()[0].createdAt.day == 19


def test_legacy_out_of_order_history_uses_newest_issue(client, auth_headers):
    _publish(client, auth_headers, _weekly(FIRST, 10))
    _publish(client, auth_headers, _weekly(SECOND, 20))
    payload = json.loads(_history().read_bytes())
    payload["batches"].append(payload["batches"][0])
    _history().write_text(json.dumps(payload), encoding="utf-8")
    reload_hub_stores()
    assert forecasts.forecasting_service.latest_items()[0].predictedIncidence == 20


def test_failed_postgres_save_is_not_a_receipt(monkeypatch):
    # Substitute only the PostgreSQL transport; exercise the real service and payload.
    stored = {}
    monkeypatch.setattr(forecasts, "postgres_enabled", lambda: True)
    monkeypatch.setattr(forecasts, "load_payload", stored.get)

    def unavailable(store, payload):
        raise OSError("unavailable")

    monkeypatch.setattr(forecasts, "save_payload", unavailable)
    batch = ForecastBatch.model_validate(_weekly(FIRST, 10))
    service = forecasts.ForecastingService()
    with pytest.raises(OSError):
        service.accept_batch(batch)
    assert service.latest_items() == []
    monkeypatch.setattr(forecasts, "save_payload", stored.__setitem__)
    assert service.accept_batch(batch) == 75
    assert forecasts.ForecastingService().accept_batch(batch) == 75
    assert len(stored["forecasts"]["batches"]) == 1


@pytest.mark.parametrize("recover", ["retry", "restart"])
def test_repair_interrupted_alert_write(client, auth_headers, monkeypatch, recover):
    _publish(client, auth_headers, _weekly(FIRST, 10))

    def unavailable(path, payload):
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(alerts, "write_json", unavailable)
        with pytest.raises(OSError):
            _publish(client, auth_headers, _weekly(SECOND, 20))
    if recover == "retry":
        _publish(client, auth_headers, _weekly(SECOND, 20))
    reload_hub_stores()
    assert len(json.loads(_history().read_bytes())["batches"]) == 2
    assert alerts.alert_service.list_alerts()[0].createdAt.day == 19


@pytest.mark.parametrize("filename", ["forecasts.json", "alerts.json"])
def test_corrupt_history_or_triage_is_not_treated_as_empty(filename):
    path = _history().with_name(filename)
    path.write_text("{", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        reload_hub_stores()
    assert path.read_text(encoding="utf-8") == "{"


def test_missing_forecast_file_does_not_erase_saved_alerts(client, auth_headers):
    _publish(client, auth_headers, _weekly(FIRST, 10))
    path = _history().with_name("alerts.json")
    before = path.read_bytes()
    _history().unlink()
    reload_hub_stores()
    assert path.read_bytes() == before


def test_demo_seed_does_not_replace_real_forecasts(client, auth_headers):
    from app.services.demo_seed import seed_demo_hub

    _publish(client, auth_headers, _weekly(FIRST, 10))
    seed_demo_hub()
    assert forecasts.forecasting_service.latest_items()[0].modelVersion == "weekly-v1"
