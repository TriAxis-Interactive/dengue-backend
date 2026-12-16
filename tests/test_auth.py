"""Login and JWT enforcement for public routes."""

from __future__ import annotations

from io import BytesIO

from PIL import Image


def _png() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (32, 32), (20, 160, 40)).save(buf, format="PNG")
    return buf.getvalue()


def test_login_officer_returns_bearer_token(client):
    response = client.post(
        "/v1/auth/login",
        json={"username": "officer", "password": "officer-pass"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["tokenType"] == "Bearer"
    assert body["role"] == "officer"
    assert body["accessToken"]
    assert body["expiresIn"] == 43200


def test_login_missing_password_returns_400(client):
    response = client.post("/v1/auth/login", json={"username": "officer"})
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"


def test_forecasts_without_token_returns_401(client):
    response = client.get("/v1/forecasts")
    assert response.status_code == 401


def test_citizen_forecasts_returns_403(client):
    login = client.post(
        "/v1/auth/login",
        json={"username": "citizen", "password": "citizen-pass"},
    )
    token = login.json()["accessToken"]
    response = client.get(
        "/v1/forecasts",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


def test_citizen_can_post_report(client):
    login = client.post(
        "/v1/auth/login",
        json={"username": "citizen", "password": "citizen-pass"},
    )
    token = login.json()["accessToken"]
    response = client.post(
        "/v1/reports",
        headers={"Authorization": f"Bearer {token}"},
        data={"latitude": "6.9", "longitude": "79.8"},
        files={"photo": ("a.png", _png(), "image/png")},
    )
    assert response.status_code == 201


def test_media_photo_still_unauthenticated(client):
    login = client.post(
        "/v1/auth/login",
        json={"username": "citizen", "password": "citizen-pass"},
    )
    token = login.json()["accessToken"]
    created = client.post(
        "/v1/reports",
        headers={"Authorization": f"Bearer {token}"},
        data={"latitude": "6.9", "longitude": "79.8"},
        files={"photo": ("a.png", _png(), "image/png")},
    )
    photo_path = created.json()["photoUrl"].replace("http://testserver", "")
    photo = client.get(photo_path)
    assert photo.status_code == 200


def test_internal_ml_rejects_officer_jwt(client):
    login = client.post(
        "/v1/auth/login",
        json={"username": "officer", "password": "officer-pass"},
    )
    token = login.json()["accessToken"]
    response = client.post(
        "/v1/internal/ml/forecasts",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "modelVersion": "x",
            "generatedAt": "2026-12-10T06:00:00Z",
            "items": [],
        },
    )
    assert response.status_code in {401, 403}
