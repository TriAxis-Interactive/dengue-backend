"""Derive public alerts from the latest stored forecast batch."""

from __future__ import annotations

import threading
import uuid
from pathlib import Path

from app.core.config import get_settings
from datetime import datetime, timezone

from app.models.alert import Alert, AlertLevel, AlertStatus
from app.models.forecast import Forecast, RiskLevel
from app.services.forecasting_service import forecasting_service
from app.services.db import clear_store, load_payload, postgres_enabled, save_payload
from app.services.json_store import read_json, write_json

_ALERT_NAMESPACE = uuid.UUID("6ba7b811-9dad-11d1-80b4-00c04fd430c8")


def _level_for_risk(risk: RiskLevel) -> AlertLevel | None:
    if risk == RiskLevel.very_high:
        return AlertLevel.critical
    if risk == RiskLevel.high:
        return AlertLevel.warning
    return None


def _alert_from_forecast(item: Forecast) -> Alert | None:
    level = _level_for_risk(item.riskLevel)
    if level is None:
        return None
    district = item.districtCode.value
    generated = item.generatedAt.isoformat()
    alert_id = uuid.uuid5(
        _ALERT_NAMESPACE,
        f"{district}:{item.horizonDays}:{generated}",
    )
    title = f"{district} {item.horizonDays}-day {level.value} forecast"
    message = (
        f"{district} is at {item.riskLevel.value} risk over the next "
        f"{item.horizonDays} days."
    )
    return Alert(
        id=alert_id,
        level=level,
        districtCode=item.districtCode,
        title=title,
        message=message,
        createdAt=item.generatedAt,
        status=AlertStatus.active,
    )


class AlertService:
    """JSON-backed alert list rebuilt from forecasts."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: list[Alert] = []
        self._loaded = False

    def _path(self) -> Path:
        return Path(get_settings().hub_data_dir) / "alerts.json"

    def reload(self) -> None:
        with self._lock:
            self._reload_unlocked()

    def _reload_unlocked(self) -> None:
        payload = (
            load_payload("alerts", {"items": []})
            if postgres_enabled()
            else read_json(self._path(), {"items": []}, strict=True)
        )
        items = []
        for raw in payload["items"]:
            row = dict(raw)
            row.setdefault("status", AlertStatus.active.value)
            items.append(Alert.model_validate(row))
        self._items = items
        self._loaded = True

    def _replace_unlocked(self, items: list[Alert]) -> None:
        if items == self._items:
            return
        payload = {"items": [item.model_dump(mode="json") for item in items]}
        if postgres_enabled():
            save_payload("alerts", payload)
        else:
            write_json(self._path(), payload)
        self._items = items

    def rebuild_from_forecasts(self) -> None:
        with self._lock:
            if not self._loaded:
                self._reload_unlocked()
            # Read under the alert lock so a delayed rebuild cannot restore old alerts.
            latest = forecasting_service.latest_items()
            if not latest:
                # A missing forecast store is not a new low-risk issue.
                return
            previous = {item.id: item for item in self._items}
            preserved: list[Alert] = []
            for forecast in latest:
                alert = _alert_from_forecast(forecast)
                if alert is None:
                    continue
                old = previous.get(alert.id)
                if old is not None:
                    alert = alert.model_copy(
                        update={
                            "status": old.status,
                            "acknowledgedAt": old.acknowledgedAt,
                            "resolvedAt": old.resolvedAt,
                        }
                    )
                preserved.append(alert)
            self._replace_unlocked(preserved)

    def update_status(self, alert_id, status: AlertStatus) -> Alert | None:
        now = datetime.now(timezone.utc)
        with self._lock:
            if not self._loaded:
                self._reload_unlocked()
            for index, item in enumerate(self._items):
                if item.id != alert_id:
                    continue
                updates: dict = {"status": status}
                if status == AlertStatus.acknowledged:
                    updates["acknowledgedAt"] = now
                    updates["resolvedAt"] = None
                elif status == AlertStatus.resolved:
                    updates["resolvedAt"] = now
                elif status == AlertStatus.active:
                    updates["acknowledgedAt"] = None
                    updates["resolvedAt"] = None
                updated = item.model_copy(update=updates)
                items = self._items.copy()
                items[index] = updated
                self._replace_unlocked(items)
                return updated
        return None

    def list_alerts(
        self,
        *,
        district_code: str | None = None,
        level: AlertLevel | None = None,
    ) -> list[Alert]:
        with self._lock:
            if not self._loaded:
                self._reload_unlocked()
            items = list(self._items)
        if district_code is not None:
            code = district_code.upper()
            items = [
                item
                for item in items
                if item.districtCode is not None and item.districtCode.value == code
            ]
        if level is not None:
            items = [item for item in items if item.level == level]
        return items

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
            self._loaded = True
            if postgres_enabled():
                clear_store("alerts")
            path = self._path()
            if path.is_file():
                path.unlink()


alert_service = AlertService()
