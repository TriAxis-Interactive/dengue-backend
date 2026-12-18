"""Public alerts derived from the latest forecast batch."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import OfficerAuth, UserAuth
from app.models.alert import Alert, AlertLevel, AlertListResponse, AlertStatusPatch
from app.models.forecast import DistrictCode, Pagination
from app.services.alert_service import alert_service

router = APIRouter(tags=["alerts"])


@router.get(
    "/alerts",
    response_model=AlertListResponse,
    summary="List alerts for authorities / subscribed citizens",
    operation_id="listAlerts",
)
def list_alerts(
    _auth: UserAuth,
    districtCode: DistrictCode | None = Query(default=None),
    level: AlertLevel | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=50, ge=1, le=200),
) -> AlertListResponse:
    items = alert_service.list_alerts(
        district_code=districtCode.value if districtCode else None,
        level=level,
    )
    total = len(items)
    start = (page - 1) * pageSize
    end = start + pageSize
    return AlertListResponse(
        items=items[start:end],
        pagination=Pagination(page=page, pageSize=pageSize, total=total),
    )


@router.patch(
    "/alerts/{alertId}",
    response_model=Alert,
    summary="Update alert triage status",
    operation_id="updateAlertStatus",
)
def update_alert_status(
    alertId: UUID,
    body: AlertStatusPatch,
    _auth: OfficerAuth,
) -> Alert:
    updated = alert_service.update_status(alertId, body.status)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found", "message": f"alert {alertId} not found"},
        )
    return updated
