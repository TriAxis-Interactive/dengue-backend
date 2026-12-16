"""S3 PUT/GET behind the backend media route (mocked boto3)."""

from __future__ import annotations

import io
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import get_settings

PENDING = "/v1/internal/ml/photos/pending"


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), (20, 160, 40)).save(buf, format="PNG")
    return buf.getvalue()


class FakeBody:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def read(self) -> bytes:
        return self._data


class FakeS3:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], tuple[bytes, str]] = {}
        self.put_calls = 0
        self.fail_put = False
        self.fail_head = False

    def put_object(self, Bucket, Key, Body, ContentType):
        self.put_calls += 1
        if self.fail_put:
            raise RuntimeError("put failed")
        self.objects[(Bucket, Key)] = (Body, ContentType)

    def get_object(self, Bucket, Key):
        stored = self.objects.get((Bucket, Key))
        if stored is None:
            err = Exception("missing")
            err.response = {"Error": {"Code": "NoSuchKey"}}  # type: ignore[attr-defined]
            raise err
        body, content_type = stored
        return {"Body": FakeBody(body), "ContentType": content_type}

    def head_bucket(self, Bucket):
        if self.fail_head:
            raise RuntimeError("down")
        return {}


def _enable_s3(monkeypatch, fake: FakeS3, *, local_cache: bool = True) -> None:
    monkeypatch.setenv("S3_BUCKET", "test-bucket")
    monkeypatch.setenv("S3_REGION", "ap-south-1")
    monkeypatch.setenv("PHOTO_LOCAL_CACHE", "true" if local_cache else "false")
    get_settings.cache_clear()
    monkeypatch.setattr(
        "app.services.s3_storage._s3_client", lambda _settings: fake
    )


def test_s3_put_keeps_http_photo_url_and_omits_s3_key(
    client: TestClient,
    auth_headers: dict[str, str],
    citizen_headers: dict[str, str],
    monkeypatch,
) -> None:
    fake = FakeS3()
    _enable_s3(monkeypatch, fake)
    png = _png_bytes()
    response = client.post(
        "/v1/reports",
        headers=citizen_headers,
        data={"latitude": "6.9", "longitude": "79.8"},
        files={"photo": ("photo.png", png, "image/png")},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["photoUrl"].startswith("http")
    assert "/media/reports/" in body["photoUrl"]
    assert "s3://" not in body["photoUrl"]
    assert fake.put_calls == 1
    assert any(key[1].endswith("/photo.png") for key in fake.objects)

    pending = client.get(PENDING, headers=auth_headers)
    items = pending.json()["items"]
    assert len(items) == 1
    assert items[0]["photoUrl"] == body["photoUrl"]
    assert "s3Key" not in items[0]
    assert "s3Bucket" not in items[0]


def test_s3_put_failure_rejects_report(
    client: TestClient,
    auth_headers: dict[str, str],
    citizen_headers: dict[str, str],
    monkeypatch,
) -> None:
    fake = FakeS3()
    fake.fail_put = True
    _enable_s3(monkeypatch, fake)
    response = client.post(
        "/v1/reports",
        headers=citizen_headers,
        data={"latitude": "6.9", "longitude": "79.8"},
        files={"photo": ("photo.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 503
    listed = client.get("/v1/reports", headers=citizen_headers)
    assert listed.json()["pagination"]["total"] == 0
    pending = client.get(PENDING, headers=auth_headers)
    assert pending.json()["pagination"]["total"] == 0


def test_s3_get_serves_media_without_local_file(
    client: TestClient, citizen_headers: dict[str, str], monkeypatch
) -> None:
    fake = FakeS3()
    _enable_s3(monkeypatch, fake, local_cache=False)
    png = _png_bytes()
    created = client.post(
        "/v1/reports",
        headers=citizen_headers,
        data={"latitude": "6.9", "longitude": "79.8"},
        files={"photo": ("photo.png", png, "image/png")},
    )
    assert created.status_code == 201, created.text
    report_id = created.json()["id"]
    photo = client.get(f"/v1/media/reports/{report_id}/photo")
    assert photo.status_code == 200
    assert photo.content == png
    assert photo.headers["content-type"].startswith("image/png")


def test_s3_get_missing_returns_404(
    client: TestClient, citizen_headers: dict[str, str], monkeypatch
) -> None:
    fake = FakeS3()
    _enable_s3(monkeypatch, fake, local_cache=False)
    created = client.post(
        "/v1/reports",
        headers=citizen_headers,
        data={"latitude": "6.9", "longitude": "79.8"},
        files={"photo": ("photo.png", _png_bytes(), "image/png")},
    )
    report_id = created.json()["id"]
    fake.objects.clear()
    photo = client.get(f"/v1/media/reports/{report_id}/photo")
    assert photo.status_code == 404


def test_ready_checks_s3_when_configured(client: TestClient, monkeypatch) -> None:
    fake = FakeS3()
    _enable_s3(monkeypatch, fake)
    ok = client.get("/v1/ready")
    assert ok.status_code == 200
    fake.fail_head = True
    down = client.get("/v1/ready")
    assert down.status_code == 503
    assert down.json()["status"] == "unavailable"


def test_local_only_path_still_works(
    client: TestClient, auth_headers, citizen_headers
) -> None:
    response = client.post(
        "/v1/reports",
        headers=citizen_headers,
        data={"latitude": "6.9", "longitude": "79.8"},
        files={"photo": ("photo.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 201
    photo = client.get(f"/v1/media/reports/{response.json()['id']}/photo")
    assert photo.status_code == 200
    pending = client.get(PENDING, headers=auth_headers)
    assert "s3Key" not in pending.json()["items"][0]
