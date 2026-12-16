"""Pending photo jobs + CNN result store (JSON durability)."""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from app.core.config import get_settings
from app.models.cnn import CnnAnalysis, CnnResultBatch, PendingPhotoJob
from app.services.image_delivery import maybe_push_cnn_image
from app.services.db import clear_store, load_payload, postgres_enabled, save_payload
from app.services.json_store import read_json, write_json

logger = logging.getLogger(__name__)


class CnnService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pending: list[PendingPhotoJob] = []
        self._results: dict[UUID, CnnAnalysis] = {}
        self._loaded = False

    def _pending_path(self) -> Path:
        return Path(get_settings().hub_data_dir) / "cnn_pending.json"

    def _results_path(self) -> Path:
        return Path(get_settings().hub_data_dir) / "cnn_results.json"

    def _ensure_loaded(self) -> None:
        if not self._loaded:
            self.reload()

    def reload(self) -> None:
        if postgres_enabled():
            pending_raw = load_payload("cnn_pending", {"items": []})
            results_raw = load_payload("cnn_results", {"items": []})
        else:
            pending_raw = read_json(self._pending_path(), {"items": []})
            results_raw = read_json(self._results_path(), {"items": []})
        pending = [
            PendingPhotoJob.model_validate(item)
            for item in pending_raw.get("items") or []
        ]
        results: dict[UUID, CnnAnalysis] = {}
        for item in results_raw.get("items") or []:
            analysis = CnnAnalysis.model_validate(item)
            results[analysis.reportId] = analysis
        with self._lock:
            self._pending = pending
            self._results = results
            self._loaded = True

    def _persist_unlocked(self) -> None:
        pending_payload = {"items": [j.model_dump(mode="json") for j in self._pending]}
        results_payload = {
            "items": [r.model_dump(mode="json") for r in self._results.values()]
        }
        if postgres_enabled():
            save_payload("cnn_pending", pending_payload)
            save_payload("cnn_results", results_payload)
        else:
            write_json(self._pending_path(), pending_payload)
            write_json(self._results_path(), results_payload)

    def enqueue_pending(self, job: PendingPhotoJob) -> None:
        """Add a pending photo job (tests / future report upload path)."""
        self._ensure_loaded()
        # Never persist S3 bypass fields; ML fetches via backend HTTP photoUrl.
        job = job.model_copy(update={"s3Key": None, "s3Bucket": None})
        with self._lock:
            self._pending = [
                j for j in self._pending if j.reportId != job.reportId
            ]
            self._pending.append(job)
            self._persist_unlocked()
        maybe_push_cnn_image(job)

    def list_pending(self) -> list[PendingPhotoJob]:
        self._ensure_loaded()
        with self._lock:
            return list(self._pending)

    def accept_results(self, batch: CnnResultBatch) -> int:
        """Store CNN analyses and drop matching pending jobs."""
        self._ensure_loaded()
        with self._lock:
            for item in batch.items:
                self._results[item.reportId] = item
                self._pending = [
                    j for j in self._pending if j.reportId != item.reportId
                ]
            self._persist_unlocked()
            stored = len(batch.items)
            pending_left = len(self._pending)
        logger.info(
            "Accepted CNN batch modelVersion=%s items=%d pending_left=%d",
            batch.modelVersion,
            stored,
            pending_left,
        )
        return stored

    def get_result(self, report_id: UUID) -> CnnAnalysis | None:
        self._ensure_loaded()
        with self._lock:
            return self._results.get(report_id)

    def clear(self) -> None:
        with self._lock:
            self._pending.clear()
            self._results.clear()
            self._loaded = True
            if postgres_enabled():
                clear_store("cnn_pending")
                clear_store("cnn_results")
            for path in (self._pending_path(), self._results_path()):
                if path.is_file():
                    path.unlink()


cnn_service = CnnService()


def seed_demo_pending() -> PendingPhotoJob:
    """Dev helper: one synthetic pending job (solid green PNG data-URL not used)."""
    job = PendingPhotoJob(
        reportId=UUID("11111111-1111-1111-1111-111111111111"),
        photoUrl="https://via.placeholder.com/64/14a028/ffffff.png",
        districtCode=None,
        createdAt=datetime.now(timezone.utc),
    )
    cnn_service.enqueue_pending(job)
    return job
