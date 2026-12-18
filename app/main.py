"""FastAPI entrypoint — keep this thin; only wire routers here."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.endpoints import alerts, auth, cnn, forecast, health, ml_forecasts, reports
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.services.demo_seed import seed_demo_hub
from app.services.hub_state import reload_hub_stores
from app.services.report_service import report_service

configure_logging()
settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    reload_hub_stores()
    if get_settings().seed_demo and not report_service.list_reports():
        seed_demo_hub()
    yield


app = FastAPI(
    title="Dengue Aware API",
    version="0.1.3",
    description="Backend hub for Dengue Early-Warning (contract: dengue-shared OpenAPI v0.1.3).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Map FastAPI 422 validation errors to OpenAPI BadRequest Error shape."""
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={
            "code": "validation_error",
            "message": "Invalid request body",
            "details": {"errors": jsonable_encoder(exc.errors())},
        },
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(
    _request: Request,
    exc: HTTPException,
) -> JSONResponse:
    """Prefer OpenAPI Error objects when handlers pass {code, message}."""
    if isinstance(exc.detail, dict) and "code" in exc.detail and "message" in exc.detail:
        return JSONResponse(
            status_code=exc.status_code,
            content=exc.detail,
            headers=getattr(exc, "headers", None),
        )
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": "error", "message": str(exc.detail)},
        headers=getattr(exc, "headers", None),
    )


# Public reads (needed for dashboard live bind)
app.include_router(health.router, prefix=settings.api_prefix)
app.include_router(auth.router, prefix=settings.api_prefix)
app.include_router(forecast.router, prefix=settings.api_prefix)
app.include_router(alerts.router, prefix=settings.api_prefix)

# Internal ML forecast + CNN ingest
app.include_router(ml_forecasts.router, prefix=settings.api_prefix)
app.include_router(cnn.router, prefix=settings.api_prefix)

# Reports (photo upload enqueues CNN pending)
app.include_router(reports.router, prefix=settings.api_prefix)
