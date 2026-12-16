"""HITL CNN label review + ML export."""

from __future__ import annotations

from io import BytesIO

from PIL import Image


def _png() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (32, 32), (20, 160, 40)).save(buf, format="PNG")
    return buf.getvalue()


def test_submit_review_and_export(
    client, auth_headers, citizen_headers, officer_headers, tmp_path, monkeypatch
):
    monkeypatch.setenv("HITL_REVIEWS_DIR", str(tmp_path / "hitl"))
    from app.core.config import get_settings

    get_settings.cache_clear()

    create = client.post(
        "/v1/reports",
        headers=citizen_headers,
        data={"latitude": "6.9", "longitude": "79.8"},
        files={"photo": ("a.png", _png(), "image/png")},
    )
    assert create.status_code == 201
    report_id = create.json()["id"]

    # Inject CNN result via internal ingest
    ingest = client.post(
        "/v1/internal/ml/cnn-results",
        headers=auth_headers,
        json={
            "modelVersion": "cnn-torch-v1-2026.12.10",
            "items": [
                {
                    "reportId": report_id,
                    "label": "uncertain",
                    "confidence": 0.4,
                    "modelVersion": "cnn-torch-v1-2026.12.10",
                    "analyzedAt": "2026-12-10T00:00:00Z",
                }
            ],
        },
    )
    assert ingest.status_code == 202

    detail = client.get(f"/v1/reports/{report_id}", headers=citizen_headers)
    assert detail.status_code == 200
    assert detail.json()["needsReview"] is True

    review = client.post(
        f"/v1/reports/{report_id}/cnn-review",
        headers=officer_headers,
        json={
            "correctedLabel": "breeding_likely",
            "action": "relabel",
            "notes": "tires with water",
            "reviewer": "phi_colombo",
        },
    )
    assert review.status_code == 201
    body = review.json()
    assert body["correctedLabel"] == "breeding_likely"
    assert body["reportId"] == report_id

    detail2 = client.get(f"/v1/reports/{report_id}", headers=citizen_headers)
    assert detail2.json()["needsReview"] is False
    assert detail2.json()["cnnReview"]["correctedLabel"] == "breeding_likely"

    needs = client.get(
        "/v1/reports",
        params={"needsReview": "true"},
        headers=officer_headers,
    )
    assert needs.status_code == 200
    assert needs.json()["pagination"]["total"] == 0

    export = client.get(
        "/v1/internal/ml/cnn-reviews/export",
        headers=auth_headers,
    )
    assert export.status_code == 200
    items = export.json()["items"]
    assert len(items) == 1
    assert items[0]["correctedLabel"] == "breeding_likely"


def test_submit_review_requires_action(
    client, auth_headers, citizen_headers, officer_headers
):
    create = client.post(
        "/v1/reports",
        headers=citizen_headers,
        data={"latitude": "6.9", "longitude": "79.8"},
        files={"photo": ("a.png", _png(), "image/png")},
    )
    assert create.status_code == 201
    report_id = create.json()["id"]

    ingest = client.post(
        "/v1/internal/ml/cnn-results",
        headers=auth_headers,
        json={
            "modelVersion": "cnn-torch-v1-2026.12.10",
            "items": [
                {
                    "reportId": report_id,
                    "label": "uncertain",
                    "confidence": 0.4,
                    "modelVersion": "cnn-torch-v1-2026.12.10",
                    "analyzedAt": "2026-12-10T00:00:00Z",
                }
            ],
        },
    )
    assert ingest.status_code == 202

    review = client.post(
        f"/v1/reports/{report_id}/cnn-review",
        headers=officer_headers,
        json={"correctedLabel": "breeding_likely"},
    )
    assert review.status_code == 400
    assert review.json()["code"] == "validation_error"
