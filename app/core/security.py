"""Auth helpers.

ashmax77: service tokens for ML (`serviceAuth`).
ssg1113: user JWT helpers belong here later — keep them separate.
"""

from fastapi import HTTPException, status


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
