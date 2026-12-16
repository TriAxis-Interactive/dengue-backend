"""Persist authority CNN label reviews for ML export (ADR 005)."""

from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from app.core.config import Settings, get_settings
from app.models.cnn import CnnLabel
from app.models.hitl import CnnLabelReview, CnnLabelReviewCreate, CnnReviewAction
from app.models.report import Report
from app.services.db import clear_store, load_payload, postgres_enabled, save_payload

logger = logging.getLogger(__name__)


class HitlService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_report: dict[UUID, CnnLabelReview] = {}
        self._loaded = False

    def _store_path(self, settings: Settings) -> Path:
        root = Path(settings.hitl_reviews_dir)
        root.mkdir(parents=True, exist_ok=True)
        return root / "cnn_reviews.jsonl"

    def _ensure_loaded(self) -> None:
        if not self._loaded:
            self.reload()

    def reload(self, settings: Settings | None = None) -> None:
        cfg = settings or get_settings()
        by_report: dict[UUID, CnnLabelReview] = {}
        if postgres_enabled():
            payload = load_payload("hitl_reviews", {"items": []})
            for raw in payload.get("items") or []:
                review = CnnLabelReview.model_validate(raw)
                by_report[review.reportId] = review
            with self._lock:
                self._by_report = by_report
                self._loaded = True
            return
        path = Path(cfg.hitl_reviews_dir) / "cnn_reviews.jsonl"
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    review = CnnLabelReview.model_validate_json(line)
                except (ValueError, json.JSONDecodeError):
                    logger.warning("Skipping invalid HITL JSONL line")
                    continue
                by_report[review.reportId] = review
        with self._lock:
            self._by_report = by_report
            self._loaded = True

    def _append_disk(self, review: CnnLabelReview, settings: Settings) -> None:
        path = self._store_path(settings)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(review.model_dump_json() + "\n")

    def submit_review(
        self,
        report: Report,
        body: CnnLabelReviewCreate,
        *,
        settings: Settings | None = None,
    ) -> CnnLabelReview:
        cfg = settings or get_settings()
        self._ensure_loaded()
        now = datetime.now(timezone.utc)
        model_label = report.cnn.label if report.cnn else None
        model_conf = report.cnn.confidence if report.cnn else None
        action = body.action
        if (
            action == CnnReviewAction.confirm
            and model_label is not None
            and body.correctedLabel == model_label
        ):
            action = CnnReviewAction.confirm
        elif action == CnnReviewAction.confirm:
            action = CnnReviewAction.relabel

        review = CnnLabelReview(
            reportId=report.id,
            correctedLabel=body.correctedLabel,
            action=action,
            notes=body.notes,
            reviewer=body.reviewer or "authority",
            reviewedAt=now,
            modelLabel=model_label,
            modelConfidence=model_conf,
            photoUrl=report.photoUrl,
        )
        with self._lock:
            self._by_report[report.id] = review
            if postgres_enabled():
                save_payload(
                    "hitl_reviews",
                    {
                        "items": [
                            item.model_dump(mode="json")
                            for item in self._by_report.values()
                        ]
                    },
                )
            else:
                self._append_disk(review, cfg)
        logger.info(
            "HITL review reportId=%s label=%s action=%s",
            report.id,
            review.correctedLabel.value,
            review.action.value,
        )
        return review

    def get_review(self, report_id: UUID) -> CnnLabelReview | None:
        self._ensure_loaded()
        with self._lock:
            return self._by_report.get(report_id)

    def list_reviews(self) -> list[CnnLabelReview]:
        self._ensure_loaded()
        with self._lock:
            return list(self._by_report.values())

    def needs_review(self, report: Report) -> bool:
        """True when CNN exists, not yet reviewed, and is uncertain or low-confidence."""
        if report.cnn is None:
            return False
        self._ensure_loaded()
        with self._lock:
            if report.id in self._by_report:
                return False
        if report.cnn.label == CnnLabel.uncertain:
            return True
        return report.cnn.confidence < 0.65

    def clear(self) -> None:
        with self._lock:
            self._by_report.clear()
            self._loaded = True
            if postgres_enabled():
                clear_store("hitl_reviews")
            path = Path(get_settings().hitl_reviews_dir) / "cnn_reviews.jsonl"
            if path.is_file():
                path.unlink()


hitl_service = HitlService()
