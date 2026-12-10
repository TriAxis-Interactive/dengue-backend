"""Shared FastAPI dependencies.

Coordinate signature changes with the other owner before editing.
"""

from typing import Annotated, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.security import verify_service_token

_service_bearer = HTTPBearer(auto_error=False)


def require_service_auth(
    credentials: Annotated[
        Optional[HTTPAuthorizationCredentials], Depends(_service_bearer)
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


ServiceAuth = Annotated[str, Depends(require_service_auth)]
