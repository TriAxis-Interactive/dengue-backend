# dengue-backend

API and orchestration service for the Dengue Early-Warning system.

This FastAPI (or equivalent) backend is the hub between citizens, authorities, storage, and ML. It exposes APIs, routes media, and delivers model results without owning training itself.

## Team ownership (avoid merge conflicts)

| Member | GitHub | Primary focus outside this repo | Role on `dengue-backend` |
|--------|--------|----------------------------------|---------------------------|
| **ashmax77** | ashmax77 | `dengue-ml` | Internal ML ingest, CNN/forecast write paths, S3 access for ML jobs, model download |
| **ssg1113** | ssg1113 | `dengue-web`, `dengue-mobile` | Public read/write APIs the UIs call, end-user auth surface, CORS / client-facing errors |

Both pin contracts from `dengue-shared`. Neither should casually edit the other’s owned files below—coordinate on **shared** files only.

### ashmax77 owns

**API paths**

- `GET /internal/ml/photos/pending`
- `POST /internal/ml/cnn-results`
- `POST /internal/ml/forecasts`

**Files / areas**

| Path | Why |
|------|-----|
| `app/api/endpoints/cnn.py` | Prefer **internal** CNN result ingest; keep public GET thin or hand off to ssg1113 if split later |
| `app/services/cnn_service.py` | Pending photo jobs, signed URLs for ML, persist CNN results |
| `app/services/forecasting_service.py` | Accept forecast batches from `dengue-ml`, store for later reads |
| `app/models/forecast.py` | Pydantic models for ML → backend forecast payloads |
| `app/ml_artifacts/` | Runtime model artifact directory (gitignored content) |
| `scripts/download_models.py` | Fetch exported model versions at deploy/startup |
| `tests/test_forecast.py` | Tests for forecast **ingest** / internal ML paths |

**Also owns (conceptually)**

- S3 **read** path used by ML (signed/mediated photo URLs)
- Wiring from cron / `dengue-ml` service auth (`serviceAuth`)

### ssg1113 owns

**API paths**

- `GET /health`, `GET /ready`
- `GET /forecasts`, `GET /forecasts/{districtCode}`
- `GET /reports`, `POST /reports`, `GET /reports/{reportId}`
- `GET /reports/{reportId}/cnn` (UI-facing read)
- `GET /alerts`

**Files / areas**

| Path | Why |
|------|-----|
| `app/api/endpoints/health.py` | Liveness/readiness for clients and deploy |
| `app/api/endpoints/reports.py` | Citizen upload + list/detail for web & mobile |
| `app/api/endpoints/forecast.py` | **Public GET** forecasts for the dashboard |
| `app/services/report_service.py` | Create report, store photo via backend→S3, list/get for UIs |
| `app/models/report.py` | Pydantic models for public report request/response |
| `tests/test_reports.py` | Tests for public report APIs |
| `.env.example` (client-relevant vars) | Document `API` URL / CORS-related settings for web & mobile |

**Also owns (conceptually)**

- End-user `bearerAuth` flows the UIs need
- CORS and client-friendly error shapes for web/mobile
- S3 **upload** path for citizen photos (`POST /reports`)

### Shared — touch carefully (coordinate before editing)

| Path | Rule |
|------|------|
| `app/main.py` | Only add `include_router(...)` lines; do not dump business logic here. One small PR per router. |
| `app/api/deps.py` | Agree on dependency signatures (auth, DB session) before changing. |
| `app/core/config.py` | Add new env vars in a dedicated PR; don’t rename existing keys without telling the other. |
| `app/core/security.py` | ashmax77: service tokens for ML; ssg1113: user JWT — keep helpers separate. |
| `app/core/logging.py` | Shared utility; avoid drive-by refactors. |
| `requirements.txt`, `Dockerfile` | Batch dependency changes; announce in PR description. |
| DB migrations / schema (when added) | **One owner per migration.** Agree columns using `dengue-shared` enums first. |

### Branch & PR habits

- ashmax77 branches: `backend/ml-…` (e.g. `backend/ml-cnn-ingest`)
- ssg1113 branches: `backend/public-…` (e.g. `backend/public-reports-api`)
- Prefer **separate PRs** per owner; merge often.
- Do not both edit `main.py` / `config.py` / `deps.py` in long-lived branches at the same time.
- Fake the other side: ashmax77 can ingest forecasts/CNN before the UI exists; ssg1113 can return empty lists before ML is ready. Shapes stay locked to `dengue-shared` OpenAPI.

### Quick “who do I ask?”

| Question | Owner |
|----------|--------|
| Why doesn’t the dashboard see forecasts? | ssg1113 (GET) + ashmax77 (was batch posted?) |
| Photo upload from mobile broken? | ssg1113 |
| ML can’t pull pending photos / post CNN? | ashmax77 |
| OpenAPI field / enum changed? | Agree in `dengue-shared`, then both bump pin |
| Conflict on `main.py`? | Rebase; keep only your `include_router` hunk |

## What this repo does

- **Public / internal APIs** — Forecast, citizen reports, CNN-related endpoints, and health checks for web and mobile.
- **Citizen photo flow** — Accept uploads from `dengue-mobile`, store them in S3, and make them available to `dengue-ml` for CNN analysis when requested.
- **ML results gateway** — Receive prediction and CNN outputs from `dengue-ml` and serve them to `dengue-web` (and mobile notifications where needed).
- **Auth, config, and logging** — Centralize security and runtime configuration for the apps that call this service.
- **Model artifact loading** — Download specific exported model versions at deploy or startup for inference-facing paths when required.

## What this repo does not do

- Train forecasting or CNN models (that stays in `dengue-ml`)
- Own the long-term UI for authorities (`dengue-web`) or citizen capture UX (`dengue-mobile`)
- Act as the canonical contract store (API shape is aligned with `dengue-shared`)

## Scaffold status

Most endpoint/service files are still **empty stubs** on purpose. Fill in behind your ownership lines only. Do not restructure folders without agreeing first.

**Implemented:**
- `POST /v1/internal/ml/forecasts` (ashmax77) — `ForecastBatch` ingest + `serviceAuth`; in-memory store (`ml_forecasts.py`).
- `GET /v1/internal/ml/photos/pending`, `POST /v1/internal/ml/cnn-results` — CNN job queue + result ingest (`cnn.py`).
- `POST /v1/reports` (multipart photo) — stores file under `UPLOAD_DIR`, sets `photoUrl`, **enqueues CNN pending**.
- `GET /v1/media/reports/{id}/photo` — ML download of stored photo.
- `GET /v1/forecasts`, `GET /v1/forecasts/{districtCode}`, `GET /v1/health|/ready` — public reads over the latest batch (OpenAPI `v0.1.0`; JWT optional later).

Org-wide rules (branches, secrets, contract tags, handoff): `dengue-shared/CONTRIBUTING.md`.

## Pinned contract

Pinned: **`dengue-shared` git tag `v0.1.0`** ([ADR 008](https://github.com/TriAxis-Interactive/dengue-aware-Sri-Lanka/blob/v0.1.0/docs/decisions/008-lock-openapi-v0.1.0-web-aligns.md)).  
Repo: https://github.com/TriAxis-Interactive/dengue-aware-Sri-Lanka/tree/v0.1.0  
Implement only paths in that tag’s `openapi/openapi.yaml`. Bump both owners together for a newer tag.

## Local notes (later)

- Copy `.env.example` → `.env`. Never commit real keys.
- Web/mobile need this API’s public base URL; ML needs service credentials for `/internal/ml/*` only.
