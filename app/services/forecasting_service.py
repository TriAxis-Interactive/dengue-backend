"""Accept forecast batches from dengue-ml and hold them for later reads.

Persistence is in-memory for Phase 1 so public GET can wire up later without DB.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.models.forecast import Forecast, ForecastBatch

logger = logging.getLogger(__name__)


@dataclass
class StoredBatch:
    model_version: str
    generated_at: datetime
    received_at: datetime
    items: list[Forecast] = field(default_factory=list)


class ForecastingService:
    """Thread-safe in-memory forecast store."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._batches: list[StoredBatch] = []

    def accept_batch(self, batch: ForecastBatch) -> int:
        """Store a batch; return number of forecast items accepted."""
        received = datetime.now(timezone.utc)
        stored = StoredBatch(
            model_version=batch.modelVersion,
            generated_at=batch.generatedAt,
            received_at=received,
            items=list(batch.items),
        )
        with self._lock:
            self._batches.append(stored)
            total_batches = len(self._batches)
        logger.info(
            "Accepted forecast batch modelVersion=%s items=%d batches_stored=%d",
            batch.modelVersion,
            len(batch.items),
            total_batches,
        )
        return len(batch.items)

    def latest_items(self) -> list[Forecast]:
        """Return items from the most recently accepted batch (empty if none)."""
        with self._lock:
            if not self._batches:
                return []
            return list(self._batches[-1].items)

    def clear(self) -> None:
        """Reset store (tests)."""
        with self._lock:
            self._batches.clear()


forecasting_service = ForecastingService()
