"""Optional S3 photo storage (ADR 003). Falls back to local UPLOAD_DIR when unset."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.core.config import Settings

logger = logging.getLogger(__name__)


def s3_enabled(settings: Settings) -> bool:
    return bool(getattr(settings, "s3_bucket", None))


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
    """
    if not s3_enabled(settings):
        return None
    try:
        import boto3
    except ImportError:
        logger.warning("S3_BUCKET set but boto3 not installed; skipping upload")
        return None

    key = f"reports/{report_id}/photo{suffix.lower()}"
    client = boto3.client(
        "s3",
        region_name=settings.s3_region or None,
        aws_access_key_id=settings.aws_access_key_id or None,
        aws_secret_access_key=settings.aws_secret_access_key or None,
    )
    client.put_object(
        Bucket=settings.s3_bucket,
        Key=key,
        Body=photo_bytes,
        ContentType=content_type,
    )
    logger.info("Uploaded report photo to s3://%s/%s", settings.s3_bucket, key)
    return key
