"""Reload durable hub stores on process start."""

from __future__ import annotations

from app.services.alert_service import alert_service
from app.services.cnn_service import cnn_service
from app.services.forecasting_service import forecasting_service
from app.services.hitl_service import hitl_service
from app.services.report_service import report_service


def reload_hub_stores() -> None:
    report_service.reload()
    cnn_service.reload()
    report_service.backfill_analyzed_from_cnn()
    forecasting_service.reload()
    hitl_service.reload()
    alert_service.reload()
    # A crash after persisting forecasts can leave nonempty, outdated alerts.
    alert_service.rebuild_from_forecasts()
