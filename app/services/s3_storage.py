"""S3 photo storage (ADR 003). Local UPLOAD_DIR is used when S3_BUCKET is unset."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.core.config import Settings

logger = logging.getLogger(__name__)

_MISSING_CODES = {"NoSuchKey", "NoSuchBucket", "404", "NotFound"}


class PhotoStorageError(Exception):
    """Raised when the configured photo store cannot complete a write or check."""


def s3_enabled(settings: Settings) -> bool:
    return bool(getattr(settings, "s3_bucket", None))


def photo_object_key(report_id: str, suffix: str) -> str:
    return f"reports/{report_id}/photo{suffix.lower()}"


def _s3_client(settings: Settings):
    try:
        import boto3
    except ImportError as exc:
        raise PhotoStorageError("S3_BUCKET set but boto3 is not installed") from exc
    return boto3.client(
        "s3",
        region_name=settings.s3_region or None,
        aws_access_key_id=settings.aws_access_key_id or None,
        aws_secret_access_key=settings.aws_secret_access_key or None,
    )


def _error_code(exc: BaseException) -> str:
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        error = response.get("Error") or {}
        if isinstance(error, dict):
            return str(error.get("Code") or "")
    return ""


def put_report_photo(
    *,
    settings: Settings,
    report_id: str,
    photo_bytes: bytes,
    content_type: str = "image/jpeg",
    suffix: str = ".jpg",
) -> str | None:
    """
    Upload photo to S3 when configured. Returns object key or None.
    When S3 is enabled, PUT failure raises PhotoStorageError (no silent local-only success).
    """
    if not s3_enabled(settings):
        return None
    key = photo_object_key(report_id, suffix)
    try:
        client = _s3_client(settings)
        client.put_object(
            Bucket=settings.s3_bucket,
            Key=key,
            Body=photo_bytes,
            ContentType=content_type,
        )
    except PhotoStorageError:
        raise
    except Exception as exc:  # noqa: BLE001 — map vendor errors to storage failure
        raise PhotoStorageError(f"S3 PUT failed for {key}") from exc
    logger.info("Uploaded report photo to s3://%s/%s", settings.s3_bucket, key)
    return key


def get_report_photo(
    *,
    settings: Settings,
    report_id: str,
    suffix: str,
) -> tuple[bytes, str] | None:
    """Fetch photo bytes + content type from S3. None if missing."""
    if not s3_enabled(settings):
        return None
    key = photo_object_key(report_id, suffix)
    try:
        client = _s3_client(settings)
        response: dict[str, Any] = client.get_object(
            Bucket=settings.s3_bucket, Key=key
        )
        body = response["Body"].read()
        content_type = response.get("ContentType") or "application/octet-stream"
        return body, content_type
    except PhotoStorageError:
        raise
    except Exception as exc:  # noqa: BLE001
        if _error_code(exc) in _MISSING_CODES or type(exc).__name__ == "NoSuchKey":
            return None
        raise PhotoStorageError(f"S3 GET failed for {key}") from exc


def check_s3_ready(settings: Settings) -> None:
    """Raise PhotoStorageError if S3 is configured but the bucket is unreachable."""
    if not s3_enabled(settings):
        return
    try:
        client = _s3_client(settings)
        client.head_bucket(Bucket=settings.s3_bucket)
    except PhotoStorageError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise PhotoStorageError("S3 bucket is not reachable") from exc
