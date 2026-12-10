"""Citizen reports + local photo storage; enqueues CNN pending jobs."""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from app.core.config import Settings, get_settings
from app.models.cnn import PendingPhotoJob
from app.models.forecast import DistrictCode
from app.models.report import GeoPoint, Report, ReportStatus
from app.services.cnn_service import cnn_service
from app.services.hitl_service import hitl_service
from app.services.s3_storage import put_report_photo

logger = logging.getLogger(__name__)


class ReportService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._reports: dict[UUID, Report] = {}

    def create_report(
        self,
        *,
        latitude: float,
        longitude: float,
        photo_bytes: bytes,
        photo_filename: str | None = None,
        accuracy_meters: float | None = None,
        district_code: DistrictCode | None = None,
        notes: str | None = None,
        captured_at: datetime | None = None,
        settings: Settings | None = None,
    ) -> Report:
        """Persist report + photo locally and enqueue CNN pending job."""
        cfg = settings or get_settings()
        now = datetime.now(timezone.utc)
        report_id = uuid4()
        upload_root = Path(cfg.upload_dir)
        upload_root.mkdir(parents=True, exist_ok=True)
        suffix = Path(photo_filename or "photo.jpg").suffix or ".jpg"
        photo_path = upload_root / f"{report_id}{suffix.lower()}"
        photo_path.write_bytes(photo_bytes)

        photo_url = f"{cfg.public_base_url.rstrip('/')}/media/reports/{report_id}/photo"
        s3_key = put_report_photo(
            settings=cfg,
            report_id=str(report_id),
            photo_bytes=photo_bytes,
            suffix=suffix,
        )
        report = Report(
            id=report_id,
            status=ReportStatus.queued,
            districtCode=district_code,
            location=GeoPoint(
                latitude=latitude,
                longitude=longitude,
                accuracyMeters=accuracy_meters,
            ),
            notes=notes,
            photoUrl=photo_url,
            capturedAt=captured_at,
            createdAt=now,
            updatedAt=now,
            cnn=None,
        )
        with self._lock:
            self._reports[report_id] = report

        cnn_service.enqueue_pending(
            PendingPhotoJob(
                reportId=report_id,
                photoUrl=photo_url,
                districtCode=district_code,
                createdAt=now,
                s3Key=s3_key,
                s3Bucket=(cfg.s3_bucket or None) if s3_key else None,
            )
        )
        logger.info(
            "Created report id=%s enqueued_cnn=1 photo=%s",
            report_id,
            photo_path.name,
        )
        return report

    def get_report(self, report_id: UUID) -> Report | None:
        with self._lock:
            report = self._reports.get(report_id)
            if report is None:
                return None
            cnn = cnn_service.get_result(report_id)
            updates: dict = {}
            if cnn is not None:
                updates.update(
                    {
                        "cnn": cnn,
                        "status": ReportStatus.analyzed,
                        "updatedAt": datetime.now(timezone.utc),
                    }
                )
            report = report.model_copy(update=updates) if updates else report
        review = hitl_service.get_review(report_id)
        return report.model_copy(
            update={
                "cnnReview": review,
                "needsReview": hitl_service.needs_review(report),
            }
        )

    def list_reports(self) -> list[Report]:
        with self._lock:
            ids = list(self._reports.keys())
        return [r for rid in ids if (r := self.get_report(rid)) is not None]

    def photo_path(self, report_id: UUID, settings: Settings | None = None) -> Path | None:
        cfg = settings or get_settings()
        root = Path(cfg.upload_dir)
        matches = list(root.glob(f"{report_id}.*"))
        return matches[0] if matches else None

    def clear(self) -> None:
        with self._lock:
            self._reports.clear()


report_service = ReportService()
