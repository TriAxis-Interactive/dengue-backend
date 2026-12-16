"""Report create enqueues CNN pending jobs."""

from __future__ import annotations

import io

from fastapi.testclient import TestClient
from PIL import Image

PENDING = "/v1/internal/ml/photos/pending"


def _png_file() -> tuple[str, io.BytesIO, str]:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), (20, 160, 40)).save(buf, format="PNG")
    buf.seek(0)
    return ("photo.png", buf, "image/png")


def test_create_report_enqueues_pending(
    client: TestClient,
    auth_headers: dict[str, str],
    citizen_headers: dict[str, str],
) -> None:
    response = client.post(
        "/v1/reports",
        headers=citizen_headers,
        data={"latitude": "6.9", "longitude": "79.8", "districtCode": "COL"},
        files={"photo": _png_file()},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "queued"
    assert body["photoUrl"].endswith(f"/media/reports/{body['id']}/photo")

    pending = client.get(PENDING, headers=auth_headers)
    assert pending.status_code == 200
    items = pending.json()["items"]
    assert len(items) == 1
    assert items[0]["reportId"] == body["id"]
    assert items[0]["photoUrl"] == body["photoUrl"]

    photo = client.get(body["photoUrl"].replace("http://testserver", ""))
    # TestClient uses relative paths
    photo = client.get(f"/v1/media/reports/{body['id']}/photo")
    assert photo.status_code == 200
    assert len(photo.content) > 10
