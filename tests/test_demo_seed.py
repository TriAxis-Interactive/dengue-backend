"""Synthetic hub seed for live demos without dengue-ml."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_seed_demo_populates_empty_hub(
    client: TestClient,
    officer_headers: dict[str, str],
) -> None:
    from app.services.demo_seed import seed_demo_hub

    assert seed_demo_hub() is True
    reports = client.get("/v1/reports", headers=officer_headers).json()["items"]
    assert len(reports) == 4
    assert {r["districtCode"] for r in reports} == {"COL", "GAM", "KAL", "KAN"}
    assert all("/media/reports/" in (r["photoUrl"] or "") for r in reports)
    forecasts = client.get(
        "/v1/forecasts?horizonDays=14",
        headers=officer_headers,
    ).json()["items"]
    assert any(
        f["districtCode"] == "COL" and f["riskLevel"] == "very_high" for f in forecasts
    )
    alerts = client.get("/v1/alerts", headers=officer_headers).json()["items"]
    assert any(a["level"] == "critical" for a in alerts)
    assert any(a["level"] == "warning" for a in alerts)


def test_seed_demo_is_noop_when_reports_exist(
    client: TestClient,
    officer_headers: dict[str, str],
) -> None:
    from app.services.demo_seed import seed_demo_hub

    assert seed_demo_hub() is True
    assert seed_demo_hub() is False
    listed = client.get("/v1/reports", headers=officer_headers).json()
    assert listed["pagination"]["total"] == 4
