"""Public alerts derived from the latest forecast batch."""

from fastapi import APIRouter, Query

from app.api.deps import UserAuth
from app.models.alert import AlertLevel, AlertListResponse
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
