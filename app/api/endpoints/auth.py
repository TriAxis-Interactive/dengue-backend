"""Public login for citizen and officer JWTs."""

from fastapi import APIRouter, HTTPException, status

from app.core.config import get_settings
from app.core.security import create_access_token
from app.models.auth import LoginRequest, LoginResponse

router = APIRouter(tags=["auth"])


@router.post(
    "/auth/login",
    response_model=LoginResponse,
    summary="Log in as a citizen or officer",
    operation_id="login",
)
def login(body: LoginRequest) -> LoginResponse:
    cfg = get_settings()
    role: str | None = None
    if body.username == cfg.officer_username and body.password == cfg.officer_password:
        role = "officer"
    elif body.username == cfg.citizen_username and body.password == cfg.citizen_password:
        role = "citizen"
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthorized", "message": "Invalid username or password"},
        )
    token = create_access_token(
        body.username,
        role,  # type: ignore[arg-type]
        secret=cfg.jwt_secret,
        algorithm=cfg.jwt_algorithm,
        expires_seconds=cfg.jwt_expires_seconds,
    )
    return LoginResponse(
        accessToken=token,
        tokenType="Bearer",
        role=role,  # type: ignore[arg-type]
        expiresIn=cfg.jwt_expires_seconds,
    )
