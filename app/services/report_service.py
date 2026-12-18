"""Citizen reports + photo storage; enqueues CNN pending jobs."""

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
from app.services.image_delivery import media_photo_url
from app.services.db import clear_store, load_payload, postgres_enabled, save_payload
from app.services.json_store import read_json, write_json
from app.services.s3_storage import (
    PhotoStorageError,
    get_report_photo as s3_get_report_photo,
    put_report_photo,
    s3_enabled,
)

logger = logging.getLogger(__name__)

_MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def mime_for_suffix(suffix: str, fallback: str | None = None) -> str:
    if fallback and fallback.startswith("image/"):
        return fallback
    return _MIME.get(suffix.lower(), "image/jpeg")


class ReportService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._reports: dict[UUID, Report] = {}
        self._photo_suffix: dict[UUID, str] = {}
        self._loaded = False

    def _path(self) -> Path:
        return Path(get_settings().hub_data_dir) / "reports.json"

    def _ensure_loaded(self) -> None:
        if not self._loaded:
            self.reload()

    def reload(self) -> None:
        payload = (
            load_payload("reports", {"items": []})
            if postgres_enabled()
            else read_json(self._path(), {"items": []})
        )
        reports: dict[UUID, Report] = {}
        suffixes: dict[UUID, str] = {}
        for raw in payload.get("items") or []:
            suffix = str(raw.pop("photoSuffix", ".jpg") or ".jpg")
            report = Report.model_validate(raw)
            reports[report.id] = report
            suffixes[report.id] = suffix if suffix.startswith(".") else f".{suffix}"
        with self._lock:
            self._reports = reports
            self._photo_suffix = suffixes
            self._loaded = True

    def _persist_unlocked(self) -> None:
        items = []
        for report_id, report in self._reports.items():
            row = report.model_dump(mode="json")
            row["photoSuffix"] = self._photo_suffix.get(report_id, ".jpg")
            items.append(row)
        payload = {"items": items}
        if postgres_enabled():
            save_payload("reports", payload)
        else:
            write_json(self._path(), payload)

    def create_report(
        self,
        *,
        latitude: float,
        longitude: float,
        photo_bytes: bytes,
        photo_filename: str | None = None,
        photo_content_type: str | None = None,
        accuracy_meters: float | None = None,
        district_code: DistrictCode | None = None,
        notes: str | None = None,
        captured_at: datetime | None = None,
        settings: Settings | None = None,
    ) -> Report:
        """Persist report + photo and enqueue CNN pending job."""
        cfg = settings or get_settings()
        self._ensure_loaded()
        now = datetime.now(timezone.utc)
        report_id = uuid4()
        suffix = Path(photo_filename or "photo.jpg").suffix or ".jpg"
        suffix = suffix.lower()
        content_type = mime_for_suffix(suffix, photo_content_type)

        if s3_enabled(cfg):
            put_report_photo(
                settings=cfg,
                report_id=str(report_id),
                photo_bytes=photo_bytes,
                content_type=content_type,
                suffix=suffix,
            )
            write_local = cfg.photo_local_cache
        else:
            write_local = True

        photo_path: Path | None = None
        if write_local:
            upload_root = Path(cfg.upload_dir)
            upload_root.mkdir(parents=True, exist_ok=True)
            photo_path = upload_root / f"{report_id}{suffix}"
            try:
                photo_path.write_bytes(photo_bytes)
            except OSError:
                if s3_enabled(cfg):
                    logger.warning(
                        "Local photo cache write failed for %s; S3 remains source of truth",
                        report_id,
                    )
                    photo_path = None
                else:
                    raise

        photo_url = media_photo_url(str(report_id), cfg)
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
            self._photo_suffix[report_id] = suffix
            self._persist_unlocked()

        cnn_service.enqueue_pending(
            PendingPhotoJob(
                reportId=report_id,
                photoUrl=photo_url,
                districtCode=district_code,
                createdAt=now,
            )
        )
        logger.info(
            "Created report id=%s enqueued_cnn=1 photo=%s s3=%s",
            report_id,
            photo_path.name if photo_path else suffix,
            s3_enabled(cfg),
        )
        return report

    def get_report(self, report_id: UUID) -> Report | None:
        self._ensure_loaded()
        with self._lock:
            report = self._reports.get(report_id)
            if report is None:
                return None
            cnn = cnn_service.get_result(report_id)
            if cnn is not None:
                report = report.model_copy(update={"cnn": cnn})
        review = hitl_service.get_review(report_id)
        return report.model_copy(
            update={
                "cnnReview": review,
                "needsReview": hitl_service.needs_review(report),
            }
        )

    def update_status(self, report_id: UUID, status: ReportStatus) -> Report | None:
        self._ensure_loaded()
        now = datetime.now(timezone.utc)
        with self._lock:
            report = self._reports.get(report_id)
            if report is None:
                return None
            updated = report.model_copy(update={"status": status, "updatedAt": now})
            self._reports[report_id] = updated
            self._persist_unlocked()
        return self.get_report(report_id)

    def apply_cnn_status(self, report_id: UUID) -> None:
        """Persist analyzed after CNN unless an officer already closed or rejected."""
        self._ensure_loaded()
        now = datetime.now(timezone.utc)
        with self._lock:
            report = self._reports.get(report_id)
            if report is None:
                return
            if report.status in {ReportStatus.rejected, ReportStatus.closed}:
                return
            self._reports[report_id] = report.model_copy(
                update={"status": ReportStatus.analyzed, "updatedAt": now}
            )
            self._persist_unlocked()

    def backfill_analyzed_from_cnn(self) -> None:
        """Upgrade pre-0.1.3 queued/submitted rows that already have CNN results."""
        self._ensure_loaded()
        now = datetime.now(timezone.utc)
        changed = False
        with self._lock:
            for report_id, report in list(self._reports.items()):
                if report.status not in {ReportStatus.submitted, ReportStatus.queued}:
                    continue
                if cnn_service.get_result(report_id) is None:
                    continue
                self._reports[report_id] = report.model_copy(
                    update={"status": ReportStatus.analyzed, "updatedAt": now}
                )
                changed = True
            if changed:
                self._persist_unlocked()

    def list_reports(self) -> list[Report]:
        self._ensure_loaded()
        with self._lock:
            ids = list(self._reports.keys())
        return [r for rid in ids if (r := self.get_report(rid)) is not None]

    def photo_suffix(self, report_id: UUID) -> str:
        self._ensure_loaded()
        with self._lock:
            return self._photo_suffix.get(report_id, ".jpg")

    def photo_path(self, report_id: UUID, settings: Settings | None = None) -> Path | None:
        cfg = settings or get_settings()
        root = Path(cfg.upload_dir)
        matches = list(root.glob(f"{report_id}.*"))
        return matches[0] if matches else None

    def load_photo_bytes(
        self,
        report_id: UUID,
        settings: Settings | None = None,
    ) -> tuple[bytes, str] | None:
        """Return photo bytes. S3 is source of truth when configured; local is fallback/cache."""
        cfg = settings or get_settings()
        suffix = self.photo_suffix(report_id)
        if s3_enabled(cfg):
            try:
                fetched = s3_get_report_photo(
                    settings=cfg, report_id=str(report_id), suffix=suffix
                )
            except PhotoStorageError:
                fetched = None
                logger.warning("S3 GET failed for report %s; trying local cache", report_id)
            if fetched is not None:
                return fetched
        path = self.photo_path(report_id, cfg)
        if path is not None and path.is_file():
            return path.read_bytes(), mime_for_suffix(path.suffix)
        return None

    def clear(self) -> None:
        with self._lock:
            self._reports.clear()
            self._photo_suffix.clear()
            self._loaded = True
            if postgres_enabled():
                clear_store("reports")
            path = self._path()
            if path.is_file():
                path.unlink()


report_service = ReportService()
