"""Backend-mediated CNN image delivery. ML always sees HTTP photoUrl."""

from __future__ import annotations

import logging
from urllib.parse import urlparse

from app.core.config import Settings, get_settings
from app.models.cnn import PendingPhotoJob
from app.services.s3_storage import s3_enabled

logger = logging.getLogger(__name__)


def media_photo_url(report_id: str, settings: Settings) -> str:
    base = settings.public_base_url.rstrip("/")
    return f"{base}/media/reports/{report_id}/photo"


def adapt_pending_job(
    job: PendingPhotoJob,
    settings: Settings | None = None,
) -> PendingPhotoJob:
    """Ensure pending jobs carry a backend HTTP photoUrl and no S3 bypass fields."""
    cfg = settings or get_settings()
    photo_url = job.photoUrl
    parsed = urlparse(photo_url)
    if parsed.scheme == "s3" or not photo_url:
        photo_url = media_photo_url(str(job.reportId), cfg)
    return job.model_copy(
        update={
            "photoUrl": photo_url,
            "s3Key": None,
            "s3Bucket": None,
        }
    )


def list_pending_for_ml(jobs: list[PendingPhotoJob]) -> list[PendingPhotoJob]:
    cfg = get_settings()
    return [adapt_pending_job(job, cfg) for job in jobs]


def maybe_push_cnn_image(job: PendingPhotoJob, settings: Settings | None = None) -> None:
    """
    Reserved push hook. Default CNN_DELIVERY=pull leaves the job on the pending queue.
    Do not POST to ML until dengue-ml is allowed to accept push.
    """
    cfg = settings or get_settings()
    mode = (cfg.cnn_delivery or "pull").strip().lower()
    if mode != "push":
        return
    logger.warning(
        "CNN_DELIVERY=push is reserved (url=%s); job %s stays on the pull queue",
        cfg.cnn_push_url or "(unset)",
        job.reportId,
    )


def delivery_notes(settings: Settings | None = None) -> dict[str, str | bool]:
    cfg = settings or get_settings()
    return {
        "cnnDelivery": (cfg.cnn_delivery or "pull").strip().lower(),
        "s3Enabled": s3_enabled(cfg),
        "mediaIsBackend": True,
    }
