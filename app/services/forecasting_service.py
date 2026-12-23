"""Accept forecast batches from dengue-ml and hold them for later reads.

Persistence is JSON under HUB_DATA_DIR or a PostgreSQL hub payload.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import get_settings
from app.models.forecast import Forecast, ForecastBatch
from app.services.db import clear_store, load_payload, postgres_enabled, save_payload
from app.services.json_store import read_json, write_json

logger = logging.getLogger(__name__)


class ForecastBatchError(ValueError):
    """An issue conflicts with an existing receipt or predates the latest issue."""


def _issue_time(value: datetime) -> datetime:
    # Older clients could submit an offset-free timestamp; interpret it as UTC.
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


@dataclass
class StoredBatch:
    model_version: str
    generated_at: datetime
    received_at: datetime
    items: list[Forecast] = field(default_factory=list)


class ForecastingService:
    """Serialize receipt checks and durable writes within a single hub process."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._batches: list[StoredBatch] = []
        self._loaded = False

    def _path(self) -> Path:
        return Path(get_settings().hub_data_dir) / "forecasts.json"

    def reload(self) -> None:
        with self._lock:
            self._reload_unlocked()

    def _reload_unlocked(self) -> None:
        payload = (
            load_payload("forecasts", {"batches": []})
            if postgres_enabled()
            else read_json(self._path(), {"batches": []}, strict=True)
        )
        batches: list[StoredBatch] = []
        for raw in payload["batches"]:
            items = [Forecast.model_validate(item) for item in raw["items"]]
            batches.append(
                StoredBatch(
                    model_version=raw["model_version"],
                    generated_at=_issue_time(datetime.fromisoformat(raw["generated_at"])),
                    received_at=datetime.fromisoformat(raw["received_at"]),
                    items=items,
                )
            )
        # Pre-idempotency stores can end with an older retry.
        self._batches = sorted(batches, key=lambda b: b.generated_at)
        self._loaded = True

    def _persist_unlocked(self, batches: list[StoredBatch]) -> None:
        payload = {
            "batches": [
                {
                    "model_version": b.model_version,
                    "generated_at": b.generated_at.isoformat(),
                    "received_at": b.received_at.isoformat(),
                    "items": [i.model_dump(mode="json") for i in b.items],
                }
                for b in batches
            ]
        }
        if postgres_enabled():
            save_payload("forecasts", payload)
        else:
            write_json(self._path(), payload)

    def accept_batch(self, batch: ForecastBatch) -> int:
        """Return the original count on exact retries, including historical ones."""
        generated = _issue_time(batch.generatedAt)
        issue = (batch.modelVersion, generated)
        with self._lock:
            if not self._loaded:
                self._reload_unlocked()
            for previous in reversed(self._batches):
                if previous.generated_at < generated:
                    break
                if (previous.model_version, previous.generated_at) != issue:
                    continue
                if previous.items != batch.items:
                    raise ForecastBatchError(
                        "Different items already accepted for this modelVersion and generatedAt"
                    )
                return len(previous.items)
            if self._batches and generated < self._batches[-1].generated_at:
                raise ForecastBatchError("generatedAt predates the latest accepted forecast")

            stored = StoredBatch(
                model_version=batch.modelVersion,
                generated_at=generated,
                received_at=datetime.now(timezone.utc),
                items=[item.model_copy() for item in batch.items],
            )
            batches = [*self._batches, stored]
            self._persist_unlocked(batches)
            self._batches = batches
            total_batches = len(self._batches)
        logger.info(
            "Accepted forecast batch modelVersion=%s items=%d batches_stored=%d",
            batch.modelVersion,
            len(batch.items),
            total_batches,
        )
        return len(batch.items)

    def latest_items(self) -> list[Forecast]:
        """Return items from the newest issue (empty if none)."""
        with self._lock:
            if not self._loaded:
                self._reload_unlocked()
            if not self._batches:
                return []
            return [item.model_copy() for item in self._batches[-1].items]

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
            self._loaded = True
            if postgres_enabled():
                clear_store("forecasts")
            path = self._path()
            if path.is_file():
                path.unlink()


forecasting_service = ForecastingService()
