"""Public alerts — v0.1.0 empty list stub until an alert producer exists."""

from fastapi import APIRouter, Query

from app.api.deps import UserAuth
from app.models.alert import AlertLevel, AlertListResponse
from app.models.forecast import DistrictCode, Pagination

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
    # No alert store yet; empty list keeps clients on the contract.
    _ = (districtCode, level)
    return AlertListResponse(
        items=[],
        pagination=Pagination(page=page, pageSize=pageSize, total=0),
    )
