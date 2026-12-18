"""Runtime settings from environment / .env."""

from functools import lru_cache

from pydantic import Field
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
    jwt_expires_seconds: int = 43200
    officer_username: str = "officer"
    officer_password: str = "officer-pass"
    citizen_username: str = "citizen"
    citizen_password: str = "citizen-pass"
    cors_origins: str = (
        "http://localhost:3000,http://localhost:8081,"
        "http://127.0.0.1:8081,http://localhost:19006"
    )
    # Public base used when building photoUrl for ML download (no trailing slash)
    public_base_url: str = "http://127.0.0.1:8000/v1"
    upload_dir: str = "data/uploads"
    # When S3_BUCKET is unset, local UPLOAD_DIR is the photo store (dev).
    # When set, S3 is source of truth; local disk is optional cache.
    photo_local_cache: bool = True
    s3_bucket: str = ""
    s3_region: str = ""
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    # HITL CNN reviews (ADR 005) — append-only JSONL for ML export
    hitl_reviews_dir: str = "data/hitl"
    # JSON hub stores (v1 durability; swap for a DB later without API changes)
    hub_data_dir: str = "data/hub"
    # Empty → JSON hub. Set → Postgres tables for hub metadata.
    database_url: str = ""
    # CNN image delivery: pull (today's ML loop) | push (reserved hook)
    cnn_delivery: str = "pull"
    cnn_push_url: str = ""
    # Flow 1 prep — weekly case/weather drop + future ML trigger (no ML call yet)
    weekly_cases_drop_path: str = "data/incoming/weekly_cases.csv"
    weekly_weather_drop_path: str = "data/incoming/weekly_weather.csv"
    ml_ingest_trigger_url: str = ""
    # When true, seed synthetic reports/forecasts/CNN if the reports store is empty.
    seed_demo: bool = Field(default=False, validation_alias="DENGUE_SEED_DEMO")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
