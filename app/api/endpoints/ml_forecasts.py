"""Internal ML forecast ingest.

Public GET /forecasts lives in forecast.py — do not mix them.
"""

from fastapi import APIRouter, status

from app.api.deps import ServiceAuth
from app.models.forecast import AcceptedResponse, ForecastBatch
from app.services.alert_service import alert_service
from app.services.forecasting_service import forecasting_service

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
    count = forecasting_service.accept_batch(batch)
    alert_service.rebuild_from_forecasts()
    return AcceptedResponse(accepted=True, count=count)
