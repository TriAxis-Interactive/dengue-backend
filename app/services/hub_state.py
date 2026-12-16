"""Reload durable hub stores on process start."""

from __future__ import annotations

from app.services.cnn_service import cnn_service
from app.services.forecasting_service import forecasting_service
from app.services.hitl_service import hitl_service
from app.services.report_service import report_service


def reload_hub_stores() -> None:
    report_service.reload()
    cnn_service.reload()
    forecasting_service.reload()
    hitl_service.reload()
