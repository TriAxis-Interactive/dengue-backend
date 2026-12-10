"""Pending photo jobs + CNN result store (in-memory Phase 1)."""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from uuid import UUID

from app.models.cnn import CnnAnalysis, CnnResultBatch, PendingPhotoJob

logger = logging.getLogger(__name__)


class CnnService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pending: list[PendingPhotoJob] = []
        self._results: dict[UUID, CnnAnalysis] = {}

    def enqueue_pending(self, job: PendingPhotoJob) -> None:
        """Add a pending photo job (tests / future report upload path)."""
        with self._lock:
            self._pending = [
                j for j in self._pending if j.reportId != job.reportId
            ]
            self._pending.append(job)

    def list_pending(self) -> list[PendingPhotoJob]:
        with self._lock:
            return list(self._pending)

    def accept_results(self, batch: CnnResultBatch) -> int:
        """Store CNN analyses and drop matching pending jobs."""
        with self._lock:
            for item in batch.items:
                self._results[item.reportId] = item
                self._pending = [
                    j for j in self._pending if j.reportId != item.reportId
                ]
            stored = len(batch.items)
        logger.info(
            "Accepted CNN batch modelVersion=%s items=%d pending_left=%d",
            batch.modelVersion,
            stored,
            len(self._pending),
        )
        return stored

    def get_result(self, report_id: UUID) -> CnnAnalysis | None:
        with self._lock:
            return self._results.get(report_id)

    def clear(self) -> None:
        with self._lock:
            self._pending.clear()
            self._results.clear()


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
