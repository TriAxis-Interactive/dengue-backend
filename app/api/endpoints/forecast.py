"""Public forecast reads (OpenAPI listForecasts / getForecastByDistrict).

Ingest remains on ml_forecasts.py. Auth: OpenAPI marks bearerAuth; Phase B allows
unauthenticated reads so the dashboard can verify live data before JWT lands.
"""

from fastapi import APIRouter, HTTPException, Query, status

from app.models.forecast import (
    DistrictCode,
    Forecast,
    ForecastListResponse,
    Pagination,
)
from app.services.forecasting_service import forecasting_service

router = APIRouter(prefix="/forecasts", tags=["forecasts"])


@router.get(
    "",
    response_model=ForecastListResponse,
    summary="List latest forecasts",
    operation_id="listForecasts",
)
def list_forecasts(
    districtCode: DistrictCode | None = Query(default=None),
    horizonDays: int = Query(default=14, ge=1, le=90),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=50, ge=1, le=200),
) -> ForecastListResponse:
    items = forecasting_service.list_forecasts(
        district_code=districtCode.value if districtCode else None,
        horizon_days=horizonDays,
    )
    total = len(items)
    start = (page - 1) * pageSize
    end = start + pageSize
    return ForecastListResponse(
        items=items[start:end],
        pagination=Pagination(page=page, pageSize=pageSize, total=total),
    )


@router.get(
    "/{districtCode}",
    response_model=Forecast,
    summary="Get forecast for a district",
    operation_id="getForecastByDistrict",
)
def get_forecast_by_district(
    districtCode: DistrictCode,
    horizonDays: int = Query(default=14, ge=1, le=90),
) -> Forecast:
    item = forecasting_service.get_forecast(
        districtCode.value,
        horizon_days=horizonDays,
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "not_found",
                "message": (
                    f"No forecast for districtCode={districtCode.value} "
                    f"horizonDays={horizonDays}"
                ),
            },
        )
    return item
