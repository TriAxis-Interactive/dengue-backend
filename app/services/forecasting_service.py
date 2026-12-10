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

    def list_forecasts(
        self,
        *,
        district_code: str | None = None,
        horizon_days: int | None = None,
    ) -> list[Forecast]:
        """Filter latest batch items (OpenAPI listForecasts)."""
        items = self.latest_items()
        if district_code is not None:
            code = district_code.upper()
            items = [i for i in items if i.districtCode.value == code]
        if horizon_days is not None:
            items = [i for i in items if i.horizonDays == horizon_days]
        return sorted(
            items,
            key=lambda i: (i.districtCode.value, i.horizonDays),
        )

    def get_forecast(
        self,
        district_code: str,
        *,
        horizon_days: int = 14,
    ) -> Forecast | None:
        """Return one district forecast for a horizon (OpenAPI getForecastByDistrict)."""
        code = district_code.upper()
        for item in self.latest_items():
            if item.districtCode.value == code and item.horizonDays == horizon_days:
                return item
        return None

    def clear(self) -> None:
        """Reset store (tests)."""
        with self._lock:
            self._batches.clear()


forecasting_service = ForecastingService()
