"""Auth helpers.

Service tokens for ML (`serviceAuth`).
User JWTs for citizen/officer (`bearerAuth`).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import jwt
from fastapi import HTTPException, status

Role = Literal["citizen", "officer"]


def verify_service_token(presented: str, expected: str) -> None:
    """Raise 401 if the bearer token does not match SERVICE_TOKEN."""
    if not expected or presented != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "unauthorized",
                "message": "Missing or invalid service credentials",
            },
            headers={"WWW-Authenticate": "Bearer"},
        )


def create_access_token(
    sub: str,
    role: Role,
    *,
    secret: str,
    algorithm: str,
    expires_seconds: int,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "role": role,
        "exp": now + timedelta(seconds=expires_seconds),
        "iat": now,
    }
    return jwt.encode(payload, secret, algorithm=algorithm)


def decode_access_token(token: str, *, secret: str, algorithm: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, secret, algorithms=[algorithm])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthorized", "message": "Missing or invalid user credentials"},
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    role = payload.get("role")
    sub = payload.get("sub")
    if role not in {"citizen", "officer"} or not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthorized", "message": "Missing or invalid user credentials"},
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload
