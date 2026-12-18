"""Internal CNN photo jobs + result ingest."""

from fastapi import APIRouter, Query, status

from app.api.deps import ServiceAuth
from app.models.cnn import (
    AcceptedResponse,
    CnnResultBatch,
    PendingPhotoListResponse,
)
from app.models.forecast import Pagination
from app.services.cnn_service import cnn_service
from app.services.image_delivery import list_pending_for_ml
from app.services.report_service import report_service

router = APIRouter(prefix="/internal/ml", tags=["internal-ml"])


@router.get(
    "/photos/pending",
    response_model=PendingPhotoListResponse,
    response_model_exclude_none=True,
    summary="List photos pending CNN analysis",
    operation_id="listPendingCnnPhotos",
)
def list_pending_cnn_photos(
    _auth: ServiceAuth,
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=50, ge=1, le=200),
) -> PendingPhotoListResponse:
    items = list_pending_for_ml(cnn_service.list_pending())
    total = len(items)
    start = (page - 1) * pageSize
    end = start + pageSize
    return PendingPhotoListResponse(
        items=items[start:end],
        pagination=Pagination(page=page, pageSize=pageSize, total=total),
    )


@router.post(
    "/cnn-results",
    response_model=AcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Submit CNN analysis results from dengue-ml",
    operation_id="submitCnnResults",
)
def submit_cnn_results(
    batch: CnnResultBatch,
    _auth: ServiceAuth,
) -> AcceptedResponse:
    count = cnn_service.accept_results(batch)
    for item in batch.items:
        report_service.apply_cnn_status(item.reportId)
    return AcceptedResponse(accepted=True, count=count)
