"""Internal ML forecast ingest.

Public GET /forecasts lives in forecast.py — do not mix them.
"""

from fastapi import APIRouter, HTTPException, status

from app.api.deps import ServiceAuth
from app.models.forecast import AcceptedResponse, ForecastBatch
from app.services.alert_service import alert_service
from app.services.forecasting_service import ForecastBatchError, forecasting_service

router = APIRouter(prefix="/internal/ml", tags=["internal-ml"])


@router.post(
    "/forecasts",
    response_model=AcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Publish forecast batch from dengue-ml",
    operation_id="submitForecastBatch",
)
def submit_forecast_batch(
    batch: ForecastBatch,
    _auth: ServiceAuth,
) -> AcceptedResponse:
    try:
        count = forecasting_service.accept_batch(batch)
    except ForecastBatchError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "validation_error", "message": str(exc)},
        ) from exc
    # A retry can repair an interrupted alert write, always from the latest issue.
    alert_service.rebuild_from_forecasts()
    return AcceptedResponse(accepted=True, count=count)
