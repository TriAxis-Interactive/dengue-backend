"""Runtime settings from environment / .env."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    api_prefix: str = "/v1"
    service_token: str = "change-me-ml-service"
    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    cors_origins: str = "http://localhost:3000,http://localhost:8081"
    # Public base used when building photoUrl for ML download (no trailing slash)
    public_base_url: str = "http://127.0.0.1:8000/v1"
    upload_dir: str = "data/uploads"
    # Optional S3 (ADR 003). When s3_bucket is set, report photos are also uploaded.
    s3_bucket: str = ""
    s3_region: str = ""
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    # HITL CNN reviews (ADR 005) — append-only JSONL for ML export
    hitl_reviews_dir: str = "data/hitl"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
