"""Citizen report create/get + photo media for ML download."""

from datetime import datetime
from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response

from app.api.deps import OfficerAuth, ServiceAuth, UserAuth
from app.core.config import get_settings
from app.models.forecast import DistrictCode, Pagination
from app.models.hitl import (
    CnnLabelReview,
    CnnLabelReviewCreate,
    CnnReviewExportResponse,
)
from app.models.report import (
    OFFICER_WRITABLE_REPORT_STATUSES,
    Report,
    ReportListResponse,
    ReportStatus,
    ReportStatusPatch,
)
from app.services.hitl_service import hitl_service
from app.services.report_service import report_service
from app.services.s3_storage import PhotoStorageError

router = APIRouter(tags=["reports"])


@router.post(
    "/reports",
    response_model=Report,
    status_code=status.HTTP_201_CREATED,
    summary="Create a citizen report with photo",
    operation_id="createReport",
)
async def create_report(
    _auth: UserAuth,
    latitude: Annotated[float, Form()],
    longitude: Annotated[float, Form()],
    photo: Annotated[UploadFile, File()],
    accuracyMeters: Annotated[Optional[float], Form()] = None,
    districtCode: Annotated[Optional[DistrictCode], Form()] = None,
    notes: Annotated[Optional[str], Form()] = None,
    capturedAt: Annotated[Optional[datetime], Form()] = None,
) -> Report:
    cfg = get_settings()
    raw = await photo.read()
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "validation_error", "message": "photo is empty"},
        )
    try:
        return report_service.create_report(
            latitude=latitude,
            longitude=longitude,
            photo_bytes=raw,
            photo_filename=photo.filename,
            photo_content_type=photo.content_type,
            accuracy_meters=accuracyMeters,
            district_code=districtCode,
            notes=notes,
            captured_at=capturedAt,
            settings=cfg,
        )
    except PhotoStorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "storage_error", "message": str(exc)},
        ) from exc


@router.get(
    "/reports",
    response_model=ReportListResponse,
    summary="List citizen reports",
    operation_id="listReports",
)
def list_reports(
    _auth: UserAuth,
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=50, ge=1, le=200),
    status_filter: Optional[ReportStatus] = Query(default=None, alias="status"),
    needsReview: Optional[bool] = Query(default=None),
) -> ReportListResponse:
    items = report_service.list_reports()
    if status_filter is not None:
        items = [r for r in items if r.status == status_filter]
    if needsReview is not None:
        items = [r for r in items if r.needsReview is needsReview]
    total = len(items)
    start = (page - 1) * pageSize
    end = start + pageSize
    return ReportListResponse(
        items=items[start:end],
        pagination=Pagination(page=page, pageSize=pageSize, total=total),
    )


@router.get(
    "/reports/{reportId}",
    response_model=Report,
    summary="Get a citizen report",
    operation_id="getReport",
)
def get_report(reportId: UUID, _auth: UserAuth) -> Report:
    report = report_service.get_report(reportId)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found", "message": f"report {reportId} not found"},
        )
    return report


@router.patch(
    "/reports/{reportId}",
    response_model=Report,
    summary="Update citizen report status",
    operation_id="updateReportStatus",
)
def update_report_status(
    reportId: UUID,
    body: ReportStatusPatch,
    _auth: OfficerAuth,
) -> Report:
    if body.status not in OFFICER_WRITABLE_REPORT_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "validation_error",
                "message": "status is not writable by officers",
            },
        )
    updated = report_service.update_status(reportId, body.status)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found", "message": f"report {reportId} not found"},
        )
    return updated


@router.get(
    "/reports/{reportId}/cnn",
    summary="Get CNN analysis for a report",
    operation_id="getReportCnnAnalysis",
)
def get_report_cnn(reportId: UUID, _auth: UserAuth):
    report = report_service.get_report(reportId)
    if report is None or report.cnn is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "not_found",
                "message": f"CNN result for report {reportId} not found",
            },
        )
    return report.cnn


@router.post(
    "/reports/{reportId}/cnn-review",
    response_model=CnnLabelReview,
    status_code=status.HTTP_201_CREATED,
    summary="Submit HITL CNN label review",
    operation_id="submitCnnLabelReview",
    tags=["cnn", "reports"],
)
def submit_cnn_label_review(
    reportId: UUID,
    body: CnnLabelReviewCreate,
    _auth: OfficerAuth,
) -> CnnLabelReview:
    report = report_service.get_report(reportId)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found", "message": f"report {reportId} not found"},
        )
    if report.cnn is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "validation_error",
                "message": "report has no CNN analysis to review",
            },
        )
    return hitl_service.submit_review(report, body, settings=get_settings())


@router.get(
    "/internal/ml/cnn-reviews/export",
    response_model=CnnReviewExportResponse,
    summary="Export HITL CNN reviews for dengue-ml",
    operation_id="exportCnnLabelReviews",
    tags=["internal-ml"],
)
def export_cnn_label_reviews(
    _auth: ServiceAuth,
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=200, ge=1, le=500),
) -> CnnReviewExportResponse:
    items = hitl_service.list_reviews()
    items = sorted(items, key=lambda r: r.reviewedAt)
    total = len(items)
    start = (page - 1) * pageSize
    end = start + pageSize
    return CnnReviewExportResponse(
        items=items[start:end],
        pagination=Pagination(page=page, pageSize=pageSize, total=total),
    )


@router.get(
    "/media/reports/{reportId}/photo",
    summary="Serve stored report photo (ML download)",
    include_in_schema=False,
)
def get_report_photo(reportId: UUID) -> Response:
    loaded = report_service.load_photo_bytes(reportId)
    if loaded is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found", "message": "photo not found"},
        )
    body, content_type = loaded
    return Response(content=body, media_type=content_type)
