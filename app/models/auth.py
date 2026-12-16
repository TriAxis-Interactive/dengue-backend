"""Login request/response models (OpenAPI 0.1.2)."""

from typing import Literal

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class LoginResponse(BaseModel):
    accessToken: str
    tokenType: Literal["Bearer"] = "Bearer"
    role: Literal["citizen", "officer"]
    expiresIn: int
