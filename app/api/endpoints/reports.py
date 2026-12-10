"""Citizen report create/get + photo media for ML download."""

from datetime import datetime
from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.core.config import get_settings
from app.models.forecast import DistrictCode, Pagination
from app.models.report import Report, ReportListResponse, ReportStatus
from app.services.report_service import report_service

router = APIRouter(tags=["reports"])


@router.post(
    "/reports",
    response_model=Report,
    status_code=status.HTTP_201_CREATED,
    summary="Create a citizen report with photo",
    operation_id="createReport",
)
async def create_report(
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
    return report_service.create_report(
        latitude=latitude,
        longitude=longitude,
        photo_bytes=raw,
        photo_filename=photo.filename,
        accuracy_meters=accuracyMeters,
        district_code=districtCode,
        notes=notes,
        captured_at=capturedAt,
        settings=cfg,
    )


@router.get(
    "/reports",
    response_model=ReportListResponse,
    summary="List citizen reports",
    operation_id="listReports",
)
def list_reports(
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=50, ge=1, le=200),
    status_filter: Optional[ReportStatus] = Query(default=None, alias="status"),
) -> ReportListResponse:
    items = report_service.list_reports()
    if status_filter is not None:
        items = [r for r in items if r.status == status_filter]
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
def get_report(reportId: UUID) -> Report:
    report = report_service.get_report(reportId)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found", "message": f"report {reportId} not found"},
        )
    return report


@router.get(
    "/reports/{reportId}/cnn",
    summary="Get CNN analysis for a report",
    operation_id="getReportCnnAnalysis",
)
def get_report_cnn(reportId: UUID):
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


@router.get(
    "/media/reports/{reportId}/photo",
    summary="Serve stored report photo (ML download)",
    include_in_schema=False,
)
def get_report_photo(reportId: UUID) -> FileResponse:
    path = report_service.photo_path(reportId)
    if path is None or not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found", "message": "photo not found"},
        )
    return FileResponse(path)
