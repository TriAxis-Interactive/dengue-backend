"""Shared FastAPI dependencies.

Coordinate signature changes with the other owner before editing.
"""

from typing import Annotated, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.security import decode_access_token, verify_service_token

_bearer = HTTPBearer(auto_error=False)


def require_service_auth(
    credentials: Annotated[
        Optional[HTTPAuthorizationCredentials], Depends(_bearer)
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> str:
    """Validate `serviceAuth` bearer token for `/internal/ml/*` routes."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "unauthorized",
                "message": "Missing or invalid service credentials",
            },
            headers={"WWW-Authenticate": "Bearer"},
        )
    verify_service_token(credentials.credentials, settings.service_token)
    return credentials.credentials


def _user_payload(
    credentials: Annotated[Optional[HTTPAuthorizationCredentials], Depends(_bearer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthorized", "message": "Missing or invalid user credentials"},
            headers={"WWW-Authenticate": "Bearer"},
        )
    return decode_access_token(
        credentials.credentials,
        secret=settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def require_user_auth(
    payload: Annotated[dict, Depends(_user_payload)],
) -> dict:
    return payload


def require_officer_auth(
    payload: Annotated[dict, Depends(_user_payload)],
) -> dict:
    if payload.get("role") != "officer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "forbidden", "message": "Officer role required"},
        )
    return payload


ServiceAuth = Annotated[str, Depends(require_service_auth)]
UserAuth = Annotated[dict, Depends(require_user_auth)]
OfficerAuth = Annotated[dict, Depends(require_officer_auth)]
